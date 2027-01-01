"""Les rappels, les garanties, les dates connues, l'agenda, et la liste « À traiter »."""
import json
from datetime import date

import pytest

from pecule import a_traiter, cagnotte, credits, patrimoine, personnes, rappel_import, rappels
from test_a_venir import COMPTE, _loyer, _op, _releve, qui  # noqa: F401

LE = date(2026, 12, 15)


def _rappel(conn, titre="Contrôle technique Exemple", depart="2027-01-10", **k):
    return rappels.enregistrer(conn, None, id=None, titre=titre, depart=depart, **k)


def _dates(conn, genre="rappel", le=LE):
    return [(e["date"], e["a_faire"]) if genre == "rappel" else (e["date"], e["titre"])
            for e in rappels.dates(conn, le) if e["genre"] == genre]


def test_un_rappel_unique_se_fait_et_se_remet(conn, qui):
    i = _rappel(conn)
    assert _dates(conn) == [("2027-01-10", True)]
    rappels.faire(conn, qui, i, LE)
    assert _dates(conn) == [] and rappels.calculer(conn, LE)["faits"][0]["id"] == i
    rappels.faire(conn, qui, i, LE, fait=False)
    assert _dates(conn) == [("2027-01-10", True)]


def test_un_rappel_du_31_ne_glisse_pas(conn, qui):
    i = _rappel(conn, depart="2027-01-31", rythme=1)
    assert [d for d, _ in _dates(conn)][:4] == ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]
    rappels.faire(conn, qui, i, LE)
    assert _dates(conn)[0] == ("2027-02-28", True) and not _dates(conn)[1][1]
    rappels.faire(conn, qui, i, LE, fait=False)
    assert _dates(conn)[0] == ("2027-01-31", True)


def test_un_rappel_oublie_plusieurs_fois_n_en_montre_qu_un(conn, qui):
    i = _rappel(conn, depart="2026-08-01", rythme=1)
    [premier, *_] = rappels.dates(conn, LE)
    assert premier["date"] == "2026-12-01" and premier["retard"] and _dates(conn)[1][0] == "2027-01-01"
    rappels.faire(conn, qui, i, LE)
    assert _dates(conn)[0] == ("2027-01-01", True)


def test_changer_la_date_remet_le_rappel_a_faire(conn, qui):
    i = _rappel(conn)
    rappels.faire(conn, qui, i, LE)
    rappels.enregistrer(conn, qui, id=i, titre="Autre Exemple", depart="2027-01-10")
    assert _dates(conn) == []                                       # même date : toujours fait
    rappels.enregistrer(conn, qui, id=i, titre="Autre Exemple", depart="2027-02-10")
    assert _dates(conn) == [("2027-02-10", True)]


@pytest.mark.parametrize("champs", [{"titre": " "}, {"depart": "10/01/2027"}, {"depart": "1800-01-01"}, {"rythme": 5},
                                    {"avant": 4}, {"montant": -3}, {"pour_id": 99}, {"titre": "x" * 81}])
def test_rappel_refuse(conn, qui, champs):
    with pytest.raises(ValueError):
        _rappel(conn, **{"titre": "Exemple", **champs})


def test_une_garantie(conn, qui):
    op = conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2025-01-05', 'Dépense',"
                      " 'CB MAGASIN EXEMPLE', 45000)").lastrowid
    g = rappels.garantie_de(conn, op)
    assert g["id"] is None and g["mois"] == 24 and g["vendeur"] == "CB MAGASIN EXEMPLE" and g["montant"] == 45000
    g.pop("id")
    i = rappels.enregistrer_garantie(conn, qui, id=None, **{**g, "objet": "Lave-linge Exemple"})
    assert rappels.garantie_de(conn, op)["id"] == i
    [x] = rappels.garanties(conn, LE)
    assert x["fin"] == "2027-01-05" and x["jours"] == 21 and x["bientot"] and not x["finie"] and 0.9 < x["part"] < 1
    assert _dates(conn, "garantie") == [("2027-01-05", "Fin de garantie : Lave-linge Exemple")]
    assert rappels.garanties(conn, date(2027, 2, 1))[0]["finie"] and _dates(conn, "garantie", date(2027, 2, 1)) == []
    conn.execute("DELETE FROM operations WHERE id = ?", (op,))      # l'achat supprimé, la garantie reste
    assert rappels.garanties(conn, LE)[0]["operation_id"] is None
    rappels.supprimer_garantie(conn, qui, i)
    assert rappels.garanties(conn, LE) == []
    with pytest.raises(ValueError):
        rappels.enregistrer_garantie(conn, qui, id=None, objet="Vélo Exemple", achat="2026-01-01", mois=0)


def test_les_dates_que_pecule_connait(conn, qui):
    _loyer(conn, 5)                                                 # tous les mois : n'encombre pas la liste
    _loyer(conn, 20, periodicite="Annuel", premier_mois=3, montant=32000)
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Boutique Exemple', 30000, 3, '2026-11-20', 'Courses')")
    cagnotte.ajouter_depense(conn, qui, libelle="Vacances Exemple", montant=90000, mois=7, annee=2027)
    vus = [(e["genre"], e["date"], e["montant"]) for e in rappels.dates(conn, LE)]
    assert vus == [("plusieurs-fois", "2026-12-20", 10000), ("plusieurs-fois", "2027-01-20", 10000),
                   ("charge", "2027-03-20", 32000), ("depense", "2027-07", 90000)]
    assert len([e for e in rappels.dates(conn, LE, toutes_les_charges=True) if e["genre"] == "charge"]) == 13


def test_l_agenda(conn, qui):
    i = _rappel(conn, titre="Contrôle; technique, Exemple", montant=8000, avant=3)
    _rappel(conn, titre="Une ligne très longue pour vérifier le pliage à soixante-quinze octets, accents")
    cagnotte.ajouter_depense(conn, qui, libelle="Vacances Exemple", montant=90000, mois=7, annee=2027)
    texte = rappels.agenda(conn, LE, genres={"rappel"})
    assert texte.startswith("BEGIN:VCALENDAR\r\n") and texte.endswith("END:VCALENDAR\r\n")
    assert f"UID:rappel-{i}-2027-01-10@pecule" in texte and "DTSTART;VALUE=DATE:20270110" in texte
    assert "SUMMARY:Contrôle\\; technique\\, Exemple\r\n" in texte and "TRIGGER:-P3D" in texte
    assert "€" not in texte and "Vacances" not in texte
    assert all(len(l.encode()) <= 75 for l in texte.split("\r\n"))
    assert "accents" in texte.replace("\r\n ", "")
    complet = rappels.agenda(conn, LE, genres={"rappel", "depense"}, montants=True)
    assert "80\\,00" in complet and "DTSTART;VALUE=DATE:20270701" in complet and "jour non connu" in complet


# ---------------------------------------------------------------------------------------------- « À traiter »

def _titres(conn, qui, le=LE):
    return [l["titre"] for l in a_traiter.lister(conn, le, qui)["lignes"]]


def test_rien_a_traiter_sur_une_base_neuve(conn, qui):
    assert a_traiter.lister(conn, LE, qui) == {"lignes": [], "total": 0, "caches": 0}


def test_ce_qui_attend(conn, qui):
    conn.execute("UPDATE rapprochements SET solde_depart = 5000000")
    _rappel(conn, depart="2026-12-10")                              # en retard : tout en haut
    _rappel(conn, titre="Bientôt Exemple", depart="2026-12-18")
    _rappel(conn, titre="Plus tard Exemple", depart="2027-03-01")
    for mois in ("09", "10", "11"):
        _op(conn, f"2026-{mois}-05", "LOYER EXEMPLE", 80000)
        _op(conn, f"2026-{mois}-08", "PRLV ABONNEMENT EXEMPLE", 1299)
        _op(conn, f"2026-{mois}-09", "EAU EXEMPLE", 3000 if mois != "11" else 3100)
    _op(conn, "2026-12-12", "ACHAT EXEMPLE", 500, categorie="À classer")
    _releve(conn, "2026-12-12")
    _loyer(conn, 5)
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire)"
                 " VALUES ('Eau Exemple', 2000, 'Mensuel', 9, 'Logement', 'EAU EXEMPLE')")
    titres = _titres(conn, qui)
    assert titres[0] == "Contrôle technique Exemple" and "Bientôt Exemple" in titres and "Plus tard Exemple" not in titres
    assert "1 opération à classer" in titres
    assert "2 charges attendues ne sont pas passées" in titres
    assert "Eau Exemple a augmenté" in titres
    assert any(t.startswith("Un abonnement ?") and "Abonnement Exemple" in t for t in titres)


def test_plus_tard_et_ignorer(conn, qui):
    autre = personnes.enregistrer(conn, id=None, nom="Personne B", logins=[], ce_pc=False)
    _op(conn, "2026-12-12", "ACHAT EXEMPLE", 500, categorie="À classer")
    _releve(conn, "2026-12-12")
    [l] = a_traiter.lister(conn, LE, qui)["lignes"]
    a_traiter.reporter(conn, qui, l["cle"], LE)
    assert a_traiter.lister(conn, LE, qui) == {"lignes": [], "total": 0, "caches": 1}
    assert len(_titres(conn, autre)) == 1                           # ne vaut que pour soi
    assert "1 opération à classer" in _titres(conn, qui, date(2026, 12, 22))
    a_traiter.reporter(conn, qui, l["cle"], LE, pour_de_bon=True)
    assert "1 opération à classer" not in _titres(conn, qui, date(2028, 12, 22))
    _op(conn, "2026-12-12", "ACHAT EXEMPLE", 700, categorie="À classer")
    assert _titres(conn, qui) == ["2 opérations à classer"]         # la situation a changé : elle revient
    a_traiter.tout_remontrer(conn, qui)
    assert a_traiter.lister(conn, LE, qui)["caches"] == 0
    with pytest.raises(ValueError):
        a_traiter.reporter(conn, qui, "", LE)


def test_le_reste_de_la_liste(conn, qui):
    _op(conn, "2026-10-12", "ACHAT EXEMPLE", 500)
    _releve(conn, "2026-10-12")
    cagnotte.ajouter_depense(conn, qui, libelle="Révision Exemple", montant=30000, mois=11, annee=2026)
    bien = patrimoine.enregistrer_element(conn, qui, id=None, nom="Maison Exemple", genre="bien")
    patrimoine.enregistrer_valeur(conn, qui, bien, date="2025-10-01", valeur=20000000)
    titres = _titres(conn, qui)
    [l] = [l for l in a_traiter.lister(conn, LE, qui)["lignes"] if l["cle"].startswith("valeur:")]
    assert l["lien"] == "#/patrimoine"
    assert "Un relevé à importer" in titres
    assert "Révision Exemple : c'est payé ?" in titres and "Maison Exemple : sa valeur a plus d'un an" in titres


def test_un_decouvert_prevu(conn, qui):
    _releve(conn, "2026-12-14")
    _op(conn, "2026-12-14", "ACHAT EXEMPLE", 90000)                 # il reste 100 €
    _loyer(conn, 20)
    [l] = [l for l in a_traiter.lister(conn, LE, qui)["lignes"] if l["cle"].startswith("decouvert")]
    assert l["presse"] and l["titre"] == "Découvert prévu le 20/12/2026" and l["lien"] == "#/prevision"
    [l] = [l for l in a_traiter.lister(conn, date(2026, 12, 21), qui)["lignes"] if l["cle"].startswith("decouvert")]
    assert l["titre"] == "Le compte serait déjà à découvert"


def _alertes(conn, qui, decouvert="1", masquees=()):
    personnes.definir_preference(conn, qui, "alertes", json.dumps({"decouvert": decouvert, "masquees": list(masquees)}))


def test_un_decouvert_lointain_attend_son_heure(conn, qui):
    """D'origine : le mois en cours et le suivant ; chacun règle son horizon."""
    _releve(conn, "2026-12-14")
    _op(conn, "2026-12-14", "ACHAT EXEMPLE", 90000)
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, premier_mois, projection)"
                 " VALUES ('Travaux Exemple', 9000000, 'Annuel', 10, 3, 1)")
    vu = lambda le=LE: any(t.startswith("Découvert prévu") for t in _titres(conn, qui, le))
    assert not vu() and not vu(date(2027, 1, 31)) and vu(date(2027, 2, 1))
    _alertes(conn, qui, "0")
    assert not vu(date(2027, 2, 28)) and vu(date(2027, 3, 1))
    _alertes(conn, qui, "3")
    assert vu()
    _alertes(conn, qui, "jamais")
    assert not vu(date(2027, 3, 1))


def test_masquer_un_genre_d_alerte(conn, qui):
    autre = personnes.enregistrer(conn, id=None, nom="Personne B", logins=[], ce_pc=False)
    _op(conn, "2026-10-12", "ACHAT EXEMPLE", 500, categorie="À classer")
    _releve(conn, "2026-10-12")
    assert {"Un relevé à importer", "1 opération à classer"} <= set(_titres(conn, qui)) and rappel_import.etat(conn, LE, qui)["montrer"]
    _alertes(conn, qui, masquees=["import", "classer"])
    assert not {"Un relevé à importer", "1 opération à classer"} & set(_titres(conn, qui))
    assert not rappel_import.etat(conn, LE, qui)["montrer"] and rappel_import.etat(conn, LE, autre)["montrer"]
    assert "1 opération à classer" in _titres(conn, autre) and a_traiter.lister(conn, LE, qui)["caches"] == 0


def test_une_dette_saisie_a_la_main_et_des_credits(conn, qui):
    _op(conn, "2026-12-12", "ACHAT EXEMPLE", 500)
    _releve(conn, "2026-12-12")
    dette = patrimoine.enregistrer_element(conn, qui, id=None, nom="Mon prêt", genre="dette")
    patrimoine.enregistrer_valeur(conn, qui, dette, date="2025-06-01", valeur=500000)
    assert _titres(conn, qui) == ["Mon prêt : sa valeur a plus d'un an"]
    credits.enregistrer(conn, qui, nom="Prêt Exemple", famille="immobilier", restant_du=450000)
    [l] = [l for l in a_traiter.lister(conn, LE, qui)["lignes"] if l["cle"].startswith("dette:")]
    assert (l["titre"], l["lien"]) == ("Mon prêt : est-ce un de tes crédits ?", "#/patrimoine")
    patrimoine.dire_si_credit(conn, qui, dette, True)               # la page Crédits la suit : plus rien à tenir ici
    assert _titres(conn, qui) == []


def test_les_liens_portent_un_libelle_avec_des_signes(conn, qui):
    for mois in ("09", "10", "11"):
        _op(conn, f"2026-{mois}-09", "EAU & GAZ EXEMPLE", 3000 if mois != "11" else 3100)
    _releve(conn, "2026-12-12")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire)"
                 " VALUES ('Eau & gaz Exemple', 2000, 'Mensuel', 9, 'Logement', 'EAU & GAZ EXEMPLE')")
    [l] = [l for l in a_traiter.lister(conn, LE, qui)["lignes"] if l["titre"].endswith("augmenté")]
    assert l["lien"] == "#/charges?texte=Eau%20%26%20gaz%20Exemple"
