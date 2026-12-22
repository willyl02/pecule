"""Le bilan de l'année, une page à imprimer : les chiffres de l'année face à la même période de l'année d'avant, les mois,
les catégories, les plus grosses dépenses, les prélèvements qui ont bougé, le patrimoine et les crédits. Vision budget,
arrêté au dernier relevé : une année en cours se compare aux mêmes mois de l'année d'avant, pas à l'année entière."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from . import credits, patrimoine, surveillance, tendances
from .argent import diviser
from .db import sans_accents
from .journal import derniere_date
from .resume_import import ECART_MIN, ECART_PART
from .tableau_de_bord import categories_d_epargne, taux_epargne

GROSSES = 10
DEPART_MAX = "01-31"            # un journal qui commence plus tard n'a pas toute l'année d'avant à comparer


def _periode(conn: sqlite3.Connection, debut: str, fin: str) -> dict:
    revenus, depenses, verse, retire = conn.execute(
        "SELECT coalesce(sum(CASE o.type WHEN 'Revenu' THEN o.montant END), 0),"
        " coalesce(sum(CASE o.type WHEN 'Dépense' THEN o.montant END), 0),"
        " coalesce(sum(CASE WHEN o.type = 'Dépense' AND c.nature = 'Épargne' THEN o.montant END), 0),"
        " coalesce(sum(CASE WHEN o.type = 'Revenu' AND c.nature = 'Épargne' THEN o.montant END), 0)"
        " FROM operations o LEFT JOIN categories c ON c.nom = o.categorie"
        " WHERE o.budget = 1 AND substr(o.date, 1, 10) BETWEEN ? AND ?", (debut, fin)).fetchone()
    return {"revenus": revenus, "depenses": depenses, "solde": revenus - depenses, "verse": verse, "retire": retire,
            "taux_epargne": taux_epargne(revenus, depenses, verse, retire)}


def _par_categorie(conn: sqlite3.Connection, genre: str, debut: str, fin: str) -> dict[str, int]:
    return dict(conn.execute(
        "SELECT categorie, sum(montant) FROM operations WHERE budget = 1 AND type = ?"
        " AND substr(date, 1, 10) BETWEEN ? AND ? GROUP BY 1", (genre, debut, fin)).fetchall())


def _categories(conn: sqlite3.Connection, genre: str, periode: tuple[str, str], avant: tuple[str, str] | None,
                mois: int) -> list[dict]:
    """Les catégories de l'année, la plus grosse d'abord ; celles qui n'existaient que l'année d'avant comptent aussi."""
    epargne = categories_d_epargne(conn)
    siennes = _par_categorie(conn, genre, *periode)
    anciennes = _par_categorie(conn, genre, *avant) if avant else {}
    total = sum(siennes.values())
    lignes = [{"categorie": c, "montant": siennes.get(c, 0), "part": siennes.get(c, 0) / total if total else None,
               "par_mois": diviser(siennes.get(c, 0), mois), "avant": anciennes.get(c, 0) if avant else None,
               "ecart": siennes.get(c, 0) - anciennes.get(c, 0) if avant else None, "epargne": c in epargne}
              for c in {**siennes, **anciennes}]
    return sorted(lignes, key=lambda l: (-l["montant"], l["categorie"]))


def _mois(conn: sqlite3.Connection, annee: int, fin: str) -> list[dict]:
    lignes = []
    for m in range(1, int(fin[5:7]) + 1):
        dernier = f"{annee}-{m:02d}-{calendar.monthrange(annee, m)[1]:02d}"
        lignes.append({"mois": f"{annee}-{m:02d}", "complet": dernier <= fin,
                       **_periode(conn, f"{annee}-{m:02d}-01", dernier)})
    return lignes


def _prelevements(conn: sqlite3.Connection, rattaches: dict[int, list[dict]], debut: str, fin: str) -> list[dict]:
    """Les charges dont le dernier prélèvement de l'année n'a pas le montant du dernier d'avant l'année (à défaut, du
    premier de l'année)."""
    lignes = []
    for c in conn.execute("SELECT id, libelle FROM charges WHERE suspendue_le IS NULL ORDER BY ordre, id"):
        siens = [p for p in rattaches.get(c["id"], []) if p["date"][:10] <= fin]
        de_l_annee = [p for p in siens if p["date"][:10] >= debut]
        if not de_l_annee:
            continue
        avant = next((p for p in reversed(siens) if p["date"][:10] < debut), de_l_annee[0])["montant"]
        apres = de_l_annee[-1]["montant"]
        ecart = apres - avant
        if abs(ecart) >= ECART_MIN and abs(ecart) >= avant * ECART_PART:
            lignes.append({"libelle": c["libelle"], "avant": avant, "apres": apres, "ecart": ecart,
                           "depuis": next(p["date"][:10] for p in de_l_annee if p["montant"] == apres)})
    return sorted(lignes, key=lambda l: -l["ecart"])


def _achats(conn: sqlite3.Connection, debut: str, fin: str, sauf: set[int], epargne: set[str]) -> list[dict]:
    """Les plus gros achats, sans les charges ni l'épargne. Un achat payé en plusieurs fois compte une fois, pour ce qui
    en a été payé dans la période ; les parts d'une opération partagée restent ensemble."""
    lignes = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, categorie, montant FROM releve WHERE budget = 1 AND type = 'Dépense'"
        " AND substr(date, 1, 10) BETWEEN ? AND ? ORDER BY date, id", (debut, fin))]
    lignes = [{**l, "fois": 1} for l in lignes if l["id"] not in sauf and l["categorie"] not in epargne]
    for e in conn.execute("SELECT marchand, montant_total, echeances FROM echelonnes WHERE trim(marchand) <> ''"
                          " AND echeances > 1"):
        mot, montant = sans_accents(e["marchand"].strip()), e["montant_total"] / e["echeances"]
        siennes = [l for l in lignes if l["fois"] == 1 and mot in sans_accents(l["libelle"])
                   and montant * 0.9 <= l["montant"] <= montant * 1.1][:e["echeances"]]
        if len(siennes) > 1:
            ids = {l["id"] for l in siennes}
            lignes = [l for l in lignes if l["id"] not in ids]
            lignes.append({**siennes[0], "montant": sum(l["montant"] for l in siennes), "fois": len(siennes)})
    return sorted(lignes, key=lambda l: (-l["montant"], l["date"], l["id"]))[:GROSSES]


def _patrimoine(conn: sqlite3.Connection, annee: int) -> dict | None:
    points = patrimoine.calculer(conn)["mois"]
    siens = [p for p in points if p["mois"][:4] == str(annee)]
    if not siens:
        return None
    # le point de départ : la fin de l'année d'avant, sinon le premier mois connu de l'année
    debut = next((p for p in points if p["mois"] == f"{annee - 1}-12"), siens[0])
    cles = ("comptes", "livrets", "biens", "dettes", "net")
    return {"debut": {"date": debut["date"], **{k: debut[k] for k in cles}},
            "fin": {"date": siens[-1]["date"], **{k: siens[-1][k] for k in cles}},
            "variation": siens[-1]["net"] - debut["net"]}


def _credits(conn: sqlite3.Connection, debut: str, fin: str, aujourdhui: date) -> dict | None:
    """Ce qui a été payé dans l'année sur chaque crédit (échéances et remboursements anticipés retrouvés au journal), et
    ce qu'il reste à rembourser aujourd'hui."""
    d = credits.calculer(conn, aujourdhui)
    if not d["credits"]:
        return None
    _, _, _, _, paiements = credits._les_paiements(conn, min(aujourdhui, date.fromisoformat(fin)))
    anticipes = {c: [a for a in siens if a["operation_id"] and debut <= a["date"] <= fin]
                 for c, siens in credits.les_anticipes(conn).items()}
    lignes = []
    for c in d["credits"]:
        membres = [c["id"], *(u["id"] for u in c["utilisations"])]
        siens = {p["id"]: p["montant"] for m in membres for p in paiements.get(m, []) if debut <= p["date"][:10] <= fin}
        extra = sum(a["montant"] for m in membres for a in anticipes.get(m, []))
        restant = c["calcul"]["restant_estime"]
        if siens or extra or restant > 0:
            lignes.append({"nom": c["nom"], "paye": sum(siens.values()) + extra, "echeances": len(siens),
                           "anticipe": extra, "restant": restant})
    return {"lignes": sorted(lignes, key=lambda l: -l["paye"]), "paye": sum(l["paye"] for l in lignes),
            "restant": d["totaux"]["restant"]}


def calculer(conn: sqlite3.Connection, annee: int, aujourdhui: date) -> dict:
    """Le bilan d'une année (centimes) ; `mois` vide si elle n'a aucune opération."""
    toutes = [int(r[0]) for r in conn.execute("SELECT DISTINCT substr(date, 1, 4) FROM operations ORDER BY 1")]
    frontiere = (derniere_date(conn) or "")[:10]
    premiere = (conn.execute("SELECT min(date) FROM operations").fetchone()[0] or "")[:10]
    debut, fin = f"{annee}-01-01", min(f"{annee}-12-31", frontiere)
    base = {"annee": annee, "annees": toutes, "au": fin, "complet": fin == f"{annee}-12-31"}
    if annee not in toutes or fin < debut:
        return {**base, "mois": []}
    avant = None
    if premiere <= f"{annee - 1}-{DEPART_MAX}":
        jour = min(int(fin[8:10]), calendar.monthrange(annee - 1, int(fin[5:7]))[1])
        if int(fin[8:10]) == calendar.monthrange(annee, int(fin[5:7]))[1]:      # une fin de mois reste une fin de mois
            jour = calendar.monthrange(annee - 1, int(fin[5:7]))[1]
        avant = (f"{annee - 1}-01-01", f"{annee - 1}-{fin[5:7]}-{jour:02d}")
    periode = (debut, fin)
    mois = _mois(conn, annee, fin)
    avec = [m for m in mois if m["revenus"] or m["depenses"]]
    complets = [m for m in avec if m["complet"]]
    rattaches = surveillance.rattacher(conn)
    recurrentes = {p["id"] for siens in rattaches.values() for p in siens}
    chiffres = _periode(conn, *periode)
    nombre = len(avec) or 1
    return {**base, "comparaison": {"annee": annee - 1, "au": avant[1]} if avant else None,
            "chiffres": {**chiffres, "revenus_par_mois": diviser(chiffres["revenus"], nombre),
                         "depenses_par_mois": diviser(chiffres["depenses"], nombre)},
            "avant": _periode(conn, *avant) if avant else None, "mois": mois,
            "meilleur": max(complets, key=lambda m: m["solde"])["mois"] if len(complets) > 1 else None,
            "pire": min(complets, key=lambda m: m["solde"])["mois"] if len(complets) > 1 else None,
            "depenses": _categories(conn, "Dépense", periode, avant, nombre),
            "revenus": _categories(conn, "Revenu", periode, avant, nombre),
            "natures": tendances.cinquante_trente_vingt(conn, annee)["parts"],
            "plus_grosses": _achats(conn, *periode, recurrentes, categories_d_epargne(conn)),
            "prelevements": _prelevements(conn, rattaches, *periode),
            "patrimoine": _patrimoine(conn, annee), "credits": _credits(conn, *periode, aujourdhui)}
