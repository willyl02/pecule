"""L'impôt sur le revenu : les avis, une ligne par année de revenus, et les contrôles du classeur, chacun refaisant
l'avis à partir de ses composantes (docs/reference/fiscalite.md § 3). Un contrôle tolère un euro d'écart (les
arrondis de l'administration). Un champ non saisi compte 0 dans une somme, comme N() dans le classeur."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

from . import actions
from .argent import arrondir, diviser, produit
from .db import transaction

MONTANTS = ("salaires_1", "salaires_2", "revenu_imposable", "revenu_fiscal", "impot_net", "solde", "heures_sup_1",
            "heures_sup_2", "prime_partage", "bareme", "decote", "reduction", "reprise_avance", "credit_garde",
            "credit_modernisation", "retenue_source", "avance_reprise", "garde_depenses", "garde_retenu")
NOMBRES = ("avis_en", "parts", "taux_marginal")
BAREME = ("bareme", "decote", "reduction", "reprise_avance", "credit_garde", "credit_modernisation")
EVOLUTIONS = ("salaires_1", "salaires_2", "total_brut", "revenu_imposable", "revenu_fiscal", "impot_net")
TOLERANCE = 100


def enregistrer_avis(conn: sqlite3.Connection, personne_id: int | None, *, annee: int, depuis_pdf: bool = False,
                     **champs) -> None:
    """Remplace l'avis de l'année de revenus `annee` ; « avis établi en » vaut par défaut l'année suivante."""
    if isinstance(annee, bool) or not isinstance(annee, int) or not 1900 < annee < 3000:
        raise ValueError("Année invalide.")
    inconnus = set(champs) - set(MONTANTS) - set(NOMBRES)
    if inconnus:
        raise ValueError(f"Champ inconnu : {', '.join(sorted(inconnus))}.")
    valeurs = {c: champs.get(c) for c in (*NOMBRES, *MONTANTS)}
    for c, v in valeurs.items():
        entier = isinstance(v, int) and not isinstance(v, bool)
        if v is not None and not (entier or (c in ("parts", "taux_marginal") and isinstance(v, float))):
            raise ValueError(f"Valeur invalide : {c}.")
    if valeurs["avis_en"] is None:
        valeurs["avis_en"] = annee + 1
    with transaction(conn):
        conn.execute(f"INSERT OR REPLACE INTO impot_revenu (annee, {', '.join(valeurs)}, modifie_par)"
                     f" VALUES (?, {', '.join('?' * len(valeurs))}, ?)", (annee, *valeurs.values(), personne_id))
        actions.noter(conn, personne_id, "avis d'impôt sur le revenu", str(annee), depuis_pdf=depuis_pdf)


def supprimer_avis(conn: sqlite3.Connection, personne_id: int | None, annee: int) -> None:
    with transaction(conn):
        if conn.execute("DELETE FROM impot_revenu WHERE annee = ?", (annee,)).rowcount:
            actions.noter(conn, personne_id, "avis d'impôt sur le revenu supprimé", str(annee))


def _n(v) -> int:
    return v or 0


def _controle(ecart: int) -> dict:
    return {"ok": abs(ecart) <= TOLERANCE, "ecart": ecart}


def _rapport(a, b) -> float | None:
    return a / b if a is not None and b else None


def _annee(r: dict) -> dict:
    ri, net, solde = r["revenu_imposable"], r["impot_net"], r["solde"]
    statut = "à compléter" if ri is None else ("à payer" if _n(solde) > 0 else
                                                "remboursé" if _n(solde) < 0 else "soldé")
    ecart_rfr = r["revenu_fiscal"] - _n(ri) if r["revenu_fiscal"] else None
    exonere = _n(r["heures_sup_1"]) + _n(r["heures_sup_2"]) + _n(r["prime_partage"]) if ri is not None else None
    recalcule = _n(net) - _n(r["retenue_source"]) + _n(r["avance_reprise"]) if net is not None else None
    depenses, retenu = r["garde_depenses"], r["garde_retenu"]
    return {
        "annee": r["annee"], "avis_en": r["avis_en"], "parts": r["parts"], "salaires_1": r["salaires_1"],
        "salaires_2": r["salaires_2"],
        "total_brut": (_n(r["salaires_1"]) + _n(r["salaires_2"])
                       if r["salaires_1"] is not None or r["salaires_2"] is not None else None),
        "revenu_imposable": ri, "revenu_fiscal": r["revenu_fiscal"], "impot_net": net,
        "taux_moyen": _rapport(_n(net), ri), "taux_marginal": r["taux_marginal"], "solde": solde, "statut": statut,
        "rfr": {"ecart": ecart_rfr, "heures_sup_1": r["heures_sup_1"], "heures_sup_2": r["heures_sup_2"],
                "prime_partage": r["prime_partage"], "exonere": exonere,
                "controle": _controle(_n(ecart_rfr) - exonere) if ri is not None else None},
        "bareme": {**{c: r[c] for c in BAREME}, "impot_net": net,
                   "controle": _controle(sum(_n(r[c]) for c in BAREME) - net) if net is not None else None},
        "source": {"impot_net": net, "retenue_source": r["retenue_source"], "avance_reprise": r["avance_reprise"],
                   "solde_recalcule": recalcule,
                   "solde": solde, "controle": _controle(recalcule - _n(solde)) if net is not None else None,
                   "couverture": _rapport(r["retenue_source"], net)},
        "garde": {"depenses": depenses, "retenu": retenu,
                  "plafond_atteint": _n(retenu) < depenses if depenses else None,
                  "credit": -_n(r["credit_garde"]),
                  "au_dela": max(0, depenses - _n(retenu)) if depenses else None},
        "heures_sup": {"exonere": exonere, "taux_marginal": r["taux_marginal"],
                       "economie": (produit(exonere, r["taux_marginal"])
                                    if exonere is not None and r["taux_marginal"] is not None else None),
                       "part": _rapport(exonere, r["revenu_fiscal"])},
    }


def _premiere_derniere(annees: list[dict], cle: str) -> tuple:
    valeurs = [a[cle] for a in annees if a[cle] is not None]
    return (annees[0][cle] if annees else None), (valeurs[-1] if valeurs else None)


def calculer(conn: sqlite3.Connection) -> dict:
    lignes = [dict(r) for r in conn.execute("SELECT * FROM impot_revenu ORDER BY annee")]
    annees = [_annee(r) for r in lignes]
    evolution = {}
    for cle in EVOLUTIONS:
        premiere, derniere = _premiere_derniere(annees, cle)
        evolution[cle] = {"premiere": premiere, "derniere": derniere,
                          "ecart": derniere - premiere if premiere is not None and derniere is not None else None,
                          "part": _rapport(derniere, premiere) - 1 if _rapport(derniere, premiere) is not None
                          else None}
    economie_exacte = sum((Decimal(a["heures_sup"]["exonere"]) * Decimal(str(a["heures_sup"]["taux_marginal"]))
                           for a in annees if a["heures_sup"]["economie"] is not None), Decimal(0))
    totaux = {
        "bareme": {c: sum(_n(a["bareme"][c]) for a in annees) for c in (*BAREME, "impot_net")},
        "garde": {"depenses": sum(_n(a["garde"]["depenses"]) for a in annees),
                  "retenu": sum(_n(a["garde"]["retenu"]) for a in annees),
                  "credit": sum(a["garde"]["credit"] for a in annees),
                  "au_dela": sum(_n(a["garde"]["au_dela"]) for a in annees)},
        "heures_sup": {"exonere": sum(_n(a["heures_sup"]["exonere"]) for a in annees),
                       "economie": arrondir(economie_exacte)},
    }
    ev_revenu, ev_impot = evolution["revenu_imposable"]["part"], evolution["impot_net"]["part"]
    taux = [a["taux_moyen"] for a in annees if a["taux_moyen"] is not None]
    soldes = [a["solde"] for a in annees if a["solde"] is not None]
    synthese = {
        "evolution_revenu": ev_revenu, "evolution_impot": ev_impot,
        "rapport": ev_impot / ev_revenu if ev_impot is not None and ev_revenu else None,
        "taux_moyen_premiere": annees[0]["taux_moyen"] if annees else None,
        "taux_moyen_derniere": taux[-1] if taux else None,
        "impot_cumule": sum(_n(a["impot_net"]) for a in annees),
        "retenue_cumulee": sum(_n(a["source"]["retenue_source"]) for a in annees),
        "credits_garde_cumules": totaux["garde"]["credit"],
        "exoneres_cumules": totaux["heures_sup"]["exonere"],
        "economie_cumulee": totaux["heures_sup"]["economie"],
        "annees_saisies": sum(a["revenu_imposable"] is not None for a in annees),
        "annees_remboursees": sum(a["statut"] == "remboursé" for a in annees),
        "solde_moyen": diviser(sum(soldes), len(soldes)) if soldes else None,
    }
    return {"annees": annees, "evolution": evolution, "totaux": totaux, "synthese": synthese}
