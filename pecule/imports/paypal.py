"""Relevé PayPal : import (docs/reference/import.md § 7) et rapprochement avec le journal bancaire
(docs/reference/cartes-paypal.md § 2).

PayPal écrit le marchand sur la ligne d'achat, et l'alimentation depuis la banque (« Virement bancaire… ») sur une
autre ligne, à la même seconde et sans nom : elle reprend le marchand de son horodatage. Le rapprochement retrouve,
pour chaque ligne « PAYPAL » du relevé bancaire, l'alimentation qu'elle paie, pour écrire le marchand dans le
commentaire et, si la ligne n'était pas ventilée, sa catégorie.
"""
from __future__ import annotations

import sqlite3
from datetime import date as Date

from ..classement import A_CLASSER, Classeur, non_classee
from .releves import Releve

ACHAT = "Achat"
PRELEVEMENT = "Prélèvement bancaire"
NON_VENTILES = "Paiements non ventilés"
PREFIXE = "PayPal : "
JOURS_MAX = 6


def nature(type_paypal: str) -> str:
    t = (type_paypal or "").strip().lower()
    if t.startswith("virement bancaire"):
        return PRELEVEMENT
    if "utorisation" in t:
        return "Autorisation"
    if "remboursement" in t:
        return "Remboursement"
    if t.startswith("paiement"):
        return ACHAT
    if t.startswith("retrait"):
        return "Retrait"
    if t.startswith("dépôt"):
        return "Dépôt"
    return "Autre"


def _cle(numero: str, type_paypal: str, etat: str, heure: str) -> tuple[str, str, str, str]:
    return (numero or "").strip().upper(), (type_paypal or "").strip(), (etat or "").strip(), (heure or "").strip()


def importer(conn: sqlite3.Connection, releve: Releve, import_id: int | None, classeur: Classeur) -> dict:
    """Ajoute les lignes nouvelles du relevé. Rend ajoutees, deja, achats, prelevements, total_achats (centimes,
    achats ajoutés) et a_classer (achats et prélèvements ajoutés sans catégorie)."""
    vues = {_cle(*r) for r in conn.execute("SELECT numero, type_paypal, etat, heure FROM paypal")}
    marchands: dict[tuple[Date, str], str] = {}
    for ligne in releve.lignes:
        if ligne.nom:
            marchands.setdefault((ligne.date, ligne.heure), ligne.nom)
    r = {"ajoutees": 0, "deja": 0, "achats": 0, "prelevements": 0, "total_achats": 0, "a_classer": 0}
    for ligne in releve.lignes:
        cle = _cle(ligne.numero, ligne.type_paypal, ligne.etat, ligne.heure)
        if cle in vues:
            r["deja"] += 1
            continue
        vues.add(cle)
        marchand = ligne.nom or marchands.get((ligne.date, ligne.heure), "")
        genre = nature(ligne.type_paypal)
        categorie = sous_categorie = None
        if genre in (ACHAT, PRELEVEMENT):
            categorie, sous_categorie = classeur.par_regle(marchand) or A_CLASSER
            r["a_classer"] += non_classee(categorie, sous_categorie)
        conn.execute(
            "INSERT INTO paypal (date, heure, marchand, nature, type_paypal, etat, montant, numero, categorie,"
            " sous_categorie, import_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ligne.date.isoformat(), ligne.heure.strip(), marchand, genre, ligne.type_paypal.strip(), ligne.etat.strip(),
             ligne.montant, ligne.numero.strip(), categorie, sous_categorie, import_id))
        r["ajoutees"] += 1
        if genre == ACHAT:
            r["achats"] += 1
            r["total_achats"] += abs(ligne.montant)
        elif genre == PRELEVEMENT:
            r["prelevements"] += 1
    return r


def rapprocher(conn: sqlite3.Connection) -> dict:
    """Refait tout le rapprochement. Rend lignes (« PAYPAL » au journal), appariees, sans, classees."""
    conn.execute("UPDATE paypal SET correspondance_date = NULL, ecart_jours = NULL")
    libres = [{**dict(p), "jour": Date.fromisoformat(p["date"]), "prise": False} for p in conn.execute(
        "SELECT id, date, marchand, montant, categorie, sous_categorie FROM paypal WHERE nature = ? ORDER BY id",
        (PRELEVEMENT,))]
    r = {"lignes": 0, "appariees": 0, "sans": 0, "classees": 0}
    for op in conn.execute("SELECT id, date, type, montant, libelle, categorie, sous_categorie, commentaire"
                           " FROM operations ORDER BY date, id").fetchall():
        if not "".join((op["libelle"] or "").split()).upper().startswith("PAYPAL"):
            continue
        r["lignes"] += 1
        jour = Date.fromisoformat(op["date"])
        signe = -op["montant"] if op["type"] == "Dépense" else op["montant"]
        candidates = [p for p in libres if not p["prise"] and p["montant"] + signe == 0
                      and 0 <= (jour - p["jour"]).days <= JOURS_MAX]
        if not candidates:
            r["sans"] += 1
            continue
        p = min(candidates, key=lambda c: (jour - c["jour"]).days)  # à égalité, la première du relevé
        p["prise"] = True
        r["appariees"] += 1
        conn.execute("UPDATE paypal SET correspondance_date = ?, ecart_jours = ? WHERE id = ?",
                     (op["date"], (jour - p["jour"]).days, p["id"]))
        if not p["marchand"]:
            continue
        maj = {}
        if not op["commentaire"] or op["commentaire"].startswith(PREFIXE):
            maj["commentaire"] = f"{PREFIXE}{p['marchand']}"
        pas_ventilee = op["categorie"] == NON_VENTILES or non_classee(op["categorie"], op["sous_categorie"])
        if pas_ventilee and p["categorie"] and not non_classee(p["categorie"], p["sous_categorie"]):
            maj["categorie"], maj["sous_categorie"] = p["categorie"], p["sous_categorie"] or ""
            r["classees"] += 1
        maj = {c: v for c, v in maj.items() if v != op[c]}
        if maj:
            conn.execute(f"UPDATE operations SET {', '.join(f'{c} = ?' for c in maj)} WHERE id = ?",
                         (*maj.values(), op["id"]))
    return r
