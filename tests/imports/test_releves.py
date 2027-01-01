from datetime import date

import pytest

from pecule.demo.releves import csv_carte, csv_compte, csv_paypal
from pecule.imports.releves import LigneBanque, LigneIllisible, LignePayPal, ReleveInconnu, reconnaitre

JANVIER = (date(2026, 1, 1), date(2026, 1, 31))


def ligne_fictive(**autres):
    champs = dict(numero_ligne=2, date=date(2026, 1, 2), libelle="CB BOULANGERIE DU COIN", montant=-1250,
                  reference="", cat_banque="Alimentation", sc_banque="Boulangerie", date_valeur=date(2026, 1, 2))
    return LigneBanque(**{**champs, **autres})


def achat_paypal(**autres):
    champs = dict(numero_ligne=2, date=date(2026, 3, 10), heure="14:02:11", nom="Boutique Exemple",
                  type_paypal="Paiement express", etat="Terminé", montant=-2500, numero="1AB23456CD789012E")
    return LignePayPal(**{**champs, **autres})


def test_reconnait_compte_par_nom():
    r = reconnaitre(*csv_compte("00000000001", *JANVIER, [ligne_fictive()]))
    assert (r.genre, r.source, r.numero, r.debut, r.fin) == ("compte", "Compte 00000000001", "00000000001", *JANVIER)
    assert r.lignes == [ligne_fictive()]


def test_reconnait_carte():
    nom, contenu = csv_carte("1111", *JANVIER, [ligne_fictive(date_valeur=date(2026, 2, 3))])
    assert nom == "carte_1111_01012026_31012026.csv"
    r = reconnaitre(nom.replace("carte", "CARTE"), contenu)
    assert (r.genre, r.source, r.numero) == ("carte", "Carte 1111", "1111")
    assert r.lignes[0].date_valeur == date(2026, 2, 3)


def test_reconnait_paypal_par_entete():
    nom, contenu = csv_paypal([achat_paypal()])
    assert nom == "Download.csv"
    r = reconnaitre("Releve quelconque.csv", contenu)
    assert (r.genre, r.source, r.numero) == ("paypal", "PayPal", "")
    assert r.lignes == [achat_paypal()]


def test_nom_avec_suffixe_de_telechargement():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    r = reconnaitre(nom.replace(".csv", " (1).csv"), contenu)
    assert (r.genre, r.fin) == ("compte", date(2026, 1, 31))


def test_fichier_renomme_se_lit_par_ses_colonnes():
    """Les mêmes lignes, au mot près, que sous le nom donné par la banque ; seul le numéro du compte est perdu."""
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive(reference="EXA1"), ligne_fictive(montant=241800)])
    attendu, lu = reconnaitre(nom, contenu), reconnaitre("releve-janvier.csv", contenu)
    assert lu.lignes == attendu.lignes and [l.libelle_complet for l in lu.lignes] == [l.libelle_complet for l in attendu.lignes]
    assert (lu.genre, lu.numero, lu.format, lu.periode_sure) == ("compte", "", "CSV", False)


def test_fichier_inconnu_donne_les_formats_attendus():
    with pytest.raises(ReleveInconnu) as e:
        reconnaitre("notes.txt", b"Penser au pain ; et au lait\n")
    assert "OFX, QIF et CAMT.053" in str(e.value)
    assert "<numéro de compte>_<JJMMAAAA>_<JJMMAAAA>.csv" in str(e.value)
    assert "carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv" in str(e.value)
    assert "operations_<numéro de compte>" in str(e.value) and "facturettes_<NNNN>" in str(e.value)


# --- des noms qui changent : la banque renomme parfois ses exports ----------------------------------------------------

def test_nouveau_nom_du_releve_de_compte():
    _, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    r = reconnaitre("operations_00000000001_01012026_31012026.csv", contenu)
    assert (r.genre, r.source, r.numero, r.debut, r.fin) == ("compte", "Compte 00000000001", "00000000001", *JANVIER)
    assert r.lignes == [ligne_fictive()]


@pytest.mark.parametrize("nom", ["facturettes_1111_01012026_31012026.csv", "Facturettes 1111 01012026 31012026 (2).csv",
                                 "releve-CB-1111-01012026-31012026.csv", "export_carte_XXXX1111_01012026_31012026.csv",
                                 "carte_00001111_01012026_31012026.csv", "01012026_31012026_facturettes_1111.csv"])
def test_nouveaux_noms_du_releve_de_carte(nom):
    _, contenu = csv_carte("1111", *JANVIER, [ligne_fictive(date_valeur=date(2026, 2, 3))])
    r = reconnaitre(nom, contenu)
    assert (r.genre, r.source, r.numero, r.debut, r.fin) == ("carte", "Carte 1111", "1111", *JANVIER)


def test_sans_mot_qui_le_dise_le_contenu_tranche():
    achats = [ligne_fictive(), ligne_fictive(numero_ligne=3, libelle="CB MARCHE EXEMPLE")]
    _, carte = csv_carte("1111", *JANVIER, achats)
    assert reconnaitre("export_1111_01012026_31012026.csv", carte).genre == "carte"
    _, compte = csv_compte("1111", *JANVIER, [*achats, ligne_fictive(numero_ligne=4, libelle="PRLV ASSURANCE EXEMPLE")])
    assert reconnaitre("export_1111_01012026_31012026.csv", compte).genre == "compte"
    # un long numéro sans mot « carte » reste un compte, même si le relevé n'a que des achats par carte
    assert reconnaitre("export_00000000001_01012026_31012026.csv", carte).genre == "compte"


def test_nom_avec_dates_sans_numero():
    _, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    r = reconnaitre("operations_01012026_31012026.csv", contenu)
    assert (r.numero, r.lignes) == ("", [ligne_fictive()])
    with pytest.raises(ReleveInconnu, match="n'est pas un relevé reconnu"):
        reconnaitre("operations_01012026_31012026.csv", b"rien\n")


def test_date_impossible_dans_le_nom_refusee():
    _, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    with pytest.raises(ReleveInconnu, match="32132026"):
        reconnaitre("00000000001_01012026_32132026.csv", contenu)
    with pytest.raises(ReleveInconnu, match="avant"):
        reconnaitre("00000000001_31012026_01012026.csv", contenu)


def test_debit_negatif_credit_positif():
    salaire = ligne_fictive(numero_ligne=3, libelle="VIR SALAIRE EXEMPLE", montant=245012, reference="DEF654321",
                            cat_banque="Revenus", sc_banque="Salaires")
    r = reconnaitre(*csv_compte("00000000001", *JANVIER, [ligne_fictive(), salaire]))
    assert [l.montant for l in r.lignes] == [-1250, 245012]
    assert r.lignes[1].reference == "DEF654321"


def test_ligne_montant_nul_ignoree():
    nulle = ligne_fictive(numero_ligne=3, libelle="FRAIS OFFERTS", montant=0)
    r = reconnaitre(*csv_compte("00000000001", *JANVIER, [ligne_fictive(), nulle, ligne_fictive(numero_ligne=4)]))
    assert [l.numero_ligne for l in r.lignes] == [2, 4]


def test_lignes_courtes_vides_ou_sans_date_ignorees():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    contenu += b"\r\n\r\nTotal;;;;\r\nSolde au 31/01;x;x;x;x;x;x;x;-1,00;;x;x;x\r\n"
    assert len(reconnaitre(nom, contenu).lignes) == 1


def test_accents_windows_1252():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive(libelle="CAFÉ DE LA GARE", sc_banque="Café")])
    assert "CAFÉ".encode("cp1252") in contenu
    ligne = reconnaitre(nom, contenu).lignes[0]
    assert (ligne.libelle, ligne.sc_banque) == ("CAFÉ DE LA GARE", "Café")


def test_paypal_utf8_bom():
    nom, contenu = csv_paypal([achat_paypal(nom="Boutique Été")])
    assert contenu.startswith("﻿".encode("utf-8"))
    r = reconnaitre(nom, contenu)
    assert (r.lignes[0].nom, r.lignes[0].etat) == ("Boutique Été", "Terminé")


def test_paypal_periode_lue_dans_le_contenu():
    lignes = [achat_paypal(date=date(2026, 3, 10)), achat_paypal(numero_ligne=3, date=date(2026, 3, 2), numero="X2"),
              achat_paypal(numero_ligne=4, date=date(2026, 3, 28), numero="X3")]
    r = reconnaitre(*csv_paypal(lignes))
    assert (r.debut, r.fin) == (date(2026, 3, 2), date(2026, 3, 28))


def test_paypal_sans_operation_refuse():
    with pytest.raises(ReleveInconnu, match="aucune opération"):
        reconnaitre(*csv_paypal([]))


def test_point_virgule_dans_des_guillemets():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive(libelle="CB MARCHE; HALLES")])
    assert b'"CB MARCHE; HALLES"' in contenu
    assert reconnaitre(nom, contenu).lignes[0].libelle == "CB MARCHE; HALLES"


def test_csv_reenregistre_par_excel():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive()])
    contenu = contenu.replace(b"02/01/2026", b"2026-01-02 00:00:00").replace(b"-12,50", b"-12.5")
    assert reconnaitre(nom, contenu).lignes[0].montant == -1250


def csv_avec_montant_illisible_ligne_3():
    nom, contenu = csv_compte("00000000001", *JANVIER, [ligne_fictive(), ligne_fictive(numero_ligne=3, montant=-777)])
    return nom, contenu.replace(b"-7,77", b"-7,7x")


def test_ligne_illisible_donne_son_numero():
    with pytest.raises(LigneIllisible, match="ligne 3") as e:
        reconnaitre(*csv_avec_montant_illisible_ligne_3())
    assert e.value.numero_ligne == 3
