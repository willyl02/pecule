"""Le catalogue des cartes du Tableau de bord et la vue de chaque personne (spec lot 7 § 6.1 et 6.2)."""
import json

import pytest

from pecule import vues


def test_catalogue():
    assert len(vues.CARTES) == 35 and vues.CARTES["projets"] == "epargne"
    assert list(vues.CARTES)[:8] == list(vues.VUE_ORIGINE) == [
        "reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte", "excedent", "socle-charges",
        "projection"]
    assert {vues.CARTES[c] for c in ("rythme", "postes-lourds", "revenus-au-solde", "fixe-variable", "socle-categorie",
                                     "depenses-identifiees")} == {"graphiques"}
    assert vues.CARTES["pareto"] == "tendances"
    assert (vues.CARTES["schema-flux"], vues.CARTES["calendrier"], vues.CARTES["analyse-claude"],
            vues.CARTES["patrimoine"], vues.CARTES["solde-cumule"]) == ("budget", "charges", "bilan", "epargne",
                                                                         "prevision")


def test_valider():
    assert vues.valider(["rythme", "reste-a-vivre", "calendrier"]) == ["rythme", "reste-a-vivre", "calendrier"]


@pytest.mark.parametrize("liste, message", [
    (["rythme", "disparue"], "Carte inconnue : disparue."),
    (["rythme", "rythme"], "La carte rythme est en double."),
    ("rythme", "liste"),
    ([1], "Carte inconnue"),
])
def test_valider_refuse(liste, message):
    with pytest.raises(ValueError, match=message):
        vues.valider(liste)


def test_valider_trente_au_plus(monkeypatch):
    monkeypatch.setattr(vues, "CARTES", {f"c{i}": "graphiques" for i in range(40)})
    with pytest.raises(ValueError, match="30 cartes au plus"):
        vues.valider([f"c{i}" for i in range(31)])


def test_lire_ignore_les_cartes_inconnues():
    assert vues.lire(json.dumps(["rythme", "disparue", "calendrier"])) == ["rythme", "calendrier"]


@pytest.mark.parametrize("valeur", [None, "", "[]", '["disparue"]', "{", '{"a": 1}', "[1, 2]"])
def test_lire_vide_ou_illisible(valeur):
    assert vues.lire(valeur) == list(vues.VUE_ORIGINE)
