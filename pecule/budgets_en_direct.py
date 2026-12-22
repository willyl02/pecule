"""Les budgets du mois en direct : pour chaque catégorie à budget, ce que la Prévision prévoit, ce que le journal a déjà,
ce qu'il reste et si le rythme tient jusqu'à la fin du mois. Les budgets sont ceux de la Prévision (le réglage de
l'année, ou la saisie du mois), les dépenses celles de la vision budget, achats de carte à leur date.

États : `sans` (pas de budget), `attente` (rien n'est encore relevé ce mois-ci), `depasse`, `vite` (en cours de mois, la part dépensée dépasse de plus de dix points la
part du mois déjà relevée), `ok`.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from .a_venir import mois_plus
from .argent import diviser
from .journal import derniere_date
from .projection import budgets_du_mois

MARGE = 0.10        # l'avance tolérée sur le rythme du mois
MOIS_MOYENNE = 6    # la moyenne proposée pour fixer un budget


def _depenses(conn: sqlite3.Connection, du: str, au: str) -> dict[str, int]:
    return dict(conn.execute(
        "SELECT coalesce(categorie, ''), sum(montant) FROM operations WHERE budget = 1 AND type = 'Dépense'"
        " AND substr(date, 1, 7) BETWEEN ? AND ? GROUP BY 1", (du, au)).fetchall())


def _moyennes(conn: sqlite3.Connection, annee: int, mois: int) -> dict[str, int]:
    """La dépense moyenne par mois sur les six mois d'avant (moins si le journal commence après)."""
    debut = conn.execute("SELECT min(substr(date, 1, 7)) FROM operations").fetchone()[0]
    clefs = ["%04d-%02d" % mois_plus(annee, mois, -k) for k in range(MOIS_MOYENNE, 0, -1)]
    clefs = [c for c in clefs if debut and c >= debut]
    if not clefs:
        return {}
    return {c: diviser(v, len(clefs)) for c, v in _depenses(conn, clefs[0], clefs[-1]).items()}


def calculer(conn: sqlite3.Connection, aujourdhui: date, mois: tuple[int, int] | None = None) -> dict:
    courant = (aujourdhui.year, aujourdhui.month)
    annee, m = mois or courant
    cle = f"{annee:04d}-{m:02d}"
    statut = "en_cours" if (annee, m) == courant else "passe" if (annee, m) < courant else "a_venir"
    dernier = calendar.monthrange(annee, m)[1]
    au = (derniere_date(conn) or "")[:10] or None
    if statut == "en_cours":
        releves = int(au[8:10]) if au and au[:7] == cle else dernier if au and au[:7] > cle else 0
        restants = dernier - aujourdhui.day
    else:
        releves, restants = (dernier, 0) if statut == "passe" else (0, dernier)
    a_couvrir = dernier - releves
    prevus, faites = budgets_du_mois(conn, annee, m), _depenses(conn, cle, cle)
    moyennes = _moyennes(conn, annee, m)
    saisies = {r[0] for r in conn.execute("SELECT categorie FROM prevision_saisies WHERE annee = ? AND mois = ?"
                                          " AND poste = 'budget'", (annee, m))}
    lignes = []
    for categorie, budget in prevus.items():
        depense = faites.get(categorie, 0)
        reste = budget - depense if budget else None
        if not budget:
            etat = "sans"
        elif reste < 0:
            etat = "depasse"
        elif statut == "en_cours" and not releves:
            etat = "attente"
        elif statut == "en_cours" and depense / budget > releves / dernier + MARGE and a_couvrir:
            etat = "vite"
        else:
            etat = "ok"
        lignes.append({"categorie": categorie, "budget": budget, "depense": depense, "reste": reste,
                       "part": round(depense / budget, 4) if budget else None, "etat": etat,
                       "par_jour": diviser(reste, a_couvrir) if etat in ("ok", "vite") and statut == "en_cours"
                       and reste > 0 and a_couvrir else None,
                       "moyenne": moyennes.get(categorie, 0), "saisie": categorie in saisies})
    avec = [l for l in lignes if l["budget"]]
    return {"mois": cle, "statut": statut, "au": au, "jours_restants": restants, "jours_a_couvrir": a_couvrir,
            "releve": round(releves / dernier, 4), "lignes": lignes,
            "totaux": {k: sum(l[k] for l in avec) for k in ("budget", "depense", "reste")}}
