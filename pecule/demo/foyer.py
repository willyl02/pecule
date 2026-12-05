"""Un foyer fictif et déterministe, pour les tests et le mode démo.

Deux personnes (A et B), un compte courant, deux cartes à débit différé, un livret et PayPal, du 1er janvier au
30 novembre 2026. Les libellés, les noms et les montants sont inventés. Le journal (`operations`) est celui qu'on
obtiendrait en important tous les relevés : classé par les règles et les correspondances, règlements de carte
sortis du budget, prélèvements PayPal rapprochés des achats.
"""
from __future__ import annotations

import calendar
import copy
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..classement import A_CLASSER, Classeur
from ..imports.releves import LigneBanque, LignePayPal
from .maison import MAISON
from .releves import csv_carte, csv_compte, csv_paypal

DEBUT, FIN = date(2026, 1, 1), date(2026, 11, 30)
COMPTE_COURANT, NUMERO_COMPTE = "Compte courant", "00000000001"
CARTES = {"1111": "Carte 1111 (Personne A)", "2222": "Carte 2222 (Personne B)"}

CATEGORIES = [
    {"nom": "Salaires", "type": "Revenu", "nature": None, "budget_variable": True,
     "sous_categories": ["Personne A", "Personne B"]},
    {"nom": "Remboursements", "type": "Revenu", "nature": None, "budget_variable": True,
     "sous_categories": ["Santé", "Divers"]},
    {"nom": "Logement", "type": "Dépense", "nature": "Besoin", "budget_variable": False,
     "sous_categories": ["Crédit immobilier", "Électricité", "Eau", "Assurance habitation", "Taxe foncière",
                         "Électroménager"]},
    {"nom": "Courses", "type": "Dépense", "nature": "Besoin", "budget_variable": True,
     "sous_categories": ["Supermarché", "Boulangerie", "Marché"]},
    {"nom": "Transport", "type": "Dépense", "nature": "Besoin", "budget_variable": True,
     "sous_categories": ["Carburant", "Vélo"]},
    {"nom": "Télécom", "type": "Dépense", "nature": "Besoin", "budget_variable": False,
     "sous_categories": ["Internet", "Mobile"]},
    {"nom": "Santé", "type": "Dépense", "nature": "Besoin", "budget_variable": True,
     "sous_categories": ["Pharmacie", "Médecin"]},
    {"nom": "Impôts", "type": "Dépense", "nature": "Besoin", "budget_variable": False,
     "sous_categories": ["Impôt sur le revenu"]},
    {"nom": "Sorties", "type": "Dépense", "nature": "Envie", "budget_variable": True,
     "sous_categories": ["Café", "Restaurant", "Cinéma"]},
    {"nom": "Shopping", "type": "Dépense", "nature": "Envie", "budget_variable": True,
     "sous_categories": ["Vêtements", "Livres", "En ligne"]},
    {"nom": "Épargne", "type": "Dépense", "nature": "Épargne", "budget_variable": False, "sous_categories": ["Livret"]},
    {"nom": "Paiements non ventilés", "type": "Revenu / Dépense", "nature": None, "budget_variable": False,
     "sous_categories": ["PayPal", "Espèces"]},
    {"nom": "Banque", "type": "Dépense", "nature": None, "budget_variable": False, "sous_categories": ["Règlement carte"]},
]

COMPTES = [
    {"nom": COMPTE_COURANT, "nature": "courant", "numero_compte": NUMERO_COMPTE, "numero_carte": None, "decouvert": 50000},
    *({"nom": nom, "nature": "carte", "numero_compte": None, "numero_carte": n, "decouvert": 0} for n, nom in CARTES.items()),
    {"nom": "Livret A", "nature": "epargne", "numero_compte": None, "numero_carte": None, "decouvert": 0},
]

PERIODICITES = [
    {"nom": "Mensuel", "occurrences": 12, "premier_mois": None, "mois_consecutifs": True},
    {"nom": "Bimestriel", "occurrences": 6, "premier_mois": 2, "mois_consecutifs": False},
    {"nom": "Trimestriel", "occurrences": 4, "premier_mois": 1, "mois_consecutifs": False},
    {"nom": "Semestriel", "occurrences": 2, "premier_mois": 1, "mois_consecutifs": False},
    {"nom": "Annuel", "occurrences": 1, "premier_mois": None, "mois_consecutifs": False},
    {"nom": "Mensuel (10 mois)", "occurrences": 10, "premier_mois": 1, "mois_consecutifs": True},
    # créées par l'ajout d'un paiement en plusieurs fois, comme dans le classeur (recurrent.md § 3)
    {"nom": "Mensuel (3 mois)", "occurrences": 3, "premier_mois": None, "mois_consecutifs": True},
    {"nom": "Mensuel (4 mois)", "occurrences": 4, "premier_mois": None, "mois_consecutifs": True},
]

HYPOTHESES = [  # les clés que donne la reprise du classeur (docs/reference/reprise.md, Paramètres F5 et R5:R8)
    {"cle": "taux_livret_a", "libelle": "Taux du Livret A", "valeur": 0.02, "commentaire": ""},
    {"cle": "frais_gestion_tf_gemapi", "libelle": "Frais de gestion — taxes foncières & GEMAPI", "valeur": 0.03,
     "commentaire": "Valeur d'exemple"},
    {"cle": "frais_gestion_teom", "libelle": "Frais de gestion — TEOM", "valeur": 0.08, "commentaire": "Valeur d'exemple"},
    {"cle": "frais_gestion_tse", "libelle": "Frais de gestion — taxe spéciale d'équipement", "valeur": 0.09,
     "commentaire": "Valeur d'exemple"},
    {"cle": "revalorisation_bases", "libelle": "Revalorisation prévisionnelle des bases", "valeur": 0.02,
     "commentaire": "Valeur d'exemple"},
]

# Le livret de la feuille Épargne (A titulaire, B sous-catégorie, C solde au 1er janvier, I solde relevé).
LIVRETS = [{"titulaire": "Personne A", "categorie": "Épargne", "sous_categorie": "Livret", "solde_debut": 250000,
            "solde_releve": None}]

REGLES = [
    ("SALAIRE EXEMPLE", "Salaires", "Personne A"), ("SALAIRE ATELIER", "Salaires", "Personne B"),
    ("CREDIT IMMO", "Logement", "Crédit immobilier"), ("ENERGIE EXEMPLE", "Logement", "Électricité"),
    ("EAU EXEMPLE", "Logement", "Eau"), ("ASSURANCE EXEMPLE", "Logement", "Assurance habitation"),
    ("TAXE FONCIERE", "Logement", "Taxe foncière"), ("MARCHE EXEMPLE", "Courses", "Supermarché"),
    ("BOULANGERIE", "Courses", "Boulangerie"), ("STATION", "Transport", "Carburant"),
    ("ABONNEMENT BOX", "Télécom", "Internet"), ("ABONNEMENT MOBILE", "Télécom", "Mobile"),
    ("IMPOT EXEMPLE", "Impôts", "Impôt sur le revenu"), ("CAFE DU PORT", "Sorties", "Café"),
    ("RESTAURANT", "Sorties", "Restaurant"), ("CINEMA", "Sorties", "Cinéma"), ("LIBRAIRIE", "Shopping", "Livres"),
    ("BOUTIQUE EXEMPLE", "Shopping", "En ligne"), ("LIVRET EXEMPLE", "Épargne", "Livret"),
    ("DEBIT DIFFERE", "Banque", "Règlement carte"), ("PAYPAL", "Paiements non ventilés", "PayPal"),
    ("RETRAIT DAB", "Paiements non ventilés", "Espèces"), ("ELECTROMENAGER EXEMPLE", "Logement", "Électroménager"),
    ("VELO EXEMPLE", "Transport", "Vélo"),
]

CORRESPONDANCES = [
    ("Sante", "", "Santé", "Pharmacie"),
    ("Shopping", "Habillement", "Shopping", "Vêtements"),
    ("Alimentation", "", "Courses", "Supermarché"),
]


def _charge(libelle, categorie, sous_categorie, montant, periodicite, jour, libelle_bancaire, *, commentaire="",
            projection=True, prevision=True, premier_mois=None, doublon_verifie=False) -> dict:
    return {"libelle": libelle, "categorie": categorie, "sous_categorie": sous_categorie, "montant": montant,
            "periodicite": periodicite, "jour": jour, "commentaire": commentaire, "projection": int(projection),
            "prevision": int(prevision), "libelle_bancaire": libelle_bancaire, "premier_mois": premier_mois,
            "doublon_verifie": int(doublon_verifie)}


# Les prélèvements du journal, plus une vieille ligne qui ressemble à une autre (contrôle doublon), deux forfaits
# mobiles voulus (l'un marqué VÉRIFIÉ) et un entretien annuel sans jour ni libellé bancaire.
CHARGES = [
    _charge("Versement livret", "Épargne", "Livret", 15000, "Mensuel", 2, "LIVRET EXEMPLE"),
    _charge("Crédit immobilier", "Logement", "Crédit immobilier", 84512, "Mensuel", 5, "CREDIT IMMO EXEMPLE"),
    _charge("Assurance habitation", "Logement", "Assurance habitation", 3845, "Mensuel", 6, "ASSURANCE EXEMPLE"),
    _charge("Box internet", "Télécom", "Internet", 2999, "Mensuel", 8, "ABONNEMENT BOX EXEMPLE"),
    _charge("Box internet (ancien contrat)", "Télécom", "Internet", 2499, "Mensuel", 8, "", commentaire="À résilier",
            projection=False, prevision=False),
    _charge("Électricité", "Logement", "Électricité", 9600, "Mensuel", 10, "ENERGIE EXEMPLE"),
    _charge("Mobile Personne A", "Télécom", "Mobile", 1299, "Mensuel", 12, "ABONNEMENT MOBILE EXEMPLE"),
    _charge("Mobile Personne B", "Télécom", "Mobile", 1299, "Mensuel", 12, "ABONNEMENT MOBILE EXEMPLE",
            doublon_verifie=True),
    _charge("Impôt sur le revenu", "Impôts", "Impôt sur le revenu", 12300, "Mensuel", 15, "IMPOT EXEMPLE"),
    _charge("Taxe foncière", "Logement", "Taxe foncière", 8150, "Mensuel (10 mois)", 15, "TAXE FONCIERE EXEMPLE"),
    _charge("Eau", "Logement", "Eau", 10500, "Trimestriel", 16, "EAU EXEMPLE", premier_mois=1),
    _charge("Entretien chaudière", "Logement", "", 12000, "Annuel", None, "", premier_mois=12,
            commentaire="Date selon le passage du technicien"),
]

REVENUS = [
    {"libelle": "Salaire Personne A", "categorie": "Salaires", "sous_categorie": "Personne A", "montant": 241837,
     "periodicite": "Mensuel", "jour": 27, "commentaire": "", "projection": 1},
    {"libelle": "Salaire Personne B", "categorie": "Salaires", "sous_categorie": "Personne B", "montant": 189214,
     "periodicite": "Mensuel", "jour": 28, "commentaire": "", "projection": 1},
]

# Un plan soldé (payé par le compte) et un plan en cours au 30/11/2026 (payé par la carte 1111).
ECHELONNES = [
    {"marchand": "Magasin Électroménager Exemple", "montant_total": 59997, "echeances": 3,
     "premiere_echeance": "2026-03-14", "categorie": "Logement", "sous_categorie": "Électroménager",
     "paye_via": COMPTE_COURANT},
    {"marchand": "Boutique Vélo Exemple", "montant_total": 120000, "echeances": 4, "premiere_echeance": "2026-10-20",
     "categorie": "Transport", "sous_categorie": "Vélo", "paye_via": CARTES["1111"]},
]

PREVISION = {
    "annee": 2026,
    "modes": {**{m: "Réel" for m in range(1, 10)}, 10: "Auto", 11: "Simulation", 12: "Auto"},
    "reglages": {("revenu", "Salaires"): 431000, ("revenu", "Remboursements"): 2000, ("autres_revenus", ""): 0,
                 ("budget", "Courses"): 52000, ("budget", "Transport"): 14000, ("budget", "Santé"): 4000,
                 ("budget", "Sorties"): 16000, ("budget", "Shopping"): 9000, ("debits_differes", ""): 30000},
    "saisies": {("budget", "Sorties", 11): 22000, ("budget", "Courses", 12): 68000, ("budget", "Shopping", 12): 25000},
}
SOLDE_DE_DEPART = 245000

MARCHANDS_PAYPAL = ["Boutique Exemple", "Librairie en ligne Exemple", "Jeux Exemple"]


def _jour(mois: int, jour: int) -> date:
    return date(2026, mois, min(jour, calendar.monthrange(2026, mois)[1]))


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


@dataclass
class FoyerFictif:
    graine: int = 1
    categories: list[dict] = field(init=False)
    comptes: list[dict] = field(init=False)
    periodicites: list[dict] = field(init=False)
    regles: list[tuple[str, str, str]] = field(init=False)
    correspondances: list[tuple[str, str, str, str]] = field(init=False)
    hypotheses: list[dict] = field(init=False)
    mouvements: list[dict] = field(init=False)     # lignes brutes des relevés (compte, cartes)
    paypal_brut: list[dict] = field(init=False)    # lignes brutes du relevé PayPal
    operations: list[dict] = field(init=False)
    imports: list[dict] = field(init=False)
    paypal: list[dict] = field(init=False)
    charges: list[dict] = field(init=False)
    revenus: list[dict] = field(init=False)
    echelonnes: list[dict] = field(init=False)
    prevision: dict = field(init=False)
    rapprochement: dict = field(init=False)
    blocs_budget: dict[str, str] = field(init=False)   # catégorie → bloc forcé (page Budget)
    livrets: list[dict] = field(init=False)            # page Épargne : solde au 1er janvier 2026
    maison: dict = field(init=False)                   # lot 5 : compteurs et fiscalité (demo/maison.py)

    def __post_init__(self) -> None:
        self.categories = [dict(c, sous_categories=list(c["sous_categories"])) for c in CATEGORIES]
        self.comptes = [dict(c) for c in COMPTES]
        self.periodicites = [dict(p) for p in PERIODICITES]
        self.regles = list(REGLES)
        self.correspondances = list(CORRESPONDANCES)
        self.hypotheses = [dict(h) for h in HYPOTHESES]
        self.blocs_budget = {"Courses": "pilotable"}
        self.livrets = [dict(l) for l in LIVRETS]
        self.maison = copy.deepcopy(MAISON)
        hasard = random.Random(self.graine)
        self.mouvements, self.paypal_brut = [], []
        self._generer(hasard)
        self.mouvements.sort(key=lambda m: (m["date"], m["ordre"]))
        self.paypal_brut.sort(key=lambda p: (p["date"], p["heure"], p["montant"]))
        self._journal()
        self._imports()
        self.charges = [dict(c) for c in CHARGES]
        self.revenus = [dict(r) for r in REVENUS]
        self.echelonnes = [dict(e) for e in ECHELONNES]
        self.prevision = {"annee": PREVISION["annee"], "modes": dict(PREVISION["modes"]),
                          "reglages": dict(PREVISION["reglages"]), "saisies": dict(PREVISION["saisies"])}
        # Le relevé d'octobre : départ + lignes pointées (avant novembre), au centime près.
        pointe = sum(o["montant"] if o["type"] == "Revenu" else -o["montant"] for o in self.operations
                     if o["compte"] == COMPTE_COURANT and o["pointee"])
        self.rapprochement = {"compte": COMPTE_COURANT, "solde_depart": SOLDE_DE_DEPART,
                              "solde_releve": SOLDE_DE_DEPART + pointe}

    # ------------------------------------------------------------ génération
    def _mouvement(self, ou: str, jour: date, libelle: str, montant: int, banque: tuple[str, str], *,
                   reference: str = "", date_valeur: date | None = None, recurrente: bool = False) -> None:
        self.mouvements.append({"ou": ou, "date": jour, "libelle": libelle, "montant": montant, "reference": reference,
                                "cat_banque": banque[0], "sc_banque": banque[1], "date_valeur": date_valeur or jour,
                                "recurrente": recurrente, "ordre": len(self.mouvements)})

    def _generer(self, h: random.Random) -> None:
        ref = lambda: f"EX{h.getrandbits(32):08X}"  # noqa: E731
        compte = lambda *a, **k: self._mouvement("compte", *a, **k)  # noqa: E731
        achats_cartes: dict[tuple[str, date], int] = {}
        for mois in range(1, 12):
            # revenus
            compte(_jour(mois, 27), "VIR SALAIRE EXEMPLE SA", 241837 + h.randint(-1500, 1500), ("Revenus", "Salaires"), reference=ref())
            compte(_jour(mois, 28), "VIR SALAIRE ATELIER EXEMPLE", 189214 + h.randint(-900, 900), ("Revenus", "Salaires"), reference=ref())
            if mois in (2, 5, 9):
                compte(_jour(mois, 19), "VIR REMBOURSEMENT SANTE EXEMPLE", h.randint(1500, 6000), ("Remboursements", ""), reference=ref())
            # prélèvements
            for jour, libelle, montant, banque in [
                (2, "VIR LIVRET EXEMPLE", -15000, ("Epargne", "Livret")),
                (5, "PRLV CREDIT IMMO EXEMPLE", -84512, ("Logement", "Pret immobilier")),
                # l'assurance augmente de 15 % en septembre et manque en novembre (pour la Surveillance)
                (6, "PRLV ASSURANCE EXEMPLE", -4422 if mois >= 9 else -3845, ("Logement", "Assurance")),
                (8, "PRLV ABONNEMENT BOX EXEMPLE", -2999, ("Telecom", "Internet")),
                (10, "PRLV ENERGIE EXEMPLE", -9600, ("Logement", "Energie")),
                (12, "PRLV ABONNEMENT MOBILE EXEMPLE", -1299, ("Telecom", "Mobile")),
                (12, "PRLV ABONNEMENT MOBILE EXEMPLE", -1299, ("Telecom", "Mobile")),
                (15, "PRLV IMPOT EXEMPLE", -12300, ("Impots", "Impot sur le revenu")),
            ]:
                reference = ref()   # tirée même pour une ligne omise : le reste du hasard ne bouge pas
                if not (mois == 11 and "ASSURANCE" in libelle):
                    compte(_jour(mois, jour), libelle, montant, banque, reference=reference, recurrente=True)
            if mois <= 10:
                compte(_jour(mois, 15), "PRLV TAXE FONCIERE EXEMPLE", -8150, ("Impots", "Taxe fonciere"), reference=ref(), recurrente=True)
            if mois in (1, 4, 7, 10):
                compte(_jour(mois, 16), "PRLV EAU EXEMPLE", -h.randint(9000, 12000), ("Logement", "Eau"), reference=ref(), recurrente=True)
            # dépenses courantes payées par la carte du compte (pas de référence : le dénombrement les dédoublonne)
            dernier = calendar.monthrange(2026, mois)[1]
            for jour in range(1, dernier + 1):
                if date(2026, mois, jour).weekday() == 5:
                    compte(_jour(mois, jour), "CB MARCHE EXEMPLE", -h.randint(3000, 14000), ("Alimentation", "Supermarche"))
            for jour in sorted(h.sample(range(1, dernier + 1), 8)):
                compte(_jour(mois, jour), "CB BOULANGERIE DU COIN", -h.randint(110, 950), ("Alimentation", "Boulangerie"))
            for jour in sorted(h.sample([j for j in range(1, dernier + 1) if (mois, j) != (3, 14)], 3)):
                compte(_jour(mois, jour), "CB CAFE DU PORT", -240, ("Loisirs", "Cafe"))
            if mois == 3:  # quatre cafés identiques le même jour : seul le dénombrement les distingue
                for _ in range(4):
                    compte(date(2026, 3, 14), "CB CAFE DU PORT", -240, ("Loisirs", "Cafe"))
            for jour in sorted(h.sample(range(1, dernier + 1), 2)):
                compte(_jour(mois, jour), "CB STATION EXEMPLE", -h.randint(4000, 7500), ("Transport", "Carburant"))
            compte(_jour(mois, h.randint(1, dernier)), "RETRAIT DAB EXEMPLE", -h.choice([2000, 4000, 6000]), ("Retrait", ""))
            # achats aux cartes à débit différé, prélevés le 3 du mois suivant
            reglement = date(2026, 12, 3) if mois == 11 else _jour(mois + 1, 3)
            for carte, achats in (("1111", [("LIBRAIRIE EXEMPLE", ("Loisirs", "Livres"), 1500, 4500, 1),
                                            ("RESTAURANT EXEMPLE", ("Loisirs", "Restaurant"), 2500, 9000, 2),
                                            ("STATION SERVICE EXEMPLE", ("Transport", "Carburant"), 4000, 7000, 1)]),
                                  ("2222", [("PHARMACIE EXEMPLE", ("Sante", "Pharmacie"), 500, 3500, 1),
                                            ("CINEMA EXEMPLE", ("Loisirs", "Cinema"), 900, 2400, 1),
                                            ("BOUTIQUE VETEMENTS EXEMPLE", ("Shopping", "Habillement"), 2000, 8000,
                                             1 if mois % 2 else 0)])):
                for libelle, banque, bas, haut, combien in achats:
                    for jour in sorted(h.sample(range(1, dernier + 1), combien)):
                        montant = -h.randint(bas, haut)
                        self._mouvement(carte, _jour(mois, jour), libelle, montant, banque, date_valeur=reglement)
                        achats_cartes[(carte, reglement)] = achats_cartes.get((carte, reglement), 0) + montant
                if carte == "2222" and mois == 6:
                    self._mouvement(carte, _jour(mois, 20), "REMBOURSEMENT BOUTIQUE VETEMENTS EXEMPLE", 3500,
                                    ("Shopping", "Habillement"), date_valeur=reglement)
                    achats_cartes[(carte, reglement)] += 3500
            # PayPal, chaque mois : un achat, l'alimentation depuis la banque au même instant, le prélèvement 1 à 3 jours
            # après
            jour = _jour(mois, h.randint(1, dernier - 4))
            heure = f"{h.randint(8, 22):02d}:{h.randint(0, 59):02d}:{h.randint(0, 59):02d}"
            marchand, montant = h.choice(MARCHANDS_PAYPAL), h.randint(1200, 9000)
            for nom, genre, signe in ((marchand, "Paiement express", -1), ("", "Virement bancaire sur le compte PayPal", 1)):
                self.paypal_brut.append({"date": jour, "heure": heure, "nom": nom, "type_paypal": genre,
                                         "etat": "Terminé", "montant": signe * montant,
                                         "numero": f"{h.getrandbits(64):016X}"})
            compte(jour + timedelta(days=h.randint(1, 3)), "PAYPAL EUROPE EXEMPLE", -montant, ("Achats", "Paiement en ligne"),
                   reference=ref())
        # les échéances des deux paiements en plusieurs fois (références fixes : le hasard reste le même)
        for mois in (3, 4, 5):
            compte(_jour(mois, 14), "PRLV MAGASIN ELECTROMENAGER EXEMPLE", -19999, ("Achats", "Electromenager"),
                   reference=f"EXECHEANCE{mois:02d}")
        for mois in (10, 11):
            reglement = date(2026, 12, 3) if mois == 11 else _jour(mois + 1, 3)
            self._mouvement("1111", _jour(mois, 20), "BOUTIQUE VELO EXEMPLE", -30000, ("Sport", "Velo"),
                            date_valeur=reglement)
            achats_cartes[("1111", reglement)] = achats_cartes.get(("1111", reglement), 0) - 30000
        # règlements groupés des cartes : la somme des achats prélevés ce jour-là
        for (carte, jour), total in sorted(achats_cartes.items()):
            if jour <= FIN:
                compte(jour, f"DEBIT DIFFERE CARTE {carte}", total, ("Banque", "Carte"), reference=ref())

    # --------------------------------------------------------------- journal
    def _journal(self) -> None:
        classeur = Classeur(self.regles, self.correspondances)
        self.operations = []
        for m in self.mouvements:
            carte = m["ou"] != "compte"
            categorie, sous_categorie = classeur.classer(m["libelle"], m["cat_banque"], m["sc_banque"])
            reglement = m["date_valeur"] if carte else (m["date"] if "DEBIT DIFFERE" in m["libelle"] else None)
            self.operations.append({
                "date": m["date"].isoformat(), "type": "Dépense" if m["montant"] < 0 else "Revenu",
                "categorie": categorie, "sous_categorie": sous_categorie, "libelle": m["libelle"],
                "montant": abs(m["montant"]), "compte": CARTES[m["ou"]] if carte else COMPTE_COURANT,
                "pointee": int(m["date"] < date(2026, 11, 1)), "recurrente": int(m["recurrente"]),
                "commentaire": f"Achat carte {m['ou']} - {m['cat_banque']} / {m['sc_banque']}" if carte else "",
                "budget": 0 if "DEBIT DIFFERE" in m["libelle"] else 1, "date_reglement": _iso(reglement),
                "reference": m["reference"]})
        # PayPal : classement des achats, marchand des alimentations, rapprochement des prélèvements
        self.paypal = []
        for p in self.paypal_brut:
            marchand = p["nom"] or next(q["nom"] for q in self.paypal_brut
                                        if q["date"] == p["date"] and q["heure"] == p["heure"] and q["nom"])
            categorie, sous_categorie = classeur.par_regle(marchand) or A_CLASSER
            self.paypal.append({"date": p["date"].isoformat(), "heure": p["heure"], "marchand": marchand,
                                "nature": "Achat" if p["montant"] < 0 else "Prélèvement bancaire",
                                "type_paypal": p["type_paypal"], "etat": p["etat"], "montant": p["montant"],
                                "numero": p["numero"], "categorie": categorie, "sous_categorie": sous_categorie,
                                "correspondance_date": None, "ecart_jours": None})
        for op in (o for o in self.operations if o["libelle"].startswith("PAYPAL")):
            jour = date.fromisoformat(op["date"])
            candidates = [p for p in self.paypal if p["nature"] == "Prélèvement bancaire" and p["correspondance_date"] is None
                          and p["montant"] == op["montant"] and 0 <= (jour - date.fromisoformat(p["date"])).days <= 6]
            if not candidates:
                continue
            p = min(candidates, key=lambda c: (jour - date.fromisoformat(c["date"])).days)
            p["correspondance_date"], p["ecart_jours"] = op["date"], (jour - date.fromisoformat(p["date"])).days
            op["commentaire"] = f"PayPal : {p['marchand']}"
            if p["categorie"] != A_CLASSER[0]:
                op["categorie"], op["sous_categorie"] = p["categorie"], p["sous_categorie"]

    def _imports(self) -> None:
        self.imports = []
        for mois in range(1, 12):
            debut, fin = date(2026, mois, 1), _jour(mois, 31)
            quand = f"{date(2026, 12, 2) if mois == 11 else _jour(mois + 1, 2)}T09:00:00"
            for source, ou in [(f"Compte {NUMERO_COMPTE}", "compte"), *((f"Carte {n}", n) for n in CARTES)]:
                lignes = [m for m in self.mouvements if m["ou"] == ou and debut <= m["date"] <= fin]
                nom = (csv_compte(NUMERO_COMPTE, debut, fin, []) if ou == "compte" else csv_carte(ou, debut, fin, []))[0]
                self.imports.append({"date_import": quand, "source": source, "debut": debut.isoformat(),
                                     "fin": fin.isoformat(), "lignes": len(lignes),
                                     "montant": sum(abs(m["montant"]) for m in lignes), "fichier": nom, "remarque": ""})
            lignes = [p for p in self.paypal_brut if debut <= p["date"] <= fin]
            if lignes:
                achats = sum(-p["montant"] for p in lignes if p["montant"] < 0)
                self.imports.append({"date_import": quand, "source": "PayPal", "debut": min(p["date"] for p in lignes).isoformat(),
                                     "fin": max(p["date"] for p in lignes).isoformat(), "lignes": len(lignes),
                                     "montant": achats, "fichier": "Download.csv", "remarque": ""})

    # ---------------------------------------------------------------- relevés
    def releves(self, debut: date, fin: date) -> list[tuple[str, bytes]]:
        """Les relevés de la période, tels que la banque et PayPal les donneraient : compte, cartes, PayPal."""
        def lignes(ou: str) -> list[LigneBanque]:
            choisis = [m for m in self.mouvements if m["ou"] == ou and debut <= m["date"] <= fin]
            return [LigneBanque(numero_ligne=i, date=m["date"], libelle=m["libelle"], montant=m["montant"],
                                reference=m["reference"], cat_banque=m["cat_banque"], sc_banque=m["sc_banque"],
                                date_valeur=m["date_valeur"]) for i, m in enumerate(choisis, start=2)]
        fichiers = [csv_compte(NUMERO_COMPTE, debut, fin, lignes("compte"))]
        fichiers += [csv_carte(n, debut, fin, lignes(n)) for n in CARTES]
        choisis = [p for p in self.paypal_brut if debut <= p["date"] <= fin]
        if choisis:
            fichiers.append(csv_paypal([LignePayPal(numero_ligne=i, date=p["date"], heure=p["heure"], nom=p["nom"],
                                                    type_paypal=p["type_paypal"], etat=p["etat"], montant=p["montant"],
                                                    numero=p["numero"]) for i, p in enumerate(choisis, start=2)]))
        return fichiers
