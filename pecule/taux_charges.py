"""Taux de charges fixes (0.17.0) : toutes les dépenses récurrentes ramenées au mois (une charge annuelle compte pour
un douzième), crédits et paiements en plusieurs fois compris, face aux revenus récurrents ramenés au mois.

- Charges : celles de Charges, hors pause ; une charge qui alimente un livret, ou rangée dans une catégorie de nature
  Épargne, est de l'épargne, comptée à part.
  Une charge qui paie un crédit va dans le groupe « Crédits ».
- Crédits : un crédit en cours qu'aucune charge ne paie compte pour sa mensualité.
- Paiements en plusieurs fois : les échéances des douze mois qui commencent ce mois-ci, divisées par douze.
- Revenus : ceux de Revenus, mois par mois sur l'année (le montant prévu de chaque mois pour un salaire irrégulier).
  Par défaut le mois médian : la moitié des mois rapporte moins, l'autre plus, et les pics (primes, treizième mois)
  ne gonflent pas un mois ordinaire ; ou la moyenne (le total de l'année divisé par douze).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import credits, recurrent
from .argent import diviser
from .echeancier import (_fins_de_credit, du, echeances_echelonne, mois_prevus, montant_revenu, periodicites,
                         plus_mois, rythme)

SEUILS = (0.5, 0.7)   # vert en dessous de 50 %, orange jusqu'à 70 %, rouge au-delà
CREDITS = "Crédits"
ECHELONNES = "Paiements en plusieurs fois"
SANS_CATEGORIE = "Sans catégorie"
MODES_REVENUS = ("mediane", "moyenne")
PIC = 1.2   # un mois qui rapporte 20 % de plus que le mois médian est un pic


def revenus_par_mois(conn: sqlite3.Connection, annee: int) -> list[int]:
    """Les revenus récurrents de chaque mois de l'année (douze totaux)."""
    connues, prevus = periodicites(conn), mois_prevus(conn, annee)
    lignes = conn.execute("SELECT id, montant, periodicite, variable FROM revenus").fetchall()
    return [sum(montant_revenu(r, m, prevus.get(r["id"]), connues) for r in lignes) for m in range(1, 13)]


def _mediane(valeurs: list[int]) -> int:
    v = sorted(valeurs)
    return diviser(v[5] + v[6], 2)


def _niveau(taux: float | None) -> str | None:
    if taux is None:
        return None
    return "ok" if taux < SEUILS[0] else "attention" if taux <= SEUILS[1] else "haut"


def calculer(conn: sqlite3.Connection, aujourdhui: date, revenus: str = "mediane") -> dict:
    if revenus not in MODES_REVENUS:
        raise ValueError("Revenus : « mediane » ou « moyenne ».")
    annuels: dict[str, list[int]] = {}   # groupe → [coût annuel, nombre de postes]
    epargne, sans_montant = 0, []
    annee = aujourdhui.year
    du_mois = [0] * 12                   # mois par mois : ce qui tombe vraiment ce mois-là
    connues, fins = periodicites(conn), _fins_de_credit(conn)
    d_epargne = {r[0] for r in conn.execute("SELECT nom FROM categories WHERE nature = 'Épargne'")}

    def ajouter(groupe: str, annuel: int) -> None:
        g = annuels.setdefault(groupe or SANS_CATEGORIE, [0, 0])
        g[0] += annuel
        g[1] += 1

    for c in recurrent.lister(conn, "charges", annee=aujourdhui.year):
        if c["suspendue_le"]:
            continue
        if c["cout_annuel"] is None:
            sans_montant.append(c["libelle"])
        elif c.get("livret_id") or c["categorie"] in d_epargne:
            epargne += c["cout_annuel"]
        else:
            ajouter(CREDITS if c["credit"] else c["categorie"], c["cout_annuel"])
            r = rythme(connues.get(c["periodicite"]), c["premier_mois"])
            for m in range(1, 13):
                if du(r, m) and not (c["id"] in fins and f"{annee:04d}-{m:02d}" > fins[c["id"]]):
                    du_mois[m - 1] += c["montant"]

    sans_charge = []
    a_des_credits = conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone()
    for d in credits.calculer(conn, aujourdhui)["credits"] if a_des_credits else []:
        k = d["calcul"]
        paye = d["charges"] or any(u["charges"] for u in d["utilisations"])
        if not paye and k["restant_estime"] > 0 and (k.get("mensualite_effective") or 0) > 0:
            ajouter(CREDITS, k["mensualite_effective"] * 12)
            sans_charge.append(d["nom"])
            depuis, jusqu_a = (d.get("debut") or "")[:7], (k.get("fin_estimee") or "9999-12")
            for m in range(1, 13):
                if depuis <= f"{annee:04d}-{m:02d}" <= jusqu_a:
                    du_mois[m - 1] += k["mensualite_effective"]

    debut = date(aujourdhui.year, aujourdhui.month, 1)
    fin = plus_mois(debut, 12)
    for e in conn.execute("SELECT * FROM echelonnes"):
        echeances = echeances_echelonne(dict(e))
        dans = sum(m for jour, m in echeances if debut <= jour < fin)
        if dans:
            ajouter(ECHELONNES, dans)
        for jour, m in echeances:
            if jour.year == annee:
                du_mois[jour.month - 1] += m

    par_mois = revenus_par_mois(conn, aujourdhui.year)
    moyenne, mediane = diviser(sum(par_mois), 12), _mediane(par_mois)
    mode = revenus
    revenus = mediane if mode == "mediane" else moyenne
    charges = diviser(sum(a for a, _ in annuels.values()), 12)
    taux = charges / revenus if revenus else None
    mois = [{"mois": m, "charges": du_mois[m - 1], "revenus": par_mois[m - 1],
             "taux": du_mois[m - 1] / par_mois[m - 1] if par_mois[m - 1] else None} for m in range(1, 13)]
    avec_taux = [x for x in mois if x["taux"] is not None]
    pics = [m for m, v in enumerate(par_mois, 1) if mediane and v > mediane * PIC]
    hors_pics = [x for x in avec_taux if x["mois"] not in pics]
    ordinaires = None
    if pics and hors_pics:
        somme_c, somme_r = sum(x["charges"] for x in hors_pics), sum(x["revenus"] for x in hors_pics)
        ordinaires = {"mois": [x["mois"] for x in hors_pics], "charges": diviser(somme_c, len(hors_pics)),
                      "revenus": diviser(somme_r, len(hors_pics)), "taux": somme_c / somme_r,
                      "niveau": _niveau(somme_c / somme_r)}
    postes = sorted(({"groupe": g, "mensuel": diviser(a, 12), "nombre": n} for g, (a, n) in annuels.items() if a),
                    key=lambda p: (-p["mensuel"], p["groupe"]))
    return {"revenus": revenus, "charges": charges, "taux": taux, "niveau": _niveau(taux), "seuils": list(SEUILS),
            "reste": revenus - charges, "epargne": diviser(epargne, 12), "postes": postes,
            "credits_sans_charge": sans_charge, "sans_montant": sans_montant,
            "revenus_mode": mode, "revenus_moyenne": moyenne, "revenus_mediane": mediane, "revenus_par_mois": par_mois,
            "pics": pics, "annee": annee, "par_mois": mois, "ordinaires": ordinaires,
            "mois_max": max(avec_taux, key=lambda x: x["taux"])["mois"] if avec_taux else None}
