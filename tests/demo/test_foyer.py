import sys
from collections import Counter
from datetime import date
from pathlib import Path

from pecule.demo.foyer import FoyerFictif
from pecule.imports.releves import reconnaitre

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from verifier_donnees import _lire_mots, mots_interdits  # noqa: E402


def test_foyer_deterministe():
    assert FoyerFictif() == FoyerFictif(1)
    assert FoyerFictif(1).releves(date(2026, 3, 1), date(2026, 3, 31)) == FoyerFictif(1).releves(date(2026, 3, 1), date(2026, 3, 31))
    assert FoyerFictif(2).operations != FoyerFictif(1).operations


def test_foyer_sans_mot_interdit(tmp_path):
    foyer = FoyerFictif()
    texte = repr(vars(foyer)) + "".join(c.decode("utf-8-sig", errors="replace") if n == "Download.csv" else c.decode("cp1252")
                                        for n, c in foyer.releves(date(2026, 1, 1), date(2026, 11, 30)))
    fichier = tmp_path / "foyer.txt"
    fichier.write_text(texte, encoding="utf-8")
    assert mots_interdits([fichier], _lire_mots()) == []


def test_foyer_plausible():
    foyer = FoyerFictif()
    ops = foyer.operations
    assert {c["nature"] for c in foyer.comptes} >= {"courant", "carte", "epargne"}
    assert {c["numero_carte"] for c in foyer.comptes if c["nature"] == "carte"} == {"1111", "2222"}
    assert next(c for c in foyer.comptes if c["nature"] == "courant")["numero_compte"] == "00000000001"
    assert all(o["date"].startswith("2026-") for o in ops)
    assert any(o["libelle"].startswith("DEBIT DIFFERE CARTE 1111") and o["budget"] == 0 for o in ops)
    assert any(o["libelle"].startswith("PAYPAL") for o in ops) and foyer.paypal
    cafes = Counter((o["date"], o["libelle"], o["montant"]) for o in ops if "CAFE" in o["libelle"])
    assert max(cafes.values()) == 4
    assert any(o["categorie"] == "À classer" for o in ops)
    assert any(o["commentaire"].startswith("Achat carte 1111 - ") for o in ops)


def test_reglement_de_carte_egal_aux_achats():
    foyer = FoyerFictif()
    carte = next(c["nom"] for c in foyer.comptes if c["numero_carte"] == "1111")
    for reglement in (o for o in foyer.operations if o["libelle"] == "DEBIT DIFFERE CARTE 1111"):
        achats = sum(o["montant"] if o["type"] == "Dépense" else -o["montant"] for o in foyer.operations
                     if o["compte"] == carte and o["date_reglement"] == reglement["date"])
        assert achats == reglement["montant"]


def test_releves_relus_donnent_le_journal():
    foyer = FoyerFictif()
    fichiers = foyer.releves(date(2026, 3, 1), date(2026, 3, 31))
    releves = {r.source: r for r in (reconnaitre(n, c) for n, c in fichiers)}
    assert set(releves) == {"Compte 00000000001", "Carte 1111", "Carte 2222", "PayPal"}
    attendu = sum(1 for o in foyer.operations if o["date"].startswith("2026-03") and o["compte"] == "Compte courant")
    assert len(releves["Compte 00000000001"].lignes) == attendu
    assert all(date(2026, 3, 1) <= l.date <= date(2026, 3, 31) for r in releves.values() for l in r.lignes)


def test_fixture_foyer_ecrit_les_referentiels(conn, foyer):
    from pecule import classement, referentiels
    categories = referentiels.lister_categories(conn)
    assert [c["nom"] for c in categories] == [c["nom"] for c in foyer.categories]
    assert [s["nom"] for s in categories[0]["sous_categories"]] == foyer.categories[0]["sous_categories"]
    assert referentiels.compte_pour_carte(conn, "1111") == "Carte 1111 (Personne A)"
    assert referentiels.compte_courant(conn, "00000000001") == "Compte courant"
    assert len(referentiels.lister_periodicites(conn)) == len(foyer.periodicites)
    assert len(referentiels.lister_hypotheses(conn)) == len(foyer.hypotheses)
    assert len(classement.lister_regles(conn)) == len(foyer.regles)
    assert not any(r["hors_liste"] for r in classement.lister_regles(conn) + classement.lister_correspondances(conn))
    assert classement.charger_classeur(conn).classer("PHARMACIE EXEMPLE", "Sante", "Pharmacie") == ("Santé", "Pharmacie")


def test_foyer_lot2_coherent():
    from pecule.demo.classeur import DATE_DU_CLASSEUR
    from pecule.echelonnes import etat
    foyer = FoyerFictif()
    categories = {c["nom"]: c for c in foyer.categories}
    periodicites = {p["nom"] for p in foyer.periodicites}
    comptes = {c["nom"] for c in foyer.comptes}
    for ligne in foyer.charges + foyer.revenus + foyer.echelonnes:
        assert ligne["categorie"] in categories
        assert not ligne["sous_categorie"] or ligne["sous_categorie"] in categories[ligne["categorie"]]["sous_categories"]
    assert all(ligne["periodicite"] in periodicites for ligne in foyer.charges + foyer.revenus)
    assert all(f"Mensuel ({e['echeances']} mois)" in periodicites for e in foyer.echelonnes)
    assert all(e["paye_via"] in comptes for e in foyer.echelonnes) and foyer.rapprochement["compte"] in comptes
    assert 10 <= len(foyer.charges) <= 14 and [r["jour"] for r in foyer.revenus] == [27, 28]
    assert sum(c["doublon_verifie"] for c in foyer.charges) == 1
    assert any(c["periodicite"] == "Trimestriel" and c["premier_mois"] for c in foyer.charges)
    assert any(not c["libelle_bancaire"] for c in foyer.charges)
    assert sorted(etat(e, DATE_DU_CLASSEUR)["statut"] for e in foyer.echelonnes) == ["En cours", "Soldé"]
    assert sorted(etat(e, date(2026, 11, 30))["statut"] for e in foyer.echelonnes) == ["En cours", "Soldé"]
    assert categories["Salaires"]["budget_variable"] and categories["Remboursements"]["budget_variable"]
    p = foyer.prevision
    assert p["annee"] == 2026 and p["modes"][11] == "Simulation" and any(m == 12 for (_, _, m) in p["saisies"])
    postes = {("revenu", c) for c in ("Salaires", "Remboursements")} | {("autres_revenus", ""), ("debits_differes", "")}
    postes |= {("budget", c["nom"]) for c in foyer.categories if c["budget_variable"] and c["type"] != "Revenu"}
    assert set(p["reglages"]) <= postes and {(po, c) for (po, c, _) in p["saisies"]} <= postes


def test_classeur_fictif_lot2_a_la_forme_du_vrai(tmp_path):
    import openpyxl
    from pecule.demo.classeur import DATE_DU_CLASSEUR, fabriquer
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer)
    wb = openpyxl.load_workbook(chemin)
    assert wb.properties.modified.date() == DATE_DU_CLASSEUR == date(2026, 12, 2)
    charges, revenus = wb["Charges récurrentes"], wb["Revenus récurrents"]
    assert charges.tables["tblCharges"].ref == "A4:O43" and revenus.tables["tblRevenus"].ref == "A4:K24"
    libelles = [charges[f"A{r}"].value for r in range(5, 44) if charges[f"A{r}"].value]
    echelonnes = [x for x in libelles if x.startswith("Échelonné : ")]
    assert len(libelles) == len(foyer.charges) + len(foyer.echelonnes) and len(echelonnes) == len(foyer.echelonnes)
    plans = wb["Échelonnés"]
    for r in range(16, 16 + len(foyer.echelonnes)):
        assert charges[f"A{plans[f'M{r}'].value}"].value.startswith(f"Échelonné : {plans[f'A{r}'].value} (")
    assert sum(1 for r in range(5, 44) if charges[f"K{r}"].value == "VÉRIFIÉ") == 1 + len(foyer.echelonnes)
    assert [revenus[f"A{r}"].value for r in range(5, 7)] == [x["libelle"] for x in foyer.revenus]
    prevision = wb["Prévision annuelle"]
    assert [prevision[f"A{r}"].value for r in (16, 17, 18, 22)] == ["Salaires", "Remboursements", "Autres revenus",
                                                                  "Charges cochées Prévision"]
    assert prevision["L12"].value == "Simulation"
    cellules = [prevision.cell(r, c).value for r in [16, 17, 18, 22, *range(25, 34), 40] for c in range(2, 14)]
    constantes = [v for v in cellules if isinstance(v, (int, float))]
    assert len(constantes) == len(foyer.prevision["saisies"]) and any(str(v).startswith("=") for v in cellules)
    tdb = wb["Tableau de bord"]
    assert tdb["C32"].value == foyer.rapprochement["compte"]
    assert round(tdb["C33"].value * 100) == foyer.rapprochement["solde_depart"]
