"""Fabrique des relevés CSV inventés, dans les formats que Rubaro lit (docs/reference/formats.md).

Ce sont les seuls relevés des tests : le dépôt ne contient aucun fichier CSV.
"""
from __future__ import annotations

from datetime import date

from ..imports.releves import LigneBanque, LignePayPal

ENTETE_BANQUE = ("Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;"
                 "Type operation;Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation")
ENTETE_PAYPAL = ('"Date","Heure","Fuseau horaire","Nom","Type","État","Devise","Montant","Frais","Net",'
                 '"De l\'adresse email","À l\'adresse email","Expédition","Numéro de transaction"')


def _jjmmaaaa(d: date) -> str:
    return d.strftime("%d%m%Y")


def _montant(centimes: int) -> str:
    """-1250 → « -12,50 » (virgule décimale, comme la banque)."""
    signe = "-" if centimes < 0 else ""
    entiers, cents = divmod(abs(centimes), 100)
    return f"{signe}{entiers},{cents:02d}"


def _champ(texte: str, sep: str) -> str:
    return f'"{texte}"' if sep in texte or '"' in texte else texte


def _type_operation(libelle: str) -> str:
    for debut, genre in (("CB ", "Carte"), ("PRLV", "Prelevement"), ("DEBIT", "Prelevement"), ("VIR", "Virement"),
                         ("RETRAIT", "Retrait"), ("PAYPAL", "Prelevement")):
        if libelle.startswith(debut):
            return genre
    return "Carte"


def _banque(lignes: list[LigneBanque]) -> bytes:
    sortie = [ENTETE_BANQUE]
    for l in lignes:
        debit, credit = (_montant(l.montant), "") if l.montant < 0 else ("", _montant(l.montant))
        valeur = l.date_valeur or l.date
        champs = [l.date.strftime("%d/%m/%Y"), l.libelle, l.libelle_complet or l.libelle, l.reference, "", _type_operation(l.libelle),
                  l.cat_banque, l.sc_banque, debit, credit, l.date.strftime("%d/%m/%Y"), valeur.strftime("%d/%m/%Y"), "0"]
        sortie.append(";".join(_champ(c, ";") for c in champs))
    return ("\r\n".join(sortie) + "\r\n").encode("cp1252")


def csv_compte(numero: str, debut: date, fin: date, lignes: list[LigneBanque]) -> tuple[str, bytes]:
    """Relevé du compte courant : `<numéro>_<JJMMAAAA>_<JJMMAAAA>.csv`, Windows-1252, « ; »."""
    return f"{numero}_{_jjmmaaaa(debut)}_{_jjmmaaaa(fin)}.csv", _banque(lignes)


def csv_carte(numero_carte: str, debut: date, fin: date, lignes: list[LigneBanque]) -> tuple[str, bytes]:
    """Relevé d'une carte à débit différé : `carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv` ; la date de valeur est le
    jour où l'achat sera prélevé sur le compte courant."""
    return f"carte_{numero_carte}_{_jjmmaaaa(debut)}_{_jjmmaaaa(fin)}.csv", _banque(lignes)


def csv_paypal(lignes: list[LignePayPal]) -> tuple[str, bytes]:
    """Relevé PayPal : `Download.csv`, UTF-8 avec BOM, « , », chaque champ entre guillemets."""
    sortie = [ENTETE_PAYPAL]
    for l in lignes:
        champs = [l.date.strftime("%d/%m/%Y"), l.heure, "Europe/Paris", l.nom, l.type_paypal, l.etat, "EUR",
                  _montant(l.montant), "0,00", _montant(l.montant), "", "", "", l.numero]
        sortie.append(",".join('"{}"'.format(c.replace('"', '""')) for c in champs))
    return "Download.csv", ("\r\n".join(sortie) + "\r\n").encode("utf-8-sig")
