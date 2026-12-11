"""Les lecteurs des avis de taxe foncière et d'impôt sur le revenu, et de l'échéancier du service déchets (spec lot 8
§ 6.2) : les champs des formulaires de la page Fiscalité (docs/reference/fiscalite.md). Les montants de ces avis
sont en euros entiers ; Pécule compte en centimes.
"""
from __future__ import annotations

import re

from .texte import DATE, NOMBRE, Lecteur, contient, montant, motif, saisie, taux

_NOMBRE_NU = NOMBRE.removeprefix("-?")
_DECIMAL = r"\d+,\d+"
_ENTIER = r"(?<![\w,])\d+(?![\w,])"


def _ligne_de(texte: str, libelle: str) -> str | None:
    """La fin de la ligne qui suit le libellé."""
    trouve = re.search(motif(libelle), texte, re.IGNORECASE)
    if not trouve:
        return None
    fin = texte.find("\n", trouve.end())
    return texte[trouve.end(): fin if fin >= 0 else len(texte)]


def _fin_de_ligne(texte: str, libelle: str, *, signe: bool = False) -> int | None:
    """Le nombre qui termine la ligne du libellé, en centimes ; signé si `signe` (un « - » le précède)."""
    ligne = _ligne_de(texte, libelle)
    if ligne is None:
        return None
    trouve = re.search(rf"(?:([+-])\s*)?({_NOMBRE_NU})\s*%?\s*€?\s*$", ligne)
    if not trouve:
        return None
    valeur = montant(trouve.group(2))
    return -valeur if signe and trouve.group(1) == "-" and valeur else valeur


def _colonnes(texte: str, libelle: str) -> list[int]:
    """Les nombres entiers de la ligne du libellé (deux colonnes : déclarant 1, déclarant 2), en centimes."""
    ligne = _ligne_de(texte, libelle)
    return [montant(x) for x in re.findall(_ENTIER, ligne or "")]


def _heures_sup(texte: str, colonne: str) -> list[int]:
    """Les heures supplémentaires exonérées des deux déclarants (ligne « … RTT……  Nets  a  b »), en centimes."""
    trouve = re.search(rf"Heures\s*suppl[ée]mentaires\s*et\s*jours\s*RTT[.\s]*{colonne}([^\n]*)", texte, re.IGNORECASE)
    return [montant(x) for x in re.findall(_ENTIER, trouve.group(1))] if trouve else []


def _annee(texte: str, *motifs: str) -> int | None:
    for m in motifs:
        if trouve := re.search(m, texte, re.IGNORECASE):
            return int(trouve.group(1))
    return None


# --- taxe foncière -----------------------------------------------------------------------------------------------

def _seulement(ligne: str, motif_nombre: str) -> list[str] | None:
    """Les nombres d'une ligne qui n'a rien d'autre (au moins deux) ; None sinon."""
    morceaux = ligne.split()
    if len(morceaux) >= 2 and all(re.fullmatch(motif_nombre, m) for m in morceaux):
        return morceaux
    return None


def _repartir(valeurs: list[float]) -> dict[str, float | None]:
    """Le tableau de l'avis n'a pas d'intitulés lisibles : la commune vient d'abord ; ensuite un taux d'au moins 1 %
    est l'intercommunalité (puis la TEOM), un taux plus petit la taxe spéciale d'équipement (puis la GEMAPI)."""
    taux_ = {"commune": None, "interco": None, "teom": None, "tse": None, "gemapi": None}
    if not valeurs:
        return taux_
    taux_["commune"] = valeurs[0]
    for v in valeurs[1:]:
        for cle in (("interco", "teom") if v >= 0.01 else ("tse", "gemapi")):
            if taux_[cle] is None:
                taux_[cle] = v
                break
    return taux_


def _lire_taxe_fonciere(texte: str) -> dict:
    lignes = texte.split("\n")
    rangs_taux = [i for i, l in enumerate(lignes) if _seulement(l, _DECIMAL)]
    taux_, base = _repartir([]), None
    if rangs_taux:
        dernier = rangs_taux[-1]
        taux_ = _repartir([taux(x) for x in _seulement(lignes[dernier], _DECIMAL)])
        base = next((montant(entiers[0]) for l in lignes[dernier + 1:] if (entiers := _seulement(l, r"\d+"))), None)
    somme = re.search(rf"{motif('Somme à payer')}.*?({_NOMBRE_NU})\s*(?:€|EUR)", texte, re.IGNORECASE | re.DOTALL)
    champs = {
        "annee": _annee(texte, r"Date limite de paiement\s*:\s*\d{2}/\d{2}/(\d{4})",
                        r"suivantes pour (\d{4})"),
        "base": base, "taux": taux_, "avis": montant(somme.group(1)) if somme else None,
    }
    manquants = [] if taux_["commune"] is not None else ["taux"]
    resultat = saisie("fiscalite", champs, ("annee", "base", "avis"), onglet="taxe_fonciere")
    resultat["champs"]["taux"] = taux_
    resultat["manquants"] += manquants
    return {"saisies": [resultat], "controles": [], "rien": None}


TAXE_FONCIERE = Lecteur(
    type="taxe_fonciere",
    reconnait=lambda t: (re.search(r"taxes?\s*fonci[eè]res?", t, re.IGNORECASE) is not None
                         and contient(t, "Somme à payer")),
    titre=lambda t: f"Avis de taxe foncière {_annee(t, r'paiement\s*:\s*\d{2}/\d{2}/(\d{4})') or ''}".strip(),
    lire=_lire_taxe_fonciere,
)


# --- impôt sur le revenu -----------------------------------------------------------------------------------------

def _lire_impot(texte: str) -> dict:
    salaires = _colonnes(texte, "Salaires....")
    heures = _heures_sup(texte, "Nets") or _heures_sup(texte, "Déclarés")
    marginal = re.search(rf"{motif('Taux marginal d')}\D*?({_DECIMAL})\s*%", texte, re.IGNORECASE)
    retenue = _fin_de_ligne(texte, "Retenue à la source prélevée")
    champs = {
        "annee": _annee(texte, r"Imp[ôo]t sur les revenus de (\d{4})"),
        "avis_en": _annee(texte, r"d[ée]claration de revenus\s+effectu[ée]e\s+en\s+(\d{4})"),
        "salaires_1": salaires[0] if salaires else None,
        "salaires_2": salaires[1] if len(salaires) > 1 else None,
        "revenu_imposable": _fin_de_ligne(texte, "Revenu imposable"),
        "revenu_fiscal": _fin_de_ligne(texte, "Revenu fiscal de référence"),
        "bareme": _fin_de_ligne(texte, "Impôt sur les revenus soumis au barème"),
        "decote": _fin_de_ligne(texte, "Décote", signe=True),
        "impot_net": _fin_de_ligne(texte, "Total de l'impôt sur le revenu net"),
        "retenue_source": abs(retenue) if retenue is not None else None,
        "avance_reprise": _fin_de_ligne(texte, "Avance perçue sur les réductions et crédits d'impôt"),
        "solde": _fin_de_ligne(texte, "Solde d'impôt sur les revenus", signe=True),
        "heures_sup_1": heures[0] if heures else None,
        "heures_sup_2": heures[1] if len(heures) > 1 else None,
        "taux_marginal": taux(marginal.group(1)) if marginal else None,
    }
    attendus = ("annee", "salaires_1", "salaires_2", "revenu_imposable", "revenu_fiscal", "impot_net", "solde",
                "taux_marginal")
    return {"saisies": [saisie("fiscalite", champs, attendus, onglet="impot")], "controles": [], "rien": None}


def _titre_impot(texte: str) -> str:
    annee = _annee(texte, r"Imp[ôo]t sur les revenus de (\d{4})")
    if annee is None:
        return "Avis d'impôt sur le revenu"
    avis_en = _annee(texte, r"d[ée]claration de revenus\s+effectu[ée]e\s+en\s+(\d{4})") or annee + 1
    return f"Avis d'impôt {avis_en} sur les revenus {annee}"


IMPOT = Lecteur(
    type="impot",
    reconnait=lambda t: (re.search(r"Imp[ôo]t sur les revenus de \d{4}", t, re.IGNORECASE) is not None
                         and contient(t, "Revenu fiscal de référence")),
    titre=lambda t: _titre_impot(t),
    lire=_lire_impot,
)


# --- échéancier du service déchets -------------------------------------------------------------------------------

def _lire_dechets(texte: str) -> dict:
    annee = _annee(texte, r"Ech[ée]ancier pour l'ann[ée]e (\d{4})", r"collecte du \d{2}/\d{2}/(\d{4})")
    abonnement = _ligne_de(texte, "Abonnement au service")
    prix = re.findall(_DECIMAL, re.sub(DATE, " ", abonnement or ""))
    levees_supp = _ligne_de(texte, "Levées supp.")
    supp = re.findall(_DECIMAL, re.sub(DATE, " ", levees_supp or ""))
    forfait = re.search(r"forfait de (\d+)", texte, re.IGNORECASE)
    avant = annee - 1 if annee else None
    levees = None
    if avant and (detail := re.search(rf"lev[ée]es sur l'ann[ée]e {avant}\s*\n.*?Nombre de lev[ée]es\s*:\s*(\d+)",
                                       texte, re.IGNORECASE)):
        levees = int(detail.group(1))
    elif forfait:
        levees = int(forfait.group(1)) + (int(montant(supp[1]) // 100) if len(supp) >= 3 else 0)
    cette_annee = {"annee": annee, "tarif": montant(prix[0]) if prix else None,
                   "abonnement": montant(prix[-1]) if prix else None,
                   "regularisation": montant(supp[-1]) if len(supp) >= 3 else None}
    return {"saisies": [saisie("fiscalite", cette_annee, ("annee", "tarif", "abonnement"), onglet="locale"),
                        saisie("fiscalite", {"annee": avant, "levees": levees}, ("annee", "levees"), onglet="locale")],
            "controles": [], "rien": None}


DECHETS = Lecteur(
    type="dechets",
    reconnait=lambda t: (re.search(r"d[ée]chets", t, re.IGNORECASE) is not None
                         and re.search(r"[ée]ch[ée]ancier", t, re.IGNORECASE) is not None
                         and contient(t, "Abonnement au service")),
    titre=lambda t: f"Échéancier déchets {_annee(t, r'Ech[ée]ancier pour l.ann[ée]e (\d{4})') or ''}".strip(),
    lire=_lire_dechets,
)
