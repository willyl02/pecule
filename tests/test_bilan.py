"""Le bilan du mois et l'analyse de Claude (spec lot 6 § 6.5 et 6.6). Données inventées."""
import pytest

from pecule import actions, bilan, referentiels


def _cat(conn, nom, genre, nature, sous=()):
    i = referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=nature,
                                           budget_variable=True)
    for s in sous:
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=i, nom=s)


def _op(conn, jour, genre, montant, categorie, sous="", libelle="OPERATION EXEMPLE", budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, ?, ?, ?, 'Compte Exemple', ?)", (jour, genre, categorie, sous, libelle, montant,
                                                                    budget))


@pytest.fixture
def base(conn):
    _cat(conn, "Salaires", "Revenu", None, ["Salaire"])
    _cat(conn, "Logement", "Dépense", "Besoin", ["Loyer"])
    _cat(conn, "Courses", "Dépense", "Besoin", ["Marché"])
    _cat(conn, "Sorties", "Dépense", "Envie", ["Restaurant", "Cinéma"])
    _cat(conn, "Épargne", "Revenu / Dépense", "Épargne", ["Livret"])
    for mois, marche, resto in (("01", 40000, 10000), ("02", 42000, 12000)):
        _op(conn, f"2026-{mois}-01", "Revenu", 300000, "Salaires", "Salaire", "SALAIRE EXEMPLE")
        _op(conn, f"2026-{mois}-05", "Dépense", 80000, "Logement", "Loyer", "LOYER EXEMPLE")
        _op(conn, f"2026-{mois}-12", "Dépense", marche, "Courses", "Marché", "MARCHE EXEMPLE")
        _op(conn, f"2026-{mois}-20", "Dépense", resto, "Sorties", "Restaurant", "RESTO EXEMPLE")
    _op(conn, "2026-03-01", "Revenu", 310000, "Salaires", "Salaire", "SALAIRE EXEMPLE")
    _op(conn, "2026-03-05", "Dépense", 80000, "Logement", "Loyer", "LOYER EXEMPLE")
    _op(conn, "2026-03-12", "Dépense", 50000, "Courses", "Marché", "MARCHE EXEMPLE")
    _op(conn, "2026-03-20", "Dépense", 10000, "Sorties", "Restaurant", "RESTO EXEMPLE")
    _op(conn, "2026-03-21", "Dépense", 2500, "Sorties", "Cinéma", "CINEMA EXEMPLE")
    _op(conn, "2026-03-25", "Dépense", 20000, "Épargne", "Livret", "VIR LIVRET EXEMPLE")
    _op(conn, "2026-03-28", "Dépense", 999999, "Logement", "Loyer", "HORS BUDGET EXEMPLE", budget=0)
    return conn


def _import(conn, fin):
    conn.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant) VALUES"
                 " ('2026-04-02', 'Banque', '2026-01-01', ?, 1, 0)", (fin,))


def test_mois_par_defaut(base):
    assert bilan.mois_disponibles(base) == ["2026-01", "2026-02", "2026-03"]
    _import(base, "2026-03-31")
    assert bilan.mois_par_defaut(base) == "2026-03"
    base.execute("UPDATE imports SET fin = '2026-03-15'")
    assert bilan.mois_par_defaut(base) == "2026-02"


def test_mois_par_defaut_sans_operation(conn):
    assert (bilan.mois_disponibles(conn), bilan.mois_par_defaut(conn)) == ([], None)


def test_chiffres_du_mois(base):
    b = bilan.calculer(base, "2026-03")
    assert (b["mois"], b["libelle"], b["precedent"], b["suivant"]) == ("2026-03", "mars 2026", "2026-02", None)
    c = b["chiffres"]
    assert (c["revenus"], c["depenses"], c["solde"]) == (310000, 162500, 147500)
    assert c["taux_epargne"] == pytest.approx((147500 + 20000) / 310000)      # versé sur le livret : de l'épargne
    h = b["habitude"]
    assert (h["revenus"], h["depenses"], h["solde"], h["mois"]) == (300000, 132000, 168000, 2)
    assert h["taux_epargne"] == pytest.approx(0.56)


def test_habitude_douze_mois_au_plus(base):
    for n in range(1, 13):
        _op(base, f"2025-{n:02d}-01", "Revenu", 100000, "Salaires", "Salaire")
    assert bilan.calculer(base, "2026-03")["habitude"]["mois"] == 12


def test_premier_mois_sans_habitude(base):
    b = bilan.calculer(base, "2026-01")
    assert b["habitude"] is None and b["ecarts"] == {"hausses": [], "baisses": []} and b["precedent"] is None


def test_ecarts_hausses_et_baisses(base):
    e = bilan.calculer(base, "2026-03")["ecarts"]
    assert [(x["sous_categorie"], x["montant"], x["habitude"], x["ecart"]) for x in e["hausses"]] == [
        ("Livret", 20000, 0, 20000), ("Marché", 50000, 41000, 9000), ("Cinéma", 2500, 0, 2500)]
    assert [(x["sous_categorie"], x["ecart"]) for x in e["baisses"]] == [("Restaurant", -1000)]
    base.execute("UPDATE operations SET montant = 10001 WHERE libelle = 'RESTO EXEMPLE' AND date = '2026-03-20'")
    assert bilan.calculer(base, "2026-03")["ecarts"]["baisses"] == []         # 9,99 € : sous le seuil
    _op(base, "2026-03-22", "Dépense", 1500, "Sorties", "Restaurant")
    _op(base, "2026-03-26", "Dépense", 30000, "Logement", "Loyer")
    assert len(bilan.calculer(base, "2026-03")["ecarts"]["hausses"]) == 3      # trois au plus


def test_sous_categorie_nouvelle_en_hausse(base):
    hausses = bilan.calculer(base, "2026-03")["ecarts"]["hausses"]
    cinema = next(x for x in hausses if x["sous_categorie"] == "Cinéma")
    assert (cinema["categorie"], cinema["habitude"]) == ("Sorties", 0)


def test_revenus_nuls_taux_none(conn):
    _cat(conn, "Sorties", "Dépense", "Envie", ["Restaurant"])
    _op(conn, "2026-01-10", "Dépense", 1000, "Sorties", "Restaurant")
    assert bilan.calculer(conn, "2026-01")["chiffres"]["taux_epargne"] is None


def test_plus_grosses_depenses(base):
    plus = bilan.calculer(base, "2026-03")["plus_grosses"]
    assert [x["montant"] for x in plus] == [80000, 50000, 20000, 10000, 2500]
    assert plus[0] == {"date": "2026-03-05", "libelle": "LOYER EXEMPLE", "categorie": "Logement",
                       "sous_categorie": "Loyer", "montant": 80000}


def test_natures_du_mois(base):
    n = bilan.calculer(base, "2026-03")["natures"]
    assert n["total"] == 162500
    assert [(p["nature"], p["cible"], p["montant"]) for p in n["parts"]] == [
        ("Besoin", 0.5, 130000), ("Envie", 0.3, 12500), ("Épargne", 0.2, 20000), ("Non classé", None, 0)]
    assert n["parts"][0]["part"] == pytest.approx(130000 / 162500)


@pytest.mark.parametrize("mois, message", [("2026-13", "Mois invalide"), ("mars", "Mois invalide"),
                                           ("2026-07", "Aucune opération en juillet 2026")])
def test_mois_invalide_refuse(base, mois, message):
    with pytest.raises(ValueError, match=message):
        bilan.calculer(base, mois)


def test_mois_en_cours_pas_complet(base):
    _import(base, "2026-03-15")
    b = bilan.calculer(base, "2026-03")
    assert (b["complet"], b["au"]) == (False, "2026-03-15")
    assert bilan.calculer(base, "2026-02")["complet"] is True


def test_patrimoine_du_mois(base):
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    base.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES ('Compte Exemple', 0)")
    b = bilan.calculer(base, "2026-02")
    assert b["patrimoine"] == {"net": 336000, "variation": 166000, "dont_credits": 0}
    assert bilan.calculer(base, "2026-01")["patrimoine"] == {"net": 170000, "variation": None, "dont_credits": 0}


def test_enregistrer_analyse(base):
    assert bilan.enregistrer_analyse(base, "2026-03", "  Premier texte.  ") == len("Premier texte.")
    bilan.enregistrer_analyse(base, "2026-03", "Un mois calme.\n\n- Une piste")
    a = bilan.calculer(base, "2026-03")["analyse"]
    assert a["texte"] == "Un mois calme.\n\n- Une piste" and a["ecrit_le"][:2] == "20"
    notees = [x for x in actions.lister(base) if x["quoi"] == "analyse du mois écrite par Claude"]
    assert len(notees) == 2 and notees[0]["personne_id"] is None and notees[0]["detail"] == "mars 2026"
    assert bilan.calculer(base, "2026-02")["analyse"] is None


@pytest.mark.parametrize("texte, message", [("   ", "vide"), ("x" * 4001, "4000 caractères")])
def test_analyse_trop_longue_ou_vide_refusee(base, texte, message):
    with pytest.raises(ValueError, match=message):
        bilan.enregistrer_analyse(base, "2026-03", texte)
    with pytest.raises(ValueError, match="Aucune opération"):
        bilan.enregistrer_analyse(base, "2026-07", "Un texte.")
    assert base.execute("SELECT count(*) FROM analyses").fetchone()[0] == 0


def test_supprimer_analyse(base):
    bilan.enregistrer_analyse(base, "2026-03", "Un texte.")
    bilan.supprimer_analyse(base, None, "2026-03")
    assert bilan.calculer(base, "2026-03")["analyse"] is None
    assert actions.lister(base)[0]["quoi"] == "analyse du mois supprimée"


def test_mois_par_defaut_journal_d_un_seul_mois_en_cours(conn):
    """Un premier relevé arrêté en cours de mois : pas de mois complet, le bilan s'ouvre sur ce mois (pas d'erreur)."""
    _cat(conn, "Sorties", "Dépense", "Envie", ["Restaurant"])
    _op(conn, "2026-03-02", "Dépense", 1000, "Sorties", "Restaurant")
    _import(conn, "2026-03-15")
    assert bilan.mois_par_defaut(conn) == "2026-03"
    assert bilan.calculer(conn, bilan.mois_par_defaut(conn))["complet"] is False
