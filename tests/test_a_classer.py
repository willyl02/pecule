"""Classer une opération à la fois : les propositions, la règle retenue, le retour en arrière."""
import pytest

from pecule import a_classer, classement, personnes, referentiels
from test_a_venir import COMPTE, qui  # noqa: F401


def _op(conn, jour, libelle, montant, *, categorie, sous_categorie="", type_="Dépense"):
    return conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (jour, type_, categorie, sous_categorie, libelle, montant, COMPTE)).lastrowid


@pytest.fixture
def rangement(conn, qui):
    for nom, sous in (("Courses", ["Boulangerie", "Supermarché"]), ("Loisirs", ["Sorties"])):
        cat = conn.execute("SELECT id FROM categories WHERE nom = ?", (nom,)).fetchone()
        cat = cat[0] if cat else referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type="Dépense",
                                                                    nature=None, budget_variable=False)
        for s in sous:
            referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=s)
    for jour in ("03", "10"):
        _op(conn, f"2026-11-{jour}", f"CB FOURNIL EXEMPLE 11{jour}", 450, categorie="Courses", sous_categorie="Boulangerie")
    _op(conn, "2026-11-12", "FOURNIL DU LAC EXEMPLE", 900, categorie="Loisirs", sous_categorie="Sorties")
    _op(conn, "2026-11-20", "MARCHE EXEMPLE", 3210, categorie="Courses", sous_categorie="Supermarché")
    return qui


def _poser(conn, jour, libelle, montant):
    return _op(conn, jour, libelle, montant, categorie="À classer", sous_categorie="À classer")


def test_les_mots_qui_disent_qui_c_est():
    assert a_classer.cle("PRLV SEPA Café du Lac 12/03 REF99812") == ("CAFE", "LAC")
    assert a_classer.mot_cle("CB FOURNIL EXEMPLE 1203 PARIS") == "FOURNIL EXEMPLE"
    assert a_classer.mot_cle("CB 1203") == "CB 1203"


def test_les_propositions_et_leurs_raisons(conn, rangement):
    i = _poser(conn, "2026-12-01", "CB FOURNIL EXEMPLE 1201", 500)
    d = a_classer.lister(conn)
    assert d["total"] == a_classer.nombre(conn) == 1 and d["lignes"][0]["id"] == i
    p = d["lignes"][0]["propositions"]
    assert [(x["categorie"], x["sous_categorie"]) for x in p] == [("Courses", "Boulangerie"), ("Loisirs", "Sorties"),
                                                                  ("Courses", "Supermarché")]
    assert p[0]["raison"] == "Même libellé, 2 fois déjà" and p[1]["raison"] == "Commence aussi par « Fournil »"
    assert p[2]["raison"] == "Souvent utilisée"
    _poser(conn, "2026-12-02", "INCONNU EXEMPLE", 3210)
    assert a_classer.lister(conn)["lignes"][0]["propositions"][0]["raison"] == "Même montant que « MARCHE EXEMPLE »"


def test_un_foyer_neuf_n_a_pas_de_proposition(conn, qui):
    _poser(conn, "2026-12-01", "CB FOURNIL EXEMPLE", 500)
    assert a_classer.lister(conn)["lignes"][0]["propositions"] == []


def test_classer_puis_revenir_en_arriere(conn, rangement):
    a, b = (_poser(conn, f"2026-12-0{n}", f"CB ATELIER EXEMPLE 120{n}", 1000 * n) for n in (1, 2))
    _poser(conn, "2026-12-03", "AUTRE EXEMPLE", 700)
    assert a_classer.lister(conn)["lignes"][-1]["semblables"] == 1
    r = a_classer.classer(conn, rangement, a, "Loisirs", "Sorties", retenir=True)
    assert sorted(r["ids"]) == [a, b] and r["restent"] == 1
    assert classement.charger_classeur(conn).par_regle("CB ATELIER EXEMPLE 0101") == ("Loisirs", "Sorties")
    assert a_classer.annuler(conn, rangement, r["ids"], r["regle_id"]) == {"restent": 3}
    assert classement.charger_classeur(conn).par_regle("CB ATELIER EXEMPLE 0101") is None
    assert not any(x[0] for x in conn.execute("SELECT classee_main FROM operations WHERE id IN (?, ?)", (a, b)))


def test_sans_retenir_les_autres_ne_bougent_pas(conn, rangement):
    a = _poser(conn, "2026-12-01", "CB ATELIER EXEMPLE", 1000)
    _poser(conn, "2026-12-02", "CB ATELIER EXEMPLE", 1000)
    r = a_classer.classer(conn, rangement, a, "Loisirs")
    assert r == {"ids": [a], "regle_id": None, "restent": 1}
    with pytest.raises(ValueError, match="Choisis une catégorie"):
        a_classer.classer(conn, rangement, a, "À classer")


def test_le_salaire_pour_lire_une_depense_en_temps_de_travail():
    assert personnes.temps_travail('{"salaire": 200000, "heures": 35}') == '{"salaire":200000,"heures":35}'
    for mauvais in ('{"salaire": 0, "heures": 35}', '{"salaire": 200000, "heures": 200}', "[]", "rien"):
        with pytest.raises(ValueError):
            personnes.temps_travail(mauvais)
