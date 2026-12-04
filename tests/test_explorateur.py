"""Explorateur : une sélection (année, période, type, catégorie, sous-catégorie, compte, hors budget) et son résultat
(docs/reference/analyse.md § 3). Données inventées."""
import pytest

from pecule import explorateur
from pecule.explorateur import Selection


def _op(conn, jour, categorie, montant, *, sous="", genre="Dépense", compte="Compte", budget=1):
    return conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                        " VALUES (?, ?, ?, ?, 'Achat Exemple', ?, ?, ?)",
                        (jour, genre, categorie, sous, montant, compte, budget)).lastrowid


@pytest.fixture
def journal(conn):
    _op(conn, "2026-01-05", "Courses", 5000, sous="Marché")
    _op(conn, "2026-01-18", "Courses", 3000)
    _op(conn, "2026-02-02", "Courses", 2000, compte="Carte")
    _op(conn, "2026-04-02", "Courses", 1000)                 # hors de la période
    _op(conn, "2026-01-20", "Courses", 4000, budget=0)       # hors budget
    _op(conn, "2026-03-01", "Sorties", 9000)
    _op(conn, "2026-01-27", "Salaires", 200000, genre="Revenu")
    _op(conn, "2025-01-10", "Courses", 8000)                 # année précédente
    return conn


def test_explorer_exemple(journal):
    r = explorateur.explorer(journal, Selection(2026, "1er trimestre", "Dépense", categorie="Courses"))
    assert (r["total"], r["nombre"], r["moyenne"], r["plus_grosse"]) == (10000, 3, 3333, 5000)
    assert (r["mois_couverts"], r["moyenne_par_mois"]) == (3, 3333)
    assert r["part_annee"] == pytest.approx(10000 / 20000)   # dépenses de l'année en vision budget
    assert r["par_mois"][0] == {"mois": 1, "montant": 8000, "nombre": 2, "moyenne": 4000, "part": pytest.approx(0.8)}
    assert r["par_mois"][2] == {"mois": 3, "montant": 0, "nombre": 0, "moyenne": None, "part": 0}
    assert r["par_mois"][3] is None and len(r["par_mois"]) == 12
    assert [o["montant"] for o in r["plus_grosses"]] == [5000, 3000, 2000]
    assert set(r["plus_grosses"][0]) >= {"id", "date", "libelle", "categorie", "sous_categorie", "compte", "type",
                                         "montant"}


def test_explorer_evolution(journal):
    r = explorateur.explorer(journal, Selection(2026, "Janvier", "Dépense", categorie="Courses"))
    assert (r["total"], r["annee_precedente"], r["evolution"]) == (8000, 8000, pytest.approx(0))
    r = explorateur.explorer(journal, Selection(2026, "1er trimestre", "Dépense", categorie="Courses"))
    assert r["evolution"] == pytest.approx(0.25)


def test_explorer_annee_precedente_nulle(journal):
    r = explorateur.explorer(journal, Selection(2026, categorie="Sorties"))
    assert (r["annee_precedente"], r["evolution"]) == (0, None)


def test_explorer_hors_budget(journal):
    s = Selection(2026, "1er trimestre", "Dépense", categorie="Courses", hors_budget=True)
    r = explorateur.explorer(journal, s)
    assert (r["total"], r["nombre"]) == (14000, 4)
    assert r["part_annee"] == pytest.approx(14000 / 24000)


def test_explorer_toutes_garde_les_champs_vides(journal):
    _op(journal, "2026-01-30", "", 700)
    r = explorateur.explorer(journal, Selection(2026, "Janvier", "Dépense"))
    assert r["total"] == 8700   # « toutes » = aucun filtre : la ligne sans catégorie compte
    r = explorateur.explorer(journal, Selection(2026, "Janvier", "Dépense", categorie="Courses", sous_categorie="Marché"))
    assert (r["total"], r["nombre"]) == (5000, 1)
    r = explorateur.explorer(journal, Selection(2026, "1er semestre", "Tous", compte="Carte"))
    assert r["total"] == 2000 and r["mois_couverts"] == 6


def test_plus_grosses_egalite_la_derniere_d_abord(conn):
    premiere = _op(conn, "2026-05-01", "Courses", 5000)
    seconde = _op(conn, "2026-05-02", "Courses", 5000)
    r = explorateur.explorer(conn, Selection(2026))
    assert [o["id"] for o in r["plus_grosses"]] == [seconde, premiere]


def test_quinze_plus_grosses_au_plus(conn):
    for i in range(20):
        _op(conn, "2026-06-01", "Courses", 100 + i)
    r = explorateur.explorer(conn, Selection(2026))
    assert len(r["plus_grosses"]) == 15 and r["plus_grosses"][0]["montant"] == 119 and r["nombre"] == 20


def test_explorer_selection_vide(journal):
    r = explorateur.explorer(journal, Selection(2026, categorie="Inconnue"))
    assert (r["total"], r["nombre"], r["moyenne"], r["plus_grosse"], r["plus_grosses"]) == (0, 0, None, None, [])
    assert r["moyenne_par_mois"] == 0 and r["evolution"] is None
    r = explorateur.explorer(journal, Selection(2031))
    assert r["part_annee"] is None and all(m["part"] is None for m in r["par_mois"])


def test_periode_inconnue_refusee(journal):
    with pytest.raises(ValueError):
        explorateur.explorer(journal, Selection(2026, "5e trimestre"))
    with pytest.raises(ValueError):
        explorateur.explorer(journal, Selection(2026, type="Virement"))
    assert list(explorateur.PERIODES)[:7] == ["Année entière", "1er trimestre", "2e trimestre", "3e trimestre",
                                              "4e trimestre", "1er semestre", "2e semestre"]
    assert explorateur.PERIODES["Décembre"] == (12, 12) and len(explorateur.PERIODES) == 19
