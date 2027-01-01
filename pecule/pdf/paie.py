"""Lire une fiche de paie (le texte d'un PDF) : du brut au net versé, et le détail des lignes quand sa mise en page est connue.

Les mentions obligatoires (net à payer avant impôt, net imposable, impôt prélevé…) se cherchent dans tous les modèles. Les
lignes (salaire de base, primes, paniers, retenues) se lisent dans les tableaux dont les montants n'ont pas de virgule
(« 200050 » pour 2 000,50), et dans ceux à colonnes « À déduire » et « À payer ». Une fiche se vérifie elle-même : ses lignes doivent redonner son brut, et le brut son net.
"""
from __future__ import annotations

import re
import unicodedata

_NOMBRE = r"-?(?:\d{1,3}(?:[ \xa0\u202f.]\d{3})+|\d+),\d{2}-?"
_ENTIER = re.compile(r"(?<![\w,./-])-?\d{2,9}(?![\w,./])")
_JOUR = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_POINTAGES = re.compile(r"\d{2}/\d{2}/\d{4}\s*\d{2}/\d{2}/\d{4}.*$")      # le relevé des présences, à droite du tableau


class PasUneFiche(ValueError):
    def __init__(self):
        super().__init__("Ce PDF ne ressemble pas à une fiche de paie.")


def serrer(texte: str) -> str:
    """Sans accents, sans espaces, en capitales : pypdf colle ou écarte les mots selon le document."""
    sans = "".join(c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c))
    return re.sub(r"[\s’'*]", "", sans).upper()


def _centimes(nombre: str) -> int:
    signe = -1 if "-" in nombre else 1
    return signe * int(re.sub(r"\D", "", nombre))


def _nombres(ligne: str) -> list[int]:
    return [_centimes(n) for n in re.findall(r"(?<![\d,])" + _NOMBRE + r"(?![\d,])", ligne)]


def _montant(lignes: list[tuple[str, str]], *debuts: str) -> int | None:
    """Le premier montant après l'un de ces intitulés, sur la même ligne."""
    for debut in debuts:
        for serree, ligne in lignes:
            # ce qui précède l'intitulé ne compte pas : deux tableaux peuvent partager une ligne
            if debut in serree and (trouves := _nombres(_apres(ligne, debut))):
                return trouves[0]
    return None


def _apres(ligne: str, debut: str) -> str:
    for i in range(len(ligne) + 1):
        if debut in serrer(ligne[:i]):
            return ligne[i:]
    return ligne


def _bord(ligne: str, mot: str) -> int | None:
    trouve = list(re.finditer(mot, ligne, re.I))
    return trouve[-1].end() if trouve else None


def _tableau(lignes: list[tuple[str, str]], debut: re.Pattern, fin: re.Pattern) -> list[dict]:
    """Les lignes d'un tableau : libellé, quantité, prix, montant. La part de l'employeur n'est pas de l'argent reçu."""
    sortie, bord_montant, bord_part = [], None, None
    for serree, ligne in lignes:
        if debut.search(serree):                        # l'en-tête revient quand le tableau passe sur la page suivante
            bord_montant = _bord(ligne, r"montant|salari[ée]")
            bord_part = _bord(ligne, r"employeur|part") or 10_000
            if bord_part <= (bord_montant or 0):
                bord_part = 10_000
            continue
        if bord_montant is None:
            continue
        if fin.search(serree):
            break
        ligne = _POINTAGES.sub("", ligne)
        nombres = list(_ENTIER.finditer(ligne))
        # les nombres du libellé (« 125% », « tranche 1 ») sont à gauche des colonnes
        nombres = [n for n in nombres if n.end() > bord_montant - 42]
        if not nombres:
            continue
        libelle = " ".join(ligne[:nombres[0].start()].split())
        dernier = nombres[-1]
        if _COMPTEUR.search(serrer(libelle)):
            continue
        if abs(dernier.end() - bord_part) < abs(dernier.end() - bord_montant) or not re.search(r"[A-Za-z]", libelle):
            continue
        if abs(dernier.end() - bord_montant) > 9:       # une quantité seule : un compteur, pas de l'argent
            continue
        avant = [int(n.group()) for n in nombres[:-1]]
        sortie.append({"libelle": libelle, "quantite": avant[0] if len(avant) == 2 else None,
                       "prix": avant[-1] if avant else None, "montant": int(dernier.group())})
    return sortie


_COMPTEUR = re.compile(r"NETSOCIAL|^CUMUL|^SOLDE|^MONTANTNETDES")           # écrits comme de l'argent, mais pour information
_SAISIE = re.compile(r"SAISIE|OPPOSITION")
_DEBUT_BRUT, _FIN_BRUT = re.compile(r"ELEMENTSDEREVENUBRUT"), re.compile(r"REMUNERATIONBRUTE|SALAIREBRUTSOUMIS|MONTANTBRUT")
_DEBUT_DIVERS = re.compile(r"AUTRESELEMENTSDEPAIE|REMBOURSEMENTSETDEDUCTIONSDIVERSES")
_FIN_DIVERS = re.compile(r"NETAPAYERAVANT|DONTEVOLUTION")            # le tableau peut continuer page suivante


def _net_paye(lignes: list[tuple[str, str]], fiche: dict, saisies: int) -> int | None:
    """Le net avant impôt moins l'impôt, s'il est bien écrit quelque part ; sinon le montant à côté de « net payé »."""
    if fiche["net_avant_impot"] is not None and fiche["impot"] is not None:
        attendu = fiche["net_avant_impot"] - (fiche["impot"] or 0) + saisies
        if any(attendu in _nombres(l) for _, l in lignes):
            return attendu
    for i, (serree, _) in enumerate(lignes):
        if re.search(r"NETPAYE|NETVERSE|NETAPAYER(?!AVANT)", serree):
            for _, ligne in lignes[i:i + 2]:            # le montant est parfois sous son intitulé
                if trouves := _nombres(ligne):
                    return trouves[-1]
    return fiche["net_avant_impot"]


# ------------------------------------------ les fiches en rubriques (« À déduire », « À payer »)
_COLLE = re.compile(r"-?\d{1,3}(?:[ \xa0\u202f]\d{3})*,\d{2}")          # « 245,264,580 » : 245,26 puis le taux, 4,580
_RUBRIQUE = re.compile(r"\s*(\w{4})\s+(?!-->)(\S.*?)\s{3,}(\S.*)$")
_PRECISIONS = re.compile(r"\s+(?:conv|Non[A-Z][a-zé]{1,3}|NM)\b\.?")      # « Prime annuelle NonCad. conv. »
_POUR_MEMOIRE = re.compile(r"NETSOCIAL|NONIMPOSABLE")


def _colles(ligne: str) -> list[int]:
    return [_centimes(n) for n in _COLLE.findall(ligne)]


def _en_rubriques(lignes: list[tuple[str, str]], fiche: dict) -> bool:
    """Complète la fiche si elle a cette présentation : les montants y sont collés à leur taux, et ce qui se déduit n'a pas de
    signe, seulement une autre colonne."""
    payer, partie = None, "brut"
    for serree, ligne in lignes:
        if "RUBRIQUES" in serree and (trouve := re.search(r"A\s+DEDUIRE.*?A\s+PAYER", ligne)):
            payer = trouve.end()
            continue
        if payer is None:
            continue
        if serree.startswith("NETAPAYERAVANT"):
            fiche["net_avant_impot"] = _colles(ligne)[-1] if _colles(ligne) else None
            payer = None                                 # le tableau reprend, avec son en-tête, page suivante
        elif serree.startswith("TOTALBRUT"):
            fiche["brut"], partie = (_colles(ligne) or [None])[0], "divers"
        elif serree.startswith("TOTALDESCOTISATIONS"):
            fiche["employeur"], fiche["cotisations"] = (*_colles(ligne), None, None)[:2]
            partie = "divers"
        elif (r := _RUBRIQUE.match(ligne)) and any(c.isdigit() for c in r[1]) and not _POUR_MEMOIRE.search(serrer(r[2])):
            colonnes = [n for bloc in re.split(r"\s{3,}", r[3]) if (n := _colles(bloc))]
            if colonnes:
                signe = 1 if len(ligne.rstrip()) > payer - 5 else -1
                fiche["lignes"].append({"libelle": _PRECISIONS.sub("", " ".join(r[2].split())), "prix": None, "partie": partie,
                                        "quantite": colonnes[0][0] if len(colonnes) > 1 else None, "montant": signe * colonnes[-1][0]})
    if not fiche["lignes"]:
        return False
    fiche["base"] = next((l["montant"] for l in fiche["lignes"] if re.match(r"SALAIRE(DE)?BASE", serrer(l["libelle"]))), None)
    fiche["impot"] = next((abs(n[2]) for s, l in lignes if s.startswith("IMPOTSURLEREVENUPRELEVE") and len(n := _colles(l)) > 2), None)
    fiche["taux_horaire"] = _montant(lignes, "TAUXHORAIRE")
    pied = next((n for i, (s, _) in enumerate(lignes) if "NETAPAYERAUSALARIE" in s for _, l in lignes[i + 1:i + 4]
                 if len(n := _nombres(l)) == 2), None)
    if pied:
        fiche["net_paye"], fiche["cout_total"] = pied
    return True


def controler(fiche: dict) -> int:
    """Ce qui manque ou dépasse, en centimes, quand on refait l'addition de la fiche ; 0 : elle tombe juste (ou n'a pas de
    détail à vérifier)."""
    parties = {p: sum(l["montant"] for l in fiche["lignes"] if l["partie"] == p) for p in ("brut", "divers")}
    if not parties["brut"] or fiche["brut"] is None:
        return 0
    if parties["brut"] != fiche["brut"]:
        return parties["brut"] - fiche["brut"]
    if fiche["cotisations"] is None or fiche["net_avant_impot"] is None:
        return 0
    return fiche["brut"] - fiche["cotisations"] + parties["divers"] - fiche["net_avant_impot"]


def lire(texte: str) -> dict:
    """{debut, fin, verse_le, brut, cotisations, employeur, net_avant_impot, impot, net_imposable, net_social, net_paye,
    cout_total, base, taux_horaire, lignes}. Centimes ; ce qui n'est pas écrit sur la fiche vaut None."""
    lignes = [(serrer(l), l) for page in texte.split("\f") for l in page.splitlines() if l.strip()]
    tout = "\n".join(s for s, _ in lignes)
    if "NETAPAYER" not in tout and "NETPAYE" not in tout:
        raise PasUneFiche
    periode = next(((a, b) for s, _ in lignes if (a := re.search(r"(?:PERIODE|DU)\D*(\d{2})/(\d{2})/(\d{4})", s))
                    and "PERIODE" in s for b in [_JOUR.findall(s)[-1]]), None)
    if periode is None:                              # « PAIE DU jj/mm/aaaa AU jj/mm/aaaa »
        periode = next(((p, p.groups()[3:]) for s, _ in lignes
                        if (p := re.match(r"PAIEDU(\d{2})/(\d{2})/(\d{4})AU(\d{2})/(\d{2})/(\d{4})", s))), None)
    if periode is None:
        raise ValueError("La période de cette fiche n'est pas lisible.")
    j, m, a = periode[0].groups()[:3]
    fiche = {"debut": f"{a}-{m}-{j}", "fin": "-".join(reversed(periode[1]))}
    verse = next((x for s, _ in lignes if (x := re.search(r"(?:PAIEMENTEFFECTUELE|DATEDEPAIEMENT:?|PAYELE:?)(\d{2})/(\d{2})/(\d{4})", s))), None)
    fiche["verse_le"] = "-".join(reversed(verse.groups())) if verse else None
    fiche["brut"] = _montant(lignes, "BRUTFISCAL", "MONTANTBRUT", "SALAIREBRUT", "TOTALBRUT")
    # le récapitulatif en bas de fiche : « suppression des cotisations salariales » se lit aussi plus haut
    recap = lignes[::-1]
    fiche["cotisations"] = _montant(recap, "COTISATIONSSALARIALES", "TOTALDESCOTISATIONS", "TOTALCOTISATIONS")
    if fiche["cotisations"] is not None:
        fiche["cotisations"] = abs(fiche["cotisations"])
    fiche["employeur"] = _montant(recap, "COTISATIONSPATRONALES")
    fiche["net_avant_impot"] = _montant(lignes, "NETAPAYERAVANTIMPOT")
    fiche["net_imposable"] = _montant(lignes, "NETFISCAL", "NETIMPOSABLE")
    impot = _montant(recap, "PRELEV.ALASOURCE", "FISCALE.PAS")
    fiche["impot"] = abs(impot) if impot is not None else None
    fiche["cout_total"] = _montant(lignes, "TOTALVERSEPAR")
    fiche["base"] = _montant(lignes, "SALTPSPLEINMENS") or next(       # « 151,67 h × 13,20 = 2 002,04 » : le plus grand
        (max(n) for s, l in lignes if re.match(r"SALAIRE(DEBASE|MENSUEL)", s) and (n := _nombres(l))), None)
    fiche["taux_horaire"] = _montant(lignes, "TAUXHORAIRE")
    social = next((e for i, (s, l) in enumerate(lignes) if s.lstrip(">").startswith("MONTANTNETSOCIAL") and (e := _ENTIER.findall(l))), None)
    fiche["net_social"] = int(social[-1]) if social else _montant(lignes, "MONTANTNETSOCIAL")
    brut = _tableau(lignes, _DEBUT_BRUT, _FIN_BRUT)
    divers = _tableau(lignes, _DEBUT_DIVERS, _FIN_DIVERS)
    # une saisie ou une opposition se retire du net après l'impôt
    fiche["lignes"] = [{**l, "partie": "brut"} for l in brut] + [
        {**l, "partie": "saisie" if _SAISIE.search(serrer(l["libelle"])) else "divers"} for l in divers]
    saisies = sum(l["montant"] for l in fiche["lignes"] if l["partie"] == "saisie")
    fiche["net_paye"] = None
    if fiche["lignes"] or not _en_rubriques(lignes, fiche):
        fiche["net_paye"] = _net_paye(lignes, fiche, saisies)
    if fiche["net_paye"] is None:
        raise ValueError("Le net versé n'a pas été trouvé sur cette fiche.")
    if fiche["impot"] is None and fiche["net_avant_impot"] is not None:
        fiche["impot"] = max(fiche["net_avant_impot"] + saisies - fiche["net_paye"], 0)
    return fiche
