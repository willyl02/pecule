"""La maison du foyer fictif (lot 5) : factures d'eau et d'électricité, avis de taxe foncière, années du service
déchets, simulation des levées et avis d'impôt sur le revenu. Tout est inventé.

`ecrire_feuilles` écrit seulement les cellules de saisie, aux adresses que lit la reprise
(docs/reference/reprise.md, Compteurs et Fiscalité) ; les cellules calculées viennent des valeurs de Pécule
(`classeur.fabriquer(valeurs_calculees=…)`). Comme dans le vrai classeur, les années de *Taxe foncière*,
*Fiscalité locale* et *Impôt sur le revenu* sont du texte.
"""
from __future__ import annotations

from datetime import datetime

from ..fiscalite import HYPOTHESES_DECHETS

COLONNES_FACTURE = ("date_facture", "debut", "fin", "index_depart", "index_fin", "index_depart_2", "index_fin_2", "eau",
                    "assainissement", "organismes", "regularisation", "abonnement", "consommation", "services",
                    "taxes", "tva", "total_facture", "mensualite", "reglees", "exceptionnelle", "commentaire")
COLONNES_EAU = {"eau": "I", "assainissement": "J", "organismes": "K", "regularisation": "L"}
COLONNES_ELECTRICITE = {"abonnement": "K", "consommation": "L", "services": "M", "taxes": "N", "tva": "O"}
COLONNES_TAUX = {"commune": "D", "interco": "F", "teom": "H", "tse": "J", "gemapi": "L"}
CELLULES_SIMULATION = {"dechets_forfait_levees": "B92", "dechets_prix_levee": "B93", "dechets_objectif_levees": "B94",
                       "dechets_tarif": "B95", "teom_taux_avant": "B105"}
EN_EUROS = {"dechets_prix_levee", "dechets_tarif"}
# Impôt : (ligne du premier bloc, {champ: colonne}) ; l'année k est à la ligne + k de chaque bloc.
BLOCS_IMPOT = ((6, {"avis_en": "B", "parts": "C", "salaires_1": "D", "salaires_2": "E", "revenu_imposable": "G",
                    "revenu_fiscal": "H", "impot_net": "I", "taux_marginal": "K", "solde": "L"}),
               (40, {"heures_sup_1": "E", "heures_sup_2": "F", "prime_partage": "G"}),
               (73, {"bareme": "B", "decote": "C", "reduction": "D", "reprise_avance": "E", "credit_garde": "F",
                     "credit_modernisation": "G"}),
               (107, {"retenue_source": "C", "avance_reprise": "D"}),
               (140, {"garde_depenses": "B", "garde_retenu": "C"}))
NOMBRES_IMPOT = ("avis_en", "parts", "taux_marginal")
COMMENTAIRE_SIMULATION = "repris du classeur"


def _facture(date_facture: str, fin: str, index_fin: int, montants: dict[str, int | None], **autres) -> dict:
    ligne = dict.fromkeys(COLONNES_FACTURE)
    ligne.update(date_facture=date_facture, fin=fin, index_fin=index_fin, exceptionnelle=0, commentaire="",
                 **montants, **autres)
    return ligne


def _eau(date_facture, fin, index_fin, eau, assainissement, organismes, regularisation, mensualite, **premiere):
    montants = {"eau": eau, "assainissement": assainissement, "organismes": organismes,
                "regularisation": regularisation}
    total = sum(v for v in montants.values() if v is not None)
    return _facture(date_facture, fin, index_fin, montants, total_facture=total, mensualite=mensualite, **premiere)


def _electricite(date_facture, fin, index_fin, index_fin_2, abonnement, consommation, services, taxes, tva, reglees,
                 **premiere):
    montants = {"abonnement": abonnement, "consommation": consommation, "services": services, "taxes": taxes,
                "tva": tva}
    return _facture(date_facture, fin, index_fin, montants, index_fin_2=index_fin_2,
                    total_facture=sum(montants.values()), reglees=reglees, **premiere)


def _tf(annee, base, commune, interco, teom, tse, gemapi, avis) -> dict:
    return {"annee": annee, "base": base, "taux_commune": commune, "taux_interco": interco, "taux_teom": teom,
            "taux_tse": tse, "taux_gemapi": gemapi, "avis": avis}


def _impot(annee, parts, salaires_1, salaires_2, heures_sup_1, heures_sup_2, prime_partage, bareme, garde_depenses,
           garde_retenu, retenue_source, avance_reprise) -> dict:
    """Un avis cohérent : revenu imposable à 90 % des salaires, revenu fiscal = imposable + exonérés, impôt net =
    barème + crédit de garde (50 % du retenu, signé comme sur l'avis), solde = net − retenue + avance reprise."""
    revenu_imposable = (salaires_1 + salaires_2) * 9 // 10
    credit_garde = -(garde_retenu // 2)
    impot_net = bareme + credit_garde
    return {"annee": annee, "avis_en": annee + 1, "parts": parts, "taux_marginal": 0.11, "salaires_1": salaires_1,
            "salaires_2": salaires_2, "revenu_imposable": revenu_imposable,
            "revenu_fiscal": revenu_imposable + heures_sup_1 + heures_sup_2 + prime_partage, "impot_net": impot_net,
            "solde": impot_net - retenue_source + avance_reprise, "heures_sup_1": heures_sup_1,
            "heures_sup_2": heures_sup_2, "prime_partage": prime_partage, "bareme": bareme, "decote": 0,
            "reduction": 0, "reprise_avance": 0, "credit_garde": credit_garde, "credit_modernisation": 0,
            "retenue_source": retenue_source, "avance_reprise": avance_reprise, "garde_depenses": garde_depenses,
            "garde_retenu": garde_retenu}


_SIMULATION = {"dechets_forfait_levees": 12.0, "dechets_prix_levee": 3.5, "dechets_objectif_levees": 10.0,
               "dechets_tarif": 200.0, "teom_taux_avant": 0.105}

MAISON = {
    "compteurs": {
        "eau": {"categorie": "Logement", "sous_categorie": "Eau", "derive_prix": 0.03, "derive_volume": 0.0,
                "mensualite": None},
        "electricite": {"categorie": "Logement", "sous_categorie": "Électricité", "derive_prix": 0.04,
                        "derive_volume": -0.01, "mensualite": 9600},
    },
    # Deux factures par an, bornes exclues (une période commence le jour où finit la précédente).
    "factures_eau": [
        _eau("2024-06-05", "2024-05-31", 1244, 7040, 8360, 1980, None, 3000, debut="2023-11-30", index_depart=1200),
        _eau("2024-12-05", "2024-11-30", 1291, 7520, 8930, 2115, None, 3000),
        _eau("2025-06-05", "2025-05-31", 1333, 6930, 8190, 1932, -1500, 3100),
        _eau("2025-12-05", "2025-11-30", 1380, 7755, 9165, 2162, None, 3100),
        _eau("2026-06-05", "2026-05-31", 1423, 7310, 8600, 2021, None, 3100),
        _eau("2026-12-01", "2026-11-30", 1469, 7820, 9200, 2162, None, 3200),
    ],
    # Une facture par an, bornes incluses ; le second cadran apparaît en 2024 (il part de 0).
    "factures_electricite": [
        _electricite("2022-02-10", "2022-01-31", 19200, None, 15600, 63000, 600, 12600, 17880, 108000,
                     debut="2021-02-01", index_depart=15000),
        _electricite("2023-02-10", "2023-01-31", 23300, None, 16800, 70110, 600, 13200, 19260, 114000),
        _electricite("2024-02-10", "2024-01-31", 26100, 1300, 18000, 74000, 600, 13500, 20400, 120000),
        _electricite("2025-02-10", "2025-01-31", 28850, 2650, 18600, 72500, 600, 14000, 20500, 115200),
        _electricite("2026-02-10", "2026-01-31", 31550, 4050, 19200, 73800, 600, 14200, 21000, 115200),
    ],
    # La TEOM jusqu'en 2023, puis la redevance (taux de TEOM vide : taxe non appliquée). Avis 2023 : 1 € d'écart.
    "taxe_fonciere": [
        _tf(2022, 250000, 0.4012, 0.0521, 0.105, 0.003, 0.0025, 146600),
        _tf(2023, 267500, 0.4012, 0.0521, 0.105, 0.003, 0.0025, 156900),
        _tf(2024, 278200, 0.4112, 0.0521, None, 0.003, 0.0025, 134400),
        _tf(2025, 284800, 0.4112, 0.0521, None, 0.003, 0.0025, 137600),
        _tf(2026, 289100, 0.4112, 0.0531, None, 0.003, 0.0025, None),
    ],
    "dechets": [
        {"annee": 2024, "tarif": 18500, "abonnement": 18500, "regularisation": None, "levees": 14},
        {"annee": 2025, "tarif": 19000, "abonnement": 19000, "regularisation": 700, "levees": 11},
        {"annee": 2026, "tarif": 19500, "abonnement": 19500, "regularisation": 0, "levees": 9},
    ],
    "simulation": [{"cle": cle, "libelle": libelle, "valeur": _SIMULATION[cle], "commentaire": COMMENTAIRE_SIMULATION}
                   for cle, libelle in HYPOTHESES_DECHETS.items()],
    "impot": [
        _impot(2021, 2.5, 3200000, 2600000, 120000, 0, 0, 380000, 260000, 230000, 330000, 0),
        _impot(2022, 2.5, 3300000, 2700000, 150000, 30000, 0, 410000, 250000, 250000, 300000, 0),
        _impot(2023, 3.0, 3400000, 2800000, 100000, 50000, 80000, 360000, 320000, 300000, 220000, 75000),
        _impot(2024, 3.0, 3500000, 2900000, 90000, 40000, 0, 380000, 350000, 320000, 230000, 90000),
        _impot(2025, 3.0, 3600000, 3000000, 80000, 0, 0, 400000, 340000, 340000, 240000, 96000),
    ],
}
ANNEES_FISCALITE_LOCALE = (2022, 2026)   # A6:A30 : de la première année de taxe foncière à la dernière


def _jour(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso) if iso else None


def _euros(centimes: int | None) -> float | None:
    return None if centimes is None else centimes / 100


def _compteur(ws, reglages: dict, factures: list[dict], colonnes: dict[str, str], *, electricite: bool) -> None:
    ws["A9"], ws["B9"] = "Dérive du prix", "Dérive du volume"
    ws["A10"], ws["B10"] = reglages["derive_prix"], reglages["derive_volume"]
    if electricite:
        ws["C9"], ws["C10"] = "Mensualité en cours", _euros(reglages["mensualite"])
    for n, f in enumerate(factures, start=14):
        ws[f"A{n}"], ws[f"C{n}"], ws[f"F{n}"] = _jour(f["date_facture"]), _jour(f["fin"]), f["index_fin"]
        if n == 14:
            ws["B14"], ws["E14"] = _jour(f["debut"]), f["index_depart"]
            if electricite:
                ws["G14"] = f["index_depart_2"]
        for bloc, colonne in colonnes.items():
            ws[f"{colonne}{n}"] = _euros(f[bloc])
        if electricite:
            ws[f"H{n}"], ws[f"Q{n}"], ws[f"T{n}"] = f["index_fin_2"], _euros(f["total_facture"]), _euros(f["reglees"])
        else:
            ws[f"N{n}"], ws[f"Q{n}"] = _euros(f["total_facture"]), _euros(f["mensualite"])


def ecrire_feuilles(feuilles: dict, maison: dict) -> None:
    """Les cellules de saisie des feuilles Eau, Électricité, Taxe foncière, Fiscalité locale et Impôt sur le revenu."""
    _compteur(feuilles["Eau"], maison["compteurs"]["eau"], maison["factures_eau"], COLONNES_EAU, electricite=False)
    _compteur(feuilles["Électricité"], maison["compteurs"]["electricite"], maison["factures_electricite"],
              COLONNES_ELECTRICITE, electricite=True)

    ws = feuilles["Taxe foncière"]
    for n, t in enumerate(maison["taxe_fonciere"], start=5):
        ws[f"A{n}"], ws[f"B{n}"], ws[f"Q{n}"] = str(t["annee"]), _euros(t["base"]), _euros(t["avis"])
        for cle, colonne in COLONNES_TAUX.items():
            ws[f"{colonne}{n}"] = t[f"taux_{cle}"]

    ws = feuilles["Fiscalité locale"]
    dechets = {x["annee"]: x for x in maison["dechets"]}
    premiere, derniere = ANNEES_FISCALITE_LOCALE
    for n, annee in enumerate(range(premiere, derniere + 1), start=6):   # coût du service : saisi deux fois
        x = dechets.get(annee)
        ws[f"A{n}"] = str(annee)
        ws[f"C{n}"] = _euros((x["abonnement"] or 0) + (x["regularisation"] or 0)) if x else 0
    for n, x in enumerate(maison["dechets"], start=36):
        ws[f"A{n}"], ws[f"B{n}"] = str(x["annee"]), _euros(x["tarif"])
        ws[f"C{n}"], ws[f"D{n}"] = _euros(x["abonnement"]), _euros(x["regularisation"])
    for n, x in enumerate([x for x in maison["dechets"] if x["levees"] is not None], start=64):
        ws[f"A{n}"], ws[f"B{n}"], ws[f"F{n}"] = str(x["annee"]), x["levees"], _euros(x["abonnement"])
    for h in maison["simulation"]:
        valeur = h["valeur"]
        ws[CELLULES_SIMULATION[h["cle"]]] = int(valeur) if float(valeur).is_integer() and h["cle"] != "teom_taux_avant" \
            else valeur

    ws = feuilles["Impôt sur le revenu"]
    for k, avis in enumerate(maison["impot"]):
        ws[f"A{6 + k}"] = str(avis["annee"])
        for premiere_ligne, champs in BLOCS_IMPOT:
            for champ, colonne in champs.items():
                v = avis[champ]
                ws[f"{colonne}{premiere_ligne + k}"] = v if champ in NOMBRES_IMPOT else _euros(v)
