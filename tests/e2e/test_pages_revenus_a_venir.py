"""Les revenus à venir dans le navigateur, sur la démo (journal à jour fin novembre, décembre en cours) : la barre d'une
couleur à part et le solde projeté de « Revenus, dépenses et solde du compte », la mention dans « Les douze mois »,
le graphique du rythme ; le réglage de la tuile les masque."""
import json
from datetime import date

import pytest

from outils import attendre, dessine, series

pytestmark = pytest.mark.skipif(date.today() < date(2026, 12, 1),
                                reason="la démo est relevée jusqu'à fin novembre 2026 : décembre doit être commencé")
EN_COURS = date.today().year == 2026   # le solde projeté n'existe que pour le mois en cours


def _noms(page, selecteur):
    return [s["nom"] for s in series(page, selecteur)]


def _vue(page, reglages):
    propres = {"negatif", "decouvert"}                      # réglages du seul rythme
    tuiles = [{"type": t, "w": w, "h": 0, "reglages": {k: v for k, v in reglages.items() if t == "rythme" or k not in propres}}
              for t, w in (("flux-compte", 4), ("excedent", 4), ("douze-mois", 8), ("rythme", 12))]
    page.evaluate("""async (v) => { const r = await fetch('/api/preferences', {method: 'POST', headers: {'X-Pecule': '1',
        'Content-Type': 'application/json'}, body: JSON.stringify({cle: 'tableau_de_bord', valeur: v})});
        if (!r.ok) throw new Error(await r.text()); }""", json.dumps({"version": 2, "tuiles": tuiles}))
    page.reload()
    attendre(lambda: dessine(page, "#tb-g-flux") and dessine(page, "#gr-rythme"))


def test_revenus_a_venir_montres_puis_masques(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _vue(page, {})
    assert "Revenus à venir" in _noms(page, "#tb-g-flux")
    assert ("Solde projeté (fin du mois)" in _noms(page, "#tb-g-flux")) == EN_COURS
    a_venir = page.evaluate("""() => echarts.getInstanceByDom(document.querySelector('#tb-g-flux')).getOption().series
        .find((s) => s.name === 'Revenus à venir').data""")
    assert a_venir[:11] == [None] * 11 and a_venir[11] > 0
    assert "Prévu en fin de mois" in _noms(page, "#tb-g-solde")
    assert "Revenus à venir" in _noms(page, "#gr-rythme")
    decembre = page.locator("#tb-mois tbody tr").nth(11).inner_text()
    assert decembre.count("à venir") == 2 and decembre.count("prévu") == 2      # revenus, dépenses ; solde, taux
    assert "prévu" not in page.locator("#tb-mois tbody tr").nth(10).inner_text()
    capturer("revenus-a-venir")
    _vue(page, {"a_venir": "masquer"})
    assert "Revenus à venir" not in _noms(page, "#tb-g-flux") and "Solde projeté (fin du mois)" not in _noms(page, "#tb-g-flux")
    assert "Revenus à venir" not in _noms(page, "#gr-rythme")
    assert "à venir" not in page.inner_text("#tb-mois") and "prévu" not in page.inner_text("#tb-mois")
    assert not erreurs


def _option(page):
    return page.evaluate("""() => { const o = echarts.getInstanceByDom(document.querySelector('#gr-jour')).getOption();
        const s = o.series[0];
        return {degrade: typeof s.lineStyle.color === 'object', decouvert: (s.markLine && s.markLine.data || []).map((d) => d.yAxis)}; }""")


def test_solde_jour_negatif_en_couleur_et_decouvert_reglables(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _vue(page, {})
    assert _option(page) == {"degrade": False, "decouvert": [-50000]}     # par défaut : la limite ; jamais sous zéro
    capturer("solde-jour-reglages")
    _vue(page, {"negatif": "meme", "decouvert": "masquer"})
    assert _option(page) == {"degrade": False, "decouvert": []}
    # La démo ne passe jamais sous zéro : un solde qui plonge de 1 000 € l'y fait passer, la courbe change de couleur.
    def plonger(route):
        r = route.fetch()
        v = r.json()
        for j in v["solde_jour"]:
            j["solde"] -= 100000
        route.fulfill(response=r, json=v)
    page.route("**/api/graphiques?*", plonger)
    _vue(page, {})
    assert _option(page) == {"degrade": True, "decouvert": [-50000]}
    _vue(page, {"negatif": "meme"})
    assert _option(page)["degrade"] is False
    assert not erreurs
