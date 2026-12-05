import hashlib
from datetime import datetime

import openpyxl

from pecule.demo.classeur import fabriquer
from pecule.demo.foyer import FoyerFictif
from pecule.reprise.classeur import lire

CHAMPS_OP = ("date", "type", "categorie", "sous_categorie", "libelle", "montant", "compte", "pointee", "recurrente",
             "commentaire", "budget", "date_reglement", "reference")


def _tri(lignes, champs):
    return sorted(tuple(l[c] for c in champs) for l in lignes)


def test_lit_le_journal_et_les_referentiels_du_faux_classeur(tmp_path):
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer)
    d = lire(chemin)
    assert d.anomalies == []
    assert _tri(d.operations, CHAMPS_OP) == _tri(foyer.operations, CHAMPS_OP)
    assert [(c["nom"], c["type"], c["nature"], c["budget_variable"]) for c in d.categories] == [
        (c["nom"], c["type"], c["nature"], c["budget_variable"]) for c in foyer.categories]
    assert [(s["categorie"], s["nom"]) for s in d.sous_categories] == [
        (c["nom"], s) for c in foyer.categories for s in c["sous_categories"]]
    assert d.comptes == [{k: c[k] for k in ("nom", "nature", "numero_compte", "numero_carte", "decouvert")}
                         for c in foyer.comptes]
    assert d.periodicites == foyer.periodicites
    assert sorted(d.regles) == sorted(foyer.regles)
    assert sorted(d.correspondances) == sorted(foyer.correspondances)
    assert d.hypotheses == foyer.hypotheses + foyer.maison["simulation"]   # Paramètres, puis Fiscalité locale
    champs = ("date_import", "source", "debut", "fin", "lignes", "montant", "fichier", "remarque")
    assert _tri(d.imports, champs) == _tri(foyer.imports, champs)
    champs = ("date", "heure", "marchand", "nature", "type_paypal", "etat", "montant", "numero", "categorie",
              "sous_categorie", "correspondance_date", "ecart_jours")
    assert _tri(d.paypal, champs) == _tri(foyer.paypal, champs)


def test_classeur_lu_sur_une_copie(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif())
    avant = hashlib.sha256(chemin.read_bytes()).hexdigest(), chemin.stat().st_mtime_ns
    lire(chemin)
    assert (hashlib.sha256(chemin.read_bytes()).hexdigest(), chemin.stat().st_mtime_ns) == avant
    assert sorted(p.name for p in tmp_path.iterdir()) == ["classeur.xlsx"]


def test_montants_sans_erreur_d_arrondi(tmp_path):
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer)
    wb = openpyxl.load_workbook(chemin)
    ws = wb["Transactions"]
    for ligne, valeur in zip(range(5, 9), (0.1 + 0.2, 1.15, 2418.37, 19.99)):
        ws[f"F{ligne}"] = valeur
    ws["F9"] = "12,50"           # un montant écrit en texte
    wb.save(chemin)
    montants = [o["montant"] for o in lire(chemin).operations[:5]]
    assert montants == [30, 115, 241837, 1999, 1250]


def test_valeurs_en_erreur_et_ligne_vide_signalees(tmp_path):
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer, abimer={"montant_ligne_3": "#VALEUR!", "ligne_vide": 5})
    d = lire(chemin)
    assert len(d.operations) == len(foyer.operations) - 1
    assert d.operations[2]["montant"] == 0 and d.operations[2]["libelle"] == foyer.operations[2]["libelle"]
    assert any("#VALEUR!" in a and "ligne 7" in a for a in d.anomalies)
    assert any("ligne 9" in a and "vide" in a for a in d.anomalies)
    assert len(d.anomalies) == 2   # les lignes vides en fin de tableau ne sont pas signalées
    assert "ligne 7" in d.anomalies[0]   # dans l'ordre des lignes de chaque feuille


def test_montant_negatif_rendu_positif_et_date_illisible(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    foyer = FoyerFictif()
    fabriquer(chemin, foyer)
    wb = openpyxl.load_workbook(chemin)
    ws = wb["Transactions"]
    ws["F5"] = -12.5
    ws["A6"] = "31/02/2026"
    ws["A7"] = "05/03/2026"
    wb.save(chemin)
    d = lire(chemin)
    assert d.operations[0]["montant"] == 1250
    assert d.operations[1]["date"] == "2026-03-05"     # la ligne 6, illisible, n'est pas reprise
    assert len(d.operations) == len(foyer.operations) - 1
    assert sum("négatif" in a for a in d.anomalies) == 1 and sum("31/02/2026" in a for a in d.anomalies) == 1


def test_valeurs_calculees(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif(), valeurs_calculees={"Tableau de bord!C8": 1234.56, "Analyse!B5": "x"})
    wb = openpyxl.load_workbook(chemin)
    assert wb["Tableau de bord"]["C8"].value == 1234.56 and wb["Analyse"]["B5"].value == "x"
    assert isinstance(wb["Transactions"]["A5"].value, datetime)   # des dates Excel, comme le vrai


# ================================================================== lot 2
def _faux(tmp_path, foyer=None):
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer or FoyerFictif())
    return chemin


def test_lit_le_recurrent_du_faux_classeur(tmp_path):
    foyer = FoyerFictif()
    d = lire(_faux(tmp_path, foyer))
    assert d.anomalies == []
    assert d.charges == foyer.charges and d.revenus == foyer.revenus and d.echelonnes == foyer.echelonnes
    assert not any(c["libelle"].startswith("Échelonné") for c in d.charges)


def test_echelonne_sans_ligne_de_charge_signale(tmp_path):
    chemin = _faux(tmp_path)
    wb = openpyxl.load_workbook(chemin)
    wb["Échelonnés"]["M16"] = 5   # la ligne 5 des charges n'est pas une ligne « Échelonné : »
    wb.save(chemin)
    d = lire(chemin)
    assert (d.echelonnes[0]["categorie"], d.echelonnes[0]["sous_categorie"]) == ("", "")
    assert any(a.startswith("Échelonnés, ligne 16 : ") and "sans catégorie" in a for a in d.anomalies)


def test_saisies_par_dessus_seulement_les_constantes(tmp_path):
    foyer = FoyerFictif()
    d = lire(_faux(tmp_path, foyer))
    assert d.prevision["saisies"] == foyer.prevision["saisies"]


def test_modes_et_reglages(tmp_path):
    foyer = FoyerFictif()
    d = lire(_faux(tmp_path, foyer))
    assert d.prevision["annee"] == 2026
    assert d.prevision["modes"] == foyer.prevision["modes"] and d.prevision["reglages"] == foyer.prevision["reglages"]
    assert next(c for c in d.categories if c["nom"] == "Salaires")["budget_variable"] is True


def test_rapprochement_repris(tmp_path):
    foyer = FoyerFictif()
    assert lire(_faux(tmp_path, foyer)).rapprochement == foyer.rapprochement


def test_periodicite_hors_liste_gardee_et_signalee(tmp_path):
    chemin = _faux(tmp_path)
    wb = openpyxl.load_workbook(chemin)
    ws = wb["Charges récurrentes"]
    ws["E5"], ws["I6"], ws["O7"], ws["K8"] = "Tous les 45 jours", 40, "Brumaire", "vérifié"
    wb.save(chemin)
    d = lire(chemin)
    assert d.charges[0]["periodicite"] == "Tous les 45 jours" and d.charges[1]["jour"] is None
    assert d.charges[2]["premier_mois"] is None and d.charges[3]["doublon_verifie"] == 1
    assert [a.split(" : ", 1)[0] for a in d.anomalies] == [f"Charges récurrentes, ligne {n}" for n in (5, 6, 7)]
    assert "Tous les 45 jours" in d.anomalies[0]


# ================================================================== lot 3
def test_blocs_forces_lus(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    foyer = FoyerFictif()
    assert foyer.blocs_budget == {"Courses": "pilotable"}
    noms = [c["nom"] for c in foyer.categories]
    # une deuxième saisie à la main, accents et casse comme on les tape ; une troisième illisible
    autre, illisible = noms.index("Logement"), noms.index("Santé")
    fabriquer(chemin, foyer, valeurs_calculees={f"Flux budget!F{18 + autre}": "dépenses INCOMPRESSIBLES",
                                                f"Flux budget!F{18 + illisible}": "Bloc Exemple"})
    d = lire(chemin)
    assert sorted((b["categorie"], b["bloc"]) for b in d.blocs_budget) == [
        ("Courses", "pilotable"), ("Logement", "incompressible")]
    assert any("Flux budget" in a and "Bloc Exemple" in a for a in d.anomalies)


# ================================================================== lot 4
LIVRET_DEMO = {"titulaire": "Personne A", "categorie": "Épargne", "sous_categorie": "Livret", "annee": 2026,
               "solde_debut": 250000, "solde_releve": None}


def test_livrets_lus(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    foyer = FoyerFictif()
    assert foyer.livrets == [{k: v for k, v in LIVRET_DEMO.items() if k != "annee"}]
    fabriquer(chemin, foyer)
    d = lire(chemin)
    assert d.anomalies == [] and d.livrets == [LIVRET_DEMO]
    # le même nom de sous-catégorie ailleurs : la catégorie de nature Épargne l'emporte ; un relevé à 0 est vide
    next(c for c in foyer.categories if c["nom"] == "Logement")["sous_categories"].append("Livret")
    fabriquer(chemin, foyer, valeurs_calculees={
        "Épargne!I11": 2612.5,
        "Épargne!A12": "Personne B", "Épargne!B12": "Plan Exemple", "Épargne!C12": 100.0,   # sous-catégorie inconnue
        "Épargne!A13": "Personne B", "Épargne!I13": 50.0,                                    # sans sous-catégorie
        "Épargne!A14": "Personne B", "Épargne!B14": "Livret", "Épargne!I14": 0})             # même couple
    d = lire(chemin)
    assert d.livrets == [{**LIVRET_DEMO, "solde_releve": 261250}]
    assert [a.split(" : ", 1)[0] for a in d.anomalies] == [f"Épargne, ligne {n}" for n in (12, 13, 14)]
    assert "Plan Exemple" in d.anomalies[0] and "sous-catégorie" in d.anomalies[1] and "déjà" in d.anomalies[2]


def test_livret_sans_titulaire_ni_solde_negatif(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif(), valeurs_calculees={"Épargne!A11": None, "Épargne!C11": -5.0})
    d = lire(chemin)
    assert d.livrets == [{**LIVRET_DEMO, "titulaire": "Livret", "solde_debut": None}]
    assert [a.split(" : ", 1)[0] for a in d.anomalies] == ["Épargne, ligne 11"] * 2
