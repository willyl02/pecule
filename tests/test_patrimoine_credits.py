"""Le restant dû des crédits dans le patrimoine, et la projection en trois scénarios. Données inventées."""
import json
from datetime import date

import pytest

from pecule import credits, epargne, patrimoine, referentiels

FINS = [date(2025, 11, 30), date(2025, 12, 31), date(2026, 1, 31), date(2026, 5, 31), date(2026, 6, 30), date(2026, 7, 31),
        date(2026, 12, 31)]
REPERE = date(2026, 6, 30)


def _credit(conn, nom="Prêt Exemple", **champs):
    base = {"famille": "consommation", "restant_du": 60000, "restant_au": "2026-06-15", "mensualite": 10000, "jour": 10,
            "taux": 0.0}
    return credits.enregistrer(conn, None, nom=nom, **{**base, **champs})


def _restants(conn, jours=FINS, repere=REPERE):
    return [c["valeurs"] for c in credits.restants(conn, jours, repere)]


# --- le restant dû à une date -----------------------------------------------------------------------------------------

def test_restant_passe_et_a_venir(conn):
    _credit(conn, capital_emprunte=120000, debut="2025-12-20")
    assert _restants(conn) == [[0, 120000, 110000, 70000, 60000, 50000, 0]]


def test_sans_date_de_debut_le_credit_commence_a_son_capital(conn):
    _credit(conn, capital_emprunte=120000)
    assert _restants(conn) == [[0, 120000, 110000, 70000, 60000, 50000, 0]]


def test_debut_deduit_de_la_fin_et_de_la_duree(conn):
    _credit(conn, fin="2026-12-20", duree_mois=12)
    assert _restants(conn)[0][:3] == [0, 120000, 110000]


def test_sans_rien_on_remonte_les_echeances(conn):
    _credit(conn)
    assert _restants(conn)[0][:4] == [130000, 120000, 110000, 70000]


def test_avec_des_interets_l_aller_et_le_retour_se_rejoignent(conn):
    fins = [date(2026, m, 28) for m in range(1, 13)]
    _credit(conn, "A", restant_du=1000000, restant_au="2026-01-01", mensualite=30000, taux=0.036)
    [aller] = _restants(conn, fins)
    _credit(conn, "B", restant_du=aller[-1], restant_au="2026-12-28", mensualite=30000, taux=0.036)
    retour = _restants(conn, fins)[1]
    assert all(abs(x - y) <= 12 for x, y in zip(aller, retour, strict=True)) and retour[0] > retour[-1]


def test_anticipe_deja_compte_dans_le_restant(conn):
    i = _credit(conn, capital_emprunte=120000, debut="2025-01-05")
    credits.ajouter_anticipe(conn, None, i, date="2026-06-12", montant=30000, effet="duree", surveiller=False)
    assert _restants(conn)[0][3:5] == [100000, 60000]       # fin mai : l'échéance de juin et l'anticipé en plus


def test_reserve_utilisee_deux_fois(conn):
    i = _credit(conn, famille="renouvelable", plafond=300000, restant_du=50000, restant_au="2026-04-15")
    credits.utiliser_reserve(conn, None, i, aujourdhui=REPERE, date="2026-06-20", montant=100000, mensualite=20000,
                             charges=False)
    # fin mai, l'ancien échéancier (50 000 moins une échéance) ; fin juin, l'ancien solde et ce qui a été utilisé
    assert _restants(conn)[0][3:] == [40000, 130000, 110000, 10000]


def test_reserve_payee_par_ses_achats(conn):
    i = _credit(conn, famille="renouvelable", plafond=300000, mensualite=0, restant_du=0, restant_au=None, jour=None)
    for nom, debut, restant in (("Achat 1", "2026-01-05", 20000), ("Achat 2", "2026-06-20", 40000)):
        _credit(conn, nom, parent_id=i, restant_du=restant, restant_au="2026-06-25", debut=debut, capital_emprunte=70000)
    assert _restants(conn) == [[0, 0, 70000, 30000, 60000, 40000, 0]]


def test_credit_solde(conn):
    _credit(conn, restant_du=0, restant_au="2026-06-15", capital_emprunte=30000, fin="2026-01-10", duree_mois=3)
    assert _restants(conn) == [[20000, 10000, 0, 0, 0, 0, 0]]


def test_restant_sans_date(conn):
    _credit(conn, restant_au=None)
    assert _restants(conn)[0][3:6] == [70000, 60000, 50000]


# --- dans le patrimoine -------------------------------------------------------------------------------------------------

def _op(conn, jour, genre, montant, categorie="", sous_categorie=""):
    return conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, categorie, sous_categorie)"
                        " VALUES (?, ?, 'OPERATION EXEMPLE', ?, 'Compte Exemple', ?, ?)",
                        (jour, genre, montant, categorie, sous_categorie)).lastrowid


@pytest.fixture
def base(conn):
    """Onze mois de journal : 2 000 € de revenus et 1 700 € de dépenses par mois, dont 100 € vers un livret."""
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES ('Compte Exemple', 100000)")
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Épargne", type="Revenu / Dépense",
                                             nature="Épargne", budget_variable=False)
    referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom="Livret Exemple")
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne",
                                        sous_categorie="Livret Exemple", taux=0.02)
    epargne.regler_soldes(conn, None, livret, 2026, solde_debut=500000, solde_releve=None)
    for m in range(1, 12):
        _op(conn, f"2026-{m:02d}-02", "Revenu", 200000)
        _op(conn, f"2026-{m:02d}-03", "Dépense", 160000)
        _op(conn, f"2026-{m:02d}-04", "Dépense", 10000, "Épargne", "Livret Exemple")
    conn.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant) VALUES"
                 " ('2026-12-01', 'Banque', '2026-11-01', '2026-11-30', 3, 0)")
    return conn


def test_les_credits_entrent_tout_seuls(base):
    _credit(base, restant_du=90000, restant_au="2026-11-15", capital_emprunte=120000)
    _credit(base, "Prêt fini", restant_du=0, restant_au="2026-02-01", mensualite=0)
    r = patrimoine.calculer(base)
    fin = r["actuel"]
    assert (fin["dettes"], fin["dont_credits"]) == (90000, 90000)
    assert fin["net"] == fin["comptes"] + fin["livrets"] - 90000
    assert [m["dettes"] for m in r["mois"]][-4:] == [120000, 110000, 100000, 90000] and r["mois"][0]["dettes"] == 0
    assert r["credits"] == {"comptes": True, "a_dire": [], "lignes": [{"id": 1, "nom": "Prêt Exemple", "restant": 90000}]}


def test_sans_credit_rien_ne_change(base):
    r = patrimoine.calculer(base)
    assert r["credits"] == {"comptes": False, "a_dire": [], "lignes": []} and r["actuel"]["dont_credits"] == 0


def test_une_dette_saisie_a_la_main_n_est_pas_comptee_deux_fois(base):
    dette = patrimoine.enregistrer_element(base, None, id=None, nom="Mon prêt", genre="dette")
    patrimoine.enregistrer_valeur(base, None, dette, date="2026-01-01", valeur=95000)
    _credit(base, restant_du=90000, restant_au="2026-11-15")
    r = patrimoine.calculer(base)                        # on ne sait pas encore : la dette saisie compte seule
    assert r["credits"]["a_dire"] == [{"id": dette, "nom": "Mon prêt"}] and not r["credits"]["comptes"]
    assert r["actuel"]["dettes"] == 95000
    patrimoine.dire_si_credit(base, None, dette, True)
    r = patrimoine.calculer(base)
    assert r["actuel"]["dettes"] == 90000 and r["elements"][0]["dans_credits"] is True
    patrimoine.dire_si_credit(base, None, dette, False)
    assert patrimoine.calculer(base)["actuel"]["dettes"] == 185000


def test_une_dette_ajoutee_apres_les_credits_en_est_une_autre(base):
    _credit(base)
    i = patrimoine.enregistrer_element(base, None, id=None, nom="Dette familiale", genre="dette")
    patrimoine.enregistrer_valeur(base, None, i, date="2026-01-01", valeur=5000)
    assert patrimoine.calculer(base)["credits"]["a_dire"] == []
    bien = patrimoine.enregistrer_element(base, None, id=None, nom="Maison Exemple", genre="bien")
    with pytest.raises(ValueError, match="Seule une dette"):
        patrimoine.dire_si_credit(base, None, bien, True)
    with pytest.raises(ValueError, match="n'existe plus"):
        patrimoine.dire_si_credit(base, None, 999, True)


# --- la projection ------------------------------------------------------------------------------------------------------

def _projeter(conn, **r):
    return patrimoine.projeter(conn, patrimoine.reglages(json.dumps(r)))


def test_le_rythme_vient_du_journal(base):
    r = _projeter(base, annees=1)
    # 2 000 € - 1 700 € sur le compte, et 100 € sur le livret
    assert r["rythme"] == {"montant": 40000, "mois": 11, "du": "2026-01", "au": "2026-11"} and r["mensuel"] == 40000
    i = _credit(base)
    op = _op(base, "2026-05-10", "Dépense", 220000)      # un remboursement anticipé : il ne revient pas chaque mois
    a = credits.ajouter_anticipe(base, None, i, date="2026-05-10", montant=220000, effet="duree", surveiller=False)
    base.execute("UPDATE credits_anticipes SET operation_id = ? WHERE id = ?", (op, a))
    assert _projeter(base, annees=1)["rythme"]["montant"] == 40000


def test_trois_scenarios(base):
    r = _projeter(base, annees=1, mensuel=20000, ecart=5000)
    a = r["depart"]
    assert (r["au"], len(r["points"]), r["points"][0]["mois"], r["points"][-1]["mois"]) == ("2026-11-30", 12, "2026-12", "2027-11")
    interets = round(a["livrets"] * 0.02)
    assert [r["points"][-1][k] for k in ("prudent", "milieu", "haut")] == [
        a["net"] + interets + 12 * x for x in (15000, 20000, 25000)]
    assert r["passe"][-1] == {"mois": "2026-11", "net": a["net"]} and r["taux_livrets"] == 0.02


def test_les_credits_baissent_et_liberent_leur_mensualite(base):
    _credit(base, restant_du=30000, restant_au="2026-11-15")             # fini en février 2027
    sans, avec = (_projeter(base, annees=1, mensuel=0, ecart=0, liberees=x) for x in (False, True))
    assert [p["dettes"] for p in sans["points"]][:4] == [20000, 10000, 0, 0]
    assert (sans["fin_credits"], sans["liberable"]) == ("2027-02", 10000)
    # de mars à novembre 2027, neuf mensualités mises de côté
    assert avec["points"][-1]["milieu"] - sans["points"][-1]["milieu"] == 90000
    assert avec["points"][2]["milieu"] == sans["points"][2]["milieu"]


def test_biens_qui_prennent_de_la_valeur_et_retour_en_positif(base):
    bien = patrimoine.enregistrer_element(base, None, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(base, None, bien, date="2026-01-01", valeur=1000000)
    r = _projeter(base, annees=1, mensuel=0, ecart=0, biens=0.05)
    assert r["points"][-1]["milieu"] == r["depart"]["net"] + 50000 + round(r["depart"]["livrets"] * 0.02)
    assert r["positif"] is None
    _credit(base, restant_du=3000000, restant_au="2026-11-15", mensualite=100000)
    r = _projeter(base, annees=3, mensuel=0, ecart=0)
    assert r["depart"]["net"] < 0 and r["positif"] == next(p["mois"] for p in r["points"] if p["milieu"] >= 0)


def test_journal_trop_court_ou_vide(conn):
    r = _projeter(conn)
    assert (r["points"], r["rythme"], r["depart"]) == ([], None, None)
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    _op(conn, "2026-01-05", "Revenu", 1000)
    r = _projeter(conn, annees=1)
    assert (r["rythme"], r["mensuel"], len(r["points"])) == (None, 0, 12)


@pytest.mark.parametrize("texte", ["pas du json", '{"annees": 7}', '{"mensuel": "100"}', '{"ecart": -1}', '{"biens": 3}',
                                   '{"liberees": 1}', "[1]"])
def test_reglages_refuses(texte):
    with pytest.raises(ValueError, match="réglages de la projection"):
        patrimoine.reglages(texte)


def test_reglages_d_origine():
    assert patrimoine.reglages(None) == patrimoine.DEFAUTS
