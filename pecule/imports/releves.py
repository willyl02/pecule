"""Reconnaître un relevé et en lire les lignes : compte courant, carte à débit différé, PayPal.

Le genre se lit dans le nom du fichier ou, pour PayPal, dans l'en-tête. Le nom est lu avec souplesse, la banque
change parfois sa façon de nommer ses exports (`00000000001_…`, puis `operations_00000000001_…`) : les deux derniers
blocs de 8 chiffres sont la période (JJMMAAAA), l'autre bloc de chiffres est le numéro du compte ou de la carte, et
un mot du nom (« carte », « facturettes », « cb »…) dit qu'il s'agit d'une carte. Sans mot qui le dise, un numéro de
quatre chiffres dont toutes les lignes sont des paiements par carte est une carte ; le reste est un compte. Seules les
positions des colonnes comptent (docs/reference/formats.md).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import PurePath
from typing import Literal

from ..argent import en_centimes
from . import lecture

FORMATS_ATTENDUS = ("<numéro de compte>_<JJMMAAAA>_<JJMMAAAA>.csv ou operations_<numéro de compte>_<JJMMAAAA>_"
                    "<JJMMAAAA>.csv (relevé du compte), carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv ou facturettes_<NNNN>_"
                    "<JJMMAAAA>_<JJMMAAAA>.csv (relevé d'une carte)")
_SUFFIXE_TELECHARGEMENT = re.compile(r"\s*\(\d+\)$")
_HUIT_CHIFFRES = re.compile(r"^\d{8}$")
_SEPARATEURS = re.compile(r"[_\s.\-]+")
_NUMERO_MASQUE = re.compile(r"^[A-Za-z*#]*?(\d{4,})$")       # « XXXX1111 », « ****1111 » : les chiffres de la fin
# un mot du nom qui dit « carte » (sans casse ni accents)
MOTS_CARTE = frozenset({"carte", "cartes", "cb", "card", "facturette", "facturettes", "differe", "debit-differe"})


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
    libelle_complet: str = field(default="", compare=False)      # « PRLV … » : qui prélève vraiment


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
    # pour les fichiers des autres banques (formats.py)
    format: str = ""                              # « CSV », « OFX »… ; vide pour les exports lus d'après leur nom
    periode_sure: bool = True                     # la période est écrite, pas déduite des opérations
    solde: tuple[int, Date] | None = None         # celui que la banque annonce
    ignorees: dict[str, int] = field(default_factory=dict)       # raison → lignes laissées de côté
    etiquette: str = ""                           # le nom du compte, tel que le fichier l'écrit
    empreinte: str = ""                           # pour retrouver le compte choisi la fois d'avant


class ReleveInconnu(Exception):
    """Le fichier n'est pas un relevé que Rubaro sait lire."""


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


def _plier(mot: str) -> str:
    return mot.lower().translate(str.maketrans("éèêàâîôûç", "eeeaaiouc"))


def _lire_nom(nom: str) -> tuple[str | None, str, Date, Date] | None:
    """(genre, numéro, début, fin) d'après le nom du fichier ; None si le nom n'a pas une forme bancaire (deux
    dates JJMMAAAA et un numéro). Le genre est None quand aucun mot du nom ne dit « carte » : le contenu tranchera."""
    base = _SUFFIXE_TELECHARGEMENT.sub("", PurePath(nom).stem.strip())
    morceaux = [m for m in _SEPARATEURS.split(base) if m]
    dates = [i for i, m in enumerate(morceaux) if _HUIT_CHIFFRES.match(m)][-2:]
    if len(dates) < 2:
        return None
    reste = [m for i, m in enumerate(morceaux) if i not in dates]
    numeros = [x[1] for m in reste if (x := _NUMERO_MASQUE.match(m))]
    if not numeros:
        return None
    carte = any(_plier(m) in MOTS_CARTE for m in reste)
    numero = numeros[-1][-4:] if carte else numeros[-1]
    debut, fin = _date_du_nom(nom, morceaux[dates[0]]), _date_du_nom(nom, morceaux[dates[1]])
    if fin < debut:
        raise ReleveInconnu(f"« {nom} » : la période finit avant de commencer.")
    return ("carte" if carte else None), numero, debut, fin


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
            date_valeur=lecture.date(champs[11]), libelle_complet=champs[2].strip()))
    return trouvees


def _que_des_paiements_carte(contenu: str) -> bool:
    """Toutes les opérations du fichier sont des paiements par carte (colonne « Type opération ») : un relevé de
    carte à débit différé, pas celui du compte."""
    lignes = contenu.splitlines()
    if len(lignes) < 2:
        return False
    sep = lecture.separateur(lignes[0])
    types = [lecture.decouper(l, sep)[5].strip().lower() for l in lignes[1:]
             if l.strip() and len(lecture.decouper(l, sep)) >= 12 and lecture.date(lecture.decouper(l, sep)[0])]
    return bool(types) and all(t.startswith("carte") for t in types)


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
    """Reconnaît le relevé (le premier, si le fichier en porte plusieurs) et lit ses lignes."""
    return reconnaitre_tous(nom_fichier, contenu)[0]


def reconnaitre_tous(nom_fichier: str, contenu: bytes) -> list[Releve]:
    """Reconnaît les relevés du fichier, un par compte, et lit leurs lignes ; lève ReleveInconnu ou LigneIllisible."""
    from . import formats
    nom = PurePath(nom_fichier).name
    if formats.est_standard(contenu):
        return formats.lire(nom, contenu) or _inconnu(nom)
    texte = lecture.texte(contenu)
    d_apres_nom = _lire_nom(nom)
    if d_apres_nom:
        genre, numero, debut, fin = d_apres_nom
        lignes = _lignes_banque(nom, texte)
        if genre is None:
            genre = "carte" if len(numero) == 4 and _que_des_paiements_carte(texte) else "compte"
        source = f"Compte {numero}" if genre == "compte" else f"Carte {numero}"
        if lignes or not (autres := formats.lire(nom, contenu)):      # un nom du même genre, d'autres colonnes
            return [Releve(nom, genre, source, numero, debut, fin, lignes)]
        return autres
    premiere = next(iter(texte.splitlines()), "")
    if _est_paypal(premiere):
        lignes = _lignes_paypal(nom, texte)
        if not lignes:
            raise ReleveInconnu(f"Le relevé PayPal « {nom} » ne contient aucune opération lisible.")
        dates = [l.date for l in lignes]
        return [Releve(nom, "paypal", "PayPal", "", min(dates), max(dates), lignes)]
    return formats.lire(nom, contenu) or _inconnu(nom)


def _inconnu(nom: str):
    raise ReleveInconnu(f"« {nom} » n'est pas un relevé reconnu. Rubaro lit les exports OFX, QIF et CAMT.053, les CSV et les "
                        "classeurs Excel qui ont une colonne de date, un libellé et un montant (ou un débit et un crédit), et "
                        f"le relevé PayPal. Il reconnaît aussi, d'après leur nom, {FORMATS_ATTENDUS}.")
