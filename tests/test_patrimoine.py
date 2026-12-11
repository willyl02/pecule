"""Le patrimoine : comptes, livrets, biens et dettes, mois par mois (spec lot 6 § 6.4). Données inventées."""
from datetime import date

import pytest

from pecule import epargne, patrimoine, referentiels
from pecule.reprise import appliquer


def _op(conn, jour, genre, montant, compte="Compte Exemple", categorie="", sous_categorie=""):
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, categorie, sous_categorie)"
                 " VALUES (?, ?, 'OPERATION EXEMPLE', ?, ?, ?, ?)", (jour, genre, montant, compte, categorie,
                                                                     sous_categorie))


@pytest.fixture
def base(conn):
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant'), ('Carte Exemple', 'carte')")
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES ('Compte Exemple', 100000)")
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Épargne", type="Revenu / Dépense",
                                             nature="Épargne", budget_variable=False)
    referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom="Livret Exemple")
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne",
                                        sous_categorie="Livret Exemple")
    epargne.regler_soldes(conn, None, livret, 2026, solde_debut=500000, solde_releve=None)
    _op(conn, "2026-01-05", "Dépense", 20000)
    _op(conn, "2026-02-10", "Revenu", 50000)
    _op(conn, "2026-03-15", "Dépense", 10000)
    for mois in ("01", "02", "03"):
        _op(conn, f"2026-{mois}-02", "Dépense", 10000, categorie="Épargne", sous_categorie="Livret Exemple")
    _op(conn, "2026-02-20", "Dépense", 99999, compte="Carte Exemple")     # une carte : hors patrimoine
    return conn


def test_valeur_au_interpole():
    points = [(date(2026, 1, 1), 0), (date(2026, 2, 1), 31000)]
    assert patrimoine.valeur_au(points, date(2026, 1, 16)) == 15000
    assert patrimoine.valeur_au(points, date(2025, 12, 31)) is None
    assert patrimoine.valeur_au(points, date(2026, 5, 1)) == 31000
    assert patrimoine.valeur_au(points, date(2026, 2, 1)) == 31000
    assert patrimoine.valeur_au([], date(2026, 1, 1)) is None


def test_patrimoine_mois_par_mois(base):
    r = patrimoine.calculer(base)
    assert [(m["mois"], m["date"], m["comptes"], m["livrets"], m["biens"], m["dettes"], m["net"]) for m in r["mois"]] == [
        ("2026-01", "2026-01-31", 70000, 510000, 0, 0, 580000),
        ("2026-02", "2026-02-28", 110000, 520000, 0, 0, 630000),
        ("2026-03", "2026-03-15", 90000, 530000, 0, 0, 620000)]
    assert r["actuel"] == r["mois"][-1] and r["au"] == "2026-03-15"
    assert r["comptes_sans_depart"] == []


def test_bien_a_une_seule_valeur(base):
    i = patrimoine.enregistrer_element(base, None, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(base, None, i, date="2026-02-15", valeur=3000000)
    r = patrimoine.calculer(base)
    assert [m["biens"] for m in r["mois"]] == [0, 3000000, 3000000]
    [e] = r["elements"]
    assert (e["nom"], e["genre"], e["derniere"]) == ("Maison Exemple", "bien", {"date": "2026-02-15", "valeur": 3000000})


def test_dette_en_negatif_dans_le_net(base):
    i = patrimoine.enregistrer_element(base, None, id=None, nom="Prêt Exemple", genre="dette")
    patrimoine.enregistrer_valeur(base, None, i, date="2026-01-01", valeur=200000)
    r = patrimoine.calculer(base)
    assert [(m["dettes"], m["net"]) for m in r["mois"]] == [(200000, 380000), (200000, 430000), (200000, 420000)]


def test_dernier_point_a_la_frontiere(base):
    base.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant) VALUES"
                 " ('2026-04-01', 'Banque', '2026-03-01', '2026-03-31', 1, 0)")
    r = patrimoine.calculer(base)
    assert (r["au"], r["mois"][-1]["date"]) == ("2026-03-31", "2026-03-31")


def test_compte_sans_solde_de_depart_signale(base):
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Joint Exemple', 'courant')")
    assert patrimoine.calculer(base)["comptes_sans_depart"] == ["Compte Joint Exemple"]


def test_journal_vide(conn):
    r = patrimoine.calculer(conn)
    assert (r["mois"], r["actuel"], r["evolution"], r["au"]) == ([], None, None, None)


def test_evolution_sur_un_an_ou_depuis_le_debut(base):
    assert patrimoine.calculer(base)["evolution"] == {"depuis": "2026-01", "ecart": 40000}
    for n in range(1, 13):
        _op(base, f"2025-{n:02d}-15", "Revenu", 1000)
    r = patrimoine.calculer(base)
    assert r["mois"][0]["mois"] == "2025-01" and r["evolution"]["depuis"] == "2025-03"
    assert r["evolution"]["ecart"] == r["actuel"]["net"] - r["mois"][2]["net"]


def test_evolution_un_seul_point(conn):
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    _op(conn, "2026-01-05", "Revenu", 1000)
    assert patrimoine.calculer(conn)["evolution"] is None


def test_element_nom_unique_et_genre(conn):
    patrimoine.enregistrer_element(conn, None, id=None, nom="Maison Exemple", genre="bien")
    for nom, genre, message in (("maison exemple", "bien", "existe déjà"), ("Voiture Exemple", "chose", "bien ou une dette"),
                                ("  ", "bien", "nom")):
        with pytest.raises(ValueError, match=message):
            patrimoine.enregistrer_element(conn, None, id=None, nom=nom, genre=genre)


def test_valeur_negative_refusee(conn):
    i = patrimoine.enregistrer_element(conn, None, id=None, nom="Maison Exemple", genre="bien")
    for jour, valeur, message in (("2026-01-01", -1, "positive"), ("2026-13-01", 100, "Date"), ("2026-01-01", True, "positive")):
        with pytest.raises(ValueError, match=message):
            patrimoine.enregistrer_valeur(conn, None, i, date=jour, valeur=valeur)
    with pytest.raises(ValueError, match="n'existe plus"):
        patrimoine.enregistrer_valeur(conn, None, 999, date="2026-01-01", valeur=100)


def test_nouvelle_valeur_du_meme_jour_remplace(conn):
    i = patrimoine.enregistrer_element(conn, None, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(conn, None, i, date="2026-01-01", valeur=100)
    patrimoine.enregistrer_valeur(conn, None, i, date="2026-01-01", valeur=200)
    patrimoine.enregistrer_valeur(conn, None, i, date="2026-03-01", valeur=300)
    [e] = patrimoine.calculer(conn)["elements"]
    assert e["valeurs"] == [{"date": "2026-01-01", "valeur": 200}, {"date": "2026-03-01", "valeur": 300}]
    patrimoine.supprimer_valeur(conn, None, i, "2026-03-01")
    assert patrimoine.calculer(conn)["elements"][0]["derniere"] == {"date": "2026-01-01", "valeur": 200}


def test_supprimer_un_element_supprime_ses_valeurs(conn):
    i = patrimoine.enregistrer_element(conn, None, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(conn, None, i, date="2026-01-01", valeur=100)
    patrimoine.supprimer_element(conn, None, i)
    assert conn.execute("SELECT count(*) FROM patrimoine_valeurs").fetchone()[0] == 0
    assert patrimoine.calculer(conn)["elements"] == []


def test_actions_du_patrimoine_sans_effet_sur_la_reprise(conn):
    i = patrimoine.enregistrer_element(conn, None, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(conn, None, i, date="2026-01-01", valeur=100)
    patrimoine.supprimer_valeur(conn, None, i, "2026-01-01")
    patrimoine.supprimer_element(conn, None, i)
    assert appliquer.modifie_depuis(conn) == []
    assert set(patrimoine.ACTIONS) <= appliquer.SANS_EFFET
    assert not {"patrimoine_elements", "patrimoine_valeurs", "analyses"} & set(appliquer.TABLES_REMPLACEES)
