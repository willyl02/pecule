"""Les compteurs d'eau et d'électricité : réglages, saisie des factures, chaîne des index, projections, synthèses
(docs/reference/compteurs.md). Données inventées."""
import pytest

from pecule import classement, compteurs, referentiels
from pecule.referentiels import EnUsage


@pytest.fixture
def base(conn):
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Logement", type="Dépense", nature="Besoin",
                                             budget_variable=False)
    for nom in ("Eau", "Électricité"):
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    return conn


EAU_1 = {"date_facture": "2025-09-15", "debut": "2025-03-01", "fin": "2025-08-31", "index_depart": 1200, "index_fin": 1260,
             "montants": {"eau": 12000, "assainissement": 9000, "organismes": 2500}, "total_facture": 23500,
             "mensualite": 4000}


def _eau(conn, id=None, **champs):
    return compteurs.enregistrer_facture(conn, None, "eau", id=id, **{**EAU_1, **champs})


def _actions(conn):
    return [r[0] for r in conn.execute("SELECT quoi FROM actions ORDER BY id")]


# ------------------------------------------------------------------ tâche 1 : réglages et saisie
def test_deux_compteurs_crees_par_la_migration(base):
    assert [r[0] for r in base.execute("SELECT id FROM compteurs ORDER BY id")] == ["eau", "electricite"]
    eau = compteurs.lire_compteur(base, "eau")
    assert (eau["derive_prix"], eau["derive_volume"], eau["categorie"]) == (0, 0, None)
    assert eau["reglage"].factures_par_an == 2 and compteurs.REGLAGES["electricite"].cadrans == 2
    assert list(compteurs.REGLAGES["eau"].blocs) == ["eau", "assainissement", "organismes", "regularisation"]
    assert list(compteurs.REGLAGES["electricite"].blocs) == ["abonnement", "consommation", "services", "taxes", "tva"]


def test_enregistrer_facture_eau(base):
    id = _eau(base)
    [f] = compteurs.lister_factures(base, "eau")
    assert f["id"] == id and f["index_fin"] == 1260 and f["eau"] == 12000 and f["regularisation"] is None
    assert f["total_facture"] == 23500 and f["exceptionnelle"] == 0
    assert _actions(base)[-1] == "facture d'eau"
    assert base.execute("SELECT detail FROM actions ORDER BY id DESC").fetchone()[0] == "du 15/09/2025"


def test_modifier_facture(base):
    id = _eau(base)
    assert _eau(base, id=id, total_facture=23400) == id
    [f] = compteurs.lister_factures(base, "eau")
    assert f["total_facture"] == 23400


def test_aucun_montant_refuse(base):
    with pytest.raises(ValueError, match="au moins un montant"):
        _eau(base, montants={"eau": None})


def test_fin_en_double_refusee(base):
    _eau(base)
    with pytest.raises(ValueError, match="finit déjà le 31/08/2025"):
        _eau(base, date_facture="2025-10-01")


def test_fin_avant_debut_refusee(base):
    with pytest.raises(ValueError, match="doit suivre son début"):
        _eau(base, fin="2025-02-28")
    elec = {"date_facture": "2025-01-10", "debut": "2024-01-01", "fin": "2024-12-31", "index_depart": 10000, "index_fin": 13500,
                "montants": {"consommation": 80000}}
    compteurs.enregistrer_facture(base, None, "electricite", id=None, **elec)
    with pytest.raises(ValueError, match="doit suivre son début"):   # début = fin de la précédente + 1 jour
        compteurs.enregistrer_facture(base, None, "electricite", id=None, **{**elec, "debut": None,
                                      "index_depart": None, "fin": "2025-01-01", "index_fin": 13600})


def test_index_qui_recule_refuse(base):
    _eau(base)
    seconde = {"date_facture": "2026-03-15", "debut": None, "index_depart": None, "fin": "2026-02-28", "index_fin": 1250}
    with pytest.raises(ValueError, match="plus petit que l'index de début"):
        _eau(base, **seconde)
    _eau(base, **{**seconde, "index_depart": 0})   # nouveau compteur
    assert len(compteurs.lister_factures(base, "eau")) == 2


def test_modifier_qui_casse_la_suivante_refuse(base):
    id = _eau(base)
    _eau(base, date_facture="2026-03-15", debut=None, index_depart=None, fin="2026-02-28", index_fin=1300)
    with pytest.raises(ValueError, match="partirait d'un index plus grand"):
        _eau(base, id=id, index_fin=1310)


def test_cadran_2_refuse_pour_l_eau(base):
    with pytest.raises(ValueError, match="cadran"):
        _eau(base, index_fin_2=10)


def test_bloc_inconnu_refuse(base):
    with pytest.raises(ValueError, match="tva"):
        _eau(base, montants={"eau": 100, "tva": 20})


def test_compteur_inconnu_refuse(base):
    with pytest.raises(ValueError, match="Compteur inconnu"):
        compteurs.enregistrer_facture(base, None, "gaz", id=None, **EAU_1)


def test_supprimer_facture(base):
    id = _eau(base)
    compteurs.supprimer_facture(base, None, "eau", id)
    assert compteurs.lister_factures(base, "eau") == [] and _actions(base)[-1] == "facture d'eau supprimée"


def test_regler_compteur(base):
    compteurs.regler(base, None, "electricite", derive_prix=0.03, derive_volume=0.02, mensualite=8000,
                     categorie="Logement", sous_categorie="Électricité")
    e = compteurs.lire_compteur(base, "electricite")
    assert (e["derive_prix"], e["derive_volume"], e["mensualite"]) == (0.03, 0.02, 8000)
    assert (e["categorie"], e["sous_categorie"]) == ("Logement", "Électricité")
    assert _actions(base)[-1] == "réglages du compteur"
    with pytest.raises(ValueError, match="n'existe pas"):
        compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                         sous_categorie="Gaz")
    compteurs.regler(base, None, "electricite", derive_prix=0, derive_volume=0, mensualite=None, categorie=None,
                     sous_categorie=None)
    assert compteurs.lire_compteur(base, "electricite")["categorie"] is None


def test_renommer_suit_le_compteur(base):
    compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                     sous_categorie="Eau")
    sc = base.execute("SELECT id, categorie_id FROM sous_categories WHERE nom = 'Eau'").fetchone()
    referentiels.enregistrer_sous_categorie(base, None, id=sc[0], categorie_id=sc[1], nom="Eau potable")
    classement.renommer_categorie_partout(base, "Logement", "Maison")
    e = compteurs.lire_compteur(base, "eau")
    assert (e["categorie"], e["sous_categorie"]) == ("Maison", "Eau potable")


def test_supprimer_sous_categorie_d_un_compteur_refusee(base):
    compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                     sous_categorie="Eau")
    sc = base.execute("SELECT id FROM sous_categories WHERE nom = 'Eau'").fetchone()[0]
    with pytest.raises(EnUsage, match="compteur"):
        referentiels.supprimer_sous_categorie(base, None, sc)
