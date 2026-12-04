import pytest

from pecule import actions, classement as K, personnes, referentiels as R
from pecule.classement import A_CLASSER, Classeur


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, libelle, categorie="À classer", sous_categorie="À classer", montant=1000, main=0):
    return conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, classee_main)"
                        " VALUES ('2026-02-03', 'Dépense', ?, ?, ?, ?, ?)",
                        (categorie, sous_categorie, libelle, montant, main)).lastrowid


def _classement(conn, id):
    return tuple(conn.execute("SELECT categorie, sous_categorie FROM operations WHERE id = ?", (id,)).fetchone())


def test_regle_la_plus_longue_gagne():
    c = Classeur([("ABONNEMENT", "Télécom", "Internet"), ("ABONNEMENT MOBILE", "Télécom", "Mobile")], [])
    assert c.classer("PRLV ABONNEMENT MOBILE 12") == ("Télécom", "Mobile")
    assert c.classer("prlv abonnement box") == ("Télécom", "Internet")


def test_a_longueur_egale_ordre_alphabetique():
    c = Classeur([("BETA", "B", "b"), ("ALFA", "A", "a")], [])
    assert c.classer("ALFA BETA") == ("A", "a")


def test_sous_chaine_comme_le_classeur():
    c = Classeur([(" gaz ", "Logement", "Énergie")], [])
    assert c.par_regle("LA GAZETTE DU COIN") == ("Logement", "Énergie")
    assert c.par_regle("RIEN") is None


def test_expliquer_dit_ce_qui_a_decide():
    c = Classeur([("CINE", "Sorties", "Cinéma")], [("LOISIRS", "", "Loisirs", "Autres")])
    assert c.expliquer("CINE DU PORT") == {"categorie": "Sorties", "sous_categorie": "Cinéma", "par": "règle",
                                            "mot_cle": "CINE"}
    assert c.expliquer("X", "Loisirs") == {"categorie": "Loisirs", "sous_categorie": "Autres",
                                           "par": "correspondance", "mot_cle": None}


def test_correspondance_exacte_puis_categorie_seule():
    c = Classeur([], [("LOISIRS", "CINEMA", "Loisirs", "Cinéma"), ("LOISIRS", "", "Loisirs", "Autres")])
    assert c.classer("X", "Loisirs", "Cinema") == ("Loisirs", "Cinéma")
    assert c.classer("X", "loisirs", "Musée") == ("Loisirs", "Autres")
    assert c.classer("X", " Loisirs ", "") == ("Loisirs", "Autres")


def test_regle_avant_correspondance():
    c = Classeur([("CINE", "Sorties", "Cinéma")], [("LOISIRS", "", "Loisirs", "Autres")])
    assert c.classer("CINE DU PORT", "Loisirs", "") == ("Sorties", "Cinéma")


def test_a_classer_par_defaut():
    assert Classeur([], []).classer("RIEN") == A_CLASSER


@pytest.mark.parametrize("cat, sc, attendu", [
    ("", "", True), ("À classer", "À classer", True), ("A CLASSER", "x", True), ("Divers", "Non catégorisé", True),
    ("divers", "non-categorise", True), ("Divers", "Cadeaux", False), ("Courses", "À classer", False)])
def test_ligne_non_classee(cat, sc, attendu):
    assert K.non_classee(cat, sc) is attendu


def test_regles_et_correspondances_en_base(conn, qui):
    r = K.enregistrer_regle(conn, qui, id=None, mot_cle=" marche exemple ", categorie="Courses", sous_categorie="Épicerie")
    K.enregistrer_regle(conn, qui, id=None, mot_cle="MARCHE EXEMPLE ESSENCE", categorie="Transport", sous_categorie="Carburant")
    with pytest.raises(ValueError, match="existe déjà"):
        K.enregistrer_regle(conn, qui, id=None, mot_cle="Marche Exemple", categorie="X", sous_categorie="")
    assert [x["mot_cle"] for x in K.lister_regles(conn)] == ["MARCHE EXEMPLE ESSENCE", "MARCHE EXEMPLE"]
    K.enregistrer_correspondance(conn, qui, id=None, cat_banque="Santé", sc_banque="", categorie="Santé",
                                 sous_categorie="Divers")
    with pytest.raises(ValueError, match="existe déjà"):
        K.enregistrer_correspondance(conn, qui, id=None, cat_banque="SANTÉ", sc_banque=" ", categorie="X",
                                     sous_categorie="")
    classeur = K.charger_classeur(conn)
    assert classeur.classer("MARCHE EXEMPLE ESSENCE 0412") == ("Transport", "Carburant")
    assert classeur.classer("PHARMACIE", "Santé", "Pharmacie") == ("Santé", "Divers")
    K.supprimer_regle(conn, qui, r)
    assert [x["mot_cle"] for x in K.lister_regles(conn)] == ["MARCHE EXEMPLE ESSENCE"]


def test_regle_hors_liste_signalee(conn, qui):
    R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    K.enregistrer_regle(conn, qui, id=None, mot_cle="A", categorie="Courses", sous_categorie="Inconnue")
    K.enregistrer_regle(conn, qui, id=None, mot_cle="B", categorie="Courses", sous_categorie="")
    hors = {x["mot_cle"]: x["hors_liste"] for x in K.lister_regles(conn)}
    assert hors == {"A": True, "B": False}


def test_rejouer_ne_touche_pas_les_lignes_classees_a_la_main(conn, qui):
    K.enregistrer_regle(conn, qui, id=None, mot_cle="BOULANGERIE", categorie="Courses", sous_categorie="Pain")
    main = _op(conn, "CB BOULANGERIE DU COIN", "Sorties", "Café", main=1)
    autre = _op(conn, "CB BOULANGERIE DU PORT", "Sorties", "Café")
    assert K.rejouer_regles(conn, qui, portee="toutes_sauf_main") == 1
    assert _classement(conn, main) == ("Sorties", "Café")
    assert _classement(conn, autre) == ("Courses", "Pain")


def test_rejouer_a_classer_seulement(conn, qui):
    K.enregistrer_regle(conn, qui, id=None, mot_cle="BOULANGERIE", categorie="Courses", sous_categorie="Pain")
    a = _op(conn, "CB BOULANGERIE 1")
    b = _op(conn, "CB BOULANGERIE 2", "Divers", "Non catégorisé")
    c = _op(conn, "CB BOULANGERIE 3", "Sorties", "Café")
    d = _op(conn, "SANS REGLE")
    deja = _op(conn, "CB BOULANGERIE 4", "Courses", "Pain")
    assert K.rejouer_regles(conn, qui, portee="a_classer") == 2
    assert [_classement(conn, x) for x in (a, b, c, d, deja)] == [
        ("Courses", "Pain"), ("Courses", "Pain"), ("Sorties", "Café"), A_CLASSER, ("Courses", "Pain")]
    assert conn.execute("SELECT modifie_par FROM operations WHERE id = ?", (a,)).fetchone()[0] == qui
    assert actions.lister(conn, limite=1)[0]["quoi"] == "règles rejouées"


def test_apercu_compte_lignes_et_montant(conn, qui):
    _op(conn, "CB Café Exemple", montant=350)
    _op(conn, "CB CAFÉ EXEMPLE 2", montant=420)
    _op(conn, "AUTRE", "Sorties", "Café", montant=1000)
    assert K.apercu_reclassement(conn, mode="libelle", texte="café exemple") == {"lignes": 2, "montant": 770}
    assert K.apercu_reclassement(conn, mode="categorie", texte="Sorties") == {"lignes": 1, "montant": 1000}
    assert K.apercu_reclassement(conn, mode="sous_categorie", texte="À classer") == {"lignes": 2, "montant": 770}
    assert K.apercu_reclassement(conn, mode="sous_categorie", texte="Café", categorie="Courses") == {"lignes": 0, "montant": 0}


def test_reclasser_libelle_marque_classee_main_et_cree_la_regle(conn, qui):
    a = _op(conn, "CB CAFE EXEMPLE")
    b = _op(conn, "PRLV AUTRE")
    r = K.reclasser(conn, qui, mode="libelle", texte="cafe exemple", nouvelle_categorie="Sorties",
                    nouvelle_sous_categorie="Café", creer_regle=True)
    assert r["lignes"] == 1
    assert _classement(conn, a) == ("Sorties", "Café") and _classement(conn, b) == A_CLASSER
    assert conn.execute("SELECT classee_main FROM operations WHERE id = ?", (a,)).fetchone()[0] == 1
    assert [(x["mot_cle"], x["categorie"], x["sous_categorie"]) for x in K.lister_regles(conn)] == [
        ("CAFE EXEMPLE", "Sorties", "Café")]
    K.reclasser(conn, qui, mode="libelle", texte="Cafe Exemple", nouvelle_categorie="Sorties",
                nouvelle_sous_categorie="Bar", creer_regle=True)
    assert [(x["mot_cle"], x["sous_categorie"]) for x in K.lister_regles(conn)] == [("CAFE EXEMPLE", "Bar")]


def test_renommer_categorie_partout(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Sorties", type="Dépense", nature=None, budget_variable=False)
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Café")
    op = _op(conn, "CB CAFE", "Sorties", "Café")
    K.enregistrer_regle(conn, qui, id=None, mot_cle="CAFE", categorie="Sorties", sous_categorie="Café")
    K.enregistrer_correspondance(conn, qui, id=None, cat_banque="Loisirs", sc_banque="", categorie="Sorties",
                                 sous_categorie="Café")
    r = K.reclasser(conn, qui, mode="categorie", texte="Sorties", nouveau_nom="Loisirs")
    assert r["lignes"] == 1
    assert [x["nom"] for x in R.lister_categories(conn)] == ["Loisirs"]
    assert _classement(conn, op) == ("Loisirs", "Café")
    assert K.lister_regles(conn)[0]["categorie"] == "Loisirs"
    assert K.lister_correspondances(conn)[0]["categorie"] == "Loisirs"
    K.reclasser(conn, qui, mode="sous_categorie", texte="Café", nouveau_nom="Bar")
    assert _classement(conn, op) == ("Loisirs", "Bar")
    assert R.lister_categories(conn)[0]["sous_categories"][0]["nom"] == "Bar"
    assert K.lister_regles(conn)[0]["sous_categorie"] == "Bar"


def test_renommer_vers_une_categorie_existante_fusionne(conn, qui):
    a = R.enregistrer_categorie(conn, qui, id=None, nom="Sorties", type="Dépense", nature=None, budget_variable=False)
    b = R.enregistrer_categorie(conn, qui, id=None, nom="Loisirs", type="Dépense", nature=None, budget_variable=False)
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=a, nom="Café")
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=a, nom="Divers")
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=b, nom="Divers")
    op = _op(conn, "CB CAFE", "Sorties", "Café")
    K.reclasser(conn, qui, mode="categorie", texte="Sorties", nouveau_nom="loisirs")
    cats = R.lister_categories(conn)
    assert [x["nom"] for x in cats] == ["Loisirs"]
    assert sorted(s["nom"] for s in cats[0]["sous_categories"]) == ["Café", "Divers"]
    assert _classement(conn, op) == ("Loisirs", "Café")


def test_reclasser_refuse_une_saisie_incomplete(conn, qui):
    with pytest.raises(ValueError):
        K.reclasser(conn, qui, mode="libelle", texte="  ", nouvelle_categorie="X")
    with pytest.raises(ValueError):
        K.reclasser(conn, qui, mode="libelle", texte="CAFE", nouvelle_categorie="")
    with pytest.raises(ValueError):
        K.reclasser(conn, qui, mode="categorie", texte="Sorties", nouveau_nom="")
