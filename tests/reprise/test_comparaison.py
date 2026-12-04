import pytest

from pecule import personnes
from pecule.demo.classeur import fabriquer
from pecule.demo.foyer import FoyerFictif
from pecule.reprise import appliquer, comparaison
from pecule.reprise.classeur import lire

ANNEE = 2026


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _tableau_de_bord(foyer: FoyerFictif, annee: int) -> dict:
    """Ce que le tableau de bord du classeur affiche, calculé à part sur le foyer (docs/reference/tableau-de-bord.md)."""
    def somme(genre, mois=None):
        return sum(o["montant"] for o in foyer.operations if o["type"] == genre and o["budget"]
                   and o["date"].startswith(str(annee)) and (mois is None or int(o["date"][5:7]) == mois))
    revenus, depenses = somme("Revenu"), somme("Dépense")
    valeurs = {"Tableau de bord!C3": annee, "Tableau de bord!C6": revenus / 100, "Tableau de bord!C7": depenses / 100,
               "Tableau de bord!C8": (revenus - depenses) / 100}
    for mois in range(1, 13):
        valeurs[f"Tableau de bord!C{15 + mois}"] = somme("Revenu", mois) / 100
        valeurs[f"Tableau de bord!D{15 + mois}"] = somme("Dépense", mois) / 100
    return valeurs


@pytest.fixture
def repris(conn, qui, tmp_path):
    foyer = FoyerFictif()
    chemin = tmp_path / "classeur.xlsm"
    fabriquer(chemin, foyer, valeurs_calculees=_tableau_de_bord(foyer, ANNEE))
    appliquer.remplacer_tout(conn, qui, lire(chemin))
    return chemin, foyer


def test_comparaison_verte_apres_reprise_du_faux_classeur(conn, repris):
    _, foyer = repris
    lignes = comparaison.comparer(conn)   # par défaut : la copie gardée par la reprise
    assert lignes and all(l.egal for l in lignes), [l for l in lignes if not l.egal]
    assert [b for b in dict.fromkeys(l.bloc for l in lignes)] == ["Journal", "Indicateurs de l'année", "Douze mois"]
    assert sum(l.bloc == "Douze mois" for l in lignes) == 24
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
                      " LIMIT 1").fetchone()
    conn.execute("UPDATE operations SET montant = montant + 1 WHERE id = ?", (op["id"],))
    rouges = [l for l in comparaison.comparer(conn, chemin) if not l.egal]
    assert {(l.bloc, l.libelle) for l in rouges} == {
        ("Journal", "Total des dépenses"), ("Indicateurs de l'année", "Dépenses 2026"),
        ("Indicateurs de l'année", "Solde 2026"), ("Douze mois", "Mars — dépenses")}
    assert sorted(l.ecart for l in rouges) == [-1, 1, 1, 1]   # écart = Pécule − classeur, en centimes


def test_bloc_ajoutable(conn, repris, monkeypatch):
    bloc = comparaison.Bloc("Essai", lambda wb: {"Un": 1, "Texte": "a"}, lambda c, annee: {"Un": 2, "Texte": "a"})
    monkeypatch.setattr(comparaison, "BLOCS", [*comparaison.BLOCS, bloc])
    essai = [(l.libelle, l.excel, l.pecule, l.egal, l.ecart) for l in comparaison.comparer(conn) if l.bloc == "Essai"]
    assert essai == [("Un", 1, 2, False, 1), ("Texte", "a", "a", True, None)]


def test_sans_reprise_rien_a_comparer(conn):
    with pytest.raises(ValueError, match="reprise"):
        comparaison.comparer(conn)
