"""L'épargne : livrets, soldes par année, intérêts projetés, contrôle d'attribution (docs/reference/epargne.md).
Données inventées."""
import pytest

from pecule import classement, epargne, referentiels, tableau_de_bord
from pecule.referentiels import EnUsage

CAT = "Épargne & placements"


@pytest.fixture
def base(conn):
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom=CAT, type="Revenu / Dépense", nature="Épargne",
                                             budget_variable=False)
    for nom in ("Livret A", "Livret B", "Assurance vie"):
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    referentiels.enregistrer_hypothese(conn, None, cle="taux_livret_a", libelle="Taux du livret", valeur=0.03,
                                       commentaire="")
    return conn


def _livret(conn, titulaire="Personne A", sous_categorie="Livret A", **reglages):
    return epargne.enregistrer_livret(conn, None, id=None, titulaire=titulaire, categorie=CAT,
                                      sous_categorie=sous_categorie, **reglages)


def _mouvement(conn, jour, type_, montant, sous_categorie="Livret A", budget=1):
    conn.execute("INSERT INTO operations (date, type, montant, categorie, sous_categorie, libelle, budget)"
                 " VALUES (?, ?, ?, ?, ?, 'VIR LIVRET EXEMPLE', ?)", (jour, type_, montant, CAT, sous_categorie, budget))


def test_calcul_exemple(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    _mouvement(base, "2026-02-01", "Dépense", 40000)
    _mouvement(base, "2026-06-01", "Dépense", 20000, budget=0)   # hors budget : compte quand même
    _mouvement(base, "2026-09-01", "Revenu", 10000)
    _mouvement(base, "2025-12-31", "Dépense", 99900)              # une autre année
    r = epargne.calculer(base, 2026)
    assert r["taux"] == 0.03
    [x] = r["livrets"]
    assert x == {"id": l, "titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Livret A",
                 "solde_debut": 100000, "origine_debut": "saisi", "versements": 60000, "retraits": 10000,
                 "solde_estime": 150000, "interets": 3750, "solde_fin": 153750, "solde_releve": None, "ecart": None,
                 "soldes_a_date": [], "type": None, "taux_propre": None, "taux": 0.03, "nom": None, "plafond": None,
                 "reste_plafond": None, "dont_charges": 0, "interets_reels": False, "origine_releve": None,
                 "releve_jusqu_au": None, "soldes_vus": []}
    assert r["totaux"] == {"solde_debut": 100000, "versements": 60000, "retraits": 10000, "solde_estime": 150000,
                           "interets": 3750, "solde_fin": 153750, "solde_releve": 0}
    assert (r["mouvements"], r["attribue"], r["a_reclasser"]) == (50000, 50000, 0)
    assert (r["estime_aujourd_hui"], r["projete_fin"]) == (150000, 153750)


def test_interets_retraits_superieurs_arrondis(base):
    base.execute("UPDATE hypotheses SET valeur = 0.025 WHERE cle = 'taux_livret_a'")
    _livret(base)
    _mouvement(base, "2026-03-01", "Dépense", 10010)
    _mouvement(base, "2026-04-01", "Revenu", 19970)
    [x] = epargne.calculer(base, 2026)["livrets"]
    # 0,025 × (−99,60 €) / 2 = −1,245 € : la moitié s'éloigne de zéro, comme ARRONDI d'Excel
    assert (x["solde_estime"], x["interets"], x["solde_fin"]) == (-9960, -125, -10085)


def test_solde_reporte_de_l_annee_precedente(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2025, solde_debut=100000, solde_releve=None)
    _mouvement(base, "2025-05-01", "Dépense", 20000)
    [x] = epargne.calculer(base, 2026)["livrets"]
    # 2025 : 1 000 + 200 + intérêts (30 + 3) = 1 233 € ; reporté au 1er janvier 2026
    assert (x["solde_debut"], x["origine_debut"]) == (123300, "reporté")
    [x] = epargne.calculer(base, 2027)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (126999, "reporté")   # 1 233 × 1,03 = 1 269,99


def test_sans_solde_saisi(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2027, solde_debut=50000, solde_releve=None)   # une année plus tard
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (0, "aucun")


def test_ecart_avec_le_releve(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=103500)
    r = epargne.calculer(base, 2026)
    [x] = r["livrets"]
    assert (x["solde_fin"], x["solde_releve"], x["ecart"]) == (103000, 103500, 500)
    assert r["totaux"]["solde_releve"] == 103500
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    assert epargne.calculer(base, 2026)["livrets"][0]["ecart"] is None


def test_regler_soldes_vides_efface_la_ligne(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=None, solde_releve=None)
    assert base.execute("SELECT count(*) FROM livrets_soldes").fetchone()[0] == 0


def test_soldes_negatifs_refuses(base):
    l = _livret(base)
    with pytest.raises(ValueError, match="négatif"):
        epargne.regler_soldes(base, None, l, 2026, solde_debut=-1, solde_releve=None)


def test_controle_d_attribution(base):
    _livret(base)
    _mouvement(base, "2026-02-01", "Dépense", 30000)
    _mouvement(base, "2026-02-02", "Dépense", 5000, sous_categorie="Assurance vie")   # pas de livret
    r = epargne.calculer(base, 2026)
    assert (r["mouvements"], r["attribue"], r["a_reclasser"]) == (35000, 30000, 5000)
    assert r["estime_aujourd_hui"] == 30000 + 5000
    assert r["projete_fin"] == 30000 + 450 + 5000   # le reste à reclasser, sans intérêts


def test_taux_absent(base):
    base.execute("DELETE FROM hypotheses WHERE cle = 'taux_livret_a'")
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    r = epargne.calculer(base, 2026)
    assert r["taux"] is None and r["livrets"][0]["interets"] == 0


def test_livret_couple_unique(base):
    _livret(base)
    with pytest.raises(ValueError, match="déjà"):
        _livret(base, titulaire="Personne B")


def test_livret_couple_inconnu_refuse(base):
    with pytest.raises(ValueError, match="n'existe pas"):
        _livret(base, sous_categorie="Plan inconnu")


def test_livret_titulaire_obligatoire(base):
    with pytest.raises(ValueError, match="titulaire"):
        _livret(base, titulaire="  ")


def test_modifier_livret(base):
    l = _livret(base)
    assert epargne.enregistrer_livret(base, None, id=l, titulaire="Personne B", categorie=CAT,
                                      sous_categorie="Livret B") == l
    assert [(x["titulaire"], x["sous_categorie"]) for x in epargne.lister_livrets(base)] == [("Personne B", "Livret B")]


def test_renommer_suit_le_livret(base):
    _livret(base)
    sc = base.execute("SELECT id FROM sous_categories WHERE nom = 'Livret A'").fetchone()[0]
    cat = base.execute("SELECT id FROM categories WHERE nom = ?", (CAT,)).fetchone()[0]
    referentiels.enregistrer_sous_categorie(base, None, id=sc, categorie_id=cat, nom="Livret jeune")
    classement.renommer_categorie_partout(base, CAT, "Placements")
    [x] = epargne.lister_livrets(base)
    assert (x["categorie"], x["sous_categorie"]) == ("Placements", "Livret jeune")


def test_supprimer_sous_categorie_d_un_livret_refusee(base):
    _livret(base)
    sc = base.execute("SELECT id FROM sous_categories WHERE nom = 'Livret A'").fetchone()[0]
    with pytest.raises(EnUsage, match="livret"):
        referentiels.supprimer_sous_categorie(base, None, sc)


def test_supprimer_livret_efface_ses_soldes(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    epargne.supprimer_livret(base, None, l)
    assert epargne.lister_livrets(base) == []
    assert base.execute("SELECT count(*) FROM livrets_soldes").fetchone()[0] == 0


def test_epargne_estimee_au_tableau_de_bord(base):
    _mouvement(base, "2026-02-01", "Dépense", 30000)
    i = tableau_de_bord.indicateurs(base, 2026)
    assert (i["verse_epargne"], i["epargne_estimee"]) == (30000, None)   # pas de livret déclaré
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    assert tableau_de_bord.indicateurs(base, 2026)["epargne_estimee"] == 130000


def test_migration_4(conn):
    assert conn.execute("PRAGMA user_version").fetchone()[0] >= 4   # les lots suivants ajoutent des migrations
    colonnes = {r[1] for r in conn.execute("PRAGMA table_info(livrets_soldes)")}
    assert colonnes >= {"livret_id", "annee", "solde_debut", "solde_releve"}


def test_solde_a_date_deduit_le_debut(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    _mouvement(base, "2026-02-01", "Dépense", 10000)
    _mouvement(base, "2026-11-02", "Dépense", 10000)
    _mouvement(base, "2026-12-20", "Dépense", 30000)   # après la date : compte dans l'année, pas dans la déduction
    epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=5000000)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (4980000, "déduit du 10/12")
    assert x["solde_estime"] == 4980000 + 50000
    assert x["soldes_a_date"] == [{"date": "2026-12-10", "solde": 5000000}]


def test_solde_a_date_le_plus_recent(base):
    l = _livret(base)
    epargne.regler_solde_a_date(base, None, l, date="2026-03-01", solde=200000)
    epargne.regler_solde_a_date(base, None, l, date="2026-06-01", solde=300000)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (300000, "déduit du 01/06")


def test_solde_a_date_supprime(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=5000000)
    epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=None)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["solde_debut"], x["origine_debut"], x["soldes_a_date"]) == (100000, "saisi", [])


def test_annee_suivante_reportee_du_solde_a_date(base):
    l = _livret(base)
    epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=100000)
    [x] = epargne.calculer(base, 2027)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (103000, "reporté")   # 1 000 € × 1,03


def test_solde_a_date_refuse(base):
    l = _livret(base)
    with pytest.raises(ValueError):
        epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=-1)
    with pytest.raises(ValueError):
        epargne.regler_solde_a_date(base, None, l, date="10/12/2026", solde=100)
    with pytest.raises(ValueError):
        epargne.regler_solde_a_date(base, None, 999, date="2026-12-10", solde=100)


def test_livret_type_et_taux_propre(base):
    l = _livret(base, type="LEP", taux=0.04)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["type"], x["taux_propre"], x["taux"]) == ("LEP", 0.04, 0.04)
    assert (x["interets"], x["solde_fin"]) == (4000, 104000)
    assert epargne.lister_livrets(base)[0]["type"] == "LEP"


def test_sans_taux_propre_le_taux_des_hypotheses(base):
    _livret(base, type="Livret A")
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["type"], x["taux_propre"], x["taux"]) == ("Livret A", None, 0.03)


def test_taux_propre_pour_l_annee_reportee(base):
    l = _livret(base, taux=0.04)
    epargne.regler_soldes(base, None, l, 2025, solde_debut=100000, solde_releve=None)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (104000, "reporté")


def test_modifier_type_et_taux(base):
    l = _livret(base, type="LEP", taux=0.04)
    epargne.enregistrer_livret(base, None, id=l, titulaire="Personne A", categorie=CAT, sous_categorie="Livret A",
                               type=None, taux=None)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["type"], x["taux_propre"], x["taux"]) == (None, None, 0.03)


@pytest.mark.parametrize("reglages, message", [
    ({"type": "Livret inventé"}, "Type de livret inconnu"),
    ({"taux": 1.5}, "entre 0 et 100 %"),
    ({"taux": -0.01}, "entre 0 et 100 %"),
    ({"taux": True}, "entre 0 et 100 %"),
])
def test_type_ou_taux_refuse(base, reglages, message):
    with pytest.raises(ValueError, match=message):
        _livret(base, **reglages)
    assert epargne.lister_livrets(base) == []


def test_types_proposes():
    assert epargne.TYPES[0] == "Livret A" and "Livret enfant" in epargne.TYPES and epargne.TYPES[-1] == "Autre"


def test_sous_total_par_titulaire(base):
    a = _livret(base, "Personne A", "Livret A")
    b = _livret(base, "Enfant Exemple", "Livret B")
    c = _livret(base, "Personne A", "Assurance vie")
    for livret, solde in ((a, 100000), (b, 20000), (c, 50000)):
        epargne.regler_soldes(base, None, livret, 2026, solde_debut=solde, solde_releve=None)
    r = epargne.calculer(base, 2026)
    assert r["par_titulaire"] == [
        {"titulaire": "Personne A", "livrets": 2, "solde_estime": 150000, "solde_fin": 154500},
        {"titulaire": "Enfant Exemple", "livrets": 1, "solde_estime": 20000, "solde_fin": 20600}]


def test_livret_nom_usuel(base):
    a = _livret(base, nom="  Compte   Exemple ")
    _livret(base, "Personne B", "Livret B", nom="   ")
    x, y = epargne.calculer(base, 2026)["livrets"]
    assert (x["id"], x["nom"], y["nom"]) == (a, "Compte Exemple", None)
    with pytest.raises(ValueError, match="60 caractères"):
        _livret(base, "Personne B", "Assurance vie", nom="x" * 61)


def test_livret_avec_nouvelle_sous_categorie(base):
    l = _livret(base, "Enfant Exemple", "Livret A Enfant", type="Livret A", nouvelle_sous_categorie=True)
    assert base.execute("SELECT count(*) FROM sous_categories WHERE nom = 'Livret A Enfant'").fetchone()[0] == 1
    _mouvement(base, "2026-03-01", "Dépense", 5000, sous_categorie="Livret A Enfant")
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["id"], x["sous_categorie"], x["versements"]) == (l, "Livret A Enfant", 5000)


@pytest.mark.parametrize("categorie, sous_categorie, message", [
    (CAT, "Livret A", "existe déjà"),
    ("Courses", "Livret Exemple", "pas une catégorie d'épargne"),
    ("Inconnue", "Livret Exemple", "pas une catégorie d'épargne"),
])
def test_nouvelle_sous_categorie_refusee(base, categorie, sous_categorie, message):
    referentiels.enregistrer_categorie(base, None, id=None, nom="Courses", type="Dépense", nature="Besoin",
                                       budget_variable=True)
    avant = base.execute("SELECT count(*) FROM sous_categories").fetchone()[0]
    with pytest.raises(ValueError, match=message):
        epargne.enregistrer_livret(base, None, id=None, titulaire="Personne A", categorie=categorie,
                                   sous_categorie=sous_categorie, nouvelle_sous_categorie=True)
    assert epargne.lister_livrets(base) == []
    assert base.execute("SELECT count(*) FROM sous_categories").fetchone()[0] == avant


def test_livret_plafond_et_reste(base):
    l = _livret(base, type="Livret A", plafond=200000)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=150000, solde_releve=None)
    _mouvement(base, "2026-03-01", "Dépense", 30000)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["plafond"], x["reste_plafond"]) == (200000, 20000)
    _mouvement(base, "2026-04-01", "Dépense", 30000)
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert x["reste_plafond"] == -10000      # au-dessus du plafond


@pytest.mark.parametrize("plafond", [0, -100, True, 12.5])
def test_plafond_refuse(base, plafond):
    with pytest.raises(ValueError, match="plafond"):
        _livret(base, plafond=plafond)


def test_plafonds_usuels():
    assert epargne.PLAFONDS_USUELS["Livret A"] == 2295000
    assert set(epargne.PLAFONDS_USUELS) <= set(epargne.TYPES)


# --- le tableau de bord d'un livret --------------------------------------------------------------------------------

def test_tableau_livret_projection(base):
    from datetime import date
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    t = epargne.tableau_livret(base, l, 2026, aujourdhui=date(2026, 12, 10), versement_mensuel=10000)
    assert t["livret"]["solde_fin"] == 103000 and t["versement_mensuel"] == 10000
    assert len(t["projection"]) == 10 and t["projection"][0] == {
        "annee": 2027, "solde_debut": 103000, "versements": 120000, "interets": 4890, "solde_fin": 227890,
        "plafonne": False}
    assert t["projection"][1]["solde_debut"] == 227890 and t["projection"][-1]["annee"] == 2036
    assert t["plafond_atteint"] is None


def test_tableau_livret_plafond_atteint(base):
    from datetime import date
    l = _livret(base, plafond=200000)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    t = epargne.tableau_livret(base, l, 2026, aujourdhui=date(2026, 12, 10), versement_mensuel=10000)
    p27, p28 = t["projection"][:2]
    assert (p27["versements"], p27["interets"], p27["solde_fin"], p27["plafonne"]) == (97000, 4545, 204545, True)
    assert (p28["versements"], p28["interets"], p28["solde_fin"]) == (0, 6136, 210681)   # les intérêts continuent
    assert t["plafond_atteint"] == 2027


def test_tableau_livret_rythme_et_mouvements(base):
    from datetime import date
    l = _livret(base)
    _mouvement(base, "2025-12-01", "Dépense", 99999)    # plus d'un an avant : hors du rythme
    _mouvement(base, "2026-01-15", "Dépense", 60000)
    _mouvement(base, "2026-06-01", "Revenu", 12000)
    _mouvement(base, "2026-07-01", "Dépense", 5000, sous_categorie="Livret B")   # un autre livret
    t = epargne.tableau_livret(base, l, 2026, aujourdhui=date(2026, 12, 10))
    assert (t["rythme_mensuel"], t["versement_mensuel"]) == (4000, 4000)
    assert [(m["date"], m["type"], m["montant"]) for m in t["mouvements"]] == [
        ("2026-06-01", "Revenu", 12000), ("2026-01-15", "Dépense", 60000), ("2025-12-01", "Dépense", 99999)]


def test_tableau_livret_retraits_au_rythme_negatif(base):
    from datetime import date
    l = _livret(base)
    _mouvement(base, "2026-06-01", "Revenu", 24000)
    t = epargne.tableau_livret(base, l, 2026, aujourdhui=date(2026, 12, 10))
    assert (t["rythme_mensuel"], t["versement_mensuel"]) == (-2000, 0)   # on ne projette pas de retraits


def test_tableau_livret_refus(base):
    from datetime import date
    l = _livret(base)
    with pytest.raises(ValueError, match="n'existe plus"):
        epargne.tableau_livret(base, 999, 2026, aujourdhui=date(2026, 12, 10))
    with pytest.raises(ValueError, match="versement"):
        epargne.tableau_livret(base, l, 2026, aujourdhui=date(2026, 12, 10), versement_mensuel=-1)


# --- une charge qui alimente un livret ------------------------------------------------------------------------------

@pytest.fixture
def poche(base):
    """Un livret d'enfant alimenté par une charge mensuelle classée hors épargne (« Argent de poche »)."""
    from pecule import recurrent
    base.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES ('Mensuel', 12,"
                 " NULL, 1)")
    livret = _livret(base, "Enfant Exemple", "Livret B")
    charge = recurrent.enregistrer(base, None, "charges", id=None, champs={
        "libelle": "Argent de poche exemple", "categorie": "Enfants", "sous_categorie": "Argent de poche",
        "montant": 1000, "periodicite": "Mensuel", "jour": 30, "libelle_bancaire": "VIR POCHE EXEMPLE",
        "livret_id": livret})
    for jour in ("2026-01-30", "2026-02-27"):
        base.execute("INSERT INTO operations (date, type, montant, categorie, sous_categorie, libelle, budget) VALUES"
                     " (?, 'Dépense', 1000, 'Enfants', 'Argent de poche', 'VIR POCHE EXEMPLE', 1)", (jour,))
    return livret, charge


def test_charge_liee_compte_dans_le_livret(base, poche):
    livret, _ = poche
    r = epargne.calculer(base, 2026)
    [x] = r["livrets"]
    assert (x["id"], x["versements"], x["dont_charges"], x["solde_estime"]) == (livret, 2000, 2000, 2000)
    # le contrôle d'attribution ne compte que les catégories d'épargne : rien à reclasser
    assert (r["mouvements"], r["attribue"], r["a_reclasser"]) == (0, 0, 0)
    assert r["estime_aujourd_hui"] == 2000


def test_charge_liee_deja_classee_au_livret_comptee_une_fois(base, poche):
    base.execute("UPDATE operations SET categorie = ?, sous_categorie = 'Livret B' WHERE date = '2026-01-30'", (CAT,))
    [x] = epargne.calculer(base, 2026)["livrets"]
    assert (x["versements"], x["dont_charges"]) == (2000, 1000)
    r = epargne.calculer(base, 2026)
    assert (r["mouvements"], r["attribue"], r["a_reclasser"]) == (1000, 1000, 0)


def test_tableau_livret_versements_prevus(base, poche):
    from datetime import date
    livret, charge = poche
    t = epargne.tableau_livret(base, livret, 2026, aujourdhui=date(2026, 12, 10))
    assert t["versements_prevus"] == [{"id": charge, "libelle": "Argent de poche exemple", "montant": 1000,
                                       "periodicite": "Mensuel", "jour": 30, "mensuel": 1000,
                                       "prochaine": "2026-12-30"}]
    assert [m["libelle"] for m in t["mouvements"]] == ["VIR POCHE EXEMPLE", "VIR POCHE EXEMPLE"]
    # deux versements sur douze mois : rythme 167 ; les versements prévus (1 000 par mois) l'emportent par défaut
    assert (t["rythme_mensuel"], t["versement_mensuel"]) == (167, 1000)
    t = epargne.tableau_livret(base, livret, 2026, aujourdhui=date(2026, 12, 31))
    assert t["versements_prevus"][0]["prochaine"] == "2027-01-30"


# --- le solde d'un livret à un jour (patrimoine) ---------------------------------------------------------------------

def test_solde_livret_au_en_cours_d_annee(base):
    from datetime import date
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=None)
    _mouvement(base, "2026-02-01", "Dépense", 40000)
    _mouvement(base, "2026-09-01", "Revenu", 10000)
    livret = epargne.lister_livrets(base)[0]
    assert epargne.solde_livret_au(base, livret, date(2026, 1, 31), 0.03) == 100000
    assert epargne.solde_livret_au(base, livret, date(2026, 2, 1), 0.03) == 140000
    assert epargne.solde_livret_au(base, livret, date(2026, 9, 30), 0.03) == 130000
    assert epargne.solde_livret_au(base, livret, date(2026, 12, 31), 0.03) == 133450   # avec les intérêts


def test_solde_livret_au_31_decembre_releve(base):
    from datetime import date
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=135000)
    assert epargne.solde_livret_au(base, epargne.lister_livrets(base)[0], date(2026, 12, 31), 0.03) == 135000


def test_livret_reporte(base):
    from datetime import date
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2025, solde_debut=100000, solde_releve=None)
    assert epargne.solde_livret_au(base, epargne.lister_livrets(base)[0], date(2026, 6, 30), 0.03) == 103000


def test_taux_effectif(base):
    _livret(base)
    _livret(base, "Personne B", "Livret B", taux=0.05)
    a, b = epargne.lister_livrets(base)
    assert (epargne.taux_effectif(base, a), epargne.taux_effectif(base, b)) == (0.03, 0.05)
