"""La composition du Tableau de bord en tuiles (spec lot 9 § 6.1)."""
import json
import re

import pytest

from pecule import tuiles, vues


def test_origine():
    o = tuiles.origine()
    assert o["version"] == 2
    assert [t["type"] for t in o["tuiles"]] == ["assistant", *vues.VUE_ORIGINE]   # Claude en tête
    assert [t["w"] for t in o["tuiles"]] == [12, 12, 12, 8, 4, 4, 4, 4, 12]
    assert all(t["h"] == 0 and t["titre"] == "" for t in o["tuiles"])
    assert len({t["id"] for t in o["tuiles"]}) == 9 and o["tuiles"][0]["id"] == "00000000"
    assert o["tuiles"][0]["reglages"] == {}
    assert next(t for t in o["tuiles"] if t["type"] == "indicateurs")["reglages"] == {"chiffres": list(tuiles.CHIFFRES)}


def test_lire_ancienne_forme():
    v = tuiles.lire('["rythme","douze-mois"]')
    assert [(t["type"], t["w"], t["h"]) for t in v["tuiles"]] == [("rythme", 12, 0), ("douze-mois", 8, 0)]


def test_lire_ancienne_forme_carte_disparue():
    v = tuiles.lire('["disparue","rapprochement"]')
    assert [(t["type"], t["w"]) for t in v["tuiles"]] == [("rapprochement", 4)]


@pytest.mark.parametrize("valeur", [None, "", "[]", "{}", "pas du json", '{"version":2,"tuiles":[]}', '"rythme"'])
def test_lire_vide_ou_illisible(valeur):
    assert tuiles.lire(valeur) == tuiles.origine()


def test_lire_reglage_invalide_reprend_le_defaut():
    v = tuiles.lire(json.dumps({"version": 2, "tuiles": [
        {"id": "a1b2c3d4", "type": "courbe", "w": 7, "h": 20, "titre": 5,
         "reglages": {"style": "camembert", "elements": [{"genre": "categorie", "nom": "Loisirs"}, {"genre": "x"}]}},
        {"id": "a1b2c3d5", "type": "inconnu", "w": 6, "h": 0}]}))
    t, = v["tuiles"]
    assert (t["id"], t["w"], t["h"], t["titre"]) == ("a1b2c3d4", 6, 3, "")
    assert t["reglages"] == {"elements": [{"genre": "categorie", "nom": "Loisirs"}], "style": "courbe",
                             "regroupement": "mois", "periode": "annee"}


def test_lire_identifiants_manquants_ou_en_double():
    v = tuiles.lire(json.dumps({"version": 2, "tuiles": [{"type": "rythme", "w": 12, "h": 0},
                                                         {"id": "a1b2c3d4", "type": "rythme", "w": 12, "h": 0},
                                                         {"id": "a1b2c3d4", "type": "rythme", "w": 12, "h": 0}]}))
    ids = [t["id"] for t in v["tuiles"]]
    assert len(set(ids)) == 3 and all(re.fullmatch(r"[0-9a-f]{8}", i) for i in ids)


def test_valider_complete_et_donne_des_identifiants():
    v = tuiles.valider({"version": 2, "tuiles": [{"type": "rythme", "w": 6, "h": 2},
                                                  {"type": "rythme", "w": 12, "h": 0, "titre": "  Mon rythme  "}]})
    a, b = v["tuiles"]
    assert a["id"] != b["id"] and re.fullmatch(r"[0-9a-f]{8}", a["id"])
    assert b["titre"] == "Mon rythme" and a["reglages"] == {"a_venir": "montrer", "negatif": "couleur",
                                                            "decouvert": "montrer"}


@pytest.mark.parametrize("h, attendu", [(0, 0), (3, 3), (3.0, 3), (2.4, 2.4), (0.5, 0.5), (7.9, 7.9), (8, 8),
                                        (1.1000000000000001, 1.1)])
def test_valider_hauteur_au_dixieme(h, attendu):
    t = tuiles.valider({"version": 2, "tuiles": [{"type": "rythme", "w": 12, "h": h}]})["tuiles"][0]
    assert t["h"] == attendu and type(t["h"]) is type(attendu)


def test_lire_hauteur_au_dixieme():
    vue = tuiles.lire(json.dumps({"version": 2, "tuiles": [
        {"type": "rythme", "w": 12, "h": 2.5}, {"type": "postes-lourds", "w": 12, "h": 2.53}]}))
    assert [t["h"] for t in vue["tuiles"]] == [2.5, tuiles.TYPES["postes-lourds"]["hauteur"]]


def test_valider_tuiles_libres():
    v = tuiles.valider({"version": 2, "tuiles": [
        {"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [
            {"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Courses"},
            {"genre": "libelle", "texte": "  abonnement   exemple "}], "style": "barres"}},
        {"type": "chiffre", "w": 3, "h": 0, "reglages": {"element": {"genre": "livret", "id": 2}, "periode": "12"}}]})
    courbe, chiffre = v["tuiles"]
    assert courbe["reglages"] == {"elements": [{"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Courses"},
                                               {"genre": "libelle", "texte": "abonnement exemple"}],
                                  "style": "barres", "regroupement": "mois", "periode": "annee"}
    assert chiffre["reglages"] == {"element": {"genre": "livret", "id": 2}, "periode": "12"}


@pytest.mark.parametrize("tuile, message", [
    ({"type": "disparue", "w": 12, "h": 0}, "Type de tuile inconnu : disparue."),
    ({"type": "rythme", "w": 5, "h": 0}, "Largeur refusée : 5"),
    ({"type": "rythme", "w": 12, "h": 9}, "Hauteur refusée : 9"),
    ({"type": "rythme", "w": 12, "h": 2.55}, "Hauteur refusée : 2.55"),
    ({"type": "rythme", "w": 12, "h": 0.4}, "Hauteur refusée : 0.4"),
    ({"type": "rythme", "w": 12, "h": "3"}, "Hauteur refusée : 3"),
    ({"type": "rythme", "w": 12, "h": True}, "Hauteur refusée : True"),
    ({"type": "rythme", "w": 12, "h": float("nan")}, "Hauteur refusée : nan"),
    ({"type": "rythme", "w": 12, "h": float("inf")}, "Hauteur refusée : inf"),
    ({"type": "rythme", "w": 12, "h": 0, "titre": "x" * 61}, "60 caractères au plus"),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": []}}, "Courbe ou barres : de 1 à 5 éléments."),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [{"genre": "ensemble", "nom": "revenus"}] * 6}},
     "Courbe ou barres : de 1 à 5 éléments."),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [{"genre": "libelle", "texte": "x"}]}},
     "Élément refusé"),
    ({"type": "chiffre", "w": 3, "h": 0, "reglages": {"element": None}}, "Chiffre : choisis un élément."),
    ({"type": "indicateurs", "w": 12, "h": 0, "reglages": {"chiffres": []}}, "au moins un chiffre"),
    ({"type": "indicateurs", "w": 12, "h": 0, "reglages": {"chiffres": ["solde", "solde"]}}, "en double"),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [{"genre": "ensemble", "nom": "revenus"}],
                                                     "periode": "48"}}, "Période refusée : 48."),
    ({"type": "rythme", "w": 12, "h": 0, "reglages": {"inconnu": 1}}, "Réglage inconnu : inconnu."),
])
def test_valider_refuse(tuile, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        tuiles.valider({"version": 2, "tuiles": [tuile]})


@pytest.mark.parametrize("element", [
    {"genre": "ensemble", "nom": "tout"}, {"genre": "categorie", "nom": ""}, {"genre": "charge", "id": "4"},
    {"genre": "livret", "id": True}, {"genre": "sous_categorie", "nom": "Courses"}, {"genre": "libelle", "texte": "x" * 41},
    "Alimentation",
])
def test_valider_element_refuse(element):
    with pytest.raises(ValueError, match="Élément refusé"):
        tuiles.valider_element(element)


def test_valider_forme_et_limites():
    for mauvaise in ([], {"tuiles": []}, {"version": 1, "tuiles": []}, {"version": 2, "tuiles": "x"}):
        with pytest.raises(ValueError, match="Une vue est un objet"):
            tuiles.valider(mauvaise)
    with pytest.raises(ValueError, match="30 tuiles au plus"):
        tuiles.valider({"version": 2, "tuiles": [{"type": "rythme", "w": 12, "h": 0}] * 31})
    with pytest.raises(ValueError, match="en double : a1b2c3d4"):
        tuiles.valider({"version": 2, "tuiles": [{"id": "a1b2c3d4", "type": "rythme", "w": 12, "h": 0}] * 2})


def test_catalogue():
    c = tuiles.catalogue()
    assert [x["type"] for x in c] == [*vues.CARTES, "courbe", "chiffre", "assistant"]
    claude = c[-1]
    assert (claude["libelle"], claude["largeur"], claude["hauteur"], claude["page"], claude["reglages"]) == (
        "Demander à Claude", 12, 0, None, [])
    courbe = next(x for x in c if x["type"] == "courbe")
    assert (courbe["libelle"], courbe["largeur"], courbe["hauteur"], courbe["page"]) == ("Courbe ou barres", 6, 3, None)
    assert [r["cle"] for r in courbe["reglages"]] == ["elements", "style", "regroupement", "periode"]
    assert next(x for x in c if x["type"] == "douze-mois")["largeur"] == 8


def test_revenus_a_venir_un_reglage_des_graphiques_du_mois():
    for type_ in ("flux-compte", "excedent"):
        assert [r["cle"] for r in tuiles.TYPES[type_]["reglages"]] == ["a_venir", "an_dernier"]
    assert [r["cle"] for r in tuiles.TYPES["douze-mois"]["reglages"]] == ["a_venir"]
    assert [r["cle"] for r in tuiles.TYPES["projection"]["reglages"]] == ["an_dernier"]
    assert [r["cle"] for r in tuiles.TYPES["rythme"]["reglages"]] == ["a_venir", "negatif", "decouvert"]
    v = tuiles.valider({"version": 2, "tuiles": [{"type": "flux-compte", "w": 4, "h": 0,
                                                  "reglages": {"a_venir": "masquer"}}]})
    assert v["tuiles"][0]["reglages"] == {"a_venir": "masquer", "an_dernier": "montrer"}
    with pytest.raises(ValueError, match="Revenus à venir refusé : peut-être"):
        tuiles.valider({"version": 2, "tuiles": [{"type": "excedent", "w": 4, "h": 0,
                                                  "reglages": {"a_venir": "peut-être"}}]})


def test_zones_des_pages():
    """Chaque section a ses zones de tuiles ; leur vue d'origine est celle de la page, cartes à leur largeur."""
    assert set(tuiles.ZONES) == {"graphiques", "budget", "charges-haut", "charges-lourdes", "tendances", "bilan-haut",
                                 "bilan-ecarts", "epargne", "patrimoine", "prevision", "credits"}
    o = tuiles.origine("graphiques")
    assert [(t["type"], t["w"], t["h"]) for t in o["tuiles"]] == [
        ("rythme", 12, 0), ("depenses-cumulees", 12, 0), ("frise-mois", 12, 0), ("revenus-au-solde", 12, 0),
        ("postes-lourds", 6, 0), ("socle-categorie", 6, 0),
        ("fixe-variable", 6, 0), ("depenses-identifiees", 6, 0)]
    assert o["tuiles"][0]["reglages"] == {"a_venir": "montrer", "negatif": "couleur", "decouvert": "montrer"}
    assert [t["type"] for t in tuiles.origine("epargne")["tuiles"]] == ["projets", "prime"]
    assert [t["type"] for t in tuiles.origine("patrimoine")["tuiles"]] == ["patrimoine", "projection-patrimoine"]
    assert tuiles.origine() == tuiles.origine("tableau-de-bord")
    with pytest.raises(ValueError, match="Zone inconnue : nulle part."):
        tuiles.origine("nulle part")


def test_zone_lue_ou_videe():
    vue = {"version": 2, "tuiles": [{"id": "a1b2c3d4", "type": "rythme", "w": 6, "h": 2.5, "titre": "",
                                     "reglages": {"negatif": "meme"}}]}
    lue = tuiles.lire(json.dumps(vue), zone="graphiques")
    assert [(t["type"], t["w"], t["h"], t["reglages"]["negatif"]) for t in lue["tuiles"]] == [("rythme", 6, 2.5, "meme")]
    assert tuiles.lire(None, zone="budget") == tuiles.origine("budget")
    assert tuiles.lire("illisible", zone="budget") == tuiles.origine("budget")
    # Une section dont on a retiré toutes les tuiles reste vide ; le Tableau de bord vide revient à son origine
    assert tuiles.lire('{"version":2,"tuiles":[]}', zone="budget") == {"version": 2, "tuiles": []}
    assert tuiles.lire('{"version":2,"tuiles":[]}') == tuiles.origine()


def test_preference_de_zone():
    assert tuiles.zone_de_preference("vue_graphiques") == "graphiques"
    assert tuiles.zone_de_preference("vue_inconnue") is None and tuiles.zone_de_preference("theme") is None
