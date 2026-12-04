"""Cartes à débit différé : synthèse par carte, rapprochement mois par mois des règlements prélevés et des achats
détaillés, répartitions par catégorie, par mois et par sous-catégorie (docs/reference/cartes-paypal.md § 1).

Une carte est un compte de nature « carte » ; ses achats sont au journal un par un, et le compte courant porte une
ligne « DEBIT DIFFERE … NNNN » par règlement. Pécule retranche les remboursements d'une carte (ses lignes de type
Revenu) et prend toutes les cartes ; `comme_le_classeur` reproduit le classeur, qui additionne toutes les lignes,
pour la comparaison. La synthèse et les répartitions lisent l'année sur la date de la ligne, le rapprochement sur la
date de règlement.
"""
from __future__ import annotations

import re
import sqlite3

from .argent import diviser

MARQUE = "DEBIT DIFFERE"
TOLERANCE = 2   # centimes : en dessous, le détail de la carte reconstitue ses règlements


def est_reglement(libelle: str) -> str | None:
    """Le numéro (4 derniers caractères) de la carte qu'un règlement groupé « DEBIT DIFFERE … NNNN » solde ; None
    pour une autre ligne."""
    texte = (libelle or "").strip()
    return texte[-4:] if MARQUE in texte.upper() else None


def _numero(nom: str, numero_carte: str | None) -> str | None:
    if numero_carte:
        return numero_carte
    trouve = re.findall(r"(?<!\d)(\d{4})(?!\d)", nom or "")
    return trouve[0] if trouve else None


def lister_cartes(conn: sqlite3.Connection) -> list[dict]:
    """Les comptes de nature carte, dans l'ordre des comptes, avec le numéro qui désigne leurs règlements (celui du
    compte, sinon les 4 chiffres de son nom)."""
    return [{"compte": r["nom"], "numero": _numero(r["nom"], r["numero_carte"])}
            for r in conn.execute("SELECT nom, numero_carte FROM comptes WHERE nature = 'carte' ORDER BY ordre, id")]


def _cartes(conn: sqlite3.Connection, noms: list[str] | None) -> list[dict]:
    if noms is None:
        return lister_cartes(conn)
    numeros = {r["nom"]: r["numero_carte"] for r in conn.execute("SELECT nom, numero_carte FROM comptes")}
    return [{"compte": n, "numero": _numero(n, numeros.get(n))} for n in noms]


def _signe(comme_le_classeur: bool) -> str:
    """L'expression SQL du montant d'une ligne : les remboursements se retranchent, sauf comme le classeur."""
    return "montant" if comme_le_classeur else "CASE WHEN type = 'Dépense' THEN montant ELSE -montant END"


def _reglements(conn: sqlite3.Connection, colonne: str, debut: str, fin: str, signe: str) -> list[tuple[str, str, int]]:
    """(numéro de carte, date, montant) des règlements groupés dont `colonne` tombe entre debut et fin."""
    lignes = conn.execute(f"SELECT libelle, {colonne} AS jour, {signe} AS montant FROM operations"
                          f" WHERE instr(upper(libelle), '{MARQUE}') > 0 AND {colonne} >= ? AND {colonne} <= ?",
                          (debut, fin)).fetchall()
    return [(est_reglement(l["libelle"]), l["jour"], l["montant"]) for l in lignes]


def _part(x: int, total: int) -> float | None:
    return x / total if total else None


def _synthese(conn, annee, liste, comme_le_classeur):
    debut, fin = f"{annee}-01-01", f"{annee}-12-31"
    signe = _signe(comme_le_classeur)
    filtre_type = "" if comme_le_classeur else " AND type = 'Dépense'"
    reglements = _reglements(conn, "date", debut, fin, signe)
    lignes = []
    for c in liste:
        achats, premier, dernier = conn.execute(
            f"SELECT count(*), min(date), max(date) FROM operations WHERE compte = ? AND date >= ? AND date <= ?"
            f"{filtre_type}", (c["compte"], debut, fin)).fetchone()
        total = conn.execute(f"SELECT coalesce(sum({signe}), 0) FROM operations"
                             " WHERE compte = ? AND date >= ? AND date <= ?", (c["compte"], debut, fin)).fetchone()[0]
        preleve = sum(m for n, _, m in reglements if c["numero"] and n == c["numero"])
        ecart = total - preleve
        detail = "Aucun" if achats == 0 else ("Complet" if abs(ecart) < TOLERANCE else "Partiel")
        lignes.append({"compte": c["compte"], "numero": c["numero"], "achats": achats, "total": total,
                       "panier": diviser(total, achats) if achats else None, "premier": premier, "dernier": dernier,
                       "preleve": preleve, "ecart": ecart, "detail": detail})
    totaux = {k: sum(l[k] for l in lignes) for k in ("achats", "total", "preleve", "ecart")}
    return {"lignes": lignes, "totaux": totaux}


def _rapprochement(conn, annee, liste, comme_le_classeur):
    signe = _signe(comme_le_classeur)
    reglements = _reglements(conn, "date_reglement", f"{annee}-01-01", f"{annee}-12-31", signe)
    detailles = {}
    if liste:
        marques = ",".join("?" * len(liste))
        for r in conn.execute(
                f"SELECT compte, CAST(substr(date_reglement, 6, 2) AS INTEGER) AS mois, sum({signe}) AS montant"
                f" FROM operations WHERE compte IN ({marques}) AND date_reglement >= ? AND date_reglement <= ?"
                " GROUP BY compte, mois", [c["compte"] for c in liste] + [f"{annee}-01-01", f"{annee}-12-31"]):
            detailles[(r["compte"], r["mois"])] = r["montant"]
    mois = []
    for m in range(1, 13):
        par_carte = {}
        for c in liste:
            preleve = sum(v for n, jour, v in reglements if c["numero"] and n == c["numero"] and int(jour[5:7]) == m)
            par_carte[c["compte"]] = {"preleve": preleve, "detaille": detailles.get((c["compte"], m), 0)}
        preleve = sum(v["preleve"] for v in par_carte.values())
        detaille = sum(v["detaille"] for v in par_carte.values())
        mois.append({"mois": m, "par_carte": par_carte, "preleve": preleve, "detaille": detaille,
                     "ecart": detaille - preleve})
    totaux = {k: sum(m[k] for m in mois) for k in ("preleve", "detaille")}
    return {"mois": mois, "totaux": {**totaux, "ecart": totaux["detaille"] - totaux["preleve"]}}


def _sommes(conn, annee, noms, comme_le_classeur, cle: str) -> dict[tuple, dict[str, int]]:
    """{clé de regroupement: {carte: montant}} des lignes des cartes `noms` datées dans l'année."""
    if not noms:
        return {}
    marques = ",".join("?" * len(noms))
    resultat: dict[tuple, dict[str, int]] = {}
    for r in conn.execute(
            f"SELECT {cle}, compte, sum({_signe(comme_le_classeur)}) AS montant FROM operations"
            f" WHERE compte IN ({marques}) AND date >= ? AND date <= ? GROUP BY {cle}, compte",
            list(noms) + [f"{annee}-01-01", f"{annee}-12-31"]):
        resultat.setdefault(tuple(r)[:-2], {})[r["compte"]] = r["montant"]
    return resultat


def _par_categorie(conn, annee, noms, comme_le_classeur):
    sommes = {k[0]: v for k, v in _sommes(conn, annee, noms, comme_le_classeur, "categorie").items()}
    ordre = [r["nom"] for r in conn.execute("SELECT nom FROM categories ORDER BY ordre, id")]
    ordre += sorted(c for c in sommes if c not in ordre)
    lignes = []
    for categorie in ordre:
        par_carte = {n: sommes.get(categorie, {}).get(n, 0) for n in noms}
        lignes.append({"categorie": categorie, "par_carte": par_carte, "total": sum(par_carte.values())})
    total = sum(l["total"] for l in lignes)
    for l in lignes:
        l["part"] = _part(l["total"], total)
        l["moyenne"] = diviser(l["total"], 12)
    return {"lignes": lignes, "total": total}


def _par_mois(conn, annee, noms, comme_le_classeur):
    sommes = {int(k[0]): v for k, v in
              _sommes(conn, annee, noms, comme_le_classeur, "CAST(substr(date, 6, 2) AS INTEGER)").items()}
    resultat = []
    for m in range(1, 13):
        par_carte = {n: sommes.get(m, {}).get(n, 0) for n in noms}
        resultat.append({"mois": m, "par_carte": par_carte, "total": sum(par_carte.values())})
    return resultat


def _par_sous_categorie(conn, annee, noms, comme_le_classeur):
    sommes = _sommes(conn, annee, noms, comme_le_classeur, "categorie, sous_categorie")
    lignes = []
    for (categorie, sous_categorie), montants in sommes.items():
        par_carte = {n: montants.get(n, 0) for n in noms}
        total = sum(par_carte.values())
        if total:
            lignes.append({"categorie": categorie, "sous_categorie": sous_categorie, "par_carte": par_carte,
                           "total": total})
    lignes.sort(key=lambda l: (-l["total"], l["categorie"], l["sous_categorie"]))
    total = sum(l["total"] for l in lignes)
    for l in lignes:
        l["part"] = _part(l["total"], total)
    return {"lignes": lignes, "total": total}


def vue(conn: sqlite3.Connection, annee: int, *, cartes: list[str] | None = None,
        cartes_repartition: list[str] | None = None, comme_le_classeur: bool = False) -> dict:
    """La page Cartes de l'année : `cartes` (noms des comptes, par défaut toutes les cartes) pour la synthèse et le
    rapprochement, `cartes_repartition` (par défaut les mêmes) pour les trois répartitions."""
    liste = _cartes(conn, cartes)
    noms = [c["compte"] for c in liste] if cartes_repartition is None else list(cartes_repartition)
    return {"cartes": [c["compte"] for c in liste],
            "synthese": _synthese(conn, annee, liste, comme_le_classeur),
            "rapprochement": _rapprochement(conn, annee, liste, comme_le_classeur),
            "par_categorie": _par_categorie(conn, annee, noms, comme_le_classeur),
            "par_mois": _par_mois(conn, annee, noms, comme_le_classeur),
            "par_sous_categorie": _par_sous_categorie(conn, annee, noms, comme_le_classeur)}
