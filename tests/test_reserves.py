"""Les réserves (crédits renouvelables) : « J'utilise ma réserve », l'annuler, la barre de ce qui est remboursé et la
charge qui s'en va quand la réserve est remboursée (le crédit, lui, reste ouvert)."""
from datetime import date

import pytest

from pecule import actions, credits, personnes, recurrent

AUJOURDHUI = date(2026, 12, 18)


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Annuel', 1, NULL, 0)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _reserve(conn, nom="Réserve Exemple", **champs):
    reglages = {"famille": "renouvelable", "preteur": "Organisme Exemple", "plafond": 300000, "restant_du": 60000,
                "restant_au": "2026-12-01", "mensualite": 5000, "jour": 5, "taux": 0.0,
                "libelle_bancaire": "RESERVE EXEMPLE"} | champs
    return credits.enregistrer(conn, None, nom=nom, **reglages)


def _fiche(conn, nom="Réserve Exemple", aujourdhui=AUJOURDHUI):
    return next(c for c in credits.calculer(conn, aujourdhui)["credits"] if c["nom"] == nom)


def test_utiliser_une_reserve_a_mensualite_propre_augmente_son_solde(conn):
    i = _reserve(conn)
    assert _fiche(conn)["calcul"]["restant_estime"] == 55000           # 600 € au 1er, échéance du 5 passée
    r = credits.utiliser_reserve(conn, None, i, date="2026-12-18", montant=100000, mensualite=7500,
                                 aujourdhui=AUJOURDHUI)
    assert (r["mode"], r["mensualite"]) == ("solde", 7500)
    c = _fiche(conn)
    assert (c["restant_du"], c["restant_au"], c["mensualite"]) == (155000, "2026-12-18", 7500)
    assert (c["calcul"]["restant_estime"], c["calcul"]["disponible"]) == (155000, 145000)
    assert c["calcul"]["mois_restants"] == 21 and c["calcul"]["fin_estimee"] == "2028-09"
    # la barre : ce qui est remboursé depuis cette utilisation
    assert (c["calcul"]["base_remboursement"], c["calcul"]["depuis"], c["calcul"]["progression"]) == (155000, "2026-12-18", 0.0)
    assert [(t["date"], t["montant"], t["mensualite"], t["dernier"]) for t in c["tirages"]] == [
        ("2026-12-18", 100000, 7500, True)]
    c = _fiche(conn, aujourdhui=date(2027, 3, 18))                     # trois échéances plus tard
    assert (c["calcul"]["restant_estime"], c["calcul"]["rembourse"]) == (132500, 22500)
    assert c["calcul"]["progression"] == round(22500 / 155000, 4)
    assert actions.lister(conn)[0]["quoi"] == "réserve utilisée"


def test_utiliser_une_reserve_avec_une_duree_calcule_la_mensualite(conn):
    i = _reserve(conn, restant_du=0, taux=0.12)
    r = credits.utiliser_reserve(conn, None, i, date="2026-12-10", montant=120000, duree_mois=12, aujourdhui=AUJOURDHUI)
    assert r["mensualite"] == 10662                                    # 1 200 € à 12 % sur un an
    c = _fiche(conn)
    assert (c["calcul"]["mois_restants"], c["prochaine_date"]) == (12, "2027-01-05")


def test_une_reserve_par_achats_en_plusieurs_fois_recoit_un_nouvel_achat(conn):
    i = _reserve(conn, restant_du=0, mensualite=0)
    credits.enregistrer(conn, None, nom="Achat en 10 fois", famille="renouvelable", parent_id=i, restant_du=50000,
                        restant_au="2026-12-01", mensualite=5000, jour=5, taux=0.0, capital_emprunte=100000)
    r = credits.utiliser_reserve(conn, None, i, date="2026-12-18", montant=30000, duree_mois=6, aujourdhui=AUJOURDHUI)
    assert (r["mode"], r["mensualite"]) == ("achat", 5000)
    c = _fiche(conn)
    neuf = next(u for u in c["utilisations"] if u["id"] == r["utilisation_id"])
    assert (neuf["nom"], neuf["restant_du"], neuf["capital_emprunte"], neuf["mensualite"]) == (
        "Utilisation du 18/12/2026", 30000, 30000, 5000)
    assert c["calcul"]["restant_estime"] == 45000 + 30000
    assert c["calcul"]["mensualite_effective"] == 10000
    # la barre de la réserve : ce qui est remboursé sur tous ses achats
    assert (c["calcul"]["base_remboursement"], c["calcul"]["rembourse"]) == (130000, 55000)
    assert c["tirages"] == []                                          # l'achat s'annule en le supprimant


def test_utiliser_une_reserve_refuse_les_saisies_impossibles(conn):
    i = _reserve(conn)
    pret = credits.enregistrer(conn, None, nom="Prêt Exemple", famille="consommation", restant_du=10000,
                               restant_au="2026-12-01", mensualite=1000, jour=5)
    essais = [
        (pret, {"date": "2026-12-18", "montant": 1000, "mensualite": 100}, "réserve"),
        (i, {"date": "2026-12-18", "montant": 300000, "mensualite": 9000}, "disponible"),
        (i, {"date": "2026-12-18", "montant": 0, "mensualite": 9000}, "montant"),
        (i, {"date": "2026-12-18", "montant": 1000}, "mensualité ou une durée"),
        (i, {"date": "2026-12-25", "montant": 1000, "mensualite": 100}, "date"),
        (i, {"date": "2026-11-20", "montant": 1000, "mensualite": 100}, "date"),
    ]
    for credit, champs, message in essais:
        with pytest.raises(ValueError, match=message):
            credits.utiliser_reserve(conn, None, credit, aujourdhui=AUJOURDHUI, **champs)
    j = _reserve(conn, "Réserve chère", taux=0.24, restant_du=0)
    with pytest.raises(ValueError, match="intérêts"):
        credits.utiliser_reserve(conn, None, j, date="2026-12-18", montant=200000, mensualite=3000, aujourdhui=AUJOURDHUI)


def test_annuler_la_derniere_utilisation_remet_la_reserve(conn):
    i = _reserve(conn)
    credits.utiliser_reserve(conn, None, i, date="2026-12-10", montant=50000, mensualite=6000, aujourdhui=AUJOURDHUI)
    credits.utiliser_reserve(conn, None, i, date="2026-12-18", montant=20000, mensualite=7000, aujourdhui=AUJOURDHUI)
    premier, second = _fiche(conn)["tirages"]
    assert (premier["dernier"], second["dernier"]) == (False, True)
    with pytest.raises(ValueError, match="dernière"):
        credits.supprimer_tirage(conn, None, premier["id"])
    credits.supprimer_tirage(conn, None, second["id"])
    c = _fiche(conn)
    assert (c["restant_au"], c["mensualite"], [t["id"] for t in c["tirages"]]) == ("2026-12-10", 6000, [premier["id"]])
    credits.supprimer_tirage(conn, None, premier["id"])
    c = _fiche(conn)
    assert (c["restant_du"], c["restant_au"], c["mensualite"], c["calcul"]["restant_estime"]) == (60000, "2026-12-01", 5000, 55000)
    # sans utilisation notée : la barre part du restant dû donné par la banque
    assert (c["calcul"]["base_remboursement"], c["calcul"]["depuis"]) == (60000, "2026-12-01")


def test_la_barre_part_du_capital_emprunte_quand_il_est_donne(conn):
    _reserve(conn, capital_emprunte=100000)
    c = _fiche(conn)["calcul"]
    assert (c["base_remboursement"], c["depuis"], c["rembourse"]) == (100000, None, 45000)


def test_la_charge_d_une_reserve_remboursee_part_et_revient_a_l_utilisation(conn, qui):
    aujourdhui = date.today()
    debut = aujourdhui.replace(day=1)
    i = _reserve(conn, restant_du=0, restant_au=debut.isoformat())
    charge = recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": "Réserve exemple", "categorie": "Crédits", "montant": 5000, "periodicite": "Mensuel", "jour": 5,
        "libelle_bancaire": "RESERVE EXEMPLE", "fin_avec_credit": True})
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[charge]
    assert ligne["credit"]["termine"] is True                          # réserve à zéro : la charge part…
    assert (ligne["suspendue_le"], ligne["suspendue_motif"]) == (aujourdhui.isoformat(), "credit")
    assert _fiche(conn, aujourdhui=aujourdhui)["id"] == i              # … le crédit reste
    r = credits.utiliser_reserve(conn, qui, i, date=aujourdhui.isoformat(), montant=40000, mensualite=4000)
    assert r["charges"] == ["Réserve exemple"]
    ligne = {l["id"]: l for l in recurrent.lister(conn, "charges")}[charge]
    assert (ligne["suspendue_le"], ligne["montant"], ligne["fin_avec_credit"]) == (None, 4000, True)
    assert ligne["credit"]["termine"] is False


def test_utiliser_sans_mettre_a_jour_la_charge(conn, qui):
    i = _reserve(conn, restant_au=date.today().isoformat())
    charge = recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": "Réserve exemple", "categorie": "Crédits", "montant": 5000, "periodicite": "Mensuel", "jour": 5,
        "libelle_bancaire": "RESERVE EXEMPLE"})
    r = credits.utiliser_reserve(conn, qui, i, date=date.today().isoformat(), montant=40000, mensualite=9000,
                                 charges=False)
    assert r["charges"] == []
    assert {l["id"]: l for l in recurrent.lister(conn, "charges")}[charge]["montant"] == 5000
