"""Reconnaître un relevé et en lire les lignes : compte courant, carte à débit différé, PayPal.

Le genre se lit dans le nom du fichier (`<numéro>_<JJMMAAAA>_<JJMMAAAA>.csv`, `carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv`)
ou, pour PayPal, dans l'en-tête. Seules les positions des colonnes comptent (docs/reference/formats.md).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import PurePath
from typing import Literal

from ..argent import en_centimes
from . import lecture

FORMATS_ATTENDUS = ("<numéro de compte>_<JJMMAAAA>_<JJMMAAAA>.csv (relevé du compte), "
                    "carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv (relevé d'une carte)")
_SUFFIXE_TELECHARGEMENT = re.compile(r"\s*\(\d+\)$")
_HUIT_CHIFFRES = re.compile(r"^\d{8}$")


@dataclass(frozen=True)
class LigneBanque:
    numero_ligne: int
    date: Date
    libelle: str
    montant: int            # centimes, signé : négatif pour un débit
    reference: str
    cat_banque: str
    sc_banque: str
    date_valeur: Date | None


@dataclass(frozen=True)
class LignePayPal:
    numero_ligne: int
    date: Date
    heure: str
    nom: str
    type_paypal: str
    etat: str
    montant: int            # centimes, signé comme dans l'export PayPal
    numero: str


@dataclass
class Releve:
    nom_fichier: str
    genre: Literal["compte", "carte", "paypal"]
    source: str
    numero: str
    debut: Date
    fin: Date
    lignes: list = field(default_factory=list)


class ReleveInconnu(Exception):
    """Le fichier n'est pas un relevé que Pécule sait lire."""


class LigneIllisible(Exception):
    """Une ligne du relevé a un montant illisible ; porte le numéro de ligne dans le fichier."""

    def __init__(self, nom_fichier: str, numero_ligne: int, detail: str):
        self.numero_ligne = numero_ligne
        super().__init__(f"{nom_fichier}, ligne {numero_ligne} : {detail}")


def _date_du_nom(nom: str, morceau: str) -> Date:
    try:
        return Date(int(morceau[4:]), int(morceau[2:4]), int(morceau[:2]))
    except ValueError:
        raise ReleveInconnu(f"« {nom} » : « {morceau} » n'est pas une date (JJMMAAAA).") from None


def _lire_nom(nom: str) -> tuple[str, str, Date, Date] | None:
    """(genre, numéro, début, fin) d'après le nom du fichier ; None si le nom n'a pas une forme bancaire."""
    base = _SUFFIXE_TELECHARGEMENT.sub("", PurePath(nom).stem.strip())
    morceaux = base.split("_")
    if len(morceaux) == 3 and morceaux[0] and all(_HUIT_CHIFFRES.match(m) for m in morceaux[1:]):
        genre, numero, d, f = "compte", morceaux[0], morceaux[1], morceaux[2]
    elif (len(morceaux) == 4 and morceaux[0].lower() == "carte" and re.fullmatch(r"\d{4}", morceaux[1])
          and all(_HUIT_CHIFFRES.match(m) for m in morceaux[2:])):
        genre, numero, d, f = "carte", morceaux[1], morceaux[2], morceaux[3]
    else:
        return None
    debut, fin = _date_du_nom(nom, d), _date_du_nom(nom, f)
    if fin < debut:
        raise ReleveInconnu(f"« {nom} » : la période finit avant de commencer.")
    return genre, numero, debut, fin


def _montant(nom: str, numero_ligne: int, valeur: str) -> int | None:
    try:
        return en_centimes(valeur)
    except ValueError:
        raise LigneIllisible(nom, numero_ligne, f"le montant « {valeur.strip()} » est illisible.") from None


def _lignes_banque(nom: str, contenu: str) -> list[LigneBanque]:
    lignes = contenu.splitlines()
    if not lignes:
        return []
    sep = lecture.separateur(lignes[0])
    trouvees = []
    for numero_ligne, brute in enumerate(lignes[1:], start=2):
        if not brute.strip():
            continue
        champs = lecture.decouper(brute, sep)
        if len(champs) < 12:
            continue
        jour = lecture.date(champs[0])
        if jour is None:
            continue
        debit = _montant(nom, numero_ligne, champs[8])
        montant = debit if debit else _montant(nom, numero_ligne, champs[9])
        if not montant:
            continue
        trouvees.append(LigneBanque(
            numero_ligne=numero_ligne, date=jour, libelle=champs[1].strip(), montant=montant,
            reference=champs[3].strip(), cat_banque=champs[6].strip(), sc_banque=champs[7].strip(),
            date_valeur=lecture.date(champs[11])))
    return trouvees


def _est_paypal(entete: str) -> bool:
    noms = {c.strip().lower() for c in lecture.decouper(entete, ",")}
    return {"date", "heure", "fuseau horaire"} <= noms


def _lignes_paypal(nom: str, contenu: str) -> list[LignePayPal]:
    trouvees = []
    for numero_ligne, brute in enumerate(contenu.splitlines()[1:], start=2):
        if not brute.strip():
            continue
        champs = lecture.decouper(brute, ",")
        if len(champs) < 14:
            continue
        jour = lecture.date(champs[0])
        if jour is None:
            continue
        montant = _montant(nom, numero_ligne, champs[7])
        trouvees.append(LignePayPal(
            numero_ligne=numero_ligne, date=jour, heure=champs[1].strip(), nom=champs[3].strip(),
            type_paypal=champs[4].strip(), etat=champs[5].strip(), montant=montant or 0, numero=champs[13].strip()))
    return trouvees


def reconnaitre(nom_fichier: str, contenu: bytes) -> Releve:
    """Reconnaît le relevé et lit ses lignes ; lève ReleveInconnu ou LigneIllisible."""
    nom = PurePath(nom_fichier).name
    texte = lecture.texte(contenu)
    d_apres_nom = _lire_nom(nom)
    if d_apres_nom:
        genre, numero, debut, fin = d_apres_nom
        source = f"Compte {numero}" if genre == "compte" else f"Carte {numero}"
        return Releve(nom, genre, source, numero, debut, fin, _lignes_banque(nom, texte))
    premiere = next(iter(texte.splitlines()), "")
    if _est_paypal(premiere):
        lignes = _lignes_paypal(nom, texte)
        if not lignes:
            raise ReleveInconnu(f"Le relevé PayPal « {nom} » ne contient aucune opération lisible.")
        dates = [l.date for l in lignes]
        return Releve(nom, "paypal", "PayPal", "", min(dates), max(dates), lignes)
    raise ReleveInconnu(f"« {nom} » n'est pas un relevé reconnu. Pécule attend un fichier nommé {FORMATS_ATTENDUS}, "
                        "ou un relevé PayPal (son en-tête commence par Date, Heure, Fuseau horaire).")
