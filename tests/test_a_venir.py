"""Ce qui reste à venir (docs/reference/a-venir.md) : prélèvements en retard ou en avance, relevé de chaque compte,
crédits sans charge, passage d'une année à l'autre."""
from datetime import date

import pytest

from pecule import credits, echeancier, journal, personnes, prevision, recurrent, surveillance, tableau_de_bord, taux_charges
from pecule.projection import projeter, revenus_a_venir

COMPTE, CARTE = "Compte Exemple", "Carte Exemple"


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO comptes (nom, nature, numero_compte, numero_carte) VALUES"
                 " (?, 'courant', '00012345678', NULL), (?, 'carte', NULL, '1111')", (COMPTE, CARTE))
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs, premier_mois) VALUES"
                 " ('Mensuel', 12, 1, NULL), ('Annuel', 1, 0, NULL), ('Trimestriel', 4, 0, NULL)")
    conn.execute("INSERT INTO categories (nom, type, nature, budget_variable, ordre) VALUES"
                 " ('Salaires', 'Revenu', NULL, 0, 1), ('Logement', 'Dépense', 'Besoin', 0, 2),"
                 " ('Courses', 'Dépense', 'Besoin', 1, 3), ('Livrets', 'Dépense', 'Épargne', 0, 4)")
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 100000)", (COMPTE,))
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, jour, libelle, montant, *, genre="Dépense", compte=COMPTE, categorie="Logement", reglement=None):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, date_reglement)"
                 " VALUES (?, ?, ?, ?, ?, ?, ?)", (jour, genre, categorie, libelle, montant, compte, reglement))


def _releve(conn, fin, source="Compte 00012345678", debut="2026-01-01"):
    conn.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant, fichier)"
                 " VALUES (?, ?, ?, ?, 0, 0, 'x')", (fin, source, debut, fin))


def _loyer(conn, jour, *, libelle_bancaire="LOYER EXEMPLE", montant=80000, periodicite="Mensuel", premier_mois=None):
    return conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire,"
                        " premier_mois) VALUES ('Loyer Exemple', ?, ?, ?, 'Logement', ?, ?)",
                        (montant, periodicite, jour, libelle_bancaire, premier_mois)).lastrowid


def _loyers_passes(conn, jour="05", mois=("2026-09", "2026-10", "2026-11")):
    for m in mois:
        _op(conn, f"{m}-{jour}", "PRLV LOYER EXEMPLE", 80000)


def _dates(p):
    return [(a["date"], a["libelle"]) for a in p["a_venir"]]


# --- le relevé de chaque compte --------------------------------------------------------------------------------------

def test_chaque_compte_a_la_date_de_son_releve(conn, qui):
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    assert journal.derniere_date(conn) == "2026-12-20"
    assert journal.derniere_date_du_compte(conn, COMPTE) == "2026-12-10"
    assert journal.derniere_date_du_compte(conn, CARTE) == "2026-12-20"


def test_compte_sans_numero_reprend_le_dernier_releve_de_compte(conn, qui):
    conn.execute("UPDATE comptes SET numero_compte = NULL")
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    assert journal.derniere_date_du_compte(conn, COMPTE) == "2026-12-10"


def test_sans_releve_la_date_du_journal(conn, qui):
    _op(conn, "2026-12-03", "X", 100)
    assert journal.derniere_date_du_compte(conn, COMPTE) == "2026-12-03"


def test_un_releve_de_carte_plus_recent_ne_fait_pas_disparaitre_les_charges_du_compte(conn, qui):
    _loyers_passes(conn, "15")
    _loyer(conn, 15)
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    p = projeter(conn, COMPTE, date(2026, 12, 20))
    assert p["frontiere"] == "2026-12-10" and _dates(p) == [("2026-12-15", "Loyer Exemple")]


def test_une_charge_payee_par_carte_et_deja_au_releve_de_carte_n_est_pas_comptee_deux_fois(conn, qui):
    for m in ("2026-10", "2026-11"):
        _op(conn, f"{m}-15", "CB LOYER EXEMPLE", 80000, compte=CARTE, reglement=f"{m}-28")
    _op(conn, "2026-12-15", "CB LOYER EXEMPLE", 80000, compte=CARTE, reglement="2026-12-28")
    _loyer(conn, 15)
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    p = projeter(conn, COMPTE, date(2026, 12, 20))
    assert (p["charges_a_venir"], p["debits_a_venir"]) == (0, 80000)


# --- en retard, en avance --------------------------------------------------------------------------------------------

def test_prelevement_en_retard_toujours_attendu(conn, qui):
    _loyers_passes(conn)
    _loyer(conn, 5)
    _releve(conn, "2026-12-06")
    p = projeter(conn, COMPTE, date(2026, 12, 7))
    assert _dates(p) == [("2026-12-07", "Loyer Exemple")]             # prévu le 5, pas vu au relevé du 6
    assert p["fin_de_mois"] == 100000 - 4 * 80000


def test_prelevement_en_avance_compte_une_seule_fois(conn, qui):
    _loyers_passes(conn, "12")
    _op(conn, "2026-12-10", "PRLV LOYER EXEMPLE", 80000)
    _loyer(conn, 12)
    _releve(conn, "2026-12-10")
    p = projeter(conn, COMPTE, date(2026, 12, 11))
    assert p["a_venir"] == [] and p["fin_de_mois"] == 100000 - 4 * 80000


def test_un_retard_de_plus_de_dix_jours_n_est_plus_attendu(conn, qui):
    _loyers_passes(conn)
    _loyer(conn, 5)
    _releve(conn, "2026-12-16")
    assert projeter(conn, COMPTE, date(2026, 12, 16))["a_venir"] == []


def test_charge_jamais_vue_au_journal_garde_sa_date(conn, qui):
    _loyer(conn, 5, libelle_bancaire="")
    _op(conn, "2026-12-06", "AUTRE CHOSE", 100)
    _releve(conn, "2026-12-06")
    assert projeter(conn, COMPTE, date(2026, 12, 7))["a_venir"] == []     # rien ne dit qu'elle est en retard


def test_charge_nouvelle_dont_le_libelle_bancaire_n_a_encore_rien_donne(conn, qui):
    _loyer(conn, 5)                                                 # libellé bancaire donné, premier prélèvement en retard
    _op(conn, "2026-12-06", "AUTRE CHOSE", 100)
    _releve(conn, "2026-12-06")
    assert _dates(projeter(conn, COMPTE, date(2026, 12, 7))) == [("2026-12-07", "Loyer Exemple")]


def test_charge_sans_jour_comptee_au_dernier_jour_comme_dans_la_prevision(conn, qui):
    _loyer(conn, None, libelle_bancaire="")
    _releve(conn, "2026-12-10")
    p = projeter(conn, COMPTE, date(2026, 12, 12))
    assert _dates(p) == [("2026-12-31", "Loyer Exemple")] and p["sans_jour"] == ["Loyer Exemple"]
    assert p["fin_de_mois"] == prevision.calculer(conn, 2026, date(2026, 12, 12))["totaux"]["solde_cumule"][11] == 20000


def test_prelevement_du_31_passe_debut_janvier(conn, qui):
    _loyers_passes(conn, "30")
    _loyer(conn, 31)
    _releve(conn, "2026-12-31")
    p = projeter(conn, COMPTE, date(2027, 1, 2))
    assert _dates(p) == [("2027-01-01", "Loyer Exemple"), ("2027-01-31", "Loyer Exemple")]


def test_prelevement_du_1er_passe_la_veille(conn, qui):
    _loyers_passes(conn, "01")
    _op(conn, "2026-11-30", "PRLV LOYER EXEMPLE", 80000)
    _loyer(conn, 1)
    _releve(conn, "2026-11-30")
    assert projeter(conn, COMPTE, date(2026, 12, 3))["a_venir"] == []


def test_un_achat_au_meme_libelle_mais_d_un_autre_montant_ne_compte_pas(conn, qui):
    _loyers_passes(conn, "15")
    _op(conn, "2026-12-08", "PRLV LOYER EXEMPLE FRAIS", 1200)
    _loyer(conn, 15)
    _releve(conn, "2026-12-10")
    assert _dates(projeter(conn, COMPTE, date(2026, 12, 11))) == [("2026-12-15", "Loyer Exemple")]


def test_deux_charges_du_meme_organisme(conn, qui):
    for m in ("2026-10", "2026-11"):
        _op(conn, f"{m}-05", "PRLV ASSUREUR EXEMPLE", 3000)
        _op(conn, f"{m}-20", "PRLV ASSUREUR EXEMPLE", 9000)
    _op(conn, "2026-12-05", "PRLV ASSUREUR EXEMPLE", 3000)
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire) VALUES"
                 " ('Auto', 3000, 'Mensuel', 5, 'Logement', 'ASSUREUR EXEMPLE'),"
                 " ('Maison', 9000, 'Mensuel', 20, 'Logement', 'ASSUREUR EXEMPLE')")
    _releve(conn, "2026-12-10")
    assert _dates(projeter(conn, COMPTE, date(2026, 12, 11))) == [("2026-12-20", "Maison")]


def test_salaire_en_retard_toujours_attendu(conn, qui):
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, categorie, libelle_bancaire) VALUES"
                 " ('Salaire Exemple', 200000, 'Mensuel', 5, 'Salaires', 'EMPLOYEUR EXEMPLE')")
    for m in ("2026-10", "2026-11"):
        _op(conn, f"{m}-05", "VIR EMPLOYEUR EXEMPLE", 200000, genre="Revenu", categorie="Salaires")
    _releve(conn, "2026-12-08")
    p = projeter(conn, COMPTE, date(2026, 12, 9))
    assert p["revenus_a_venir"] == 200000 and _dates(p) == [("2026-12-09", "Salaire Exemple")]
    assert revenus_a_venir(conn, 2026, date(2026, 12, 9))[11]["montant"] == 200000


def _salaire(conn, jour, *mois_et_jours):
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, categorie, libelle_bancaire) VALUES"
                 " ('Salaire Exemple', 200000, 'Mensuel', ?, 'Salaires', 'EMPLOYEUR EXEMPLE')", (jour,))
    for quand in mois_et_jours:
        _op(conn, f"2026-{quand}", "VIR EMPLOYEUR EXEMPLE", 200000, genre="Revenu", categorie="Salaires")


def test_salaire_de_novembre_arrive_en_decembre_celui_de_decembre_reste_attendu(conn, qui):
    _salaire(conn, 28, "09-28", "10-28", "12-02")
    _releve(conn, "2026-12-05")
    assert _dates(projeter(conn, COMPTE, date(2026, 12, 6))) == [("2026-12-28", "Salaire Exemple")]


def test_salaire_verse_loin_du_jour_indique_ne_compte_pas_deux_fois(conn, qui):
    _salaire(conn, 28, "10-03", "11-03", "12-03")               # la fiche dit le 28, il arrive le 3
    _releve(conn, "2026-12-05")
    assert projeter(conn, COMPTE, date(2026, 12, 6))["a_venir"] == []


def test_echeance_d_echelonne_reconnue_au_journal(conn, qui):
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-11-12', 'Logement')")
    _op(conn, "2026-11-12", "PRLV MAGASIN EXEMPLE", 10000)
    _op(conn, "2026-12-10", "PRLV MAGASIN EXEMPLE", 10000)
    _releve(conn, "2026-12-10")
    assert projeter(conn, COMPTE, date(2026, 12, 11))["a_venir"] == []


def test_journal_arrete_le_mois_d_avant_les_jours_manquants_comptent(conn, qui):
    _loyers_passes(conn, "28", mois=("2026-09", "2026-10"))
    _loyer(conn, 28)
    _releve(conn, "2026-11-25")
    p = projeter(conn, COMPTE, date(2026, 12, 3))
    assert p["solde_debut"] == 100000 - 3 * 80000                   # celui du 28 novembre n'est pas encore importé
    assert _dates(p) == [("2026-12-28", "Loyer Exemple")]


def test_surveillance_suit_le_releve_du_compte_de_la_charge(conn, qui):
    _loyers_passes(conn, "15")
    _loyer(conn, 15)
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    assert surveillance.calculer(conn)["attendues"] == []
    _releve(conn, "2026-12-20")
    assert [a["libelle"] for a in surveillance.calculer(conn)["attendues"]] == ["Loyer Exemple"]


# --- les crédits sans charge -----------------------------------------------------------------------------------------

def _credit(conn, **champs):
    return credits.enregistrer(conn, None, **{"nom": "Réserve Exemple", "famille": "consommation", "restant_du": 30000,
                                              "restant_au": "2026-12-01", "mensualite": 10000, "taux": 0.0,
                                              "prochaine_date": "2027-01-05", **champs})


def test_un_credit_sans_charge_entre_dans_la_projection(conn, qui):
    aujourdhui = date.today()                                       # les crédits se comptent toujours au jour même
    suivant = echeancier.plus_mois(aujourdhui.replace(day=5), 1)
    _credit(conn, restant_au=aujourdhui.isoformat(), prochaine_date=suivant.isoformat())
    _releve(conn, aujourdhui.isoformat())
    p = projeter(conn, COMPTE, aujourdhui, (suivant.year, suivant.month))
    assert _dates(p) == [(suivant.isoformat(), "Crédit : Réserve Exemple")] and p["charges_a_venir"] == 10000


def test_un_credit_paye_par_une_charge_n_est_pas_compte_deux_fois(conn, qui):
    _credit(conn, libelle_bancaire="RESERVE EXEMPLE")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire) VALUES"
                 " ('Réserve', 10000, 'Mensuel', 5, 'Logement', 'RESERVE EXEMPLE')")
    e = echeancier.du_au_mois(conn, 2027, 1, quoi="charges", pour="projection")
    assert [(x.origine, x.montant) for x in e] == [("charge", 10000)]


# --- d'une année à l'autre -------------------------------------------------------------------------------------------

def test_la_prevision_de_l_annee_suivante_reprend_les_reglages(conn, qui):
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 60000)
    r = prevision.calculer(conn, 2027, date(2026, 12, 21))
    courses = next(l for l in r["lignes"] if l["categorie"] == "Courses")
    assert courses["valeurs"] == [60000] * 12 and (courses["reglage"], courses["repris_de"]) == (60000, 2026)
    assert r["a_preparer"] == {"depuis": 2026, "budgets": 1, "revenus": 0}
    prevision.regler_poste(conn, None, 2027, "budget", "Courses", 65000)
    r = prevision.calculer(conn, 2027, date(2026, 12, 21))
    courses = next(l for l in r["lignes"] if l["categorie"] == "Courses")
    assert (courses["reglage"], courses["repris_de"]) == (65000, None) and r["a_preparer"] is None


def _salaire_irregulier(conn):
    rid = conn.execute("INSERT INTO revenus (libelle, montant, periodicite, variable, jour, categorie) VALUES"
                       " ('Salaire Exemple', 200000, 'Mensuel', 1, 28, 'Salaires')").lastrowid
    recurrent.enregistrer_mois(conn, None, rid, 2026, [None] * 4 + [500000, 400000] + [None] * 4 + [400000, 450000])
    return rid


def test_les_primes_de_l_annee_sont_reprises_l_annee_suivante(conn, qui):
    rid = _salaire_irregulier(conn)
    _loyer(conn, 5)
    t = taux_charges.calculer(conn, date(2027, 1, 2))
    assert t["pics"] == [5, 6, 11, 12] and t["ordinaires"] is not None
    m = recurrent.mois_du_revenu(conn, rid, 2027)
    assert m["montants"][4] == 500000 and m["repris_de"] == 2026
    assert recurrent.mois_du_revenu(conn, rid, 2026)["repris_de"] is None


def test_preparer_l_annee_copie_les_budgets_et_les_primes(conn, qui):
    rid = _salaire_irregulier(conn)
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 60000)
    assert prevision.preparer(conn, qui, 2027) == {"budgets": 1, "revenus": 1}
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 1000)       # 2026 change, 2027 garde ses montants
    r = prevision.calculer(conn, 2027, date(2026, 12, 21))
    assert next(l for l in r["lignes"] if l["categorie"] == "Courses")["reglage"] == 60000
    assert recurrent.mois_du_revenu(conn, rid, 2027)["repris_de"] is None and r["a_preparer"] is None
    assert prevision.preparer(conn, qui, 2027) == {"budgets": 0, "revenus": 0}


def test_effacer_un_montant_repris_ne_le_fait_pas_revenir(conn, qui):
    rid = _salaire_irregulier(conn)
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 60000)
    prevision.regler_poste(conn, None, 2027, "budget", "Courses", None)                 # case vidée : 0, pas 600 €
    r = prevision.calculer(conn, 2027, date(2026, 12, 21))
    assert next(l for l in r["lignes"] if l["categorie"] == "Courses")["valeurs"] == [0] * 12
    recurrent.enregistrer_mois(conn, None, rid, 2027, [None] * 12)                      # plus de prime en 2027
    assert echeancier.montant_revenu(conn.execute("SELECT * FROM revenus").fetchone(), 5,
                                     echeancier.mois_prevus(conn, 2027).get(rid), echeancier.periodicites(conn)) == 200000
    assert prevision.calculer(conn, 2027, date(2026, 12, 21))["a_preparer"] is None
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", None)                 # rien avant 2026 : effacé
    assert conn.execute("SELECT count(*) FROM prevision_reglages WHERE annee = 2026").fetchone()[0] == 0


def test_reste_a_vivre_de_l_annee_en_debut_d_annee(conn, qui):
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, categorie) VALUES"
                 " ('Salaire Exemple', 200000, 'Mensuel', 28, 'Salaires')")
    _loyer(conn, 5)
    _releve(conn, "2027-01-02")
    i = tableau_de_bord.indicateurs(conn, 2027, date(2027, 1, 2))
    assert i["reste_a_vivre"] == 200000 - 80000 and i["reste_a_vivre_estime"] is True
    _op(conn, "2025-03-28", "SALAIRE", 1200000, genre="Revenu", categorie="Salaires")
    i = tableau_de_bord.indicateurs(conn, 2025, date(2027, 1, 2))
    assert i["reste_a_vivre"] == 100000 - 80000 and i["reste_a_vivre_estime"] is False


# --- le mois en cours ------------------------------------------------------------------------------------------------

def _decembre(conn):
    """1 200 € de salaire attendu le 28, 800 € de loyer passés, 100 € de courses faites sur 600 € prévus."""
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, categorie) VALUES"
                 " ('Salaire Exemple', 200000, 'Mensuel', 28, 'Salaires')")
    _loyers_passes(conn, mois=("2026-11", "2026-12"))
    _loyer(conn, 5)
    _op(conn, "2026-12-08", "COURSES", 10000, categorie="Courses")
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 60000)
    prevision.regler_poste(conn, None, 2026, "autres_revenus", "", 200000)
    _releve(conn, "2026-12-10")


def test_le_reste_des_budgets_compte_dans_la_projection_du_mois(conn, qui):
    _decembre(conn)
    p = projeter(conn, COMPTE, date(2026, 12, 12))
    assert p["budgets_a_venir"] == 50000 and p["fin_de_mois"] == 100000 - 160000 - 10000 + 200000 - 50000
    assert p["jours"][9]["budgets_prevus"] == 0 and p["jours"][10]["budgets_prevus"] > 0     # à partir du 11
    assert p["reste_a_vivre"]["montant"] == p["fin_de_mois"] + 50000       # ce qu'on peut dépenser, budgets compris


def test_prevision_et_projection_donnent_le_meme_solde_en_fin_de_mois(conn, qui):
    _decembre(conn)
    fin = projeter(conn, COMPTE, date(2026, 12, 12))["fin_de_mois"]
    r = prevision.calculer(conn, 2026, date(2026, 12, 12))
    assert r["totaux"]["solde_cumule"][11] == fin == r["synthese"]["fin_annee"]
    janvier = prevision.calculer(conn, 2027, date(2026, 12, 12))
    assert janvier["synthese"]["depart"] == fin
    assert janvier["totaux"]["solde_cumule"][0] == projeter(conn, COMPTE, date(2026, 12, 12), (2027, 1))["fin_de_mois"]


def test_une_saisie_sur_le_mois_en_cours_change_le_solde_prevu(conn, qui):
    _decembre(conn)
    avant = prevision.calculer(conn, 2026, date(2026, 12, 12))["totaux"]["solde_cumule"][11]
    prevision.saisir(conn, qui, 2026, "budget", "Courses", 12, 80000, aujourd_hui=date(2026, 12, 12))
    prevision.saisir(conn, qui, 2026, "autres_revenus", "", 12, 230000, aujourd_hui=date(2026, 12, 12))
    apres = prevision.calculer(conn, 2026, date(2026, 12, 12))["totaux"]["solde_cumule"][11]
    assert apres - avant == 30000 - 20000


def test_taux_d_epargne_prevu_du_mois_et_de_l_annee(conn, qui):
    _decembre(conn)
    d = tableau_de_bord.douze_mois(conn, 2026, COMPTE, date(2026, 12, 12))
    dec = d["mois"][11]
    assert (dec["solde"], dec["taux"]) == (-90000, None)
    assert (dec["revenus_a_venir"], dec["depenses_a_venir"]) == (200000, 50000)
    assert dec["solde_prevu"] == 60000 and dec["taux_prevu"] == pytest.approx(0.3)
    assert d["mois"][10]["solde_prevu"] is None and d["mois"][10]["taux_prevu"] is None
    assert d["total"]["solde_prevu"] == 60000 - 80000 and d["total"]["taux_prevu"] == pytest.approx(-0.1)
    i = tableau_de_bord.indicateurs(conn, 2026, date(2026, 12, 12))
    assert i["taux_epargne_prevu"] == pytest.approx(-0.1) and i["taux_epargne"] is None


def test_l_argent_verse_sur_un_livret_compte_comme_de_l_epargne(conn, qui):
    _op(conn, "2026-03-01", "SALAIRE", 200000, genre="Revenu", categorie="Salaires")
    _op(conn, "2026-03-05", "LOYER", 120000)
    _op(conn, "2026-03-10", "VIR LIVRET", 50000, categorie="Livrets")
    _op(conn, "2026-03-20", "VIR DU LIVRET", 10000, genre="Revenu", categorie="Livrets")
    i = tableau_de_bord.indicateurs(conn, 2026, date(2027, 2, 1))
    assert i["solde"] == 210000 - 170000 and i["taux_epargne"] == pytest.approx(80000 / 200000)
    assert tableau_de_bord.douze_mois(conn, 2026, COMPTE, date(2027, 2, 1))["mois"][2]["taux"] == pytest.approx(0.4)
    from pecule import bilan
    assert bilan.calculer(conn, "2026-03")["chiffres"]["taux_epargne"] == pytest.approx(0.4)


# --- les centimes ----------------------------------------------------------------------------------------------------

def test_les_echeances_d_un_paiement_en_plusieurs_fois_font_le_total():
    e = {"premiere_echeance": "2026-01-10", "montant_total": 10000, "echeances": 3}
    assert [m for _, m in echeancier.echeances_echelonne(e)] == [3334, 3333, 3333]
    e = {"premiere_echeance": "2026-01-10", "montant_total": 20000, "echeances": 3}
    assert [m for _, m in echeancier.echeances_echelonne(e)] == [6666, 6667, 6667]


def test_le_reste_d_un_paiement_en_plusieurs_fois_suit_ses_echeances():
    from pecule import echelonnes
    e = {"premiere_echeance": "2026-01-10", "montant_total": 10000, "echeances": 3}
    assert [echelonnes.etat(e, date(2026, m, 15))["reste"] for m in (1, 2, 3)] == [6666, 3333, 0]
    assert echelonnes.etat(e, date(2026, 1, 1))["reste"] == 10000
