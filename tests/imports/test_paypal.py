from datetime import date

import pytest

from pecule import classement
from pecule.imports import paypal as P
from pecule.imports.releves import Releve

from fabrique import operation, paypal

MARS = date(2026, 3, 10)


def releve(*lignes) -> Releve:
    dates = [l.date for l in lignes]
    return Releve("Download.csv", "paypal", "PayPal", "", min(dates), max(dates), list(lignes))


@pytest.mark.parametrize("type_paypal, nature", [
    ("Virement bancaire sur le compte PayPal", "Prélèvement bancaire"),
    ("Autorisation générale", "Autorisation"), ("Annulation d'autorisation", "Autorisation"),
    ("Remboursement de paiement", "Remboursement"), ("Paiement express", "Achat"),
    ("paiement préapprouvé", "Achat"), ("Retrait général", "Retrait"), ("Dépôt général", "Dépôt"),
    ("Conversion de devise", "Autre"),
])
def test_nature(type_paypal, nature):
    assert P.nature(type_paypal) == nature


def test_paypal_doublon_par_numero(conn, foyer):
    achat = paypal(MARS, "14:02:11", "Boutique Exemple", "Paiement express", -2500, "1AB23")
    r = P.importer(conn, releve(achat, achat), None, classement.charger_classeur(conn))
    assert (r["ajoutees"], r["deja"], r["achats"], r["total_achats"]) == (1, 1, 1, 2500)
    meme_numero_autre_etat = paypal(MARS, "14:02:11", "Boutique Exemple", "Paiement express", -2500, "1ab23",
                                     etat="Remboursé")
    r = P.importer(conn, releve(achat, meme_numero_autre_etat), None, classement.charger_classeur(conn))
    assert (r["ajoutees"], r["deja"]) == (1, 1)
    assert conn.execute("SELECT count(*) FROM paypal").fetchone()[0] == 2


def test_paypal_marchand_par_horodatage(conn, foyer):
    lignes = [paypal(MARS, "14:02:11", "", "Virement bancaire sur le compte PayPal", 2500, "2CD"),
              paypal(MARS, "14:02:11", "Boutique Exemple", "Paiement express", -2500, "1AB"),
              paypal(MARS, "18:30:00", "", "Virement bancaire sur le compte PayPal", 900, "3EF"),
              paypal(MARS, "18:30:00", "Jeux Exemple", "Autorisation générale", -900, "4GH")]
    r = P.importer(conn, releve(*lignes), None, classement.charger_classeur(conn))
    assert (r["achats"], r["prelevements"]) == (1, 2)
    vues = {x["numero"]: dict(x) for x in conn.execute("SELECT * FROM paypal")}
    assert vues["2CD"]["marchand"] == "Boutique Exemple" and vues["2CD"]["nature"] == "Prélèvement bancaire"
    assert (vues["2CD"]["categorie"], vues["2CD"]["sous_categorie"]) == ("Shopping", "En ligne")
    assert (vues["1AB"]["categorie"], vues["1AB"]["sous_categorie"]) == ("Shopping", "En ligne")
    assert (vues["3EF"]["marchand"], vues["3EF"]["categorie"]) == ("Jeux Exemple", "À classer")
    assert vues["4GH"]["categorie"] is None   # une autorisation n'est pas classée
    assert vues["1AB"]["montant"] == -2500


def test_rapprochement_paypal_le_plus_proche(conn, foyer):
    lignes = [paypal(date(2026, 3, 8), "10:00:00", "Librairie en ligne Exemple", "Virement bancaire sur le compte PayPal", 2500, "A"),
              paypal(date(2026, 3, 10), "10:00:00", "Boutique Exemple", "Virement bancaire sur le compte PayPal", 2500, "B"),
              paypal(date(2026, 3, 1), "10:00:00", "Jeux Exemple", "Virement bancaire sur le compte PayPal", 1000, "C")]
    P.importer(conn, releve(*lignes), None, classement.charger_classeur(conn))
    premiere = operation(conn, "2026-03-12", "PAYPAL EUROPE EXEMPLE", -2500, categorie="Paiements non ventilés",
                         sous_categorie="PayPal")
    seconde = operation(conn, "2026-03-13", "PAYPAL EUROPE EXEMPLE", -2500, categorie="Paiements non ventilés",
                        sous_categorie="PayPal")
    loin = operation(conn, "2026-03-08", "PAYPAL EUROPE EXEMPLE", -1000)   # 7 jours après : trop loin
    r = P.rapprocher(conn)
    assert r == {"lignes": 3, "appariees": 2, "sans": 1, "classees": 2}
    vues = {x["numero"]: (x["correspondance_date"], x["ecart_jours"]) for x in conn.execute("SELECT * FROM paypal")}
    assert vues == {"B": ("2026-03-12", 2), "A": ("2026-03-13", 5), "C": (None, None)}
    ops = {x["id"]: dict(x) for x in conn.execute("SELECT * FROM operations")}
    assert ops[premiere]["commentaire"] == "PayPal : Boutique Exemple"
    assert (ops[premiere]["categorie"], ops[premiere]["sous_categorie"]) == ("Shopping", "En ligne")
    assert (ops[seconde]["categorie"], ops[seconde]["sous_categorie"]) == ("Shopping", "Livres")
    assert ops[loin]["commentaire"] == ""
    # remis à blanc puis refait : mêmes paires, et rien de plus à classer
    assert P.rapprocher(conn) == {**r, "classees": 0}
    assert {x["numero"]: (x["correspondance_date"], x["ecart_jours"]) for x in conn.execute("SELECT * FROM paypal")} == vues


def test_rapprochement_ne_classe_que_non_ventiles_ou_a_classer(conn, foyer):
    lignes = [paypal(date(2026, 3, 10), "10:00:00", "Boutique Exemple", "Virement bancaire sur le compte PayPal", 2500, "A"),
              paypal(date(2026, 3, 10), "11:00:00", "Boutique Exemple", "Virement bancaire sur le compte PayPal", 3000, "B"),
              paypal(date(2026, 3, 10), "12:00:00", "Boutique Exemple", "Virement bancaire sur le compte PayPal", 3500, "C"),
              paypal(date(2026, 3, 10), "13:00:00", "Inconnu Exemple", "Virement bancaire sur le compte PayPal", 4000, "D")]
    P.importer(conn, releve(*lignes), None, classement.charger_classeur(conn))
    a_classer = operation(conn, "2026-03-11", "PAYPAL EUROPE", -2500)
    a_la_main = operation(conn, "2026-03-11", "PAYPAL EUROPE", -3000, categorie="Sorties", sous_categorie="Cinéma",
                          commentaire="PayPal : ancien marchand")
    commentee = operation(conn, "2026-03-11", "PAYPAL EUROPE", -3500, categorie="Paiements non ventilés",
                          sous_categorie="PayPal", commentaire="cadeau d'anniversaire")
    sans_categorie = operation(conn, "2026-03-11", "PAYPAL EUROPE", -4000, categorie="Paiements non ventilés",
                               sous_categorie="PayPal")
    assert P.rapprocher(conn)["classees"] == 2
    ops = {x["id"]: dict(x) for x in conn.execute("SELECT * FROM operations")}
    assert (ops[a_classer]["categorie"], ops[a_classer]["commentaire"]) == ("Shopping", "PayPal : Boutique Exemple")
    assert (ops[a_la_main]["categorie"], ops[a_la_main]["commentaire"]) == ("Sorties", "PayPal : Boutique Exemple")
    assert (ops[commentee]["categorie"], ops[commentee]["commentaire"]) == ("Shopping", "cadeau d'anniversaire")
    assert (ops[sans_categorie]["categorie"], ops[sans_categorie]["commentaire"]) == ("Paiements non ventilés",
                                                                                     "PayPal : Inconnu Exemple")


def test_rejouer_les_regles_garde_le_classement_venu_de_paypal(conn, foyer):
    P.importer(conn, releve(paypal(date(2026, 3, 10), "10:00:00", "Boutique Exemple",
                                   "Virement bancaire sur le compte PayPal", 2500, "A")),
               None, classement.charger_classeur(conn))
    op = operation(conn, "2026-03-11", "PAYPAL EUROPE", -2500, categorie="Paiements non ventilés", sous_categorie="PayPal")
    P.rapprocher(conn)
    assert classement.rejouer_regles(conn, None, portee="toutes_sauf_main") == 0
    assert tuple(conn.execute("SELECT categorie, sous_categorie FROM operations WHERE id = ?", (op,)).fetchone()) == (
        "Shopping", "En ligne")
