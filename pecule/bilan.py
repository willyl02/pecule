"""Le bilan du mois (spec lot 6 § 6.5) : les chiffres du mois face à « d'habitude », ce qui a bougé, besoin / envie /
épargne, les plus grosses dépenses, le patrimoine ; et l'analyse écrite par Claude (§ 6.6), seule écriture du
connecteur. Vision budget, comme Tendances. Le bilan s'arrête au dernier relevé, pas à la date du jour.
"""
from __future__ import annotations

import calendar
import re
import sqlite3
from datetime import datetime

from . import actions, patrimoine, tendances
from .argent import diviser
from .db import transaction
from .journal import date_complete
from .tableau_de_bord import taux_epargne

LONGUEUR_MAX = 4000
SEUIL_ECART = 1000          # 10 € : en deçà, un écart ne « bouge » pas
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")
ACTION_ANALYSE = "analyse du mois écrite par Claude"
ACTION_SUPPRESSION = "analyse du mois supprimée"
_FORMAT = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def libelle(mois: str) -> str:
    return f"{MOIS[int(mois[5:7]) - 1]} {mois[:4]}"


def mois_disponibles(conn: sqlite3.Connection) -> list[str]:
    """Les mois qui ont des opérations, du plus ancien au plus récent."""
    return [r[0] for r in conn.execute("SELECT DISTINCT substr(date, 1, 7) FROM operations ORDER BY 1")]


def _fin_du_mois(mois: str) -> str:
    a, m = int(mois[:4]), int(mois[5:7])
    return f"{mois}-{calendar.monthrange(a, m)[1]:02d}"


def mois_par_defaut(conn: sqlite3.Connection) -> str | None:
    """Le dernier mois complet : celui du dernier relevé s'il s'arrête au dernier jour du mois, sinon le mois d'avant ;
    si ce mois n'a pas d'opération, le dernier mois qui en a (en cours, donc)."""
    frontiere = date_complete(conn)
    if not frontiere:
        return None
    mois = frontiere[:7]
    if frontiere[:10] < _fin_du_mois(mois):
        a, m = int(mois[:4]), int(mois[5:7])
        mois = f"{a - 1:04d}-12" if m == 1 else f"{a:04d}-{m - 1:02d}"
    # sans opération ce mois-là (un premier relevé arrêté en cours de mois) : le dernier mois qui en a
    disponibles = mois_disponibles(conn)
    if mois in disponibles or not disponibles:
        return mois if disponibles else None
    return max((m for m in disponibles if m <= frontiere[:7]), default=disponibles[-1])


def _verifier(conn: sqlite3.Connection, mois: str) -> list[str]:
    if not isinstance(mois, str) or not _FORMAT.match(mois):
        raise ValueError("Mois invalide : AAAA-MM.")
    disponibles = mois_disponibles(conn)
    if mois not in disponibles:
        raise ValueError(f"Aucune opération en {libelle(mois)}.")
    return disponibles


def _chiffres(conn: sqlite3.Connection, mois: str) -> dict:
    revenus, depenses = conn.execute(
        "SELECT coalesce(sum(CASE type WHEN 'Revenu' THEN montant END), 0),"
        " coalesce(sum(CASE type WHEN 'Dépense' THEN montant END), 0) FROM operations"
        " WHERE budget = 1 AND substr(date, 1, 7) = ?", (mois,)).fetchone()
    verse, retire = conn.execute(
        "SELECT coalesce(sum(CASE o.type WHEN 'Dépense' THEN o.montant END), 0),"
        " coalesce(sum(CASE o.type WHEN 'Revenu' THEN o.montant END), 0) FROM operations o"
        " JOIN categories c ON c.nom = o.categorie WHERE c.nature = 'Épargne' AND o.budget = 1"
        " AND substr(o.date, 1, 7) = ?", (mois,)).fetchone()
    return {"revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
            "taux_epargne": taux_epargne(revenus, depenses, verse, retire), "verse": verse, "retire": retire}


def _par_sous_categorie(conn: sqlite3.Connection, mois: str) -> dict[tuple[str, str], int]:
    return {(r[0], r[1]): r[2] for r in conn.execute(
        "SELECT categorie, sous_categorie, sum(montant) FROM operations WHERE budget = 1 AND type = 'Dépense'"
        " AND substr(date, 1, 7) = ? GROUP BY 1, 2", (mois,))}


def _habitude(conn: sqlite3.Connection, avant: list[str]) -> dict | None:
    if not avant:
        return None
    chiffres = [_chiffres(conn, m) for m in avant]
    n = len(avant)
    total = {k: sum(c[k] for c in chiffres) for k in ("revenus", "depenses", "solde", "verse", "retire")}
    moyenne = {k: diviser(total[k], n) for k in ("revenus", "depenses", "solde")}
    taux = taux_epargne(total["revenus"], total["depenses"], total["verse"], total["retire"])
    return {**moyenne, "taux_epargne": taux, "mois": n}


def _ecarts(conn: sqlite3.Connection, mois: str, avant: list[str]) -> dict:
    if not avant:
        return {"hausses": [], "baisses": []}
    du_mois = _par_sous_categorie(conn, mois)
    cumuls: dict[tuple[str, str], int] = {}
    for m in avant:
        for cle, montant in _par_sous_categorie(conn, m).items():
            cumuls[cle] = cumuls.get(cle, 0) + montant
    lignes = []
    for cle in sorted(set(du_mois) | set(cumuls)):
        habitude = diviser(cumuls.get(cle, 0), len(avant))
        montant = du_mois.get(cle, 0)
        lignes.append({"categorie": cle[0], "sous_categorie": cle[1], "montant": montant, "habitude": habitude,
                       "ecart": montant - habitude})
    hausses = sorted((l for l in lignes if l["ecart"] >= SEUIL_ECART), key=lambda l: -l["ecart"])[:3]
    baisses = sorted((l for l in lignes if l["ecart"] <= -SEUIL_ECART), key=lambda l: l["ecart"])[:3]
    return {"hausses": hausses, "baisses": baisses}


def _natures(conn: sqlite3.Connection, mois: str) -> dict:
    par = tendances.depenses_par_nature(conn, int(mois[:4]))
    i = int(mois[5:7]) - 1
    total = sum(v[i] for v in par.values())
    return {"parts": [{"nature": n, "cible": cible, "montant": par[n][i],
                       "part": par[n][i] / total if total else None} for n, cible in tendances.CIBLES.items()],
            "total": total}


def _patrimoine(conn: sqlite3.Connection, mois: str) -> dict | None:
    points = patrimoine.calculer(conn)["mois"]
    i = next((k for k, p in enumerate(points) if p["mois"] == mois), None)
    if i is None:
        return None
    return {"net": points[i]["net"], "variation": points[i]["net"] - points[i - 1]["net"] if i else None,
            "dont_credits": points[i]["dont_credits"]}


def analyse(conn: sqlite3.Connection, mois: str) -> dict | None:
    ligne = conn.execute("SELECT texte, ecrit_le FROM analyses WHERE mois = ?", (mois,)).fetchone()
    return dict(ligne) if ligne else None


def calculer(conn: sqlite3.Connection, mois: str) -> dict:
    """Le bilan d'un mois qui a des opérations (montants en centimes)."""
    disponibles = _verifier(conn, mois)
    i = disponibles.index(mois)
    avant = disponibles[max(0, i - 12):i]
    frontiere = date_complete(conn)
    plus = [dict(r) for r in conn.execute(
        "SELECT date, libelle, categorie, sous_categorie, montant FROM operations WHERE budget = 1"
        " AND type = 'Dépense' AND substr(date, 1, 7) = ? ORDER BY montant DESC, date, id LIMIT 5", (mois,))]
    return {"mois": mois, "libelle": libelle(mois),
            "complet": frontiere is not None and frontiere[:10] >= _fin_du_mois(mois), "au": frontiere,
            "precedent": disponibles[i - 1] if i else None,
            "suivant": disponibles[i + 1] if i + 1 < len(disponibles) else None, "disponibles": disponibles,
            "chiffres": _chiffres(conn, mois), "habitude": _habitude(conn, avant), "ecarts": _ecarts(conn, mois, avant),
            "natures": _natures(conn, mois), "plus_grosses": plus, "patrimoine": _patrimoine(conn, mois),
            "analyse": analyse(conn, mois)}


def enregistrer_analyse(conn: sqlite3.Connection, mois: str, texte: str) -> int:
    """L'analyse du mois écrite par Claude (remplace la précédente) ; rend le nombre de caractères gardés."""
    texte = (texte if isinstance(texte, str) else "").strip()
    if not texte:
        raise ValueError("L'analyse est vide.")
    if len(texte) > LONGUEUR_MAX:
        raise ValueError(f"L'analyse dépasse {LONGUEUR_MAX} caractères ({len(texte)}) : raccourcis-la.")
    with transaction(conn):
        _verifier(conn, mois)
        conn.execute("INSERT INTO analyses (mois, texte, ecrit_le) VALUES (?, ?, ?) ON CONFLICT (mois) DO UPDATE"
                     " SET texte = excluded.texte, ecrit_le = excluded.ecrit_le",
                     (mois, texte, datetime.now().isoformat(timespec="seconds")))
        actions.noter(conn, None, ACTION_ANALYSE, libelle(mois))
    return len(texte)


def supprimer_analyse(conn: sqlite3.Connection, personne_id: int | None, mois: str) -> None:
    if not isinstance(mois, str) or not _FORMAT.match(mois):
        raise ValueError("Mois invalide : AAAA-MM.")
    with transaction(conn):
        if conn.execute("DELETE FROM analyses WHERE mois = ?", (mois,)).rowcount:
            actions.noter(conn, personne_id, ACTION_SUPPRESSION, libelle(mois))
