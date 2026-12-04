from datetime import date

from pecule.demo.releves import csv_carte
from pecule.imports import cartes, pipeline

from fabrique import CARTE_A, COURANT, banque, operation


def test_neutralisation_debit_differe_et_ecart(conn, foyer):
    # carte 1111 : 250,00 + 70,00 − 7,60 (un remboursement) = 312,40, réglés le 06/03
    operation(conn, "2026-02-10", "LIBRAIRIE EXEMPLE", -25000, compte=CARTE_A, date_reglement="2026-03-06")
    operation(conn, "2026-02-12", "RESTAURANT EXEMPLE", -7000, compte=CARTE_A, date_reglement="2026-03-05")
    operation(conn, "2026-02-20", "REMBOURSEMENT EXEMPLE", 760, compte=CARTE_A, date_reglement="2026-03-08")
    operation(conn, "2026-02-25", "CINEMA EXEMPLE", -1200, compte=CARTE_A, date_reglement="2026-03-09")  # hors ±2 j
    ok = operation(conn, "2026-03-06", "DEBIT DIFFERE CARTE 1111", -31240)
    # carte 2222 : un seul achat de 40,00 pour un règlement de 50,00
    operation(conn, "2026-02-14", "PHARMACIE EXEMPLE", -4000, compte="Carte 2222 (Personne B)", date_reglement="2026-03-06")
    ecart = operation(conn, "2026-03-06", "DEBIT DIFFERE CARTE 2222", -5000, date_reglement="2026-03-06")
    deja = operation(conn, "2026-02-06", "DEBIT DIFFERE CARTE 2222", -1000, budget=0, date_reglement="2026-02-06")

    n, ecarts = cartes.neutraliser(conn)
    assert n == 2
    lignes = {r["id"]: r for r in conn.execute("SELECT id, budget, date_reglement FROM operations")}
    assert (lignes[ok]["budget"], lignes[ok]["date_reglement"]) == (0, "2026-03-06")
    assert lignes[ecart]["budget"] == 0 and lignes[deja]["budget"] == 0
    assert ecarts == [cartes.EcartReglement(date(2026, 2, 6), "2222", 1000, 0),
                      cartes.EcartReglement(date(2026, 3, 6), "2222", 5000, 4000)]
    assert cartes.neutraliser(conn)[0] == 0


def test_ecart_tolere_deux_centimes(conn, foyer):
    operation(conn, "2026-02-10", "LIBRAIRIE EXEMPLE", -1002, compte=CARTE_A, date_reglement="2026-03-06")
    operation(conn, "2026-03-06", "DEBIT DIFFERE CARTE 1111", -1000)
    assert cartes.neutraliser(conn) == (1, [])


def test_carte_date_reglement_et_commentaire(conn, foyer, qui):
    fichier = csv_carte("1111", date(2026, 2, 1), date(2026, 2, 28), [
        banque(date(2026, 2, 10), "LIBRAIRIE EXEMPLE", -2500, cat="Loisirs", sc="Livres", valeur=date(2026, 3, 3))])
    pipeline.executer(conn, qui, pipeline.preparer(conn, [fichier]).id)
    op = dict(conn.execute("SELECT * FROM operations").fetchone())
    assert (op["compte"], op["date"], op["type"], op["montant"]) == (CARTE_A, "2026-02-10", "Dépense", 2500)
    assert op["commentaire"] == "Achat carte 1111 - Loisirs / Livres"
    assert op["date_reglement"] == "2026-03-03"
    assert (op["categorie"], op["sous_categorie"]) == ("Shopping", "Livres")


def test_carte_inconnue_creee(conn, foyer, qui):
    fichier = csv_carte("9999", date(2026, 2, 1), date(2026, 2, 28), [
        banque(date(2026, 2, 10), "CB EXEMPLE", -2500, valeur=date(2026, 3, 3))])
    apercu = pipeline.preparer(conn, [fichier])
    assert apercu.fichiers[0].compte == "Carte 9999" and apercu.fichiers[0].erreur is None
    assert conn.execute("SELECT count(*) FROM comptes WHERE numero_carte = '9999'").fetchone()[0] == 0
    pipeline.executer(conn, qui, apercu.id)
    compte = conn.execute("SELECT nom, nature, numero_carte FROM comptes WHERE numero_carte = '9999'").fetchone()
    assert tuple(compte) == ("Carte 9999", "carte", "9999")
    assert conn.execute("SELECT compte FROM operations").fetchone()[0] == "Carte 9999"


def test_ligne_de_compte_debit_differe_reglee_le_jour_meme(conn, foyer, qui):
    from pecule.demo.releves import csv_compte
    fichier = csv_compte("00000000001", date(2026, 3, 1), date(2026, 3, 31), [
        banque(date(2026, 3, 3), "DEBIT DIFFERE CARTE 1111", -2500, "EXREF1")])
    pipeline.executer(conn, qui, pipeline.preparer(conn, [fichier]).id)
    op = conn.execute("SELECT compte, budget, date_reglement FROM operations").fetchone()
    assert tuple(op) == (COURANT, 0, "2026-03-03")
