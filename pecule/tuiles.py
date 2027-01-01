"""La composition du Tableau de bord en tuiles (spec lot 9 § 6.1).

Une composition est `{"version": 2, "tuiles": [...]}`, gardée en JSON dans la préférence `tableau_de_bord` de la
personne. Une tuile est `{"id", "type", "w", "h", "titre", "reglages"}` : `type` est une carte du catalogue du lot 7
(`vues.CARTES`) ou une tuile libre (`courbe`, `chiffre`) ; `w` la largeur en douzièmes de la ligne ; `h` la hauteur en
rangées, au dixième, de 0,5 à 8 (0 : automatique).

À l'écriture (`valider`), tout est vérifié strictement. À la lecture (`lire`), on est indulgent : une tuile d'un type
disparu est ignorée, un réglage invalide reprend sa valeur par défaut, une composition vide ou illisible redevient
la vue d'origine. L'ancienne forme (une liste d'identifiants de cartes) est lue comme des tuiles à leur largeur
d'origine.
"""
from __future__ import annotations

import copy
import json
import math
import re
import secrets

from . import vues

LARGEURS = (3, 4, 6, 8, 9, 12)
HAUTEUR_MIN, HAUTEUR_MAX = 0.5, 8
MAX_TUILES = 30
TITRE_MAX = 60
MAX_ELEMENTS = 5
NOM_MAX = 80
TEXTE_MIN, TEXTE_MAX = 2, 40

LARGEUR_CARTE: dict[str, int] = {
    **{carte: 12 for carte in vues.CARTES},
    "douze-mois": 8,
    "rapprochement": 4, "flux-compte": 4, "excedent": 4, "socle-charges": 4, "credits-fins": 6, "taux-charges": 6,
    "budgets-mois": 6, "qui-achete": 6, "a-traiter": 6, "depenses-cumulees": 6,
    "postes-lourds": 6, "fixe-variable": 6, "socle-categorie": 6, "depenses-identifiees": 6,
}

# Les zones de tuiles des sections (0.10.7) : chaque section range ses cartes dans une ou deux zones, dont la vue
# d'origine est celle de la page. La composition d'une zone est la préférence `vue_<zone>` de la personne, de la même
# forme que celle du Tableau de bord.
ZONES: dict[str, tuple[tuple[str, int], ...]] = {
    "graphiques": (("rythme", 12), ("depenses-cumulees", 12), ("frise-mois", 12), ("revenus-au-solde", 12), ("postes-lourds", 6), ("socle-categorie", 6),
                   ("fixe-variable", 6), ("depenses-identifiees", 6)),
    "budget": (("budgets-mois", 12), ("qui-achete", 12), ("schema-flux", 12)),
    "charges-haut": (("taux-charges", 12), ("cagnotte", 12), ("calendrier", 12)),
    "charges-lourdes": (("charges-repartition", 12), ("charges-lourdes", 12)),
    "tendances": (("pareto", 12), ("moyenne-mobile", 12), ("regle-5030", 12)),
    "bilan-haut": (("analyse-claude", 12),),
    "bilan-ecarts": (("ce-qui-a-bouge", 12),),
    "epargne": (("projets", 12), ("prime", 12)),
    "patrimoine": (("patrimoine", 12), ("projection-patrimoine", 12)),
    "prevision": (("solde-cumule", 12),),
    "credits": (("credits", 12), ("credits-repartition", 12), ("credits-frise", 12), ("credits-fins", 12)),
}
TABLEAU_DE_BORD = "tableau-de-bord"

CHIFFRES = ("revenus", "depenses", "solde", "taux_epargne", "charges_fixes", "part_charges_fixes",
            "reste_a_vivre", "epargne_estimee", "verse_epargne")
ENSEMBLE = ("revenus", "depenses", "solde", "epargne")


def _choix(cle: str, libelle: str, options: list[tuple[str, str]], defaut: str) -> dict:
    return {"cle": cle, "genre": "choix", "libelle": libelle, "options": [list(o) for o in options], "defaut": defaut}


TYPES: dict[str, dict] = {
    **{carte: {"page": page, "libelle": None, "largeur": LARGEUR_CARTE[carte], "hauteur": 0, "reglages": []}
       for carte, page in vues.CARTES.items()},
    "courbe": {"page": None, "libelle": "Courbe ou barres", "largeur": 6, "hauteur": 3, "reglages": [
        {"cle": "elements", "genre": "elements", "libelle": "Éléments", "defaut": [], "min": 1, "max": MAX_ELEMENTS},
        _choix("style", "Style", [("courbe", "Courbe"), ("barres", "Barres"), ("aire", "Aire")], "courbe"),
        _choix("regroupement", "Regrouper par", [("mois", "Mois"), ("trimestre", "Trimestre"), ("annee", "Année")],
               "mois"),
        _choix("periode", "Période", [("annee", "Suivre l'année affichée"), ("6", "6 derniers mois"),
                                      ("12", "12 derniers mois"), ("24", "24 derniers mois"),
                                      ("36", "36 derniers mois"), ("tout", "Depuis le début")], "annee"),
    ]},
    "chiffre": {"page": None, "libelle": "Chiffre", "largeur": 3, "hauteur": 0, "reglages": [
        {"cle": "element", "genre": "element", "libelle": "Élément", "defaut": None},
        _choix("periode", "Période", [("mois", "Ce mois-ci"), ("mois_dernier", "Le mois dernier"),
                                      ("annee", "Cette année"), ("12", "Les 12 derniers mois")], "mois"),
    ]},
}
TYPES["assistant"] = {"page": None, "libelle": "Demander à Claude", "largeur": 12, "hauteur": 0, "reglages": []}
TYPES["indicateurs"]["reglages"] = [
    {"cle": "chiffres", "genre": "chiffres", "libelle": "Chiffres affichés", "defaut": list(CHIFFRES)}]

TYPES["qui-achete"]["reglages"] = [
    _choix("periode", "Période", [("mois", "Le dernier mois du journal"), ("annee", "L'année affichée")], "mois")]

TYPES["depenses-cumulees"]["reglages"] = [
    _choix("quoi", "Dépenses", [("toutes", "Toutes, sauf l'épargne"),
                                ("courantes", "Les courantes (catégories à budget variable)")], "toutes")]

# Les graphiques du mois montrent, d'une couleur à part, les revenus récurrents encore attendus (projection.py).
for _carte in ("flux-compte", "excedent", "douze-mois", "rythme"):
    TYPES[_carte]["reglages"] = [_choix("a_venir", "Revenus à venir", [("montrer", "Les montrer, d'une couleur à part"),
                                                                       ("masquer", "Ne pas les montrer")], "montrer")]

TYPES["rythme"]["reglages"] += [
    _choix("negatif", "Solde négatif", [("couleur", "D'une autre couleur"), ("meme", "De la même couleur")], "couleur"),
    _choix("decouvert", "Découvert autorisé", [("montrer", "Montrer sa limite"), ("masquer", "Ne pas la montrer")],
           "montrer")]

# Le même mois un an plus tôt, en gris derrière (projection.py, tableau_de_bord.fenetre).
for _carte in ("flux-compte", "excedent", "projection"):
    TYPES[_carte]["reglages"] = TYPES[_carte]["reglages"] + [
        _choix("an_dernier", "Il y a un an", [("montrer", "Le montrer en gris"), ("masquer", "Ne pas le montrer")],
               "montrer")]

# Les revenus du taux de charges fixes (taux_charges.py) : le mois médian écarte les pics des salaires irréguliers.
TYPES["taux-charges"]["reglages"] = [
    _choix("revenus", "Revenus pris en compte", [("mediane", "Un mois ordinaire (le mois médian, sans les pics)"),
                                                ("moyenne", "La moyenne de l'année (total ÷ 12)")], "mediane")]

_ID = re.compile(r"^[0-9a-f]{8}$")
_NOMS_CHOIX = {"quoi": "Choix des dépenses", "style": "Style", "regroupement": "Regroupement", "periode": "Période", "a_venir": "Revenus à venir",
               "negatif": "Solde négatif", "decouvert": "Découvert autorisé", "an_dernier": "Il y a un an", "revenus": "Revenus"}


def _entier(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _hauteur(h) -> int | float | None:
    """La hauteur au dixième (0 : automatique, sinon de 0,5 à 8 rangées), entière si elle tombe juste ; None si refusée."""
    if isinstance(h, bool) or not isinstance(h, (int, float)) or not math.isfinite(h):
        return None
    dixiemes = round(h * 10)
    if abs(h * 10 - dixiemes) > 1e-6 or not (dixiemes == 0 or HAUTEUR_MIN * 10 <= dixiemes <= HAUTEUR_MAX * 10):
        return None
    return dixiemes // 10 if dixiemes % 10 == 0 else dixiemes / 10


def _nom(x) -> str | None:
    if not isinstance(x, str):
        return None
    x = " ".join(x.split())
    return x if 1 <= len(x) <= NOM_MAX else None


def valider_element(e) -> dict:
    """Un élément suivi par une tuile libre, normalisé ; sinon ValueError."""
    def refus():
        return ValueError(f"Élément refusé : {json.dumps(e, ensure_ascii=False)[:120]}.")
    if not isinstance(e, dict):
        raise refus()
    genre = e.get("genre")
    if genre == "ensemble" and e.get("nom") in ENSEMBLE:
        return {"genre": "ensemble", "nom": e["nom"]}
    if genre == "categorie" and (nom := _nom(e.get("nom"))):
        return {"genre": "categorie", "nom": nom}
    if genre == "sous_categorie" and (cat := _nom(e.get("categorie"))) and (nom := _nom(e.get("nom"))):
        return {"genre": "sous_categorie", "categorie": cat, "nom": nom}
    if genre in ("charge", "livret") and _entier(e.get("id")):
        return {"genre": genre, "id": e["id"]}
    if genre == "libelle" and isinstance(e.get("texte"), str):
        texte = " ".join(e["texte"].split())
        if TEXTE_MIN <= len(texte) <= TEXTE_MAX:
            return {"genre": "libelle", "texte": texte}
    raise refus()


def _reglage(type_: str, r: dict, valeur):
    """La valeur d'un réglage vérifiée ; ValueError sinon."""
    genre = r["genre"]
    if genre == "choix":
        permises = [o[0] for o in r["options"]]
        if valeur not in permises:
            raise ValueError(f"{_NOMS_CHOIX.get(r['cle'], r['libelle'])} refusé{'e' if r['cle'] == 'periode' else ''}"
                             f" : {valeur}.")
        return valeur
    if genre == "elements":
        if not isinstance(valeur, list) or not r["min"] <= len(valeur) <= r["max"]:
            raise ValueError(f"{TYPES[type_]['libelle']} : de {r['min']} à {r['max']} éléments.")
        return [valider_element(e) for e in valeur]
    if genre == "element":
        if valeur is None:
            raise ValueError(f"{TYPES[type_]['libelle']} : choisis un élément.")
        return valider_element(valeur)
    if genre == "chiffres":
        if not isinstance(valeur, list) or not valeur:
            raise ValueError("Indicateurs : au moins un chiffre.")
        vus: list[str] = []
        for c in valeur:
            if c not in CHIFFRES or c in vus:
                raise ValueError(f"Indicateurs : chiffre inconnu ou en double : {c}.")
            vus.append(c)
        return vus
    raise AssertionError(genre)


def _tuile_stricte(t, ids: set[str]) -> dict:
    if not isinstance(t, dict):
        raise ValueError("Une tuile est un objet.")
    type_ = t.get("type")
    if type_ not in TYPES:
        raise ValueError(f"Type de tuile inconnu : {type_}.")
    spec = TYPES[type_]
    w, h = t.get("w"), t.get("h")
    if not _entier(w) or w not in LARGEURS:
        raise ValueError(f"Largeur refusée : {w} (3, 4, 6, 8, 9 ou 12).")
    h = _hauteur(h)
    if h is None:
        raise ValueError(f"Hauteur refusée : {t.get('h')} (0, ou de 0,5 à 8 au dixième).")
    titre = t.get("titre", "")
    if titre is None:
        titre = ""
    if not isinstance(titre, str):
        raise ValueError("Le titre est un texte.")
    titre = " ".join(titre.split())
    if len(titre) > TITRE_MAX:
        raise ValueError(f"Titre trop long : {TITRE_MAX} caractères au plus.")
    donnes = t.get("reglages") or {}
    if not isinstance(donnes, dict):
        raise ValueError("Les réglages sont un objet.")
    connus = {r["cle"] for r in spec["reglages"]}
    for cle in donnes:
        if cle not in connus:
            raise ValueError(f"Réglage inconnu : {cle}.")
    reglages = {r["cle"]: _reglage(type_, r, donnes.get(r["cle"], copy.deepcopy(r["defaut"])))
                for r in spec["reglages"]}
    id_ = t.get("id")
    if id_ in (None, ""):
        id_ = _nouvel_id(ids)
    elif not isinstance(id_, str) or not _ID.match(id_):
        raise ValueError(f"Identifiant de tuile refusé : {id_}.")
    elif id_ in ids:
        raise ValueError(f"Identifiant de tuile en double : {id_}.")
    ids.add(id_)
    return {"id": id_, "type": type_, "w": w, "h": h, "titre": titre, "reglages": reglages}


def _nouvel_id(ids: set[str]) -> str:
    while (id_ := secrets.token_hex(4)) in ids:
        pass
    return id_


def valider(composition) -> dict:
    """La composition à enregistrer, normalisée ; ValueError avec un message clair sinon."""
    if (not isinstance(composition, dict) or composition.get("version") != 2
            or not isinstance(composition.get("tuiles"), list)):
        raise ValueError("Une vue est un objet {version: 2, tuiles: […]}.")
    if len(composition["tuiles"]) > MAX_TUILES:
        raise ValueError(f"{MAX_TUILES} tuiles au plus.")
    ids: set[str] = set()
    return {"version": 2, "tuiles": [_tuile_stricte(t, ids) for t in composition["tuiles"]]}


def _depuis_cartes(cartes: list[str], largeurs: dict[str, int] | None = None) -> dict:
    """Des identifiants de cartes (forme du lot 7) en tuiles à leur largeur d'origine, aux identifiants fixes."""
    largeurs = largeurs or LARGEUR_CARTE
    return {"version": 2, "tuiles": [
        {"id": f"{i:08x}", "type": c, "w": largeurs[c], "h": 0, "titre": "",
         "reglages": {r["cle"]: copy.deepcopy(r["defaut"]) for r in TYPES[c]["reglages"]}}
        for i, c in enumerate(cartes, start=1)]}


ASSISTANT = {"id": "00000000", "type": "assistant", "w": 12, "h": 0, "titre": "", "reglages": {}}


def origine(zone: str = TABLEAU_DE_BORD) -> dict:
    """La vue d'origine d'une zone. Celle du Tableau de bord : la messagerie Claude en tête (0.9.3), puis les cartes de
    la vue du lot 7 ; celle d'une section : ses cartes, à la largeur qu'elles ont dans la page."""
    if zone == TABLEAU_DE_BORD:
        vue = _depuis_cartes(list(vues.VUE_ORIGINE))
        return {**vue, "tuiles": [copy.deepcopy(ASSISTANT), *vue["tuiles"]]}
    if zone not in ZONES:
        raise ValueError(f"Zone inconnue : {zone}.")
    return _depuis_cartes([c for c, _ in ZONES[zone]], dict(ZONES[zone]))


def zone_de_preference(cle: str) -> str | None:
    """La zone dont `cle` est la préférence (« vue_graphiques » → « graphiques »), ou None."""
    zone = cle.removeprefix("vue_")
    return zone if cle.startswith("vue_") and zone in ZONES else None


def depuis_liste(liste: list) -> dict:
    """L'ancienne forme (lot 7), stricte : des cartes connues ; ValueError sinon."""
    for c in liste:
        if not isinstance(c, str) or c not in vues.CARTES:
            raise ValueError(f"Carte inconnue : {c}.")
    if len(liste) > MAX_TUILES:
        raise ValueError(f"{MAX_TUILES} tuiles au plus.")
    return _depuis_cartes(liste)


def _tuile_indulgente(t, ids: set[str]) -> dict | None:
    if not isinstance(t, dict) or t.get("type") not in TYPES:
        return None
    type_ = t["type"]
    spec = TYPES[type_]
    w = t.get("w") if _entier(t.get("w")) and t.get("w") in LARGEURS else spec["largeur"]
    h = _hauteur(t.get("h"))
    if h is None:
        h = spec["hauteur"]
    titre = " ".join(t["titre"].split())[:TITRE_MAX] if isinstance(t.get("titre"), str) else ""
    donnes = t.get("reglages") if isinstance(t.get("reglages"), dict) else {}
    reglages = {}
    for r in spec["reglages"]:
        valeur = donnes.get(r["cle"], r["defaut"])
        if r["genre"] == "elements" and isinstance(valeur, list):   # on garde les éléments lisibles
            gardes = []
            for e in valeur:
                try:
                    gardes.append(valider_element(e))
                except ValueError:
                    pass
            reglages[r["cle"]] = gardes[:r["max"]]
            continue
        try:
            reglages[r["cle"]] = _reglage(type_, r, valeur)
        except ValueError:
            reglages[r["cle"]] = copy.deepcopy(r["defaut"])
    id_ = t.get("id")
    if not isinstance(id_, str) or not _ID.match(id_) or id_ in ids:
        id_ = _nouvel_id(ids)
    ids.add(id_)
    return {"id": id_, "type": type_, "w": w, "h": h, "titre": titre, "reglages": reglages}


def lire(valeur: str | None, zone: str = TABLEAU_DE_BORD) -> dict:
    """La composition enregistrée, réparée au besoin ; vide ou illisible : la vue d'origine de la zone. Une section
    dont on a retiré toutes les tuiles reste vide (son « Ajouter une tuile » la remplit) ; le Tableau de bord, jamais."""
    try:
        donnee = json.loads(valeur) if valeur else None
    except ValueError:
        donnee = None
    if isinstance(donnee, list):
        cartes = [c for c in donnee if isinstance(c, str) and c in vues.CARTES][:MAX_TUILES]
        return _depuis_cartes(cartes) if cartes else origine(zone)
    if not isinstance(donnee, dict) or not isinstance(donnee.get("tuiles"), list):
        return origine(zone)
    if not donnee["tuiles"] and zone != TABLEAU_DE_BORD:
        return {"version": 2, "tuiles": []}
    ids: set[str] = set()
    tuiles = [t for t in (_tuile_indulgente(x, ids) for x in donnee["tuiles"][:MAX_TUILES]) if t]
    return {"version": 2, "tuiles": tuiles} if tuiles else origine(zone)


def catalogue() -> list[dict]:
    """Les types de tuile, pour l'écran : les cartes dans l'ordre du catalogue, puis les tuiles libres."""
    return [{"type": t, "page": s["page"], "libelle": s["libelle"], "largeur": s["largeur"], "hauteur": s["hauteur"],
             "reglages": copy.deepcopy(s["reglages"])} for t, s in TYPES.items()]
