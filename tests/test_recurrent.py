"""Charges et revenus récurrents (docs/reference/recurrent.md § 1 et 2)."""
import pytest

from datetime import date

from pecule import actions, personnes, prevision, recurrent


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, 1, 0), ('Annuel', 1, NULL, 0)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _charge(conn, qui, **champs):
    base = {"libelle": "Abonnement exemple", "categorie": "Loisirs", "sous_categorie": "", "montant": 1500,
            "periodicite": "Mensuel", "jour": 5}
    return recurrent.enregistrer(conn, qui, "charges", id=None, champs={**base, **champs})


def test_cout_annuel_et_mensualise(conn, qui):
    _charge(conn, qui)
    _charge(conn, qui, libelle="Assurance exemple", montant=9000, periodicite="Trimestriel")
    lignes = {l["libelle"]: l for l in recurrent.lister(conn, "charges")}
    assert (lignes["Abonnement exemple"]["occurrences"], lignes["Abonnement exemple"]["cout_annuel"],
            lignes["Abonnement exemple"]["cout_mensuel"]) == (12, 18000, 1500)
    assert (lignes["Assurance exemple"]["cout_annuel"], lignes["Assurance exemple"]["cout_mensuel"]) == (36000, 3000)
    assert lignes["Abonnement exemple"]["cree_par_nom"] == "Personne A"


def test_periodicite_inconnue_cout_vide_compte_zero(conn, qui):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite) VALUES ('Reprise hors liste', 1000, 'Bizarre')")
    _charge(conn, qui, montant=None)
    lignes = {l["libelle"]: l for l in recurrent.lister(conn, "charges")}
    assert lignes["Reprise hors liste"]["occurrences"] is None and lignes["Reprise hors liste"]["cout_annuel"] is None
    assert lignes["Abonnement exemple"]["cout_annuel"] is None
    assert recurrent.charges_fixes_annuelles(conn, 2026) == 0


@pytest.mark.parametrize("champs, message", [
    ({"jour": 32}, "jour"), ({"premier_mois": 13}, "1er mois"), ({"montant": -5}, "montant"),
    ({"libelle": "  "}, "libellé"), ({"periodicite": "Tous les 3 jours"}, "Périodicité inconnue"),
    ({"projection": "peut-être"}, "Projection"),
])
def test_enregistrer_valide_les_champs(conn, qui, champs, message):
    with pytest.raises(ValueError, match=message):
        _charge(conn, qui, **champs)


def test_champs_vides_acceptes(conn, qui):
    i = _charge(conn, qui, montant=None, jour=None, periodicite="", premier_mois=None)
    ligne = recurrent.lister(conn, "charges")[0]
    assert ligne["id"] == i and ligne["montant"] is None and ligne["jour"] is None and ligne["periodicite"] == ""


def test_modifier_garde_doublon_verifie(conn, qui):
    i = _charge(conn, qui)
    conn.execute("UPDATE charges SET doublon_verifie = 1 WHERE id = ?", (i,))
    recurrent.enregistrer(conn, qui, "charges", id=i, champs={"libelle": "Abonnement renommé", "montant": 1600,
                                                             "doublon_verifie": 0})
    ligne = recurrent.lister(conn, "charges")[0]
    assert (ligne["libelle"], ligne["montant"], ligne["doublon_verifie"], ligne["modifie_par_nom"]) == (
        "Abonnement renommé", 1600, 1, "Personne A")
    assert ligne["periodicite"] == "Mensuel"   # une modification ne touche que les champs donnés


def test_revenu_sans_champs_de_charge(conn, qui):
    i = recurrent.enregistrer(conn, qui, "revenus", id=None, champs={"libelle": "Salaire", "categorie": "Salaires",
                                                                     "montant": 245000, "periodicite": "Mensuel",
                                                                     "jour": 28})
    assert recurrent.lister(conn, "revenus")[0]["cout_annuel"] == 2940000
    assert recurrent.total_revenus_annuel(conn) == 2940000
    with pytest.raises(ValueError, match="livret_id"):
        recurrent.enregistrer(conn, qui, "revenus", id=i, champs={"livret_id": 1})
    with pytest.raises(ValueError, match="quoi"):
        recurrent.lister(conn, "budgets")


def test_supprimer_et_actions(conn, qui):
    i = _charge(conn, qui)
    recurrent.supprimer(conn, qui, "charges", i)
    assert recurrent.lister(conn, "charges") == []
    assert [a["quoi"] for a in actions.lister(conn)][:2] == ["charge supprimée", "charge créée"]


def test_synthese_par_categorie_et_plus_lourdes(conn, qui):
    _charge(conn, qui)                                                          # Loisirs 180 €
    _charge(conn, qui, libelle="Loyer exemple", categorie="Logement", montant=70000)   # Logement 8 400 €
    _charge(conn, qui, libelle="Taxe exemple", categorie="Logement", montant=50000, periodicite="Annuel")
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-11-20', 'Équipement')")   # 2 échéances en 2026
    s = recurrent.synthese(conn, 2026)
    assert s["total_annuel"] == 18000 + 840000 + 50000 + 20000
    assert s["total_mensuel"] == round((18000 + 840000 + 50000 + 20000) / 12)
    assert s["par_categorie"] == [{"categorie": "Logement", "annuel": 890000},
                                  {"categorie": "Équipement", "annuel": 20000},
                                  {"categorie": "Loisirs", "annuel": 18000}]
    assert [(x["libelle"], x["annuel"], x["origine"]) for x in s["plus_lourdes"]] == [
        ("Loyer exemple", 840000, "charge"), ("Taxe exemple", 50000, "charge"),
        ("Échelonné : Magasin Exemple (3 fois)", 20000, "echelonne"), ("Abonnement exemple", 18000, "charge")]
    assert {"categorie": "Équipement", "annuel": 10000} in recurrent.synthese(conn, 2027)["par_categorie"]
    assert recurrent.charges_fixes_annuelles(conn, 2026) == s["total_annuel"]


def test_charge_alimente_un_livret(conn, qui):
    from pecule import epargne, referentiels
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Épargne", type="Revenu / Dépense",
                                             nature="Épargne", budget_variable=False)
    referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom="Livret Exemple")
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Enfant Exemple", categorie="Épargne",
                                        sous_categorie="Livret Exemple")
    id = _charge(conn, qui, livret_id=livret)
    assert recurrent.lister(conn, "charges")[0]["livret_id"] == livret
    recurrent.enregistrer(conn, qui, "charges", id=id, champs={"livret_id": None})
    assert recurrent.lister(conn, "charges")[0]["livret_id"] is None
    with pytest.raises(ValueError, match="Ce livret n'existe plus"):
        _charge(conn, qui, livret_id=999)
    with pytest.raises(ValueError, match="Champ inconnu"):
        recurrent.enregistrer(conn, qui, "revenus", id=None, champs={"libelle": "Salaire exemple", "livret_id": livret})
    recurrent.enregistrer(conn, qui, "charges", id=id, champs={"livret_id": livret})
    epargne.supprimer_livret(conn, None, livret)
    assert recurrent.lister(conn, "charges")[0]["livret_id"] is None    # le livret parti, la charge reste


def _revenu(conn, qui, **champs):
    base = {"libelle": "Salaire A", "categorie": "Salaires", "sous_categorie": "Salaire net", "montant": 200000,
            "periodicite": "Mensuel", "jour": 28}
    return recurrent.enregistrer(conn, qui, "revenus", id=None, champs={**base, **champs})


def test_revenu_irregulier_montants_du_mois_et_cout_annuel(conn, qui):
    i = _revenu(conn, qui, variable=True)
    assert recurrent.mois_du_revenu(conn, i, 2026)["montants"] == [None] * 12
    recurrent.enregistrer_mois(conn, qui, i, 2026, [None] * 11 + [410000])
    ligne = recurrent.lister(conn, "revenus", annee=2026)[0]
    assert ligne["variable"] is True and ligne["mois_prevus"] == [None] * 11 + [410000]
    assert ligne["cout_annuel"] == 11 * 200000 + 410000
    assert ligne["cout_mensuel"] == (11 * 200000 + 410000) // 12
    recurrent.enregistrer_mois(conn, qui, i, 2026, [0] + [None] * 10 + [410000])     # rien en janvier
    assert recurrent.lister(conn, "revenus", annee=2026)[0]["cout_annuel"] == 10 * 200000 + 410000
    assert recurrent.lister(conn, "revenus", annee=2027)[0]["cout_annuel"] == 10 * 200000 + 410000   # 2027 reprend 2026
    assert recurrent.lister(conn, "revenus", annee=2025)[0]["cout_annuel"] == 12 * 200000   # rien avant : l'habituel
    recurrent.enregistrer(conn, qui, "revenus", id=i, champs={"variable": False})
    assert recurrent.lister(conn, "revenus", annee=2026)[0]["cout_annuel"] == 12 * 200000   # décoché : l'habituel
    assert actions.lister(conn)[1]["quoi"] == "revenu : montants du mois"


def test_dont_prime(conn, qui):
    i = _revenu(conn, qui, variable=True)
    primes = [None] * 4 + [150000, 0] + [None] * 5 + [90000]
    recurrent.enregistrer_mois(conn, qui, i, 2026, [None] * 5 + [210000] + [None] * 5 + [300000], primes)
    d = recurrent.mois_du_revenu(conn, i, 2026)
    assert d["primes"] == primes
    assert (d["montants"][4], d["montants"][5], d["montants"][11]) == (350000, 210000, 300000)   # mai : habituel + prime
    assert recurrent.lister(conn, "revenus", annee=2026)[0]["primes_prevues"] == primes
    prevision.preparer(conn, qui, 2027)
    assert recurrent.mois_du_revenu(conn, i, 2027)["primes"] == primes
    for mauvais in ([1] * 11, [-1] + [None] * 11):
        with pytest.raises(ValueError):
            recurrent.enregistrer_mois(conn, qui, i, 2026, [None] * 12, mauvais)
    with pytest.raises(ValueError, match="dépasse"):
        recurrent.enregistrer_mois(conn, qui, i, 2026, [100] + [None] * 11, [200] + [None] * 11)
    assert recurrent.mois_du_revenu(conn, i, 2026)["primes"] == primes


def test_revenu_irregulier_refuse_les_montants_impossibles(conn, qui):
    i = _revenu(conn, qui, variable=True)
    for mauvais in ([1] * 11, [-1] + [None] * 11, ["12"] + [None] * 11, [True] + [None] * 11):
        with pytest.raises(ValueError):
            recurrent.enregistrer_mois(conn, qui, i, 2026, mauvais)
    with pytest.raises(ValueError, match="n'existe plus"):
        recurrent.enregistrer_mois(conn, qui, 999, 2026, [None] * 12)
    recurrent.supprimer(conn, qui, "revenus", i)
    assert conn.execute("SELECT count(*) FROM revenus_mois").fetchone()[0] == 0


def _op(conn, jour, libelle, montant, *, categorie="Salaires", sous="Salaire net", genre="Revenu"):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant) VALUES"
                 " (?, ?, ?, ?, ?, ?)", (jour, genre, categorie, sous, libelle, montant))


def test_reprendre_le_reel_par_libelle_bancaire(conn, qui):
    a = _revenu(conn, qui, variable=True, libelle_bancaire="employeur éxemple")
    _revenu(conn, qui, libelle="Salaire B", libelle_bancaire="AUTRE SOCIETE")
    _op(conn, "2026-01-28", "VIR SEPA EMPLOYEUR EXEMPLE JANVIER", 201000)
    _op(conn, "2026-03-27", "VIR SEPA EMPLOYEUR EXEMPLE MARS", 199000)
    _op(conn, "2026-03-30", "VIR SEPA EMPLOYEUR EXEMPLE PRIME", 50000)
    _op(conn, "2026-03-28", "VIR SEPA AUTRE SOCIETE", 150000)
    _op(conn, "2026-04-02", "PRLV EMPLOYEUR EXEMPLE", 9900, genre="Dépense")
    _op(conn, "2026-12-01", "VIR SEPA EMPLOYEUR EXEMPLE DECEMBRE", 300000)          # mois en cours : pas repris
    r = recurrent.reel_du_revenu(conn, a, 2026, date(2026, 12, 19))
    assert r["montants"] == [201000, 0, 249000, 0, 0, 0, 0, 0, 0, 0, 0, None]
    assert r["operations"] == 3 and "employeur éxemple" in r["critere"]
    assert recurrent.reel_du_revenu(conn, a, 2025, date(2026, 12, 19))["montants"] == [0] * 12   # année finie
    assert recurrent.reel_du_revenu(conn, a, 2027, date(2026, 12, 19))["montants"] == [None] * 12


def test_reprendre_le_reel_par_categorie_si_elle_est_seule(conn, qui):
    a = _revenu(conn, qui, variable=True)
    _revenu(conn, qui, libelle="Allocation exemple", categorie="Prestations", sous_categorie="", montant=10000)
    _op(conn, "2026-02-27", "VIR QUELCONQUE", 210000)
    _op(conn, "2026-02-05", "VIR ALLOC", 10000, categorie="Prestations", sous="")
    r = recurrent.reel_du_revenu(conn, a, 2026, date(2026, 4, 1))
    assert r["montants"][:3] == [0, 210000, 0] and r["montants"][3:] == [None] * 9
    assert "Salaires" in r["critere"]
    _revenu(conn, qui, libelle="Salaire B")                                         # même catégorie : ambigu
    with pytest.raises(ValueError, match="libellé bancaire"):
        recurrent.reel_du_revenu(conn, a, 2026, date(2026, 4, 1))


def test_reprendre_le_reel_avec_le_libelle_tape_dans_le_formulaire(conn, qui):
    a = _revenu(conn, qui, variable=True)
    _revenu(conn, qui, libelle="Salaire B")
    _op(conn, "2026-01-28", "VIR SEPA EMPLOYEUR EXEMPLE", 201000)
    r = recurrent.reel_du_revenu(conn, a, 2026, date(2026, 3, 1), libelle_bancaire="Employeur")
    assert r["montants"][:2] == [201000, 0]


def test_reprendre_le_reel_devine_le_libelle_quand_la_categorie_est_partagee(conn, qui):
    a = _revenu(conn, qui, variable=True, montant=420000)
    b = _revenu(conn, qui, libelle="Salaire B", montant=290000, variable=True)
    for m in range(1, 7):
        _op(conn, f"2026-{m:02d}-27", f"VIR SEPA SALAIRE SOCIETE ALPHA {m:02d}/2026", 420000 + 1000 * m)
        _op(conn, f"2026-{m:02d}-28", "VIR SEPA SALAIRE BETA SARL", 290000)
    _op(conn, "2026-03-30", "VIR SEPA PRIME ALPHA", 80000)
    ra = recurrent.reel_du_revenu(conn, a, 2026, date(2026, 7, 2))
    assert ra["devine"] == "ALPHA" and ra["montants"][2] == 423000 + 80000 and ra["montants"][6] is None
    rb = recurrent.reel_du_revenu(conn, b, 2026, date(2026, 7, 2))
    assert rb["devine"] == "BETA" and rb["montants"][:6] == [290000] * 6
    conn.execute("DELETE FROM operations")
    with pytest.raises(ValueError, match="libellé bancaire"):
        recurrent.reel_du_revenu(conn, a, 2026, date(2026, 7, 2))


def test_charge_en_pause_sort_des_calculs_et_revient(conn, qui):
    from pecule import doublons, echeancier, surveillance
    i = _charge(conn, qui, libelle="Abonnement annuel exemple", montant=12000, periodicite="Annuel", jour=10,
                libelle_bancaire="EXEMPLE ABO")
    _charge(conn, qui, libelle="Abonnement annuel bis", montant=12000, periodicite="Annuel")   # même montant
    conn.execute("INSERT INTO operations (date, type, libelle, montant, categorie, compte) VALUES"
                 " ('2026-03-10', 'Dépense', 'PRLV EXEMPLE ABO', 12000, 'Loisirs', 'Compte courant')")
    assert doublons.alertes(conn).get(i)
    recurrent.suspendre(conn, qui, i, True, aujourdhui=date(2026, 6, 1))
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert ligne["suspendue_le"] == "2026-06-01" and ligne["reprise"] is None
    assert recurrent.synthese(conn, 2026)["total_annuel"] == 12000                 # seulement la « bis »
    assert all(e.id != i for m in range(1, 13)
               for e in echeancier.du_au_mois(conn, 2026, m, quoi="charges", pour="projection"))
    assert all(e.id != i for m in range(1, 13)
               for e in echeancier.du_au_mois(conn, 2026, m, quoi="charges", pour="prevision"))
    assert i not in doublons.alertes(conn)
    conn.execute("INSERT INTO operations (date, type, libelle, montant, categorie, compte) VALUES"
                 " ('2026-12-15', 'Dépense', 'PRLV EXEMPLE ABO', 13000, 'Loisirs', 'Compte courant')")
    s = surveillance.calculer(conn)
    assert all(a["charge_id"] != i for a in s["attendues"] + s["ecarts"])
    # Prélevée à nouveau après la pause : la ligne le signale.
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert ligne["reprise"] == {"date": "2026-12-15", "montant": 13000}
    recurrent.enregistrer(conn, qui, "charges", id=i, champs={"suspendue_le": None, "montant": 12000})
    assert {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]["suspendue_le"] == "2026-06-01"   # lecture seule
    recurrent.suspendre(conn, qui, i, False)
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert ligne["suspendue_le"] is None and ligne["reprise"] is None
    assert recurrent.synthese(conn, 2026)["total_annuel"] == 24000
    assert [a["quoi"] for a in actions.lister(conn)][:3] == ["charge réactivée", "charge modifiée", "charge mise en pause"]
    with pytest.raises(ValueError, match="n'existe plus"):
        recurrent.suspendre(conn, qui, 999, True)


def test_charge_d_un_credit_ses_echeances_et_son_retrait_a_la_fin(conn, qui):
    """Une charge qui paie un crédit montre ses échéances restantes ; cochée « retirer à la fin du crédit », elle sort
    de l'échéancier après la dernière échéance, puis passe d'elle-même en pause quand le crédit est soldé."""
    from pecule import credits, echeancier
    from pecule.echeancier import plus_mois
    aujourdhui = date.today()
    debut = plus_mois(aujourdhui.replace(day=1), 1)
    pret = credits.enregistrer(conn, None, nom="Prêt auto exemple", famille="auto", restant_du=30000,
                               restant_au=aujourdhui.isoformat(), mensualite=10000, taux=0.0,
                               prochaine_date=debut.replace(day=5).isoformat(), libelle_bancaire="PRET AUTO EXEMPLE")
    i = _charge(conn, qui, libelle="Prêt auto", montant=10000, libelle_bancaire="PRET AUTO EXEMPLE",
                fin_avec_credit=True)
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert ligne["fin_avec_credit"] is True
    assert (ligne["credit"]["id"], ligne["credit"]["echeances"], ligne["credit"]["termine"]) == (pret, 3, False)
    assert ligne["credit"]["derniere"] == plus_mois(debut, 2).replace(day=5).isoformat()

    def tombe(n):
        m = plus_mois(debut, n)
        return any(e.id == i for e in echeancier.du_au_mois(conn, m.year, m.month, quoi="charges", pour="prevision"))
    assert tombe(2) and not tombe(3)                                  # plus rien après la dernière échéance
    recurrent.enregistrer(conn, qui, "charges", id=i, champs={"fin_avec_credit": False})
    assert tombe(3)                                                   # décochée : la charge continue

    # Le crédit soldé : la charge cochée passe en pause, avec son motif ; une charge non cochée reste.
    recurrent.enregistrer(conn, qui, "charges", id=i, champs={"fin_avec_credit": True})
    credits.enregistrer(conn, None, id=pret, nom="Prêt auto exemple", famille="auto", restant_du=0,
                        restant_au=aujourdhui.isoformat(), mensualite=10000, libelle_bancaire="PRET AUTO EXEMPLE")
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert ligne["credit"]["termine"] is True
    assert (ligne["suspendue_le"], ligne["suspendue_motif"]) == (aujourdhui.isoformat(), "credit")
    assert actions.lister(conn)[0]["quoi"] == "charge retirée : crédit terminé"
    recurrent.suspendre(conn, qui, i, False)                          # réactivée à la main : elle reste active
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[i]
    assert (ligne["suspendue_le"], ligne["fin_avec_credit"]) == (None, False)
