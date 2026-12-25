"""Les lecteurs de factures d'eau et d'électricité (spec lot 8 § 6.2) : les champs du formulaire de la page Eau ou
Électricité (docs/reference/compteurs.md). Deux présentations de facture d'eau sont connues ; la facture
d'électricité a deux cadrans (heures creuses, le principal, et heures pleines) et parfois un compteur « Base » qui
devient heures pleines / heures creuses en cours d'année.
"""
from __future__ import annotations

import re

from .texte import (
    DATE,
    DATE_LIBRE,
    NOMBRE,
    Lecteur,
    apres,
    contient,
    date_fr,
    euros_lisibles,
    jour_lisible,
    montant,
    motif,
    saisie,
)

_ENTIER = r"(?<![\w,])\d+(?![\w,])"


def _premier(texte: str, libelles: tuple[str, ...]) -> int | None:
    """Le premier montant qui suit l'un des libellés, dans l'ordre où ils sont donnés."""
    for libelle in libelles:
        if (valeur := apres(texte, libelle, NOMBRE)) is not None:
            return montant(valeur)
    return None


def _ligne(texte: str, libelle: str) -> tuple[str, str] | None:
    """La ligne qui contient le libellé (depuis le libellé) et la ligne suivante."""
    trouve = re.search(motif(libelle), texte, re.IGNORECASE)
    if not trouve:
        return None
    reste = texte[trouve.end():].split("\n")
    return reste[0], (reste[1] if len(reste) > 1 else "")


def _dernier_de_ligne(texte: str, libelle: str, *, ligne_suivante: bool = False) -> int | None:
    """Le dernier montant de la ligne du libellé (ou de la suivante, si la ligne n'en a pas)."""
    lignes = _ligne(texte, libelle)
    if lignes is None:
        return None
    for ligne in (lignes[0], lignes[1]) if ligne_suivante else (lignes[0],):
        valeurs = [montant(x) for x in re.findall(NOMBRE, ligne) if "," in x]
        if valeurs:
            return valeurs[-1]
    return None


def _controle(montants: dict, total: int | None) -> list[str]:
    if total is None or not montants:
        return []
    somme = sum(v for v in montants.values() if v is not None)
    if abs(somme - total) > 1:
        return [(f"Le total des blocs ({euros_lisibles(somme)}) ne tombe pas sur le total imprimé "
                 f"({euros_lisibles(total)}) : vérifie les montants.")]
    return []


# --- eau ---------------------------------------------------------------------------------------------------------

def _index_eau(texte: str) -> tuple[int | None, int | None, str | None]:
    """L'ancien et le nouvel index, et la date du relevé, sur la ligne qui suit l'en-tête du tableau des compteurs."""
    lignes = texte.split("\n")
    for i, ligne in enumerate(lignes):
        if contient(ligne, "Ancien") and (contient(ligne, "Nouvel Index") or contient(ligne, "Nouveau relevé")):
            suivante = next((l for l in lignes[i + 1:] if l.strip()), "")
            coupure = re.search(rf"{DATE}|relev[ée]|estim[ée]", suivante, re.IGNORECASE)
            avant = suivante[:coupure.start()] if coupure else suivante
            entiers = [int(x) for x in re.findall(_ENTIER, avant)]
            jour = re.search(DATE, suivante)
            if len(entiers) >= 2:
                return entiers[-2], entiers[-1], date_fr(jour.group(0)) if jour else None
    return None, None, None


_MONTANT_EXACT = r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+),\d{2}"


def _echeancier(texte: str) -> list[dict]:
    """Les prélèvements annoncés : celui du solde, puis les mensualités, à leurs dates (le cadre tient sur une page)."""
    page = next((p for p in texte.split("\f") if contient(p, "chéancier")), "")
    echeances, genre = [], None
    for ligne in page.split("\n"):
        if contient(ligne, "chéancier"):      # « échéancier », « Echéancier en cours »
            genre = "mensualite"
        elif contient(ligne, "Prélèvement du solde"):
            genre = "solde"
        trouve = re.search(rf"({DATE})[^\S\n]+({_MONTANT_EXACT})", ligne)
        if genre and trouve and (jour := date_fr(trouve.group(1))):
            echeances.append({"date": jour, "montant": montant(trouve.group(2)), "solde": genre == "solde"})
    return echeances


def _controle_echeancier(texte: str, echeances: list[dict]) -> list[str]:
    attendu = _premier(texte, ("Total restant à prélever",))
    somme = sum(e["montant"] for e in echeances if not e["solde"])
    if not echeances or attendu is None or somme == attendu:
        return []
    return [(f"Les mensualités de l'échéancier ({euros_lisibles(somme)}) ne tombent pas sur le total imprimé "
             f"({euros_lisibles(attendu)}) : vérifie-les.")]


def _lire_eau(texte: str) -> dict:
    depart, fin_index, releve = _index_eau(texte)
    periode = re.search(rf"DU\s*({DATE})\s*AU\s*({DATE})", texte, re.IGNORECASE)
    montants = {
        "eau": _premier(texte, ("Total DISTRIBUTION DE L'EAU", "Potabilisation et distribution de l'eau")),
        "assainissement": _premier(texte, ("Total COLLECTE ET/OU TRAITEMENT DES EAUX USEES",
                                           "Collecte et dépollution des eaux usées")),
        "organismes": _premier(texte, ("Total ORGANISMES PUBLICS", "Organismes publics")),
        "regularisation": _premier(texte, ("Régularisation sur facture précédente",)),
    }
    montants = {k: v for k, v in montants.items() if v is not None}
    total = (_dernier_de_ligne(texte, "Sous-total général") if contient(texte, "Sous-total général")
             else _dernier_de_ligne(texte, "Total général"))
    echeancier = _echeancier(texte)
    champs = {
        "date_facture": date_fr(apres(texte, "FACTURE du", DATE_LIBRE)),
        "debut": date_fr(periode.group(1)) if periode else None,
        "fin": releve or (date_fr(periode.group(2)) if periode else None),
        "index_depart": depart, "index_fin": fin_index, "montants": montants, "total_facture": total,
        "mensualite": _premier(texte, ("Montant des mensualités", "Montant de la mensualité")),
        "echeancier": echeancier or None,
    }
    return {"saisies": [saisie("eau", champs, ("date_facture", "debut", "fin", "index_depart", "index_fin",
                                                "total_facture", "mensualite"),
                               montants_attendus=("eau", "assainissement", "organismes"))],
            "controles": _controle(montants, total) + _controle_echeancier(texte, echeancier), "rien": None}


EAU = Lecteur(
    type="eau",
    reconnait=lambda t: contient(t, "FACTURE du", "Organismes publics", "assainissement"),
    titre=lambda t: f"Facture d'eau du {jour_lisible(date_fr(apres(t, 'FACTURE du', DATE_LIBRE)))}",
    lire=_lire_eau,
)


# --- électricité -------------------------------------------------------------------------------------------------

def _index_electricite(texte: str) -> dict[str, list[int]]:
    """Par cadran (principal : heures creuses ou base ; hp : heures pleines), le premier index de départ et le dernier
    index de fin, ligne après ligne du tableau de la consommation."""
    debut = re.search(motif("Index début"), texte, re.IGNORECASE)
    fin = re.search(motif("Contributions et taxes"), texte, re.IGNORECASE)
    bloc = texte[debut.end(): fin.start() if fin and fin.start() > debut.end() else len(texte)]
    cadrans: dict[str, list[int]] = {}
    en_attente = None
    for brute in bloc.split("\n"):
        ligne = brute.strip()
        continuation = re.match(r"Compteur\s*N", ligne, re.IGNORECASE) is not None
        ligne = re.sub(r"-?\s*Compteur\s*N°?\s*\d+", " ", ligne, flags=re.IGNORECASE)
        etiquette = re.match(r"(Heures\s*Pleines|Heures\s*Creuses|Base)\b(.*)", ligne, re.IGNORECASE)
        if etiquette:
            cadran = "hp" if "pleine" in etiquette.group(1).lower() else "principal"
            reste = etiquette.group(2)
            if not re.match(r"\s*\d", reste):          # « Heures Creuses : 2H00-8H00 … » : l'index suit à la ligne
                en_attente = cadran
                continue
        elif continuation and en_attente:
            cadran, reste = en_attente, ligne
        else:
            continue
        en_attente = None
        entiers = [int(x) for x in re.findall(_ENTIER, reste)]
        if len(entiers) >= 2:
            if cadran not in cadrans:
                cadrans[cadran] = [entiers[0], entiers[1]]
            cadrans[cadran][1] = entiers[1]
    return cadrans


def _lire_electricite(texte: str) -> dict:
    if not contient(texte, "Index début"):
        return {"saisies": [], "controles": [],
                "rien": "Facture d'électricité sans relevé de compteur (un avoir ?) : rien à enregistrer."}
    periodes = re.findall(rf"P[ée]riode\s*du\s*({DATE})\s*au\s*({DATE})", texte, re.IGNORECASE)
    cadrans = _index_electricite(texte)
    principal, hp = cadrans.get("principal", [None, None]), cadrans.get("hp", [None, None])
    montants = {
        "abonnement": _dernier_de_ligne(texte, "Abonnement d'électricité"),
        "consommation": _dernier_de_ligne(texte, "Consommation d'électricité"),
        "services": _dernier_de_ligne(texte, "Services, prestations et frais annexes"),
        "taxes": _dernier_de_ligne(texte, "Contributions et taxes liées à l'énergie", ligne_suivante=True),
        "tva": _dernier_de_ligne(texte, "TVA (identique"),
    }
    montants = {k: v for k, v in montants.items() if v is not None}
    total = montant(apres(texte, "Total TTC", NOMBRE))
    reglees = _dernier_de_ligne(texte, "Mensualités réglées")
    champs = {
        "date_facture": date_fr(apres(texte, "FACTURE D'ÉLECTRICITÉ DU", DATE_LIBRE)),
        "debut": date_fr(periodes[0][0]) if periodes else None,
        "fin": date_fr(periodes[-1][1]) if periodes else None,
        "index_depart": principal[0], "index_fin": principal[1],
        "index_depart_2": hp[0], "index_fin_2": hp[1],
        "montants": montants, "total_facture": total, "reglees": abs(reglees) if reglees is not None else None,
    }
    return {"saisies": [saisie("electricite", champs, ("date_facture", "debut", "fin", "index_depart", "index_fin",
                                                        "total_facture"),
                               montants_attendus=("abonnement", "consommation", "taxes", "tva"))],
            "controles": _controle(montants, total), "rien": None}


def _titre_electricite(texte: str) -> str:
    jour = date_fr(apres(texte, "FACTURE D'ÉLECTRICITÉ DU", DATE_LIBRE))
    return f"Facture d'électricité du {jour_lisible(jour)}" if jour else "Facture d'électricité"


ELECTRICITE = Lecteur(
    type="electricite",
    reconnait=lambda t: contient(t, "FACTURE", "Total TTC") and re.search(r"[ÉE]LECTRICIT[ÉE]", t, re.IGNORECASE) is not None,
    titre=_titre_electricite,
    lire=_lire_electricite,
)


# --- échéancier d'électricité, reçu à part de la facture ------------------------------------------------------------

def _lire_echeancier_electricite(texte: str) -> dict:
    """Le tableau « Dates de prélèvement / Montants TTC » : une mensualité par ligne, seule avec sa date."""
    debut = re.search(motif("Dates de prélèvement"), texte, re.IGNORECASE)
    echeances = []
    une_ligne = re.compile(rf"\s*({DATE_LIBRE})\s+({_MONTANT_EXACT})\s*(?:€|EUR)?\s*")
    for ligne in texte[debut.end():].split("\n") if debut else []:
        trouve = une_ligne.fullmatch(ligne)
        if trouve and (jour := date_fr(trouve.group(1))):
            echeances.append({"date": jour, "montant": montant(trouve.group(2)), "solde": False})
        elif echeances and ligne.strip():
            break                                  # la fin du tableau
    if not echeances:
        return {"saisies": [], "controles": [],
                "rien": "Échéancier d'électricité reconnu, mais ses mensualités n'ont pas pu être lues : saisis-les."}
    return {"saisies": [saisie("electricite", {"echeancier": echeances}, (), onglet="echeancier")],
            "controles": [], "rien": None}


def _titre_echeancier(texte: str) -> str:
    # la date suit le titre, parfois à la ligne d'après, derrière le texte de la colonne de gauche
    trouve = re.search(motif("chéancier d'électricité") + rf".{{0,300}}?\bDU\s+({DATE_LIBRE})\s*N°", texte,
                       re.IGNORECASE | re.DOTALL)
    jour = date_fr(trouve.group(1)) if trouve else None
    return f"Échéancier d'électricité du {jour_lisible(jour)}" if jour else "Échéancier d'électricité"


ECHEANCIER_ELECTRICITE = Lecteur(
    type="echeancier_electricite",
    reconnait=lambda t: contient(t, "chéancier d'électricité", "Dates de prélèvement", "mensualités"),
    titre=_titre_echeancier,
    lire=_lire_echeancier_electricite,
)
