"""Les pages du lot 3 (Comprendre) dans un vrai navigateur, sur la base de démonstration : tout s'affiche, les
graphiques sont dessinés, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px). Les captures
(clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

from outils import attendre, dessine, series


def test_analyse_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("analyse", "#an-table tbody tr")

    # Catégories × mois : les lignes à zéro sont masquées, chacune a sa petite courbe
    lignes = page.locator("#an-table tbody tr")
    assert lignes.count() >= 3
    assert page.locator("#an-table tbody tr .an-allure svg path").count() == lignes.count()
    assert re.search(r"\d+ catégories? sans montant", page.inner_text("#an-vides"))
    assert page.locator("#an-table thead th").count() == 1 + 12 + 4   # catégorie, 12 mois, total, moyenne, part, allure
    # La carte de chaleur, en une seule teinte
    attendre(lambda: dessine(page, "#an-chaleur"))
    assert [s["type"] for s in series(page, "#an-chaleur")] == ["heatmap"]
    # Le classement des sous-catégories mène à l'explorateur
    lien = page.locator("#an-sous a").first.get_attribute("href")
    assert re.fullmatch(r"#/explorateur\?categorie=[^&]+&sous_categorie=.+", lien)
    capturer("analyse")

    # Les revenus : le tableau est relu
    depenses = page.inner_text("#an-table tbody")
    page.click("#an-type button[data-type='Revenu']")
    attendre(lambda: page.inner_text("#an-table tbody") != depenses)
    assert "Salaires" in page.inner_text("#an-table tbody")
    assert page.get_attribute("#an-type button[data-type='Revenu']", "aria-pressed") == "true"

    # Le détail d'une catégorie : mois par mois, barres empilées des 5 plus lourdes et « Autres » en gris
    page.click("#an-type button[data-type='Dépense']")
    attendre(lambda: "Logement" in page.inner_text("#an-table tbody"))
    page.click("#an-table a:text-is('Logement')")
    page.wait_for_selector("#an-detail-table tbody tr")
    assert "categorie=Logement" in page.url
    attendre(lambda: dessine(page, "#an-g-detail"))
    barres = series(page, "#an-g-detail")
    assert 1 <= len(barres) <= 6 and all(s["type"] == "bar" for s in barres)
    if len(barres) == 6:
        assert barres[-1]["nom"] == "Autres"
    assert page.locator("#an-detail-table tbody tr").count() >= len(barres)
    capturer("analyse-detail")
    # Retour à la vue d'ensemble
    page.click("#an-retour")
    page.wait_for_selector("#an-table tbody tr")
    assert erreurs == []


def test_tendances_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("tendances", "#td-pareto-table tbody tr")
    # Une grosse dépense en août met ce mois au-dessus de la moyenne
    page.evaluate("""async () => { const r = await fetch('/api/operations', {method: 'POST', headers: {'X-Pecule': '1',
        'Content-Type': 'application/json'}, body: JSON.stringify({date: '2026-08-14', type: 'Dépense', libelle: 'Achat Exemple',
        montant: 250000, categorie: 'Sorties'})}); if (!r.ok) throw new Error(await r.text()); }""")
    page.reload()
    page.wait_for_selector("#td-pareto-table tbody tr")
    api = page.evaluate("async () => (await fetch('/api/tendances?annee=2026')).json()")
    assert any(m["alerte"] for m in api["moyenne_mobile"]["mois"])

    # La tuile du Pareto et ses rangs (30 au plus)
    zone_a = api["pareto"]["zone_a"]
    assert re.search(rf"{zone_a} postes? font 80 % des dépenses", page.inner_text("#td-tuile-pareto"))
    assert 1 <= page.locator("#td-pareto-table tbody tr").count() <= 30
    # Les trois graphiques, chacun sur un seul axe des valeurs
    for graphique in ("#td-g-pareto", "#td-g-mobile", "#td-g-5030"):
        attendre(lambda: dessine(page, graphique))
        nombre = page.evaluate("(s) => [].concat(echarts.getInstanceByDom(document.querySelector(s)).getOption()"
                               "[s === '#td-g-5030' ? 'xAxis' : 'yAxis']).length", graphique)
        assert nombre == 1, graphique
    assert sorted(s["type"] for s in series(page, "#td-g-pareto")) == ["bar", "line"]
    # Un mois en alerte porte une icône et le mot « au-dessus »
    alertes = [m for m in api["moyenne_mobile"]["mois"] if m["alerte"]]
    assert page.locator("#td-alertes .td-alerte").count() == len(alertes)
    for li in page.locator("#td-alertes .td-alerte").all():
        assert "au-dessus" in li.inner_text() and li.locator("svg").count() == 1
    # 50/30/20 : quatre parts, « Non classé » en gris, et le tableau part / cible / écart
    assert [s["nom"] for s in series(page, "#td-g-5030")] == ["Besoin", "Envie", "Épargne", "Non classé"]
    assert page.locator("#td-5030-table tbody tr").count() == 4
    capturer("tendances")
    assert erreurs == []


def test_explorateur_filtre(ouvrir):
    page, erreurs, capturer = ouvrir("explorateur", "#ex-total")
    filtres = "#ex-filtres"

    def total():
        return page.get_attribute("#ex-total", "data-valeur")

    def api(params):
        return page.evaluate("async (p) => (await fetch('/api/explorateur?' + new URLSearchParams(p))).json()",
                             {"annee": 2026, **params})["resultat"]

    # Sans filtre : toute l'année ; pas de sous-catégorie sans catégorie
    assert int(total()) == api({})["total"]
    assert page.is_disabled(f"{filtres} [name=sous_categorie]")
    # Une catégorie remplit les sous-catégories et change le total
    avant = total()
    page.select_option(f"{filtres} [name=categorie]", "Logement")
    attendre(lambda: total() != avant)
    options = page.locator(f"{filtres} [name=sous_categorie] option").all_inner_texts()
    assert {"Crédit immobilier", "Électricité"} <= set(options)
    page.select_option(f"{filtres} [name=sous_categorie]", "Électricité")
    page.select_option(f"{filtres} [name=periode]", "1er semestre")
    attendre(lambda: "periode=" in page.url and "sous_categorie=" in page.url)
    voulu = api({"periode": "1er semestre", "categorie": "Logement", "sous_categorie": "Électricité"})
    attendre(lambda: total() == str(voulu["total"]))
    # Deux graphiques séparés : les montants et le nombre d'opérations
    for graphique in ("#ex-g-montants", "#ex-g-nombre"):
        attendre(lambda: dessine(page, graphique))
    # Les plus grosses opérations mènent au Journal
    lignes = page.locator("#ex-plus-grosses a")
    assert 1 <= lignes.count() <= 15 and lignes.count() == len(voulu["plus_grosses"])
    assert lignes.first.get_attribute("href").startswith("#/journal?")
    capturer("explorateur")

    # L'adresse garde les filtres et les rejoue au rechargement
    page.reload()
    page.wait_for_selector("#ex-total")
    assert (page.input_value(f"{filtres} [name=categorie]"), page.input_value(f"{filtres} [name=sous_categorie]"),
            page.input_value(f"{filtres} [name=periode]")) == ("Logement", "Électricité", "1er semestre")
    assert total() == str(voulu["total"])
    # Revenir à toutes les catégories vide la sous-catégorie
    page.select_option(f"{filtres} [name=categorie]", "")
    attendre(lambda: "categorie=" not in page.url)
    assert page.is_disabled(f"{filtres} [name=sous_categorie]")
    assert erreurs == []


def test_budget_bloc_force(ouvrir):
    page, erreurs, capturer = ouvrir("budget", "#bu-table tbody tr")
    attendre(lambda: dessine(page, "#bu-sankey"))
    assert [s["type"] for s in series(page, "#bu-sankey")] == ["sankey"]
    # Selon le signe du solde : la trésorerie mobilisée ou le non affecté, jamais les deux
    assert page.locator("#bu-tuiles [data-indicateur=tresorerie_mobilisee], "
                        "#bu-tuiles [data-indicateur=non_affecte]").count() == 1
    # Le bloc forcé repris du classeur de la démo
    assert page.input_value("#bu-table select[data-categorie='Courses']") == "pilotable"

    def socle():
        return page.get_attribute("#bu-tuiles [data-indicateur=incompressible] .tb-valeur", "data-valeur")

    choix = "#bu-table select[data-categorie='Sorties']"
    avant = socle()
    assert page.input_value(choix) == ""
    assert page.locator(f"{choix} option").first.inner_text().startswith("Automatique")
    # Forcer « Socle incompressible » change la tuile et reste après rechargement
    page.select_option(choix, "incompressible")
    attendre(lambda: socle() != avant)
    assert int(socle()) > int(avant)
    page.reload()
    page.wait_for_selector(choix)
    assert page.input_value(choix) == "incompressible" and socle() != avant
    attendre(lambda: dessine(page, "#bu-sankey"))
    capturer("budget")
    # Revenir en automatique
    page.select_option(choix, "")
    attendre(lambda: socle() == avant)
    page.reload()
    page.wait_for_selector(choix)
    assert page.input_value(choix) == ""
    assert erreurs == []


GRAPHIQUES = ("#gr-rythme", "#gr-solde", "#gr-jour", "#gr-cascade", "#gr-postes", "#gr-socle", "#gr-fixe", "#gr-identifiees")


def test_graphiques_s_affichent(ouvrir):
    page, erreurs, capturer = ouvrir("graphiques", "#gr-cascade")
    for graphique in GRAPHIQUES:
        attendre(lambda: dessine(page, graphique))
        # un seul axe des valeurs par graphique : le solde du compte a son propre panneau
        valeurs = page.evaluate("""(s) => { const o = echarts.getInstanceByDom(document.querySelector(s)).getOption();
            return [...[].concat(o.xAxis || []), ...[].concat(o.yAxis || [])].filter((a) => a.type === 'value').length; }""",
                                graphique)
        assert valeurs == 1, graphique
    # décembre 2026 de la démo pas encore relevé : les revenus à venir et le solde projeté s'ajoutent
    assert [s["nom"] for s in series(page, "#gr-rythme")] in (["Revenus", "Dépenses"],
                                                              ["Revenus", "Revenus à venir", "Dépenses"])
    assert {s["type"] for s in series(page, "#gr-solde")} == {"line"}
    jour = series(page, "#gr-jour")                     # un point par jour de l'année, vides après le journal
    assert [s["nom"] for s in jour] == ["Solde en fin de journée"] and jour[0]["valeurs"] == 365
    remplis = page.evaluate("""() => echarts.getInstanceByDom(document.querySelector('#gr-jour')).getOption().series[0]
        .data.filter((x) => x !== null).length""")
    assert remplis == 334                               # du 1er janvier au 30 novembre 2026
    cascade = series(page, "#gr-cascade")
    assert [s["type"] for s in cascade] == ["custom"] and cascade[0]["valeurs"] >= 2
    assert 1 <= series(page, "#gr-postes")[0]["valeurs"] <= 12
    assert 1 <= series(page, "#gr-socle")[0]["valeurs"] <= 8
    assert sorted(s["type"] for s in series(page, "#gr-fixe")) == ["bar", "line"]
    assert [s["type"] for s in series(page, "#gr-identifiees")] == ["bar", "bar"]
    capturer("graphiques")
    assert erreurs == []


def test_reglages_claude(ouvrir):
    """Réglages → Claude : l'état, le bouton pour relier (désactivé en démonstration) et le rappel sur les données."""
    page, erreurs, capturer = ouvrir("reglages?section=claude", "#cl-etat")
    assert page.locator(".st-theme[aria-current='page']").inner_text().startswith("Claude")
    bouton = page.locator("#cl-actions button[data-action='relier']")
    assert bouton.count() == 1 and bouton.is_disabled()   # la démonstration ne touche pas à Claude Desktop
    assert "démonstration" in page.inner_text("#cl-actions")
    assert "ce qu'il lit part dans la conversation" in page.inner_text("#st-contenu")
    capturer("reglages-claude")
    assert erreurs == []
