"""Reprise des compteurs (*Eau*, *Électricité*) et de la fiscalité (*Taxe foncière*, *Fiscalité locale*, *Impôt sur
le revenu*) — docs/reference/reprise.md, Compteurs et Fiscalité.

Seules les saisies sont reprises : les factures reçues (pas les projections), les années dont la base, le coût ou le
revenu imposable est une valeur (pas une formule), les réglages et les hypothèses de la simulation. Les cellules
calculées servent à la comparaison. Les références des factures de déchets (*Fiscalité locale* G36:G59) ne sont
jamais lues.
"""
from __future__ import annotations

import re

from ..argent import en_euros
from ..compteurs import REGLAGES
from ..fiscalite import COLLECTIVITES, HYPOTHESES_DECHETS

COLONNES_FACTURE = ("date_facture", "debut", "fin", "index_depart", "index_fin", "index_depart_2", "index_fin_2", "eau",
                    "assainissement", "organismes", "regularisation", "abonnement", "consommation", "services",
                    "taxes", "tva", "total_facture", "mensualite", "reglees", "exceptionnelle", "commentaire")
# Par compteur : lignes des factures, colonnes des montants (dans l'ordre des blocs), du total imprimé, de la
# mensualité de la facture, des mensualités réglées, de l'index de fin du second cadran.
_COMPTEURS = {
    "eau": {"lignes": (14, 42), "montants": "IJKL", "total": "N", "mensualite": "Q", "reglees": None, "cadran_2": None},
    "electricite": {"lignes": (14, 31), "montants": "KLMNO", "total": "Q", "mensualite": None, "reglees": "T",
                    "cadran_2": "H"},
}
_TAUX = {"commune": "D", "interco": "F", "teom": "H", "tse": "J", "gemapi": "L"}
_SIMULATION = {"dechets_forfait_levees": "B92", "dechets_prix_levee": "B93", "dechets_objectif_levees": "B94",
               "dechets_tarif": "B95", "teom_taux_avant": "B105"}
_IMPOT = ((6, {"avis_en": ("B", "entier"), "parts": ("C", "nombre"), "salaires_1": ("D", "montant"),
               "salaires_2": ("E", "montant"), "revenu_imposable": ("G", "montant"),
               "revenu_fiscal": ("H", "montant"), "impot_net": ("I", "montant"), "taux_marginal": ("K", "nombre"),
               "solde": ("L", "montant")}),
          (40, {"heures_sup_1": ("E", "montant"), "heures_sup_2": ("F", "montant"),
                "prime_partage": ("G", "montant")}),
          (73, {"bareme": ("B", "montant"), "decote": ("C", "montant"), "reduction": ("D", "montant"),
                "reprise_avance": ("E", "montant"), "credit_garde": ("F", "montant"),
                "credit_modernisation": ("G", "montant")}),
          (107, {"retenue_source": ("C", "montant"), "avance_reprise": ("D", "montant")}),
          (140, {"garde_depenses": ("B", "montant"), "garde_retenu": ("C", "montant")}))
COMMENTAIRE_SIMULATION = "repris du classeur"
_QUATRE_CHIFFRES = re.compile(r"\d{4}")


def annee(v) -> int | None:
    """Une année : entier, flottant entier ou texte de quatre chiffres (les années des feuilles de fiscalité sont du
    texte dans le classeur)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if 1900 < v < 3000 else None
    if isinstance(v, float):
        return annee(int(v)) if v.is_integer() else None
    if isinstance(v, str) and _QUATRE_CHIFFRES.fullmatch(v.strip()):
        return annee(int(v.strip()))
    return None


def _nombre(lecteur, cellule, feuille: str, ligne: int, champ: str) -> float | None:
    """Un taux, une dérive, un nombre de parts : nombre, ou texte « 3,5 » / « 3,5 % » ; vide → None."""
    v = lecteur.brute(cellule, feuille, ligne, champ)
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, int | float) and not isinstance(v, bool):
        return float(v)
    texte = str(v).strip()
    try:
        return float(texte.replace("%", "").replace(",", ".").replace(" ", "")) / (100 if "%" in texte else 1)
    except ValueError:
        lecteur.signaler(feuille, ligne, f"{champ} illisible « {texte} » (ignoré).")
        return None


def _valeur(v) -> bool:
    """Une saisie (nombre ou texte), pas une formule ni une cellule vide."""
    if v is None or isinstance(v, bool):
        return False
    return not (isinstance(v, str) and (not v.strip() or v.lstrip().startswith("=")))


def _valeurs(wf, feuille: str, colonne: str, premiere: int, derniere: int) -> dict[int, bool]:
    """Ligne → la cellule de la colonne est une saisie (lecture des formules)."""
    i = ord(colonne) - ord("A") + 1
    saisies = dict.fromkeys(range(premiere, derniere + 1), False)
    lignes = wf[feuille].iter_rows(min_row=premiere, max_row=derniere, min_col=i, max_col=i, values_only=True)
    for n, ligne in zip(range(premiere, derniere + 1), lignes, strict=False):
        saisies[n] = bool(ligne) and _valeur(ligne[0])
    return saisies


# ================================================================== compteurs
def _rattachement(d, compteur: str, lecteur) -> tuple[str | None, str | None]:
    nom = REGLAGES[compteur].sous_categorie_du_classeur
    for s in d.sous_categories:
        if s["nom"].casefold() == nom.casefold():
            return s["categorie"], s["nom"]
    lecteur.signaler(REGLAGES[compteur].nom, 10,
                     f"aucune sous-catégorie « {nom} » dans Paramètres : compteur non rattaché.")
    return None, None


def _factures(ws, compteur: str, lecteur) -> list[dict]:
    reglage, cols = REGLAGES[compteur], _COMPTEURS[compteur]
    f = ws.title
    factures, fins = [], set()
    for n in range(cols["lignes"][0], cols["lignes"][1] + 1):
        montants = {bloc: lecteur.montant(ws[f"{c}{n}"], f, n, libelle)
                    for (bloc, libelle), c in zip(reglage.blocs.items(), cols["montants"], strict=True)}
        if all(v is None for v in montants.values()):
            continue   # une projection, ou une ligne vide
        fin = lecteur.date(ws[f"C{n}"], f, n, "fin de période")
        index_fin = lecteur.entier(ws[f"F{n}"], f, n, "index de fin")
        if fin is None or index_fin is None:
            lecteur.signaler(f, n, "facture sans fin de période ou sans index de fin : non reprise.")
            continue
        if fin in fins:
            lecteur.signaler(f, n, f"une facture finit déjà le {fin:%d/%m/%Y} : non reprise.")
            continue
        fins.add(fin)
        jour = lecteur.date(ws[f"A{n}"], f, n, "date de facture")
        if jour is None:
            lecteur.signaler(f, n, "date de facture vide : la fin de période est retenue.")
            jour = fin
        ligne = dict.fromkeys(COLONNES_FACTURE)
        ligne.update(montants, compteur=compteur, date_facture=jour.isoformat(), fin=fin.isoformat(),
                     index_fin=index_fin, exceptionnelle=0, commentaire="",
                     total_facture=lecteur.montant(ws[f"{cols['total']}{n}"], f, n, "total de la facture"))
        if cols["mensualite"]:
            ligne["mensualite"] = lecteur.montant(ws[f"{cols['mensualite']}{n}"], f, n, "mensualité")
        if cols["reglees"]:
            ligne["reglees"] = lecteur.montant(ws[f"{cols['reglees']}{n}"], f, n, "mensualités réglées")
        if cols["cadran_2"]:
            ligne["index_fin_2"] = lecteur.entier(ws[f"{cols['cadran_2']}{n}"], f, n, "index de fin du second cadran")
        if not factures:   # la première : son début et ses index de départ (les suivantes enchaînent)
            debut = lecteur.date(ws[f"B{n}"], f, n, "début de période")
            ligne["debut"] = debut.isoformat() if debut else None
            ligne["index_depart"] = lecteur.entier(ws[f"E{n}"], f, n, "index de début")
            if cols["cadran_2"]:
                ligne["index_depart_2"] = lecteur.entier(ws[f"G{n}"], f, n, "index de début du second cadran")
            if debut is None:
                lecteur.signaler(f, n, "début de période vide : à compléter dans Pécule.")
            if ligne["index_depart"] is None:
                lecteur.signaler(f, n, "index de début vide : à compléter dans Pécule.")
        elif index_fin < factures[-1]["index_fin"]:   # compteur changé : son index de départ est en E
            ligne["index_depart"] = lecteur.entier(ws[f"E{n}"], f, n, "index de début")
            lecteur.signaler(f, n, "index de fin plus petit que celui de la facture précédente : nouveau compteur"
                                   + (f", parti de {ligne['index_depart']}." if ligne["index_depart"] is not None
                                      else " (index de début à compléter dans Pécule)."))
        factures.append(ligne)
    return factures


def lire_compteurs(wb, d, lecteur) -> None:
    """Les réglages des deux compteurs et leurs factures reçues."""
    for compteur, reglage in REGLAGES.items():
        if reglage.nom not in wb.sheetnames:
            continue
        ws = wb[reglage.nom]
        f = ws.title
        categorie, sous_categorie = _rattachement(d, compteur, lecteur)
        mensualite = None
        if compteur == "electricite":
            mensualite = lecteur.montant(ws["C10"], f, 10, "mensualité en cours")
        d.compteurs[compteur] = {
            "categorie": categorie, "sous_categorie": sous_categorie,
            "derive_prix": _nombre(lecteur, ws["A10"], f, 10, "dérive du prix") or 0.0,
            "derive_volume": _nombre(lecteur, ws["B10"], f, 10, "dérive du volume") or 0.0,
            "mensualite": mensualite}
        d.factures.extend(_factures(ws, compteur, lecteur))


# ================================================================== fiscalité
def _taxe_fonciere(wb, wf, lecteur) -> list[dict]:
    ws, f = wb["Taxe foncière"], "Taxe foncière"
    bases = _valeurs(wf, f, "B", 5, 29)
    lignes, vues = [], set()
    for n in range(5, 30):
        a = annee(lecteur.brute(ws[f"A{n}"], f, n, "année"))
        if a is None or not bases[n]:
            continue   # pas d'année, ou une base projetée
        if a in vues:
            lecteur.signaler(f, n, f"année {a} en double : non reprise.")
            continue
        vues.add(a)
        base = lecteur.montant(ws[f"B{n}"], f, n, "base")
        if base is not None and base < 0:
            lecteur.signaler(f, n, "base négative : à compléter dans Pécule.")
            base = None
        ligne = {"annee": a, "base": base}
        for cle, colonne in _TAUX.items():
            taux = _nombre(lecteur, ws[f"{colonne}{n}"], f, n, f"taux {COLLECTIVITES[cle]}")
            if taux is not None and taux < 0:
                lecteur.signaler(f, n, f"taux {COLLECTIVITES[cle]} négatif (ignoré).")
                taux = None
            ligne[f"taux_{cle}"] = taux
        ligne["avis"] = lecteur.montant(ws[f"Q{n}"], f, n, "montant de l'avis")
        lignes.append(ligne)
    return sorted(lignes, key=lambda x: x["annee"])


def _dechets(wb, wf, lecteur) -> list[dict]:
    """Une ligne par année : la facture (A36:D59), les levées (A64:B87), le coût du service saisi (C6:C30)."""
    ws, f = wb["Fiscalité locale"], "Fiscalité locale"
    dechets: dict[int, dict] = {}
    for n in range(36, 60):   # G36:G59 (références des factures) n'est jamais lu
        a = annee(lecteur.brute(ws[f"A{n}"], f, n, "année"))
        if a is None:
            continue
        valeurs = {champ: lecteur.montant(ws[f"{c}{n}"], f, n, libelle) for champ, c, libelle in (
            ("tarif", "B", "tarif annuel"), ("abonnement", "C", "abonnement facturé"),
            ("regularisation", "D", "régularisation"))}
        if all(v is None for v in valeurs.values()):
            continue
        if a in dechets:
            lecteur.signaler(f, n, f"facture déchets {a} en double : non reprise.")
            continue
        dechets[a] = {"annee": a, **valeurs, "levees": None}
    vides = {"tarif": None, "abonnement": None, "regularisation": None, "levees": None}
    for n in range(64, 88):
        a = annee(lecteur.brute(ws[f"A{n}"], f, n, "année"))
        if a is None:
            continue
        levees = lecteur.entier(ws[f"B{n}"], f, n, "levées")
        if levees is not None and levees < 0:
            lecteur.signaler(f, n, "nombre de levées négatif (ignoré).")
            levees = None
        abonnement = lecteur.montant(ws[f"F{n}"], f, n, "abonnement des levées")
        facture = dechets.get(a)
        if facture and abonnement is not None and facture["abonnement"] is not None \
                and abonnement != facture["abonnement"]:
            lecteur.signaler(f, n, f"abonnement des levées {a} ({en_euros(abonnement)}) différent de la facture"
                                   f" ({en_euros(facture['abonnement'])}) : la facture l'emporte.")
        if levees is None:
            continue
        if facture and facture["levees"] is not None:
            lecteur.signaler(f, n, f"levées {a} en double : non reprises.")
            continue
        dechets.setdefault(a, {"annee": a, **vides})["levees"] = levees
    couts = _valeurs(wf, f, "C", 6, 30)
    for n in range(6, 31):
        a = annee(lecteur.brute(ws[f"A{n}"], f, n, "année"))
        if a is None or not couts[n]:
            continue   # pas d'année, ou un coût projeté (formule)
        cout = lecteur.montant(ws[f"C{n}"], f, n, "coût du service")
        if cout is None:
            continue
        facture = dechets.get(a)
        facturee = facture and (facture["abonnement"] is not None or facture["regularisation"] is not None)
        if facturee:
            total = (facture["abonnement"] or 0) + (facture["regularisation"] or 0)
            if cout != total:
                lecteur.signaler(f, n, f"coût du service {a} ({en_euros(cout)}) différent de la facture"
                                       f" ({en_euros(total)}) : la facture l'emporte.")
        elif cout:
            dechets.setdefault(a, {"annee": a, **vides})["abonnement"] = cout
            lecteur.signaler(f, n, f"coût du service {a} sans facture : repris comme abonnement.")
    return [dechets[a] for a in sorted(dechets)]


def _simulation(wb, d, lecteur) -> None:
    ws, f = wb["Fiscalité locale"], "Fiscalité locale"
    for cle, coord in _SIMULATION.items():
        valeur = _nombre(lecteur, ws[coord], f, int(coord[1:]), HYPOTHESES_DECHETS[cle])
        if valeur is not None:
            d.hypotheses.append({"cle": cle, "libelle": HYPOTHESES_DECHETS[cle], "valeur": valeur,
                                 "commentaire": COMMENTAIRE_SIMULATION})


def _impot(wb, wf, lecteur) -> list[dict]:
    """Lignes 6 à 34 dont le revenu imposable (G) est une valeur ; chaque bloc à la même position que l'historique."""
    ws, f = wb["Impôt sur le revenu"], "Impôt sur le revenu"
    imposables = _valeurs(wf, f, "G", 6, 34)
    avis, vues = [], set()
    for k in range(29):
        n = 6 + k
        a = annee(lecteur.brute(ws[f"A{n}"], f, n, "année"))
        if a is None or not imposables[n]:
            continue
        if a in vues:
            lecteur.signaler(f, n, f"année {a} en double : non reprise.")
            continue
        vues.add(a)
        ligne = {"annee": a}
        for premiere, champs in _IMPOT:
            for champ, (colonne, genre) in champs.items():
                cellule, m = ws[f"{colonne}{premiere + k}"], premiere + k
                libelle = champ.replace("_", " ")
                if genre == "montant":
                    ligne[champ] = lecteur.montant(cellule, f, m, libelle)
                elif genre == "entier":
                    ligne[champ] = lecteur.entier(cellule, f, m, libelle)
                else:
                    ligne[champ] = _nombre(lecteur, cellule, f, m, libelle)
        if ligne["avis_en"] is None:
            ligne["avis_en"] = a + 1
        avis.append(ligne)
    return sorted(avis, key=lambda x: x["annee"])


def lire_fiscalite(wb, wf, d, lecteur) -> None:
    """Les avis de taxe foncière, les années du service déchets, la simulation et les avis d'impôt."""
    if "Taxe foncière" in wb.sheetnames:
        d.taxe_fonciere = _taxe_fonciere(wb, wf, lecteur)
    if "Fiscalité locale" in wb.sheetnames:
        d.dechets = _dechets(wb, wf, lecteur)
        _simulation(wb, d, lecteur)
    if "Impôt sur le revenu" in wb.sheetnames:
        d.impot_revenu = _impot(wb, wf, lecteur)
