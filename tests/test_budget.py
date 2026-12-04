"""Budget : blocs forcés, flux par catégorie, synthèse et schéma de flux (docs/reference/budget-flux.md).
Données inventées."""
import pytest

from pecule import budget, personnes, referentiels


def _cat(conn, nom, genre="Dépense", nature=None):
    return referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=nature,
                                              budget_variable=True)


def _op(conn, jour, categorie, montant, genre="Dépense", budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, 'X', ?, 'Compte', ?)", (jour, genre, categorie, montant, budget))


@pytest.fixture
def foyer(conn):
    """L'exemple du document : revenus 30 000 €, dépenses 31 000 € ; Logement 9 000 € pour 8 400 € de récurrent."""
    for nom, genre, nature in (("Salaires", "Revenu", None), ("Logement", "Dépense", "Besoin"),
                               ("Courses", "Dépense", "Besoin"), ("Épargne", "Dépense", "Épargne"),
                               ("Vacances", "Dépense", "Envie")):
        _cat(conn, nom, genre, nature)
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    conn.execute("INSERT INTO charges (libelle, categorie, montant, periodicite) VALUES ('Loyer', 'Logement', 70000,"
                 " 'Mensuel')")
    _op(conn, "2026-01-27", "Salaires", 3000000, "Revenu")
    _op(conn, "2026-02-05", "Logement", 900000)
    _op(conn, "2026-03-05", "Courses", 2000000)
    _op(conn, "2026-04-05", "Épargne", 200000)
    _op(conn, "2026-04-06", "Courses", 50000, budget=0)   # hors budget : ignoré
    return conn


def _ligne(f, nom):
    return next(c for c in f["categories"] if c["categorie"] == nom)


def test_flux_exemple_du_document(foyer):
    f = budget.flux(foyer, 2026)
    s = f["synthese"]
    assert (s["revenus"], s["depenses"], s["solde"]) == (3000000, 3100000, -100000)
    assert (s["tresorerie_mobilisee"], s["non_affecte"], s["entrees"]) == (100000, 0, 3100000)
    logement = _ligne(f, "Logement")
    assert (logement["depense"], logement["recurrent"], logement["bloc"], logement["bloc_force"]) == (
        900000, 840000, "mixte", None)
    assert (logement["incompressible"], logement["pilotable"], logement["epargne"], logement["total"]) == (
        840000, 60000, 0, 900000)
    assert (s["incompressible"], s["pilotable"], s["epargne"]) == (840000, 2060000, 200000)
    assert (s["hors_liste_depense"], s["hors_liste_revenu"]) == (0, 0)
    assert s["parts"]["incompressible"] == pytest.approx(840000 / 3100000)
    assert _ligne(f, "Salaires")["revenu"] == 3000000


def test_bloc_force_l_emporte(foyer):
    budget.regler_bloc(foyer, None, "Courses", "incompressible")
    f = budget.flux(foyer, 2026)
    assert _ligne(f, "Courses")["bloc_force"] == "incompressible"
    assert f["synthese"]["incompressible"] == 2840000 and f["synthese"]["pilotable"] == 60000


def test_nature_epargne_va_en_epargne(foyer):
    epargne = _ligne(budget.flux(foyer, 2026), "Épargne")
    assert (epargne["bloc"], epargne["bloc_force"], epargne["epargne"], epargne["pilotable"]) == (
        "epargne", None, 200000, 0)


def test_mixte_depense_sous_le_recurrent(foyer):
    foyer.execute("UPDATE operations SET montant = 50000 WHERE categorie = 'Logement'")
    logement = _ligne(budget.flux(foyer, 2026), "Logement")
    assert (logement["incompressible"], logement["pilotable"]) == (50000, 0)


def test_hors_liste_range_en_pilotable(foyer):
    _op(foyer, "2026-05-01", "Disparue", 10000)
    _op(foyer, "2026-05-02", "Disparue", 4000, "Revenu")
    s = budget.flux(foyer, 2026)["synthese"]
    assert (s["hors_liste_depense"], s["hors_liste_revenu"]) == (10000, 4000)
    assert s["pilotable"] == 2070000
    # avec la liste de catégories du classeur, ce qui n'y est pas passe en hors liste
    f = budget.flux(foyer, 2026, categories=["Salaires", "Logement"])
    assert [c["categorie"] for c in f["categories"]] == ["Salaires", "Logement"]
    assert f["synthese"]["hors_liste_depense"] == 2210000


def _equilibre(f):
    liens, ids = f["sankey"]["liens"], [n["id"] for n in f["sankey"]["noeuds"]]
    assert len(ids) == len(set(ids))
    assert all(l["valeur"] > 0 for l in liens)
    assert {l["source"] for l in liens} | {l["cible"] for l in liens} <= set(ids)
    for noeud in ("entrees", "bloc:incompressible", "bloc:pilotable", "bloc:epargne"):
        entrant = sum(l["valeur"] for l in liens if l["cible"] == noeud)
        sortant = sum(l["valeur"] for l in liens if l["source"] == noeud)
        assert entrant == sortant, noeud
    return liens


@pytest.mark.parametrize("cas", ["deficit", "excedent"])
def test_sankey_equilibre(foyer, cas):
    if cas == "excedent":
        _op(foyer, "2026-06-27", "Salaires", 500000, "Revenu")
    _op(foyer, "2026-05-01", "Disparue", 10000)
    _op(foyer, "2026-05-02", "Disparue", 4000, "Revenu")
    liens = _equilibre(budget.flux(foyer, 2026))
    sources = {l["source"] for l in liens}
    assert ("src:tresorerie" in sources) is (cas == "deficit")
    assert any(l["cible"] == "bloc:non_affecte" for l in liens) is (cas == "excedent")
    assert {"src:hors_liste", "bloc:pilotable"} <= sources and any(l["cible"] == "cat:hors_liste" for l in liens)
    # « Épargne » est à la fois un bloc et une catégorie : deux nœuds distincts
    assert {"bloc:epargne", "cat:Épargne"} <= {l["cible"] for l in liens}


def test_regler_bloc_puis_automatique(foyer):
    qui = personnes.enregistrer(foyer, id=None, nom="Personne A", logins=[], ce_pc=True)
    budget.regler_bloc(foyer, qui, "Courses", "pilotable")
    assert [tuple(r) for r in foyer.execute("SELECT bloc, modifie_par FROM budget_blocs")] == [("pilotable", qui)]
    budget.regler_bloc(foyer, qui, "Courses", None)
    assert foyer.execute("SELECT count(*) FROM budget_blocs").fetchone()[0] == 0
    assert foyer.execute("SELECT count(*) FROM actions WHERE quoi = 'bloc du budget'").fetchone()[0] == 2
    with pytest.raises(ValueError):
        budget.regler_bloc(foyer, qui, "Courses", "variable")
    with pytest.raises(ValueError):
        budget.regler_bloc(foyer, qui, "Inconnue", "pilotable")


def test_bloc_suit_le_renommage_et_la_suppression(foyer):
    budget.regler_bloc(foyer, None, "Courses", "pilotable")
    budget.regler_bloc(foyer, None, "Vacances", "incompressible")
    courses = foyer.execute("SELECT id FROM categories WHERE nom = 'Courses'").fetchone()[0]
    referentiels.enregistrer_categorie(foyer, None, id=courses, nom="Alimentation", type="Dépense", nature="Besoin",
                                       budget_variable=True)
    vacances = foyer.execute("SELECT id FROM categories WHERE nom = 'Vacances'").fetchone()[0]
    referentiels.supprimer_categorie(foyer, None, vacances)
    assert [tuple(r) for r in foyer.execute("SELECT categorie, bloc FROM budget_blocs")] == [
        ("Alimentation", "pilotable")]


def test_flux_annee_vide(foyer):
    f = budget.flux(foyer, 2031)
    assert f["synthese"]["entrees"] == 0 and f["sankey"]["liens"] == []
    assert all(v is None for v in f["synthese"]["parts"].values())
