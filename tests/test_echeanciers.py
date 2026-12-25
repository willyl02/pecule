"""L'échéancier d'une facture posé sur une charge (docs/reference/echeancier.md § 6). Données inventées ; il commence
l'an prochain, quel que soit le jour où les tests tournent."""
from datetime import date

import pytest

from pecule import a_venir, echeanciers, personnes, recurrent, resume_import, surveillance
from pecule.echeancier import du_au_mois

A = date.today().year + 1
AUJOURDHUI = date(A - 1, 11, 20)
ECHEANCES = [{"date": f"{A}-01-11", "montant": 20000, "solde": True},
             *({"date": f"{A}-{m:02d}-04", "montant": 5000, "solde": False} for m in range(2, 9)),
             {"date": f"{A}-09-08", "montant": 4996, "solde": False}]
TOTAL = 20000 + 7 * 5000 + 4996


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Mensuel (10 mois)', 10, 1, 1), ('Trimestriel', 4, 1, 0)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _charge(conn, qui, **champs):
    return recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": "Eau Exemple", "categorie": "Logement", "sous_categorie": "Eau", "montant": 4000, "jour": 12,
        "periodicite": "Mensuel", "libelle_bancaire": "EAU EXEMPLE", **champs})


def _poser(conn, qui, charge, **options):
    return echeanciers.appliquer(conn, qui, charge_id=charge, echeances=options.pop("echeances", ECHEANCES),
                                 aujourdhui=options.pop("aujourdhui", AUJOURDHUI), **options)


def _mois(conn, annee, mois):
    return [(e.jour, e.montant) for e in du_au_mois(conn, annee, mois, quoi="charges", pour="projection")]


def _op(conn, jour, montant):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte) VALUES"
                 " (?, 'Dépense', 'Logement', 'PRLV EAU EXEMPLE', ?, 'Compte courant')", (jour, montant))


def test_l_ancien_montant_puis_l_echeancier(conn, qui):
    c = _charge(conn, qui)
    assert _poser(conn, qui, c) == c
    assert _mois(conn, A - 1, 11) == _mois(conn, A - 1, 12) == [(12, 4000)]
    assert _mois(conn, A, 1) == [(11, 20000)] and _mois(conn, A, 2) == [(4, 5000)] and _mois(conn, A, 9) == [(8, 4996)]
    assert _mois(conn, A, 10) == _mois(conn, A, 12) == []
    assert _mois(conn, A + 1, 1) == [(4, 5000)]                      # l'année suivante : la mensualité, à son rythme
    [ligne] = recurrent.lister(conn, "charges")
    assert (ligne["montant"], ligne["jour"], ligne["periodicite"]) == (5000, 4, "Mensuel")
    assert (ligne["cout_annuel"], ligne["echeancier"]["annee"], len(ligne["echeancier"]["echeances"])) == (TOTAL, A, 9)
    assert recurrent.synthese(conn, A)["total_annuel"] == TOTAL


def test_les_mois_deja_sans_prelevement_le_restent(conn, qui):
    c = _charge(conn, qui, periodicite="Mensuel (10 mois)")
    _poser(conn, qui, c)
    assert _mois(conn, A - 1, 11) == _mois(conn, A - 1, 12) == []
    assert recurrent.lister(conn, "charges")[0]["periodicite"] == "Mensuel (10 mois)"


def test_une_charge_trimestrielle_devient_mensuelle(conn, qui):
    _poser(conn, qui, _charge(conn, qui, periodicite="Trimestriel", premier_mois=2))
    [ligne] = recurrent.lister(conn, "charges")
    assert (ligne["periodicite"], ligne["premier_mois"]) == ("Mensuel", None)
    assert _mois(conn, A - 1, 11) == [(12, 4000)] and _mois(conn, A - 1, 12) == []


def test_un_nouvel_echeancier_remplace_a_partir_de_son_premier_mois(conn, qui):
    c = _charge(conn, qui)
    _poser(conn, qui, c)
    suite = [{"date": f"{A}-{m:02d}-04", "montant": 6000, "solde": False} for m in (8, 9)]
    _poser(conn, qui, c, echeances=suite, aujourdhui=date(A, 7, 1))
    assert _mois(conn, A, 7) == [(4, 5000)] and _mois(conn, A, 8) == _mois(conn, A, 9) == [(4, 6000)]
    assert _mois(conn, A, 10) == []
    assert recurrent.lister(conn, "charges")[0]["cout_annuel"] == 20000 + 6 * 5000 + 2 * 6000


def test_creer_la_charge_et_mettre_l_ancienne_en_pause(conn, qui):
    vieille = _charge(conn, qui)
    c = _poser(conn, qui, None, pauses=[vieille], libelle="Eau", categorie="Logement", sous_categorie="Eau")
    assert c != vieille and _mois(conn, A - 1, 12) == [] and _mois(conn, A, 2) == [(4, 5000)]
    en_pause = {l["id"]: bool(l["suspendue_le"]) for l in recurrent.lister(conn, "charges")}
    assert en_pause == {vieille: True, c: False}


def test_changer_a_la_main_abandonne_l_echeancier(conn, qui):
    c = _charge(conn, qui)
    _poser(conn, qui, c)
    recurrent.enregistrer(conn, qui, "charges", id=c, champs={"commentaire": "vu", "montant": 5000, "jour": 4})
    assert _mois(conn, A, 1) == [(11, 20000)]                         # rien n'a changé : il reste
    recurrent.enregistrer(conn, qui, "charges", id=c, champs={"montant": 5500})
    assert _mois(conn, A, 1) == _mois(conn, A, 12) == [(4, 5500)]
    assert recurrent.lister(conn, "charges")[0]["echeancier"] is None
    _poser(conn, qui, c)
    recurrent.supprimer(conn, qui, "charges", c)
    assert conn.execute("SELECT count(*) FROM charges_echeances").fetchone()[0] == 0


@pytest.mark.parametrize("echeances, message", [
    ([], "de 1 à 24"), ([{"date": "bientôt", "montant": 100}], "illisible"),
    ([{"date": f"{A}-01-05", "montant": 0}], "positif"), ([{"date": f"{A - 2}-01-05", "montant": 100}], "terminé"),
    ([{"date": f"{A}-01-05", "montant": 100}] * 2, "même jour"), ([{"date": f"{A + 9}-01-05", "montant": 100}], "lointaine")])
def test_echeanciers_refuses(conn, qui, echeances, message):
    c = _charge(conn, qui)
    with pytest.raises(ValueError, match=message):
        _poser(conn, qui, c, echeances=echeances)
    assert recurrent.lister(conn, "charges")[0]["montant"] == 4000


def test_la_charge_du_compteur_est_proposee(conn, qui):
    eau, autre = _charge(conn, qui), _charge(conn, qui, libelle="Cadeau", sous_categorie="Divers")
    def proposees(*couple):
        return [c["id"] for c in echeanciers.charges_possibles(conn, "Eau", *couple) if c["propose"]]
    assert proposees("Logement", "Eau") == [eau] == proposees(None, None)   # « Cadeau » n'est pas l'eau
    assert proposees("Logement", "Divers") == [autre]


def test_le_solde_preleve_est_reconnu_et_ne_fait_pas_d_alerte(conn, qui):
    c = _charge(conn, qui)
    for m in (9, 10, 11, 12):
        _op(conn, f"{A - 1}-{m:02d}-12", 4000)
    _poser(conn, qui, c)
    _op(conn, f"{A}-01-11", 20000)
    conn.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant, fichier) VALUES"
                 " (?, 'Compte', ?, ?, 1, 0, 'x')", (f"{A}-01-09", f"{A}-01-01", f"{A}-01-09"))
    etat = a_venir.a_venir_du(conn, None)
    assert etat.du_mois(A, 1, "charges") == []                       # le solde est passé
    assert [(x.date.isoformat(), x.echeance.montant) for x in etat.du_mois(A, 2, "charges")] == [(f"{A}-02-04", 5000)]
    rattaches = surveillance.rattacher(conn)
    assert surveillance._ecarts(conn, rattaches) == [] and surveillance._attendues(conn, rattaches) == []
    dernier = rattaches[c][-1]
    [m] = resume_import._mouvements(conn, {dernier["id"]}, rattaches)
    assert m["a_jour"]                                               # « mettre la charge à 200 € » n'est pas proposé
    _op(conn, f"{A}-02-04", 9000)                                    # un montant que l'échéancier n'annonçait pas
    assert [e["charge_id"] for e in surveillance._ecarts(conn, surveillance.rattacher(conn))] == [c]


def test_une_absence_se_juge_a_la_date_de_l_echeancier(conn, qui):
    c = _charge(conn, qui)
    _poser(conn, qui, c)
    _op(conn, f"{A - 1}-12-12", 4000)
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES (?, 'Dépense', 'CAFE', 100)", (f"{A}-01-28",))
    [a] = surveillance._attendues(conn, surveillance.rattacher(conn))
    assert (a["jour"], a["montant"]) == (11, 20000)
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES (?, 'Dépense', 'CAFE', 100)", (f"{A}-11-28",))
    assert surveillance._attendues(conn, surveillance.rattacher(conn)) == []   # rien n'est prévu en novembre
