"""Les fichiers des autres banques : données inventées, formes des exports courants."""
import io
from datetime import date

import openpyxl
import pytest

from pecule.imports import formats
from pecule.imports.releves import LigneIllisible, ReleveInconnu, reconnaitre_tous

JOUR = date(2026, 12, 14)


def lire(contenu, nom="export.csv"):
    return reconnaitre_tous(nom, contenu if isinstance(contenu, bytes) else contenu.encode())


def lignes(contenu, nom="export.csv"):
    return [(l.date, l.libelle, l.montant) for r in lire(contenu, nom) for l in r.lignes]


@pytest.mark.parametrize("contenu", [
    "dateOp;dateVal;label;category;categoryParent;amount;accountNum;accountbalance\n"
    '2026-12-14;2026-12-15;"CARTE 13/12 MAGASIN EXEMPLE";"Courses";"Vie courante";-42,10;00000000009;100,00\n',
    'Téléchargement du 01/01/2027;\n\nCompte n° 00000000009;\n\nDate;Libellé;Débit euros;Crédit euros;\n'
    '14/12/2026;"CARTE 13/12\nMAGASIN EXEMPLE";42,10;;\n',
    '="00000000009";01/12/2026;30/12/2026;1;100,00 EUR\n\nDate de l\'opération;Libellé;Détail de l\'écriture;'
    "Montant de l'opération;Devise\n14/12/2026;CARTE 13/12;CARTE 13/12 MAGASIN EXEMPLE;-42,10;EUR\n",
    'Numéro Compte   ;00000000009\nType         ;Exemple\nSolde (EUROS)   ;100,00\n\nDate;Libellé;Montant(EUROS);\n'
    '14/12/2026;"CARTE 13/12 MAGASIN EXEMPLE";-42,10;\n',
    "Date\tLibellé\tNuméro de compte\tMontant\n14.12.26\tCARTE 13/12 MAGASIN EXEMPLE\t00000000009\t(42,10)\n",
    "compte n° 00000000009;exemple;14/12/2026;;100,00\n14/12/2026;CARTE;Achat;CARTE 13/12 MAGASIN EXEMPLE;-42,10\n",
])
@pytest.mark.parametrize("encodage", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_csv_reconnu_par_ses_colonnes(contenu, encodage):
    [r] = lire(contenu.encode(encodage))
    assert [(l.date, l.libelle, l.montant) for l in r.lignes] == [(JOUR, "CARTE 13/12 MAGASIN EXEMPLE", -4210)]
    assert (r.genre, r.numero, r.source, r.format) == ("compte", "00000000009", "Compte 00000000009", "CSV")


def test_details_d_un_csv():
    [r] = lire("dateOp;dateVal;label;category;categoryParent;amount;accountNum;accountbalance\n"
               "2026-12-14;2026-12-15;MAGASIN EXEMPLE;Courses;Vie courante;-1 042,10;00000000009;100,00\n"
               "2026-12-13;2026-12-13;VIR PERSONNE A;Virements;Virements;1.200,00;00000000009;1142,10\n")
    l = r.lignes[0]
    assert (l.cat_banque, l.sc_banque, l.date_valeur, l.montant) == ("Vie courante", "Courses", date(2026, 12, 15), -104210)
    assert r.lignes[1].montant == 120000
    assert r.solde == (10000, JOUR) and (r.debut, r.fin, r.periode_sure) == (date(2026, 12, 13), JOUR, False)


def test_montants_et_dates_a_l_anglaise():
    """La virgule des milliers et le mois d'abord se devinent sur la colonne entière."""
    assert lignes("Date,Description,Amount\n12/14/2026,SHOP,\"-1,042.10\"\n12/30/2026,PAY,\"2,000\"\n") == [
        (JOUR, "SHOP", -104210), (date(2026, 12, 30), "PAY", 200000)]
    assert lignes("Date,Description,Amount\n05/12/2026,SHOP,-4.2\n")[0][0] == date(2026, 12, 5)     # sans indice : le jour d'abord


def test_en_attente_autre_monnaie_et_frais():
    [r] = lire("Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
               "CARD,Current,2026-12-13 10:00:00,2026-12-14 10:00:00,Magasin Exemple,-42.00,0.10,EUR,COMPLETED,100.00\n"
               "CARD,Current,2026-12-14 10:00:00,,Café Exemple,-3.00,0.00,EUR,PENDING,\n"
               "CARD,Current,2026-12-14 10:00:00,2026-12-14 11:00:00,Shop,-3.00,0.00,USD,COMPLETED,50.00\n")
    assert [(l.date, l.libelle, l.montant) for l in r.lignes] == [(JOUR, "Magasin Exemple", -4210)]
    assert r.ignorees == {formats.ATTENTE: 1, formats.MONNAIE: 1}
    with pytest.raises(ReleveInconnu, match="en euros"):
        lire("Date,Description,Amount,Currency\n2026-12-14,Shop,-3.00,USD\n")


def test_sens_dans_une_colonne():
    assert lignes("Date;Libellé;Montant;Sens\n14/12/2026;MAGASIN EXEMPLE;42,10;D\n15/12/2026;VIR PERSONNE A;10,00;C\n") == [
        (JOUR, "MAGASIN EXEMPLE", -4210), (date(2026, 12, 15), "VIR PERSONNE A", 1000)]


def test_plusieurs_comptes_dans_un_fichier():
    par_colonne = lire("Date;Libellé;Montant;Numéro de compte\n14/12/2026;A;-1,00;00000000001\n14/12/2026;B;-2,00;00000000002\n")
    par_bloc = lire("Compte n° 00000000001;\nDate;Libellé;Débit;Crédit\n14/12/2026;A;1,00;\n\nCompte n° 00000000002;\n"
                    "Date;Libellé;Débit;Crédit\n14/12/2026;B;2,00;\n")
    for releves in (par_colonne, par_bloc):
        assert [(r.numero, [l.montant for l in r.lignes]) for r in releves] == [("00000000001", [-100]), ("00000000002", [-200])]


def test_sans_en_tetes():
    assert lignes("14/12/2026;15/12/2026;MAGASIN EXEMPLE;42,10;\n16/12/2026;16/12/2026;VIR PERSONNE A;;10,00\n") == [
        (JOUR, "MAGASIN EXEMPLE", -4210), (date(2026, 12, 16), "VIR PERSONNE A", 1000)]
    assert lignes("14/12/2026;MAGASIN EXEMPLE;-42,10;100,00\n15/12/2026;VIR PERSONNE A;10,00;110,00\n")[1][2] == 1000


def test_libelle_passe_partout_complete_par_le_detail():
    entete = "Date;Libellé;Détail;Montant\n"
    assert lignes(entete + "14/12/2026;PRLV SEPA;ORGANISME EXEMPLE;-5,00\n")[0][1] == "PRLV SEPA ORGANISME EXEMPLE"
    assert lignes(entete + "14/12/2026;MAGASIN;Carte 1111;-5,00\n")[0][1] == "MAGASIN"


def test_rien_n_est_perdu_en_silence():
    entete = "Date;Libellé;Montant\n"
    with pytest.raises(LigneIllisible, match="ligne 3"):
        lire(entete + "14/12/2026;A;-1,00\n14/12/2026;B;12,0,0x-3\n")
    with pytest.raises(ReleveInconnu, match="ses dates"):
        lire(entete + "14 déc 2026;A;-1,00\n")
    # un guillemet jamais refermé n'avale pas les lignes suivantes
    assert len(lignes(entete + '14/12/2026;"CAFE;-1,00\n' + "15/12/2026;B;-1,00\n" * 8)) >= 8


def test_classeur_excel():
    wb = openpyxl.Workbook()
    for l in (["Compte", "00000000009"], [], ["Date", "Libellé", "Débit", "Crédit"], [JOUR, "MAGASIN EXEMPLE", -42.1, None],
              [JOUR, "VIR PERSONNE A", None, 10]):
        wb.active.append(l)
    wb.save(tampon := io.BytesIO())
    [r] = lire(tampon.getvalue(), "export.xlsx")
    assert (r.numero, r.format, [l.montant for l in r.lignes]) == ("00000000009", "Excel", [-4210, 1000])
    with pytest.raises(ReleveInconnu, match="ne s'ouvre pas"):
        lire(b"PK\x03\x04rien", "export.xlsx")
    with pytest.raises(ReleveInconnu, match="ancien classeur"):
        lire(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 20, "export.xls")


OFX = """OFXHEADER:100
DATA:OFXSGML
CHARSET:1252

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>EUR
<BANKACCTFROM><BANKID>00000<ACCTID>00000000009<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20261201<DTEND>20261230
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261214120000[+1:CET]<TRNAMT>-42.10<FITID>A1<NAME>PRLV SEPA<MEMO>ORGANISME &amp; EXEMPLE</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261216<TRNAMT>+1000,00<FITID>A2<NAME>VIR PERSONNE A</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>957.90<DTASOF>20261230</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""


def test_ofx():
    [r] = lire(OFX, "releve.ofx")
    assert [(l.date, l.libelle, l.montant, l.reference) for l in r.lignes] == [
        (JOUR, "PRLV SEPA ORGANISME & EXEMPLE", -4210, "A1"), (date(2026, 12, 16), "VIR PERSONNE A", 100000, "A2")]
    assert (r.numero, r.debut, r.fin, r.periode_sure) == ("00000000009", date(2026, 12, 1), date(2026, 12, 30), True)
    assert r.solde == (95790, date(2026, 12, 30))
    with pytest.raises(ReleveInconnu, match="en euros"):
        lire(OFX.replace("<CURDEF>EUR", "<CURDEF>USD"), "releve.ofx")


def test_ofx_xml_sans_signe():
    """OFX 2 (XML, balises fermées) ; des montants sans signe prennent celui du type."""
    xml = ("<?xml version='1.0'?><OFX><CCSTMTRS><CURDEF>EUR</CURDEF><CCACCTFROM><ACCTID>1111</ACCTID></CCACCTFROM><BANKTRANLIST>"
           "<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261214</DTPOSTED><TRNAMT>42.10</TRNAMT><NAME>MAGASIN</NAME></STMTTRN>"
           "<STMTTRN><TRNTYPE>CREDIT</TRNTYPE><DTPOSTED>20261214</DTPOSTED><TRNAMT>5.00</TRNAMT><NAME>AVOIR</NAME></STMTTRN>"
           "</BANKTRANLIST></CCSTMTRS></OFX>")
    assert lignes(xml, "carte.ofx") == [(JOUR, "MAGASIN", -4210), (JOUR, "AVOIR", 500)]


def test_qif():
    qif = ("!Account\nNCompte Exemple\nTBank\n^\n!Type:Bank\nD01/12/2026\nT100.00\nPSolde initial\nL[Compte Exemple]\n^\n"
           "D14/12'26\nT-1,042.10\nPMAGASIN EXEMPLE\nLCourses:Supermarché\n^\nD30/12/2026\nT10.00\nPVIR PERSONNE A\n^\n")
    [r] = lire(qif, "releve.qif")
    assert [(l.date, l.libelle, l.montant, l.cat_banque, l.sc_banque) for l in r.lignes] == [
        (JOUR, "MAGASIN EXEMPLE", -104210, "Courses", "Supermarché"), (date(2026, 12, 30), "VIR PERSONNE A", 1000, "", "")]
    assert r.etiquette == "Compte Exemple"
    with pytest.raises(ReleveInconnu, match="aucune opération"):
        lire("!Type:Cat\nNCourses\n^\n", "categories.qif")


CAMT = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt><Stmt>
<FrToDt><FrDtTm>2026-12-01T00:00:00</FrDtTm><ToDtTm>2026-12-30T00:00:00</ToDtTm></FrToDt>
<Acct><Id><IBAN>FR7600000000000000000000953</IBAN></Id></Acct>
<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy="EUR">57.90</Amt><CdtDbtInd>DBIT</CdtDbtInd><Dt><Dt>2026-12-30</Dt></Dt></Bal>
<Ntry><Amt Ccy="EUR">42.10</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2026-12-14</Dt></BookgDt>
<AcctSvcrRef>REF1</AcctSvcrRef><NtryDtls><TxDtls><RltdPties><Cdtr><Pty><Nm>ORGANISME EXEMPLE</Nm></Pty></Cdtr></RltdPties>
<RmtInf><Ustrd>Facture exemple</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">5.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>PDNG</Sts><BookgDt><Dt>2026-12-15</Dt></BookgDt></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


def test_camt():
    [r] = lire(CAMT, "releve.xml")
    l = r.lignes[0]
    assert (l.date, l.libelle, l.libelle_complet, l.montant, l.reference) == (JOUR, "ORGANISME EXEMPLE", "Facture exemple", -4210, "REF1")
    assert len(r.lignes) == 1 and r.ignorees == {formats.ATTENTE: 1}
    assert (r.debut, r.fin, r.solde) == (date(2026, 12, 1), date(2026, 12, 30), (-5790, date(2026, 12, 30)))
    with pytest.raises(ReleveInconnu):
        lire(CAMT.replace("<Document", "<!DOCTYPE a><Document"), "releve.xml")


def test_numeros_de_compte():
    for vrai in ("00000000009", "FR76 0000 0000 0000 0000 0000 953", '="00000000009"', "0000001X020"):
        assert formats._est_numero(vrai)
    for faux in ("20270101120000", "1767225600", "01012026", "export", "2026", ""):
        assert not formats._est_numero(faux)
