"""« Que faire de cette prime ? » : la même somme mise dans la cagnotte des dépenses prévues, dans le remboursement
anticipé d'un crédit ou sur un livret, avec ce que chaque choix rapporte. Rien n'est enregistré.

- Cagnotte : ce qui lui manque aujourd'hui pour payer les dépenses prévues d'ici un an (cagnotte.py).
- Crédits : le simulateur de remboursement anticipé (durée raccourcie). `indemnite_max` est le plus que la loi permet à
  la banque de demander (le contrat peut prévoir moins) : pour un prêt immobilier, six mois d'intérêts sur la somme
  remboursée, 3 % du restant dû au plus ; pour un autre prêt, 1 % (0,5 % la dernière année) au-delà de 10 000 € ; rien
  pour un crédit renouvelable ou une carte.
- Livret : celui au meilleur taux. `sur_livret` est ce que la même somme y rapporterait jusqu'à la fin prévue du crédit.
  Un crédit vaut le coup quand ce qu'il économise, indemnité déduite, dépasse ce montant.

Pour une prime à venir, chaque crédit est pris à son solde de ce moment-là (`restant`, à la fin du mois de la prime, donc
après l'échéance du mois) ; `restant_aujourdhui` est montré à côté.

Le conseil suit cet ordre : la cagnotte d'abord (un trou se paie en découvert), puis les crédits qui valent le coup, du
plus cher au moins cher, puis le livret.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import cagnotte, credits, epargne, taux_charges
from .argent import diviser

SANS_INDEMNITE = 1_000_000      # 10 000 € : en dessous, un crédit à la consommation se rembourse sans frais


def _indemnite_max(famille: str, montant: int, restant: int, taux: float, mois_restants: int) -> int:
    if famille in credits.A_PLAFOND:
        return 0
    if famille == "immobilier":
        return round(min(montant * taux / 2, restant * 0.03))
    if montant <= SANS_INDEMNITE:
        return 0
    return round(montant * (0.01 if mois_restants > 12 else 0.005))


def _livrets(conn: sqlite3.Connection, aujourdhui: date) -> tuple[dict | None, int]:
    """Le livret au meilleur taux parmi ceux qui ne sont pas au plafond, et le total des livrets."""
    trouves, total = [], 0
    for l in epargne.livrets_avec_flux(conn):
        taux = epargne.taux_effectif(conn, l) or 0
        solde = max(epargne.solde_livret_au(conn, l, aujourdhui, taux), 0)
        total += solde
        if l["plafond"] is None or solde < l["plafond"]:
            trouves.append((taux, solde, l))
    if not trouves:
        return None, total
    taux, solde, l = max(trouves, key=lambda x: (x[0], x[1]))
    return {"id": l["id"], "nom": cagnotte.nom_livret(l), "taux": taux, "solde": solde}, total


def comparer(conn: sqlite3.Connection, montant: int, aujourdhui: date, mois: str | None = None) -> dict:
    """`mois` (AAAA-MM) : la prime prévue ce mois-là. La cagnotte prend alors ce qu'il faut garder sur cette prime, et les
    crédits sont remboursés à cette date ; sans lui, la somme est disponible aujourd'hui."""
    if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
        raise ValueError("Le montant de la prime est un montant positif.")
    pot = cagnotte.calculer(conn, aujourdhui)
    livret, total = _livrets(conn, aujourdhui)
    taux_livret = livret["taux"] if livret else 0
    prevue = next((p for p in pot["primes"] if p["mois"] == mois), None)
    a_garder = prevue["a_garder"] if prevue else pot["manque"]
    # demain au plus tôt : un remboursement du jour même du restant dû serait déjà dedans
    jour = max(f"{prevue['mois']}-28" if prevue else "", (aujourdhui + timedelta(days=1)).isoformat())

    les_credits = []
    def option(d: dict) -> None:
        restant = d["calcul"]["restant_estime"]
        if restant <= 0 or not d["mensualite"]:
            return
        s = credits.simuler_anticipe(conn, d["id"], montant=montant, date=jour, aujourdhui=aujourdhui)
        avant, court, restant = s["avant"], s["duree"], s["restant_alors"]
        if restant <= 0 or s["bloque"]:
            return
        mis = min(montant, restant)
        duree = max((avant["mois_restants"] or 0) - (int(jour[:4]) - aujourdhui.year) * 12
                    - int(jour[5:7]) + aujourdhui.month, 0)
        annuel = d["taux"] if d["taux"] is not None else d["taeg"]
        taux = annuel or 0
        indemnite = _indemnite_max(d["famille"], mis, restant, taux, duree)
        sur_livret = round(mis * ((1 + taux_livret) ** (duree / 12) - 1))
        les_credits.append({
            "id": d["id"], "nom": d["nom"], "famille": d["famille"], "taux": annuel, "restant": restant,
            "restant_aujourdhui": d["calcul"]["restant_estime"],
            "montant": mis, "solde": mis >= restant, "mensualite": d["mensualite"], "fin": avant["fin"],
            "nouvelle_fin": court["fin"], "mois_gagnes": court["mois_gagnes"],
            "economie_interets": court["economie_interets"], "indemnite_max": indemnite, "sur_livret": sur_livret,
            "interessant": court["economie_interets"] - indemnite > sur_livret, "sans_taux": s["sans_taux"]})

    for d in credits.calculer(conn, aujourdhui)["credits"]:
        for x in d["utilisations"] if d["calcul"]["par_utilisations"] else [d]:
            option(x)
    les_credits.sort(key=lambda c: (not c["interessant"], -(c["taux"] or 0), -c["restant"]))

    reste, conseil = montant, []
    def verser(genre: str, nom: str, somme: int, id: int | None = None) -> int:
        if somme > 0:
            conseil.append({"genre": genre, "id": id, "nom": nom, "montant": somme})
        return reste - max(somme, 0)

    reste = verser("cagnotte", "Cagnotte des dépenses prévues", min(a_garder, reste))
    for c in les_credits:
        if c["interessant"]:
            reste = verser("credit", c["nom"], min(c["restant"], reste), c["id"])
    reste = verser("epargne", livret["nom"] if livret else "Un livret", reste, livret["id"] if livret else None)

    charges = taux_charges.calculer(conn, aujourdhui)["charges"]
    suivantes = prevue["echeances"] if prevue else pot["echeances"]
    return {"montant": montant, "mois": prevue["mois"] if prevue else None,
            "cagnotte": {"manque": a_garder, "pot": pot["pot"],
                         "prochaine": suivantes[0] if suivantes else None},
            "credits": les_credits,
            "epargne": {**livret, "interets_un_an": round(montant * livret["taux"])} if livret else None,
            "matelas": {"epargne": total, "charges": charges,
                        "mois": diviser(total * 10, charges) / 10 if charges else None},
            "primes": [{"mois": p["mois"], "surplus": p["surplus"]} for p in pot["primes"]], "conseil": conseil}
