"""Les valeurs des tuiles libres (spec lot 9 § 6.4) : chaque genre d'élément est égal à la page qui montre la même
chose. Données inventées."""
from datetime import date

import pytest

from pecule import (
    epargne,
    explorateur,
    referentiels,
    series,
    surveillance,
    tableau_de_bord,
)
from pecule.explorateur import Selection

EPARGNE = "Épargne Exemple"
AUJOURDHUI = date(2026, 6, 15)


def _op(conn, jour, categorie, montant, *, sous="", genre="Dépense", libelle="Achat Exemple", budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, ?, ?, ?, 'Compte', ?)", (jour, genre, categorie, sous, libelle, montant, budget))


@pytest.fixture
def base(conn):
    def cat(nom, type_, sous=(), nature=None):
        i = referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=type_, nature=nature,
                                               budget_variable=False)
        for s in sous:
            referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=i, nom=s)
    cat("Alimentation", "Dépense", ("Courses", "Restaurant"))
    cat("Salaire", "Revenu", ("Paie",))
    cat("Remboursements", "Revenu / Dépense", ("Santé",))
    cat(EPARGNE, "Revenu / Dépense", ("Livret Exemple",), nature="Épargne")
    referentiels.enregistrer_hypothese(conn, None, cle="taux_livret_a", libelle="Taux", valeur=0.03, commentaire="")
    _op(conn, "2025-03-04", "Alimentation", 4100, sous="Courses")
    _op(conn, "2026-01-05", "Alimentation", 6200, sous="Courses", libelle="CB MARCHÉ EXEMPLE")
    _op(conn, "2026-01-20", "Alimentation", 2500, sous="Restaurant")
    _op(conn, "2026-02-11", "Alimentation", 3300, sous="Courses", libelle="cb marche exemple")
    _op(conn, "2026-02-12", "Alimentation", 9900, sous="Courses", budget=0)            # hors budget
    _op(conn, "2026-06-02", "Alimentation", 1800, sous="Courses")
    _op(conn, "2026-01-28", "Salaire", 250000, sous="Paie", genre="Revenu")
    _op(conn, "2026-02-27", "Salaire", 250000, sous="Paie", genre="Revenu")
    _op(conn, "2026-03-03", "Remboursements", 7000, sous="Santé")
    _op(conn, "2026-03-20", "Remboursements", 5000, sous="Santé", genre="Revenu")
    _op(conn, "2026-02-05", EPARGNE, 20000, sous="Livret Exemple", libelle="VIR LIVRET EXEMPLE")
    _op(conn, "2026-04-05", EPARGNE, 5000, sous="Livret Exemple", genre="Revenu", libelle="VIR LIVRET EXEMPLE")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, libelle_bancaire) VALUES"
                 " ('Assurance Exemple', 3200, 'Mensuel', 'ASSUR EXEMPLE')")
    for jour in ("2026-01-10", "2026-02-10", "2026-03-10"):
        _op(conn, jour, "Assurances", 3200, libelle="PRLV ASSUR EXEMPLE", budget=0)
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie=EPARGNE,
                                        sous_categorie="Livret Exemple", nom="Livret de test")
    epargne.regler_soldes(conn, None, livret, 2026, solde_debut=100000, solde_releve=None)
    return conn


def _valeurs(conn, element, regroupement="mois", periode="annee", annee=2026):
    s = series.serie(conn, [element], regroupement, periode, annee, AUJOURDHUI)
    return s["series"][0]["valeurs"]


# --- périodes -----------------------------------------------------------------------------------------------------

def test_periodes_mois_de_l_annee():
    p = series.periodes("mois", "annee", 2026, date(2026, 3, 10), None)
    assert len(p) == 12 and p[0] == (date(2026, 1, 1), date(2026, 2, 1), "janv. 2026")
    assert p[11] == (date(2026, 12, 1), date(2027, 1, 1), "déc. 2026")


def test_periodes_derniers_mois():
    p = series.periodes("mois", "6", 2020, date(2026, 5, 20), None)
    assert [x[2] for x in p] == ["déc. 2025", "janv. 2026", "févr. 2026", "mars 2026", "avr. 2026", "mai 2026"]


def test_periodes_trimestres_rognees():
    p = series.periodes("trimestre", "6", 2026, date(2026, 5, 20), None)
    assert [x[2] for x in p] == ["T4 2025", "T1 2026", "T2 2026"]
    assert p[0][:2] == (date(2025, 12, 1), date(2026, 1, 1)) and p[2][:2] == (date(2026, 4, 1), date(2026, 6, 1))


def test_periodes_depuis_le_debut():
    p = series.periodes("annee", "tout", 2026, date(2026, 5, 20), date(2024, 7, 3))
    assert [x[2] for x in p] == ["2024", "2025", "2026"]
    assert p[0][:2] == (date(2024, 7, 1), date(2025, 1, 1)) and p[2][1] == date(2026, 6, 1)
    assert [x[2] for x in series.periodes("mois", "tout", 2026, date(2026, 5, 20), None)] == ["mai 2026"]


# --- chaque genre égal à sa page de référence --------------------------------------------------------------------

def test_categorie_egale_l_explorateur(base):
    attendu = [m["montant"] for m in explorateur.explorer(
        base, Selection(2026, type="Dépense", categorie="Alimentation"))["par_mois"]]
    assert _valeurs(base, {"genre": "categorie", "nom": "Alimentation"})[:6] == attendu[:6]
    assert _valeurs(base, {"genre": "categorie", "nom": "Alimentation"})[:2] == [8700, 3300]


def test_sous_categorie_egale_l_explorateur(base):
    attendu = [m["montant"] for m in explorateur.explorer(
        base, Selection(2026, type="Dépense", categorie="Alimentation", sous_categorie="Courses"))["par_mois"]]
    assert _valeurs(base, {"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Courses"})[:6] == attendu[:6]


def test_ensemble_egale_le_tableau_de_bord(base):
    budget = tableau_de_bord._budget(base, 2026)
    assert _valeurs(base, {"genre": "ensemble", "nom": "revenus"})[:6] == [budget[m]["Revenu"] for m in range(1, 7)]
    assert _valeurs(base, {"genre": "ensemble", "nom": "depenses"})[:6] == [budget[m]["Dépense"] for m in range(1, 7)]
    assert _valeurs(base, {"genre": "ensemble", "nom": "solde"})[:6] == [
        budget[m]["Revenu"] - budget[m]["Dépense"] for m in range(1, 7)]
    epargne_annee = _valeurs(base, {"genre": "ensemble", "nom": "epargne"}, regroupement="annee")
    assert epargne_annee == [epargne.mouvements_epargne(base, 2026)] == [15000]


def test_categorie_revenu_et_mixte(base):
    assert _valeurs(base, {"genre": "categorie", "nom": "Salaire"})[:3] == [250000, 250000, 0]
    assert _valeurs(base, {"genre": "categorie", "nom": "Remboursements"})[2] == 2000     # 7000 − 5000


def test_charge_egale_la_surveillance(base):
    charge = base.execute("SELECT id FROM charges").fetchone()[0]
    lignes = surveillance.rattacher(base)[charge]
    assert _valeurs(base, {"genre": "charge", "id": charge})[:4] == [3200, 3200, 3200, 0]
    assert sum(o["montant"] for o in lignes) == 9600


def test_libelle_sans_accents_ni_majuscules(base):
    assert _valeurs(base, {"genre": "libelle", "texte": "Marche exemple"})[:3] == [6200, 3300, 0]


def test_livret_egale_la_page_du_livret(base):
    livret = epargne.livrets_avec_flux(base)[0]
    taux = epargne.taux_effectif(base, livret)
    valeurs = _valeurs(base, {"genre": "livret", "id": livret["id"]})
    assert valeurs[:5] == [epargne.solde_livret_au(base, livret, j, taux) for j in (
        date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30), date(2026, 5, 31))]
    assert valeurs[1] == 120000 and valeurs[5] == epargne.solde_livret_au(base, livret, AUJOURDHUI, taux)
    assert _valeurs(base, {"genre": "livret", "id": livret["id"]}, annee=2025)[0] is None   # avant le premier solde


def test_mois_futurs_vides(base):
    v = _valeurs(base, {"genre": "categorie", "nom": "Alimentation"})
    assert v[5] == 1800 and v[6:] == [None] * 6


def test_serie_element_introuvable(base):
    s = series.serie(base, [{"genre": "categorie", "nom": "Disparue"},
                            {"genre": "categorie", "nom": "Alimentation"}], "mois", "annee", 2026, AUJOURDHUI)
    assert s["series"][0] == {"element": {"genre": "categorie", "nom": "Disparue"}, "libelle": "Disparue",
                              "introuvable": True, "valeurs": None}
    assert s["series"][1]["introuvable"] is False and s["series"][1]["libelle"] == "Alimentation"
    for element in ({"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Disparue"},
                    {"genre": "charge", "id": 999}, {"genre": "livret", "id": 999}):
        assert series.serie(base, [element], "mois", "annee", 2026, AUJOURDHUI)["series"][0]["introuvable"]


def test_serie_forme(base):
    s = series.serie(base, [{"genre": "ensemble", "nom": "depenses"}], "trimestre", "annee", 2026, AUJOURDHUI)
    assert s["periodes"][0] == {"debut": "2026-01-01", "fin": "2026-04-01", "libelle": "T1 2026"}
    assert s["series"][0]["libelle"] == "Dépenses" and len(s["series"][0]["valeurs"]) == 4


def test_libelles(base):
    assert series.libelle(base, {"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Courses"}) == \
        "Alimentation › Courses"
    assert series.libelle(base, {"genre": "libelle", "texte": "netflix"}) == "« netflix »"
    assert series.libelle(base, {"genre": "ensemble", "nom": "epargne"}) == "Épargne versée"
    assert series.libelle(base, {"genre": "livret", "id": epargne.lister_livrets(base)[0]["id"]}) == "Livret de test"


# --- le chiffre ----------------------------------------------------------------------------------------------------

def test_chiffre_mois_en_cours_compare_au_meme_jour(base):
    _op(base, "2025-06-10", "Alimentation", 1200, sous="Courses")
    _op(base, "2025-06-20", "Alimentation", 9000, sous="Courses")        # après le même jour : pas compté
    c = series.chiffre(base, {"genre": "categorie", "nom": "Alimentation"}, "mois", AUJOURDHUI)
    assert (c["valeur"], c["precedente"]) == (1800, 1200)
    assert c["evolution"] == pytest.approx(0.5)
    assert (c["du"], c["au"], c["du_avant"], c["au_avant"]) == ("2026-06-01", "2026-06-15", "2025-06-01", "2025-06-15")


def test_chiffre_periodes(base):
    e = {"genre": "categorie", "nom": "Alimentation"}
    assert series.chiffre(base, e, "mois_dernier", AUJOURDHUI)["du"] == "2026-05-01"
    assert series.chiffre(base, e, "mois_dernier", AUJOURDHUI)["au"] == "2026-05-31"
    annee = series.chiffre(base, e, "annee", AUJOURDHUI)
    assert (annee["valeur"], annee["precedente"]) == (13800, 4100)
    douze = series.chiffre(base, e, "12", AUJOURDHUI)
    assert (douze["du"], douze["au"]) == ("2025-07-01", "2026-06-15")


def test_chiffre_29_fevrier(base):
    c = series.chiffre(base, {"genre": "ensemble", "nom": "depenses"}, "mois", date(2028, 2, 29))
    assert (c["du_avant"], c["au_avant"]) == ("2027-02-01", "2027-02-28")


def test_chiffre_sans_comparaison(base):
    c = series.chiffre(base, {"genre": "categorie", "nom": "Salaire"}, "mois_dernier", date(2026, 3, 5))
    assert (c["valeur"], c["precedente"], c["evolution"]) == (250000, 0, None)


def test_chiffre_livret_et_introuvable(base):
    livret = epargne.lister_livrets(base)[0]["id"]
    c = series.chiffre(base, {"genre": "livret", "id": livret}, "mois", AUJOURDHUI)
    assert c["valeur"] == 115000 and c["precedente"] is None and c["evolution"] is None
    assert series.chiffre(base, {"genre": "charge", "id": 999}, "mois", AUJOURDHUI)["introuvable"] is True


def test_disponibles(base):
    d = series.disponibles(base)
    assert [e["nom"] for e in d["ensemble"]] == ["revenus", "depenses", "solde", "epargne"]
    assert {"nom": "Alimentation", "type": "Dépense"} in d["categories"]
    assert {"categorie": "Alimentation", "nom": "Courses"} in d["sous_categories"]
    assert d["charges"][0]["libelle"] == "Assurance Exemple"
    assert d["livrets"][0]["libelle"] == "Livret de test"
