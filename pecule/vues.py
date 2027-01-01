"""Le catalogue des cartes du Tableau de bord et la vue de chaque personne (spec lot 7 § 6.1 et 6.2).

Une vue est la liste ordonnée des identifiants des cartes, gardée en JSON dans la préférence `tableau_de_bord` de la
personne. À l'écriture, elle est validée strictement ; à la lecture, une carte qui n'existe plus (retirée par une mise
à jour) est ignorée, et une vue vide ou illisible redevient la vue d'origine.
"""
from __future__ import annotations

import json

PREFERENCE = "tableau_de_bord"
MAX_CARTES = 30

# identifiant → page d'origine, dans l'ordre du catalogue
CARTES: dict[str, str] = {
    "reste-a-vivre": "tableau-de-bord", "indicateurs": "tableau-de-bord", "douze-mois": "tableau-de-bord",
    "rapprochement": "tableau-de-bord", "flux-compte": "tableau-de-bord", "excedent": "tableau-de-bord",
    "socle-charges": "tableau-de-bord", "projection": "tableau-de-bord",
    "rythme": "graphiques", "postes-lourds": "graphiques", "revenus-au-solde": "graphiques",
    "fixe-variable": "graphiques", "socle-categorie": "graphiques", "depenses-identifiees": "graphiques",
    "depenses-cumulees": "graphiques", "frise-mois": "graphiques",
    "schema-flux": "budget", "budgets-mois": "budget", "qui-achete": "budget",
    "calendrier": "charges", "charges-lourdes": "charges", "taux-charges": "charges",
    "cagnotte": "charges", "charges-repartition": "charges",
    "regle-5030": "tendances", "moyenne-mobile": "tendances", "pareto": "tendances",
    "analyse-claude": "bilan", "ce-qui-a-bouge": "bilan",
    "projets": "epargne", "prime": "epargne",
    "patrimoine": "patrimoine", "projection-patrimoine": "patrimoine",
    "solde-cumule": "prevision",
    "credits": "credits", "credits-repartition": "credits", "credits-frise": "credits",
    "credits-fins": "credits",
    "a-traiter": "rappels",
}
VUE_ORIGINE: tuple[str, ...] = ("reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte",
                                "excedent", "socle-charges", "projection")


def valider(liste) -> list[str]:
    """La vue à enregistrer : une liste d'identifiants connus, sans doublon, 30 au plus."""
    if not isinstance(liste, list):
        raise ValueError("Une vue est une liste de cartes.")
    vues: list[str] = []
    for carte in liste:
        if not isinstance(carte, str) or carte not in CARTES:
            raise ValueError(f"Carte inconnue : {carte}.")
        if carte in vues:
            raise ValueError(f"La carte {carte} est en double.")
        vues.append(carte)
    if len(vues) > MAX_CARTES:
        raise ValueError(f"{MAX_CARTES} cartes au plus.")
    return vues


def lire(valeur: str | None) -> list[str]:
    """La vue enregistrée, sans les cartes disparues ; vide ou illisible : la vue d'origine."""
    try:
        liste = json.loads(valeur) if valeur else []
    except ValueError:
        liste = []
    if not isinstance(liste, list):
        liste = []
    vue = [c for c in dict.fromkeys(x for x in liste if isinstance(x, str)) if c in CARTES][:MAX_CARTES]
    return vue or list(VUE_ORIGINE)
