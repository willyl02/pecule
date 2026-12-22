"""Projection du mois en cours (docs/reference/tableau-de-bord.md § 4)."""
from datetime import date

import pytest

from pecule import personnes
from pecule.projection import projeter

COMPTE = "Compte courant"


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO comptes (nom, nature, decouvert) VALUES ('Compte courant', 'courant', 50000),"
                 " ('Carte 1111', 'carte', 0)")
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, jour, genre, montant, *, compte=COMPTE, reglement=None):
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, date_reglement)"
                 " VALUES (?, ?, 'X', ?, ?, ?)", (jour, genre, montant, compte, reglement))


def _charge(conn, libelle, montant, jour, *, projection=1):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, projection) VALUES (?, ?, 'Mensuel', ?, ?)",
                 (libelle, montant, jour, projection))


def _revenu(conn, libelle, montant, jour):
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour) VALUES (?, ?, 'Mensuel', ?)",
                 (libelle, montant, jour))


def _jour(p, n):
    return p["jours"][n - 1]


def test_exemple_du_mois_de_30_jours(conn, qui):
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 80000)", (COMPTE,))
    _op(conn, "2026-09-03", "Dépense", 40000)
    _op(conn, "2026-09-10", "Revenu", 10000)
    _revenu(conn, "Salaire Exemple", 245000, 28)
    _charge(conn, "Loyer Exemple", 70000, 15)
    p = projeter(conn, COMPTE, date(2026, 9, 12))
    assert (p["debut"], p["solde_debut"], p["frontiere"], len(p["jours"])) == ("2026-09-01", 80000, "2026-09-10", 30)
    assert (p["enregistre"], p["revenus_a_venir"], p["charges_a_venir"], p["debits_a_venir"]) == (
        -30000, 245000, 70000, 0)
    assert p["fin_de_mois"] == 225000 and _jour(p, 30)["solde"] == 225000
    assert (p["point_bas"], p["point_bas_le"]) == (-20000, "2026-09-15")
    assert _jour(p, 10)["solde"] == 50000 and _jour(p, 3)["enregistre"] == -40000
    assert p["decouvert"] == 50000 and p["sans_jour"] == []
    assert [(a["date"], a["libelle"], a["montant"], a["genre"]) for a in p["a_venir"]] == [
        ("2026-09-15", "Loyer Exemple", 70000, "charge"), ("2026-09-28", "Salaire Exemple", 245000, "revenu")]


def test_frontiere_est_la_derniere_date(conn, qui):
    _charge(conn, "Prélèvement Exemple", 5000, 5)
    _op(conn, "2026-09-08", "Dépense", 1000)
    p = projeter(conn, COMPTE, date(2026, 9, 20))
    assert p["frontiere"] == "2026-09-08" and p["charges_a_venir"] == 0 and _jour(p, 5)["charges_prevues"] == 0
    assert _jour(p, 8)["enregistre"] == -1000 and _jour(p, 9)["enregistre"] == 0


def test_jour_31_tombe_le_dernier_jour_de_fevrier(conn, qui):
    _charge(conn, "Abonnement Exemple", 3000, 31)
    _charge(conn, "Cotisation Exemple", 2000, 29)
    _charge(conn, "Assurance Exemple", 1000, 28)
    p = projeter(conn, COMPTE, date(2027, 2, 10))
    assert len(p["jours"]) == 28 and p["frontiere"] is None
    assert _jour(p, 28)["charges_prevues"] == 6000 and p["charges_a_venir"] == 6000
    assert {a["date"] for a in p["a_venir"]} == {"2027-02-28"}


def test_projection_journal_en_retard(conn, qui):
    _op(conn, "2026-08-25", "Revenu", 100000)
    _charge(conn, "Prélèvement Exemple", 5000, 5)
    p = projeter(conn, COMPTE, date(2026, 9, 12))
    assert p["frontiere"] == "2026-08-25" and p["solde_debut"] == 100000
    assert all(j["enregistre"] == 0 for j in p["jours"]) and _jour(p, 5)["charges_prevues"] == 5000
    assert p["fin_de_mois"] == 95000


def test_debits_differes_des_autres_comptes(conn, qui):
    _op(conn, "2026-09-03", "Dépense", 1000)                                       # frontière au 3
    _op(conn, "2026-08-20", "Dépense", 12000, compte="Carte 1111", reglement="2026-09-06")
    _op(conn, "2026-08-22", "Revenu", 2000, compte="Carte 1111", reglement="2026-09-06")   # remboursement carte
    _op(conn, "2026-08-10", "Dépense", 7000, compte="Carte 1111", reglement="2026-09-02")  # déjà réglé (≤ frontière)
    _op(conn, "2026-08-11", "Dépense", 9999, compte="Carte 1111", reglement="2026-10-06")  # mois suivant
    _op(conn, "2026-09-02", "Dépense", 500, reglement="2026-09-06")                # compte suivi : pas différé
    p = projeter(conn, COMPTE, date(2026, 9, 4))
    assert _jour(p, 6)["debits_differes"] == 10000 and p["debits_a_venir"] == 10000
    assert _jour(p, 2)["debits_differes"] == 0
    assert [(a["date"], a["montant"], a["genre"]) for a in p["a_venir"]] == [("2026-09-06", 10000, "debit_differe")]
    assert "Carte 1111" in p["a_venir"][0]["libelle"]


def test_echelonne_dans_la_projection(conn, qui):
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-07-20', 'Équipement')")
    p = projeter(conn, COMPTE, date(2026, 9, 1))
    assert _jour(p, 20)["charges_prevues"] == 10000
    assert [a["libelle"] for a in p["a_venir"]] == ["Échelonné : Magasin Exemple (3 fois)"]
    assert projeter(conn, COMPTE, date(2026, 10, 1))["charges_a_venir"] == 0


def test_charge_sans_jour_signalee(conn, qui):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite) VALUES ('Assurance Exemple', 4000, 'Mensuel')")
    _revenu(conn, "Allocation Exemple", 9000, None)
    p = projeter(conn, COMPTE, date(2026, 9, 1))
    assert p["sans_jour"] == ["Assurance Exemple", "Allocation Exemple"]
    assert (p["charges_a_venir"], p["revenus_a_venir"]) == (4000, 9000)            # au dernier jour du mois
    assert {x["date"] for x in p["a_venir"]} == {"2026-09-30"}


def test_projection_non_cochee_exclue(conn, qui):
    _charge(conn, "Hors projection", 4000, 12, projection=0)
    _charge(conn, "Dans la projection", 1000, 12)
    p = projeter(conn, COMPTE, date(2026, 9, 1))
    assert p["charges_a_venir"] == 1000


def test_sans_compte_pas_de_projection(conn, qui):
    assert projeter(conn, None, date(2026, 9, 1)) is None


# --- le reste à vivre du mois ----------------------------------------------------------------------------------------

from pecule import projection


def _pr(frontiere, fin_de_mois=84000, debut="2026-03-01"):
    return {"debut": debut, "frontiere": frontiere, "fin_de_mois": fin_de_mois}


def test_reste_a_vivre_au_milieu_du_mois():
    r = projection.reste_a_vivre(_pr("2026-03-10"), 20000)
    assert r == {"montant": 64000, "plancher": 20000, "fin_de_mois": 84000, "jours": 21, "par_jour": 3048,
                 "au": "2026-03-10", "jusqu_au": "2026-03-31"}


def test_reste_a_vivre_releve_du_mois_precedent():
    r = projection.reste_a_vivre(_pr("2026-02-27"), 20000)
    assert (r["jours"], r["par_jour"]) == (31, 2065)


def test_reste_a_vivre_sans_releve():
    assert projection.reste_a_vivre(_pr(None), 0)["jours"] == 31


def test_reste_a_vivre_mois_entierement_releve():
    r = projection.reste_a_vivre(_pr("2026-03-31"), 0)
    assert (r["jours"], r["par_jour"], r["montant"]) == (0, None, 84000)


def test_reste_a_vivre_negatif():
    r = projection.reste_a_vivre(_pr("2026-03-10", fin_de_mois=10000), 20000)
    assert (r["montant"], r["par_jour"]) == (-10000, None)


def test_plancher_absent_vaut_zero(conn):
    assert projection.plancher(conn) == 0
    conn.execute("INSERT INTO hypotheses (cle, libelle, valeur) VALUES ('solde_plancher', '', NULL)")
    assert projection.plancher(conn) == 0
    conn.execute("UPDATE hypotheses SET valeur = -5 WHERE cle = 'solde_plancher'")
    assert projection.plancher(conn) == 0


def test_plancher_lu_en_euros(conn):
    conn.execute("INSERT INTO hypotheses (cle, libelle, valeur) VALUES ('solde_plancher', '', 150.5)")
    assert projection.plancher(conn) == 15050


def test_projeter_porte_le_reste_a_vivre(conn, qui):
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 80000)", (COMPTE,))
    _op(conn, "2026-09-03", "Dépense", 40000)
    p = projeter(conn, COMPTE, date(2026, 9, 12))
    assert p["reste_a_vivre"]["montant"] == p["fin_de_mois"] and p["reste_a_vivre"]["plancher"] == 0
    assert p["reste_a_vivre"]["jusqu_au"] == "2026-09-30"


def test_revenus_a_venir_apres_la_frontiere_jusqu_au_mois_en_cours(conn, qui):
    from pecule.projection import revenus_a_venir
    _op(conn, "2026-11-30", "Dépense", 1000)                                   # journal à jour au 30/11
    _revenu(conn, "Salaire Exemple", 245000, 28)
    _revenu(conn, "Allocation Exemple", 12000, 5)
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, projection) VALUES"
                 " ('Hors projection', 5000, 'Mensuel', 10, 0)")
    r = revenus_a_venir(conn, 2026, date(2026, 12, 19))
    assert [x["montant"] for x in r[:11]] == [0] * 11                          # mois relevés : rien à venir
    assert r[11]["montant"] == 257000
    assert [(l["libelle"], l["date"]) for l in r[11]["lignes"]] == [
        ("Allocation Exemple", "2026-12-05"), ("Salaire Exemple", "2026-12-28")]
    assert revenus_a_venir(conn, 2027, date(2026, 12, 19))[0]["montant"] == 0   # au-delà du mois en cours : la Prévision
    assert revenus_a_venir(conn, 2025, date(2026, 12, 19))[11]["montant"] == 0


def test_revenu_a_venir_deja_recu_d_apres_son_libelle_bancaire(conn, qui):
    from pecule.projection import revenus_a_venir
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, libelle_bancaire) VALUES"
                 " ('Salaire Exemple', 245000, 'Mensuel', 28, 'employeur exemple')")
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES"
                 " ('2026-12-03', 'Revenu', 'VIR EMPLOYEUR EXEMPLE', 245000, ?)", (COMPTE,))
    r = revenus_a_venir(conn, 2026, date(2026, 12, 19))                        # frontière : 03/12, salaire déjà là
    assert r[11]["montant"] == 0


def test_douze_mois_porte_les_revenus_a_venir_et_le_solde_projete(conn, qui):
    from pecule import tableau_de_bord
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 80000)", (COMPTE,))
    _op(conn, "2026-12-10", "Dépense", 30000)
    _revenu(conn, "Salaire Exemple", 245000, 28)
    _charge(conn, "Loyer Exemple", 70000, 15)
    d = tableau_de_bord.douze_mois(conn, 2026, COMPTE, date(2026, 12, 19))
    dec = d["mois"][11]
    assert dec["revenus_a_venir"] == 245000 and dec["revenus"] == 0
    assert dec["solde_compte"] == 50000 and dec["solde_compte_projete"] == 50000 + 245000 - 70000
    assert d["mois"][10]["solde_compte_projete"] is None and d["total"]["revenus_a_venir"] == 245000


# --- Naviguer de mois en mois (0.15.0) ---------------------------------------------------------------------------------

def _septembre(conn):
    """Le mois de l'exemple : 2 250 € en fin de mois, un salaire le 28, un loyer le 15, des courses à 300 €/mois."""
    from pecule import prevision
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 80000)", (COMPTE,))
    _op(conn, "2026-08-20", "Dépense", 5000)
    _op(conn, "2026-09-03", "Dépense", 40000)
    _op(conn, "2026-09-10", "Revenu", 10000)
    _revenu(conn, "Salaire Exemple", 245000, 28)
    _charge(conn, "Loyer Exemple", 70000, 15)
    conn.execute("INSERT INTO categories (nom, type, budget_variable, ordre) VALUES ('Courses', 'Dépense', 1, 1)")
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 30000)


def test_projeter_un_mois_passe_est_tout_reel(conn, qui):
    _septembre(conn)
    p = projeter(conn, COMPTE, date(2026, 9, 12), mois=(2026, 8))
    assert (p["debut"], p["statut"], p["solde_debut"], p["fin_de_mois"]) == ("2026-08-01", "réalisé", 80000, 75000)
    assert (p["a_venir"], p["revenus_a_venir"], p["budgets_a_venir"]) == ([], 0, 0)    # le salaire d'août est passé
    assert (p["precedent"], p["suivant"]) == (None, "2026-09")                     # le journal commence en août


def test_projeter_le_mois_prochain_enchaine_et_compte_les_budgets(conn, qui):
    _septembre(conn)
    sept = projeter(conn, COMPTE, date(2026, 9, 12))
    assert (sept["statut"], sept["fin_de_mois"], sept["budgets_a_venir"]) == ("en cours", 190000, 30000)
    assert (sept["precedent"], sept["suivant"]) == ("2026-08", "2026-10")
    octo = projeter(conn, COMPTE, date(2026, 9, 12), mois=(2026, 10))
    assert (octo["statut"], octo["solde_debut"], octo["budgets_a_venir"]) == ("prévu", 190000, 30000)
    assert octo["fin_de_mois"] == 190000 + 245000 - 70000 - 30000
    assert _jour(octo, 1)["budgets_prevus"] == 30000 // 31 and sum(j["budgets_prevus"] for j in octo["jours"]) == 30000
    assert [a["libelle"] for a in octo["a_venir"]] == ["Loyer Exemple", "Salaire Exemple"]
    assert octo["reste_a_vivre"]["montant"] == octo["fin_de_mois"] + 30000      # les budgets, c'est ce qu'on dépense


def test_l_annee_suivante_reprend_les_budgets_de_la_derniere_annee_reglee(conn, qui):
    _septembre(conn)
    janv = projeter(conn, COMPTE, date(2026, 9, 12), mois=(2027, 1))
    assert janv["budgets_a_venir"] == 30000                             # 2027 pas encore réglée : ceux de 2026
    assert janv["solde_debut"] == 190000 + 3 * (245000 - 70000 - 30000)


def test_projeter_jusqu_a_douze_mois(conn, qui):
    _septembre(conn)
    assert projeter(conn, COMPTE, date(2026, 9, 12), mois=(2027, 9))["suivant"] is None
    with pytest.raises(ValueError, match="douze mois"):
        projeter(conn, COMPTE, date(2026, 9, 12), mois=(2027, 10))


def test_projection_porte_le_meme_mois_un_an_plus_tot(conn, qui):
    """Une courbe grise : le solde réel, jour par jour, du même mois l'an dernier."""
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 80000)", (COMPTE,))
    _op(conn, "2025-09-05", "Dépense", 10000)
    _op(conn, "2025-09-20", "Revenu", 5000)
    _op(conn, "2026-09-10", "Revenu", 1000)
    p = projeter(conn, COMPTE, date(2026, 9, 12))
    an = p["an_dernier"]
    assert an["mois"] == "2025-09" and len(an["soldes"]) == 30
    assert (an["soldes"][0], an["soldes"][4], an["soldes"][19], an["soldes"][29]) == (80000, 70000, 75000, 75000)
    # Le journal commence en septembre 2025 : rien un an avant.
    assert projeter(conn, COMPTE, date(2026, 9, 12), (2025, 9))["an_dernier"] is None


def test_alerte_decouvert_au_premier_jour_projete_sous_zero(conn, qui):
    from pecule.projection import alerte_decouvert
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 10000)", (COMPTE,))
    _op(conn, "2026-09-05", "Dépense", 1000)
    _charge(conn, "Loyer Exemple", 70000, 15)
    _revenu(conn, "Salaire Exemple", 65000, 28)
    a = alerte_decouvert(conn, COMPTE, date(2026, 9, 12))
    assert a == {"mois": "2026-09", "date": "2026-09-15", "point_bas": -61000, "point_bas_le": "2026-09-15",
                 "decouvert": 50000, "depasse": True}


def test_alerte_decouvert_ignore_le_reel_et_regarde_les_mois_suivants(conn, qui):
    from pecule.projection import alerte_decouvert
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 12000)", (COMPTE,))
    _op(conn, "2026-09-02", "Dépense", 20000)    # passé sous zéro, mais c'est du réel
    _op(conn, "2026-09-12", "Revenu", 21000)
    _charge(conn, "Abonnement Exemple", 5000, 10)
    a = alerte_decouvert(conn, COMPTE, date(2026, 9, 12))
    assert (a["mois"], a["date"], a["point_bas"], a["depasse"]) == ("2026-12", "2026-12-10", -2000, False)


def test_pas_d_alerte_sans_decouvert_prevu(conn, qui):
    from pecule.projection import alerte_decouvert
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 10000)", (COMPTE,))
    _op(conn, "2026-09-05", "Revenu", 1000)
    assert alerte_decouvert(conn, COMPTE, date(2026, 9, 12)) is None
    assert alerte_decouvert(conn, None, date(2026, 9, 12)) is None
