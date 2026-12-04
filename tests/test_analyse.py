"""Analyse croisée : catégories × mois, classement des sous-catégories, détail d'une catégorie
(docs/reference/analyse.md § 1). Données inventées."""
import pytest

from pecule import analyse, referentiels


@pytest.fixture
def ref(conn):
    """Salaires (revenu) ; Logement (Loyer, Assurance) ; Courses ; Transport (Assurance)."""
    def cat(nom, genre, sous=()):
        i = referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=None,
                                               budget_variable=True)
        for s in sous:
            referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=i, nom=s)
    cat("Salaires", "Revenu")
    cat("Logement", "Dépense", ["Loyer", "Assurance"])
    cat("Courses", "Dépense")
    cat("Transport", "Dépense", ["Assurance"])
    return conn


def _op(conn, jour, genre, categorie, montant, sous="", budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, ?, 'X', ?, 'Compte', ?)", (jour, genre, categorie, sous, montant, budget))


@pytest.fixture
def exemple(ref):
    _op(ref, "2026-01-05", "Dépense", "Logement", 80000, "Loyer")
    _op(ref, "2026-02-05", "Dépense", "Logement", 80000, "Loyer")
    _op(ref, "2026-01-20", "Dépense", "Courses", 30000)
    _op(ref, "2026-01-27", "Revenu", "Salaires", 200000)
    _op(ref, "2026-03-03", "Dépense", "Courses", 5000, budget=0)   # hors budget : ignoré
    _op(ref, "2025-12-31", "Dépense", "Courses", 7000)             # autre année
    return ref


def test_croise_exemple(exemple):
    c = analyse.croise(exemple, 2026, "Dépense")
    assert [l["categorie"] for l in c["lignes"]] == ["Salaires", "Logement", "Courses", "Transport"]
    logement = c["lignes"][1]
    assert logement["mois"] == [80000, 80000] + [0] * 10
    assert (logement["total"], logement["moyenne"]) == (160000, 13333)
    assert logement["part"] == pytest.approx(160000 / 190000)
    assert c["lignes"][2]["total"] == 30000 and c["lignes"][0]["total"] == 0
    assert (c["total"], c["moyenne"], c["hors_liste"]) == (190000, 15833, 0)
    assert c["mois_totaux"] == [110000, 80000] + [0] * 10


def test_croise_tous_additionne(exemple):
    assert analyse.croise(exemple, 2026, "Tous")["total"] == 390000
    assert analyse.croise(exemple, 2026, "Revenu")["total"] == 200000


def test_croise_hors_liste_hors_totaux(exemple):
    c = analyse.croise(exemple, 2026, "Dépense", categories=["Logement"])
    assert [l["categorie"] for l in c["lignes"]] == ["Logement"]
    assert (c["total"], c["hors_liste"]) == (160000, 30000)
    assert c["mois_totaux"][0] == 80000 and c["lignes"][0]["part"] == 1


def test_sous_categories_homonymes_separees(ref):
    _op(ref, "2026-04-01", "Dépense", "Logement", 10000, "Assurance")
    _op(ref, "2026-04-02", "Dépense", "Transport", 5000, "Assurance")
    s = analyse.sous_categories(ref, 2026, "Dépense")
    assert [(l["categorie"], l["sous_categorie"], l["montant"]) for l in s["lignes"]] == [
        ("Logement", "Assurance", 10000), ("Transport", "Assurance", 5000)]
    assert s["lignes"][0]["part"] == pytest.approx(10000 / 15000) and s["lignes"][0]["moyenne"] == 833
    # le classeur additionne par nom : les deux lignes valent la somme
    s = analyse.sous_categories(ref, 2026, "Dépense", par_nom=True)
    assert [l["montant"] for l in s["lignes"]] == [15000, 15000]


def test_sous_categories_egalite_le_plus_bas_d_abord(exemple):
    _op(exemple, "2026-05-01", "Dépense", "Logement", 160000, "Assurance")
    s = analyse.sous_categories(exemple, 2026, "Dépense")
    # Loyer et Assurance à 1 600 € : Assurance, plus bas dans le référentiel, d'abord ; Courses n'a pas de sous-catégorie
    assert [l["sous_categorie"] for l in s["lignes"]] == ["Assurance", "Loyer"]
    assert s["lignes"][0]["rang_referentiel"] > s["lignes"][1]["rang_referentiel"]
    assert s["sans_sous_categorie"] == 30000


def test_detail_categorie_sans_sous_categorie(exemple):
    _op(exemple, "2026-03-10", "Dépense", "Logement", 2000)
    _op(exemple, "2026-03-11", "Dépense", "Logement", 1000, "Travaux")   # hors référentiel
    d = analyse.detail_categorie(exemple, 2026, "Dépense", "Logement")
    assert [l["sous_categorie"] for l in d["lignes"]] == ["Loyer", "Assurance", "Travaux", "Sans sous-catégorie"]
    assert [l["total"] for l in d["lignes"]] == [160000, 0, 1000, 2000]
    assert d["total"] == 163000 and d["mois_totaux"][2] == 3000
    assert d["lignes"][0]["part"] == pytest.approx(160000 / 163000) and d["lignes"][0]["moyenne"] == 13333


def test_annee_vide_sans_division_par_zero(exemple):
    c = analyse.croise(exemple, 2030, "Dépense")
    assert c["total"] == 0 and all(l["part"] is None for l in c["lignes"])
    assert analyse.sous_categories(exemple, 2030, "Dépense")["lignes"] == []
    d = analyse.detail_categorie(exemple, 2030, "Dépense", "Logement")
    assert d["total"] == 0 and all(l["part"] is None for l in d["lignes"])


def test_type_inconnu_refuse(exemple):
    with pytest.raises(ValueError):
        analyse.croise(exemple, 2026, "Virement")
