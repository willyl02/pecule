import pytest

from pecule import personnes, referentiels
from datetime import datetime

from pecule.demo.classeur import DATE_DU_CLASSEUR, fabriquer, valeurs_de_la_demo
from pecule.demo.foyer import FoyerFictif
from pecule.reprise import appliquer, comparaison
from pecule.reprise.classeur import lire

ANNEE = 2026


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


@pytest.fixture
def repris(conn, qui, tmp_path):
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsm"
    fabriquer(chemin, foyer, valeurs_calculees=valeurs_de_la_demo(foyer, ANNEE))
    appliquer.remplacer_tout(conn, qui, lire(chemin))
    return chemin, foyer

LOT1 = ("Journal", "Indicateurs de l'année", "Douze mois")
MAISON = ("Eau", "Électricité", "Taxe foncière", "Fiscalité locale", "Impôt sur le revenu")


def test_comparaison_verte_apres_reprise_du_faux_classeur(conn, repris):
    _, foyer = repris
    lignes = comparaison.comparer(conn)   # par défaut : la copie gardée par la reprise
    assert lignes and all(l.egal for l in lignes), [l for l in lignes if not l.egal]
    assert [b for b in dict.fromkeys(l.bloc for l in lignes)] == [
        *LOT1, "Rapprochement", "Projection du mois", "Prévision", "Charges", "Revenus", "Échelonnés", "Analyse",
        "Tendances", "Budget", "Cartes", "Épargne", *MAISON]
    assert sum(l.bloc == "Douze mois" for l in lignes) == 36 and sum(l.bloc == "Prévision" for l in lignes) == 52
    journal = {l.libelle: l.pecule for l in lignes if l.bloc == "Journal"}
    assert journal["Nombre d'opérations"] == len(foyer.operations)
    assert journal["Dernière date"] == max(o["date"] for o in foyer.operations)
    revenus = sum(o["montant"] for o in foyer.operations if o["type"] == "Revenu")
    assert journal["Total des revenus"] == revenus and revenus > 0
    unites = {l.libelle: l.unite for l in lignes if l.bloc == "Journal"}   # pour l'affichage
    assert unites == {"Nombre d'opérations": "nombre", "Dernière date": "date", "Total des revenus": "euros",
                      "Total des dépenses": "euros"}


def test_ecart_signale_au_centime(conn, repris):
    chemin, _ = repris
    op = conn.execute("SELECT id FROM operations WHERE budget = 1 AND type = 'Dépense' AND date LIKE '2026-03-%'"
                      " AND compte LIKE 'Carte%' LIMIT 1").fetchone()
    conn.execute("UPDATE operations SET montant = montant + 1 WHERE id = ?", (op["id"],))
    rouges = [l for l in comparaison.comparer(conn, chemin) if not l.egal and l.bloc in LOT1]
    assert {(l.bloc, l.libelle) for l in rouges} == {
        ("Journal", "Total des dépenses"), ("Indicateurs de l'année", "Dépenses 2026"),
        ("Indicateurs de l'année", "Solde 2026"), ("Douze mois", "Mars — dépenses")}
    assert sorted(l.ecart for l in rouges) == [-1, 1, 1, 1]   # écart = Pécule − classeur, en centimes


def test_bloc_ajoutable(conn, repris, monkeypatch):
    bloc = comparaison.Bloc("Essai", lambda wb: {"Un": 1, "Texte": "a"},
                            lambda c, annee, aujourd_hui: {"Un": 2, "Texte": "a"})
    monkeypatch.setattr(comparaison, "BLOCS", [*comparaison.BLOCS, bloc])
    essai = [(l.libelle, l.excel, l.pecule, l.egal, l.ecart) for l in comparaison.comparer(conn) if l.bloc == "Essai"]
    assert essai == [("Un", 1, 2, False, 1), ("Texte", "a", "a", True, None)]


def test_sans_reprise_rien_a_comparer(conn):
    with pytest.raises(ValueError, match="reprise"):
        comparaison.comparer(conn)


def test_blocs_du_lot2_lus_par_cellules(tmp_path):
    import openpyxl
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif(), valeurs_calculees={"Échelonnés!K37": 2, "Échelonnés!L37": datetime(2026, 12, 20),
                                                       "Tableau de bord!C34": 12.5, "Prévision annuelle!M41": -3.25})
    wb = openpyxl.load_workbook(chemin, data_only=True)
    assert comparaison.date_du_classeur(wb) == DATE_DU_CLASSEUR
    blocs = {b.nom: b for b in comparaison.BLOCS}
    echelonnes = comparaison.lire_bloc(wb, blocs["Échelonnés"], ANNEE)
    assert (echelonnes["Plans en cours"], echelonnes["Prochaine échéance"]) == (2, "2026-12-20")
    assert comparaison.lire_bloc(wb, blocs["Rapprochement"], ANNEE)["Revenus pointés"] == 1250
    assert comparaison.lire_bloc(wb, blocs["Prévision"], ANNEE)["Décembre — marge de manœuvre"] == -325
    assert all(b.cellules or b.lire_excel for b in comparaison.BLOCS)


def _a_la_main(foyer):
    """La projection de décembre et les échelonnés au 02/12/2026, comptés à la main sur le foyer."""
    courant = "Compte courant"
    debut = foyer.rapprochement["solde_depart"] + sum(
        o["montant"] if o["type"] == "Revenu" else -o["montant"] for o in foyer.operations if o["compte"] == courant)
    differes = sum(o["montant"] if o["type"] == "Dépense" else -o["montant"] for o in foyer.operations
                   if o["compte"] != courant and o["date_reglement"] == "2026-12-03")
    # échéancier de décembre : livret, crédit, assurance, box, électricité, deux mobiles, impôt, échéance du vélo
    jours = {2: -15000, 3: -differes, 5: -84512, 6: -3845, 8: -2999, 10: -9600, 12: -2598, 15: -12300, 20: -30000,
             27: 241837, 28: 189214}
    solde, bas, le = debut, None, None
    for j in range(1, 32):
        solde += jours.get(j, 0)
        if bas is None or solde < bas:
            bas, le = solde, j
    tdb = {"C49": debut, "C50": 0, "C51": 431051, "C52": 160854, "C53": differes, "C54": solde, "C55": bas}
    valeurs = {f"Tableau de bord!{c}": v / 100 for c, v in tdb.items()}
    valeurs |= {"Tableau de bord!D55": datetime(2026, 12, le), "Tableau de bord!C56": datetime(2026, 11, 30),
                "Échelonnés!C37": 1799.97, "Échelonnés!I37": 600.0, "Échelonnés!E37": 300.0, "Échelonnés!K37": 1,
                "Échelonnés!L37": datetime(2026, 12, 20)}
    return valeurs


def test_comparaison_lot2_a_la_date_du_classeur(conn, qui, tmp_path):
    foyer = FoyerFictif()
    valeurs, main = valeurs_de_la_demo(foyer, ANNEE), _a_la_main(foyer)
    assert set(main) <= set(valeurs)
    chemin = tmp_path / "classeur.xlsm"
    fabriquer(chemin, foyer, valeurs_calculees={**valeurs, **main})
    appliquer.remplacer_tout(conn, qui, lire(chemin))
    lignes = comparaison.comparer(conn)
    assert all(l.egal for l in lignes), [(l.bloc, l.libelle, l.excel, l.pecule) for l in lignes if not l.egal]
    conn.execute("UPDATE prevision_saisies SET valeur = valeur + 1 WHERE mois = 12 AND categorie = 'Courses'")
    rouges = {(l.bloc, l.libelle): l.ecart for l in comparaison.comparer(conn) if not l.egal}
    assert rouges[("Prévision", "Décembre — total des sorties")] == 1
    assert {bloc for bloc, _ in rouges} == {"Prévision"}


def test_deux_dates_vides_sont_egales(conn, repris, monkeypatch):
    """Plus de prochaine échéance (tous les plans soldés) : vide des deux côtés, c'est d'accord. Un montant vide
    des deux côtés reste signalé (cellule mal lue)."""
    bloc = comparaison.Bloc("Essai", lambda wb: {"Date": None, "Montant": None},
                            lambda c, annee, aujourd_hui: {"Date": None, "Montant": None}, {"Date": "date"})
    monkeypatch.setattr(comparaison, "BLOCS", [bloc])
    assert [(l.libelle, l.egal) for l in comparaison.comparer(conn)] == [("Date", True), ("Montant", False)]


# ================================================================== lot 3
def test_blocs_du_lot3(conn, repris):
    lignes = comparaison.comparer(conn)
    blocs = list(dict.fromkeys(l.bloc for l in lignes))
    assert blocs[blocs.index("Analyse"):blocs.index("Analyse") + 3] == ["Analyse", "Tendances", "Budget"]
    libelles = {(l.bloc, l.libelle) for l in lignes}
    assert {("Analyse", "Total de l'année"), ("Analyse", "Total — Courses"), ("Tendances", "Somme des 30"),
            ("Tendances", "50/30/20 — Total"), ("Tendances", "Moyenne mobile — Décembre"),
            ("Budget", "Dépenses incompressibles"), ("Budget", "Dépense hors liste")} <= libelles
    assert any(b == "Tendances" and l.startswith("Rang 1 : ") for b, l in libelles)
    assert all(l.egal for l in lignes if l.bloc in ("Analyse", "Tendances", "Budget"))


def test_parametres_lus_dans_le_classeur(tmp_path):
    import openpyxl
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer)
    wb = openpyxl.load_workbook(chemin, data_only=True)
    noms = [c["nom"] for c in foyer.categories]
    assert comparaison.parametres_analyse(wb) == {"type": "Dépense", "categories": noms}
    blocs = {b.nom: b for b in comparaison.BLOCS}
    assert blocs["Budget"].parametres(wb) == {"categories": noms}
    for saisi, type in (("Revenu", "Revenu"), ("(Tous)", "Tous")):
        fabriquer(chemin, foyer, valeurs_calculees={"Analyse!E3": saisi})
        assert comparaison.parametres_analyse(openpyxl.load_workbook(chemin, data_only=True))["type"] == type


def test_comparaison_sur_les_categories_du_classeur(conn, qui, tmp_path):
    from pecule import analyse
    foyer = FoyerFictif()
    op = foyer.operations[0]
    assert op["type"] == "Dépense" and op["budget"] and op["date"].startswith(str(ANNEE))
    chemin = tmp_path / "classeur.xlsm"
    fabriquer(chemin, foyer, abimer={"categorie_inconnue": "Catégorie Exemple"})
    appliquer.remplacer_tout(conn, qui, lire(chemin))
    assert "Catégorie Exemple" in appliquer.hors_liste(conn)   # la reprise la signale sans l'ajouter
    # puis on l'ajoute dans Pécule : le référentiel de Pécule n'est plus celui du classeur
    referentiels.enregistrer_categorie(conn, qui, id=None, nom="Catégorie Exemple", type="Dépense", nature=None,
                                       budget_variable=True)
    pecule = {(l.bloc, l.libelle): l.pecule for l in comparaison.comparer(conn)}
    assert pecule[("Budget", "Dépense hors liste")] == op["montant"]
    assert pecule[("Analyse", "Total de l'année")] == analyse.croise(conn, ANNEE, "Dépense")["total"] - op["montant"]
    assert ("Analyse", "Total — Catégorie Exemple") not in pecule


def test_moyenne_mobile_mois_futur_comparee_comme_le_classeur(conn):
    from datetime import date
    for jour, montant in (("2026-04-10", 30000), ("2026-05-10", 60000)):
        conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget)"
                     " VALUES (?, 'Dépense', 'Divers', 'X', ?, 'Compte', 1)", (jour, montant))
    t = comparaison.tendances_pecule(conn, ANNEE, date(2026, 5, 10))
    assert t["Moyenne mobile — Mai"] == 30000
    assert t["Moyenne mobile — Juin"] == 30000 and t["Moyenne mobile — Août"] == 0   # le classeur y compte des zéros


def test_un_centime_d_ecart_en_rouge(conn, repris):
    conn.execute("UPDATE operations SET montant = montant + 1 WHERE id = (SELECT id FROM operations WHERE budget = 1"
                 " AND type = 'Dépense' AND date LIKE '2026-03-%' AND categorie = 'Courses' LIMIT 1)")
    rouges = {(l.bloc, l.libelle): l.ecart for l in comparaison.comparer(conn) if not l.egal}
    assert rouges[("Tendances", "50/30/20 — Total")] == 1 and rouges[("Analyse", "Total — Courses")] == 1
    assert rouges[("Budget", "Dépenses")] == 1
    conn.execute("UPDATE operations SET montant = montant + 1 WHERE id = (SELECT id FROM operations"
                 " WHERE sous_categorie = 'Livret' AND date LIKE '2026-03-%')")
    rouges = {(l.bloc, l.libelle): l.ecart for l in comparaison.comparer(conn) if not l.egal}
    assert rouges[("Épargne", "Versements — Personne A (Livret)")] == 1
    assert rouges[("Épargne", "Total projeté au 31 décembre")] == 1
    assert rouges[("Indicateurs de l'année", "Épargne estimée")] == 1


# ================================================================== lot 4
CARTE_A, CARTE_B = "Carte 1111 (Personne A)", "Carte 2222 (Personne B)"


def test_parametres_cartes_lus(tmp_path):
    import openpyxl
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif())
    wb = openpyxl.load_workbook(chemin, data_only=True)
    assert comparaison.parametres_cartes(wb) == {"cartes": [CARTE_A, CARTE_B], "cartes_repartition": [CARTE_A, CARTE_B]}
    fabriquer(chemin, FoyerFictif(), valeurs_calculees={"Cartes!A9": "Carte 3333 (Personne B)",
                                                        "Cartes!C32": "Carte 3333"})
    wb = openpyxl.load_workbook(chemin, data_only=True)
    assert comparaison.parametres_cartes(wb) == {"cartes": [CARTE_A, CARTE_B, "Carte 3333 (Personne B)"],
                                                 "cartes_repartition": [CARTE_A, "Carte 3333 (Personne B)"]}


def test_comparaison_cartes_comme_le_classeur(conn, repris):
    from pecule import cartes
    lignes = {(l.bloc, l.libelle): l for l in comparaison.comparer(conn) if l.bloc == "Cartes"}
    assert all(l.egal for l in lignes.values()), [l for l in lignes.values() if not l.egal]
    for libelle in (f"Achats — {CARTE_A}", f"Écart — {CARTE_B}", "Achats — toutes les cartes", "Prélevé — Janvier",
                    "Détaillé — année", "Par catégorie — Sorties", "Par catégorie — total", "Achats du mois — Juin"):
        assert ("Cartes", libelle) in lignes, libelle
    assert lignes[("Cartes", f"Achats — {CARTE_A}")].unite == "nombre"
    # un remboursement en juin sur la carte 2222 : le classeur l'ajoute, Pécule hors comparaison le retranche
    total_pecule = {l["compte"]: l["total"] for l in cartes.vue(conn, ANNEE)["synthese"]["lignes"]}[CARTE_B]
    assert lignes[("Cartes", f"Total des achats — {CARTE_B}")].excel == total_pecule + 2 * 3500


def test_comparaison_cartes_d_une_carte_renommee(conn, repris):
    conn.execute("UPDATE comptes SET nom = 'Carte 2222' WHERE nom = ?", (CARTE_B,))
    conn.execute("UPDATE operations SET compte = 'Carte 2222' WHERE compte = ?", (CARTE_B,))
    lignes = [l for l in comparaison.comparer(conn) if l.bloc == "Cartes"]
    assert lignes and all(l.egal for l in lignes), [l for l in lignes if not l.egal]


def test_comparaison_epargne(conn, repris):
    lignes = {l.libelle: l for l in comparaison.comparer(conn) if l.bloc == "Épargne"}
    assert all(l.egal for l in lignes.values())
    assert lignes["Versements — Personne A (Livret)"].excel == 11 * 15000
    assert lignes["Total au 1er janvier"].excel == 250000 and lignes["Reste à reclasser"].excel == 0
    assert "Écart — Personne A (Livret)" not in lignes   # pas de solde relevé


def test_epargne_estimee_comparee(conn, repris):
    _, foyer = repris
    versements = sum(o["montant"] for o in foyer.operations if o["categorie"] == "Épargne")
    [l] = [l for l in comparaison.comparer(conn) if l.libelle == "Épargne estimée"]
    assert l.bloc == "Indicateurs de l'année" and l.egal and l.excel == 250000 + versements
    conn.execute("DELETE FROM livrets")   # sans livret, Pécule n'estime rien : rouge
    [l] = [l for l in comparaison.comparer(conn) if l.libelle == "Épargne estimée"]
    assert not l.egal and l.pecule is None


# ================================================================== lot 5
def test_blocs_maison_presents(conn, repris):
    lignes = comparaison.comparer(conn)
    par_bloc = {b: [l for l in lignes if l.bloc == b] for b in MAISON}
    assert all(par_bloc.values()) and all(l.egal for b in MAISON for l in par_bloc[b])
    libelles = {(l.bloc, l.libelle): l for l in lignes}
    assert libelles[("Eau", "Factures du tableau")].pecule == 29
    assert libelles[("Électricité", "Factures du tableau")].pecule == 18
    assert libelles[("Eau", "Volume — facture du 05/06/2024")].pecule == 44
    assert libelles[("Eau", "Statut — facture du 05/06/2027")].pecule == "projection"
    assert libelles[("Taxe foncière", "Années du tableau")].pecule == 5
    assert libelles[("Taxe foncière", "Écart — 2023")].pecule == -100
    assert libelles[("Fiscalité locale", "Total — 2025")].pecule == 157300
    assert libelles[("Impôt sur le revenu", "Contrôle du barème — 2021")].pecule == "OK"
    assert libelles[("Impôt sur le revenu", "Années remboursées")].unite == "nombre"


def test_facture_modifiee_rouge(conn, repris):
    conn.execute("UPDATE factures SET total_facture = total_facture + 1 WHERE compteur = 'eau'"
                 " AND date_facture = '2024-06-05'")
    rouges = [(l.bloc, l.libelle, l.ecart) for l in comparaison.comparer(conn) if not l.egal]
    assert ("Eau", "Écart — facture du 05/06/2024", -1) in rouges
    assert {b for b, _, _ in rouges} == {"Eau"}


def test_cellule_vide_non_comparee(conn, repris):
    lignes = [l for l in comparaison.comparer(conn) if l.bloc == "Eau"]
    assert all(l.excel is not None for l in lignes)
    # une facture projetée n'a pas d'écart (pas de total imprimé) : la cellule est vide, rien n'est comparé
    assert not any(l.libelle == "Écart — facture du 05/06/2027" for l in lignes)
    assert any(l.libelle == "Écart — facture du 05/06/2024" for l in lignes)


def test_controle_ecart_normalise(tmp_path):
    import openpyxl
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif(), valeurs_calculees={"Impôt sur le revenu!I40": "écart 3",
                                                        "Impôt sur le revenu!I73": "OK"})
    wb = openpyxl.load_workbook(chemin, data_only=True)
    impot = comparaison.lire_bloc(wb, {b.nom: b for b in comparaison.BLOCS}["Impôt sur le revenu"], ANNEE)
    assert impot["Contrôle du revenu fiscal — 2021"] == "écart"
    assert impot["Contrôle du barème — 2021"] == "OK"
    assert impot["Années du tableau"] == 5


def test_horizon_lu_dans_le_classeur(tmp_path):
    import openpyxl
    chemin = tmp_path / "classeur.xlsx"
    dates = {f"Eau!A{n}": datetime(2030, 1, 1) for n in range(20, 43)}   # 6 factures reçues + 23 lignes datées
    fabriquer(chemin, FoyerFictif(), valeurs_calculees=dates)
    wb = openpyxl.load_workbook(chemin, data_only=True)
    blocs = {b.nom: b for b in comparaison.BLOCS}
    assert blocs["Eau"].parametres(wb) == {"lignes": 29, "comme_le_classeur": True}
    assert blocs["Électricité"].parametres(wb) == {"lignes": 5, "comme_le_classeur": True}
    assert blocs["Taxe foncière"].parametres(wb) == {"jusqu_a": 2026, "comme_le_classeur": True}


def test_comparaison_reexporte_bloc():
    from pecule.reprise import blocs
    from pecule.reprise.comparaison import Bloc, LigneComparaison, Valeur, centimes, lire_cellule
    assert Bloc is blocs.Bloc and LigneComparaison is blocs.LigneComparaison and Valeur is blocs.Valeur
    assert centimes is blocs.centimes and lire_cellule is blocs.lire_cellule
    assert all(b.libelles_du_classeur for b in comparaison.BLOCS if b.nom in MAISON)
