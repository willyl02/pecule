import pytest

from pecule import personnes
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


def test_comparaison_verte_apres_reprise_du_faux_classeur(conn, repris):
    _, foyer = repris
    lignes = comparaison.comparer(conn)   # par défaut : la copie gardée par la reprise
    assert lignes and all(l.egal for l in lignes), [l for l in lignes if not l.egal]
    assert [b for b in dict.fromkeys(l.bloc for l in lignes)] == [
        *LOT1, "Rapprochement", "Projection du mois", "Prévision", "Charges", "Revenus", "Échelonnés"]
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
