"""Les pages du lot 4 (Cartes & PayPal, Surveillance, Épargne) dans un vrai navigateur, sur la base de démonstration :
tout s'affiche, les graphiques sont dessinés, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px).
Les captures (clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

from outils import attendre, dessine, series


def couleurs(page, selecteur):
    return page.evaluate("(s) => echarts.getInstanceByDom(document.querySelector(s)).getOption().series"
                         ".map((x) => x.itemStyle.color)", selecteur)


def test_cartes_paypal_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("cartes-paypal", "#ca-synthese tbody tr")
    api = page.evaluate("async () => (await fetch('/api/cartes?annee=2026')).json()")
    assert page.get_attribute("#ca-vues button[data-vue='cartes']", "aria-pressed") == "true"

    # Une ligne par carte, avec son état du détail
    lignes = page.locator("#ca-synthese tbody tr")
    assert lignes.count() == 2
    assert [l.get_attribute("data-detail") for l in lignes.all()] == [x["detail"] for x in api["synthese"]["lignes"]]
    # Le rapprochement : douze mois ; un écart non nul porte une icône et le mot « écart »
    mois = page.locator("#ca-rapprochement tbody tr")
    assert mois.count() == 12
    ecarts = [m for m in api["rapprochement"]["mois"] if m["ecart"]]
    assert ecarts   # décembre : les achats de novembre ne sont pas encore prélevés
    for m, ligne in zip(api["rapprochement"]["mois"], mois.all()):
        assert ("écart" in ligne.inner_text()) == bool(m["ecart"])
        assert (ligne.locator(".ca-ecart svg").count() == 1) == bool(m["ecart"])

    # Mois par mois : une pile par mois, une teinte par carte (dans l'ordre des comptes)
    attendre(lambda: dessine(page, "#ca-g-mois"))
    barres = series(page, "#ca-g-mois")
    assert [s["nom"] for s in barres] == api["cartes"] and all(s["type"] == "bar" for s in barres)
    assert len(set(couleurs(page, "#ca-g-mois"))) == 2
    assert page.locator("#ca-legende li").count() == 2
    # Par catégorie (barres horizontales) et par sous-catégorie
    attendre(lambda: dessine(page, "#ca-g-categories"))
    assert page.evaluate("echarts.getInstanceByDom(document.querySelector('#ca-g-categories')).getOption()"
                         ".yAxis[0].type") == "category"
    assert 1 <= page.locator("#ca-sous-categories li").count() <= 15
    capturer("cartes")

    # La vue PayPal : tuiles, filtre par nature gardé dans l'adresse
    page.click("#ca-vues button[data-vue='paypal']")
    page.wait_for_selector("#pp-table tbody tr")
    assert "vue=paypal" in page.url
    assert page.locator("#pp-tuiles .tb-tuile").count() >= 3
    page.select_option("#pp-natures select", "Achat")
    attendre(lambda: "nature=Achat" in page.url)
    attendre(lambda: set(page.locator("#pp-table tbody .pp-nature").all_inner_texts()) == {"Achat"})
    assert "vue=paypal" in page.url
    capturer("paypal")
    # Les prélèvements appariés : date bancaire, « J+n » et un lien vers le journal, comme l'explorateur
    page.select_option("#pp-natures select", "Prélèvement bancaire")
    attendre(lambda: "nature=Pr" in page.url)
    page.wait_for_selector("#pp-table tbody a")
    lien = page.locator("#pp-table tbody a").first.get_attribute("href")
    assert re.fullmatch(r"#/journal\?texte=[^&]+&mois=(1[0-2]|[1-9])", lien)
    assert re.search(r"J\+\d", page.inner_text("#pp-table tbody"))
    # Recharger garde la vue et la nature
    page.reload()
    page.wait_for_selector("#pp-table tbody tr")
    assert page.input_value("#pp-natures select") == "Prélèvement bancaire"
    assert erreurs == []


def test_surveillance_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("surveillance", "#sv-non-ventiles")
    api = page.evaluate("async () => (await fetch('/api/surveillance')).json()")
    assert re.search(r"au 30/11/2026, date de la dernière opération du journal", page.inner_text("#sv-au"))
    # Les quatre blocs ont des lignes, et leur nombre dans le titre
    for bloc, nombre in (("#sv-attendues", len(api["attendues"])), ("#sv-ecarts", len(api["ecarts"])),
                         ("#sv-nouveaux", len(api["nouveaux"])), ("#sv-non-ventiles", len(api["non_ventiles"]["lignes"]))):
        assert nombre >= 1, bloc
        assert page.locator(f"{bloc} .su-ligne").count() == nombre, bloc
        assert re.search(rf"\b{nombre}\b", page.inner_text(f"{bloc} h2")), bloc
    # Les liens : la charge, le libellé au journal
    assert page.get_attribute("#sv-attendues .su-ligne a", "href") == "#/charges?texte=Assurance+habitation"
    assert re.search(r"Plusieurs montants : 38,45\s€ / 44,22\s€", page.inner_text("#sv-ecarts"))
    assert page.locator("#sv-ecarts .su-ligne svg").count() >= 1   # un écart : une icône, pas la couleur seule
    lien = page.get_attribute("#sv-nouveaux .su-ligne a", "href")
    assert lien.startswith("#/journal?texte=")
    capturer("surveillance")
    # « Créer une règle » ouvre Reclasser en masse avec le libellé prérempli et son aperçu
    cle = api["non_ventiles"]["lignes"][0]["cle"]
    page.locator("#sv-non-ventiles .su-ligne").first.locator("a", has_text="Créer une règle").click()
    page.wait_for_selector("#reclasser")
    assert page.input_value("#reclasser [name=texte]") == cle
    attendre(lambda: "Aperçu" in page.inner_text("#reclasser .cl-apercu"))
    assert erreurs == []


def test_epargne_saisie(ouvrir):
    page, erreurs, capturer = ouvrir("epargne", "#ep-table tbody tr")
    lignes = page.locator("#ep-table tbody tr")
    assert lignes.count() == 1 and "Personne A" in lignes.first.inner_text()
    assert page.locator("#ep-tuiles .tb-tuile").count() == 4
    assert re.search(r"Reste à reclasser", page.inner_text("#ep-controle"))
    assert page.get_attribute("#ep-controle a", "href").startswith("#/journal?categorie=")
    assert "écart" not in lignes.first.inner_text()

    # Échap annule, Entrée enregistre ; l'écart avec le relevé apparaît et reste après rechargement
    page.click("#ep-table tbody tr [data-champ=solde_debut]")
    page.fill("#ep-table input[name=solde_debut]", "9 999,99")
    page.press("#ep-table input[name=solde_debut]", "Escape")
    attendre(lambda: page.locator("#ep-table input").count() == 0)
    assert "9 999,99" not in page.inner_text("#ep-table tbody")
    page.click("#ep-table tbody tr [data-champ=solde_releve]")
    page.fill("#ep-table input[name=solde_releve]", "4 200,00")
    page.press("#ep-table input[name=solde_releve]", "Enter")
    attendre(lambda: "écart" in page.inner_text("#ep-table tbody tr"))
    page.reload()
    page.wait_for_selector("#ep-table tbody tr")
    ligne = page.inner_text("#ep-table tbody tr")
    assert "écart" in ligne and re.search(r"4\s200,00", ligne)
    assert page.locator("#ep-table tbody tr .ep-ecart svg").count() == 1
    capturer("epargne")

    # Ajouter un livret sur une nouvelle sous-catégorie d'épargne, puis le supprimer
    page.evaluate("""async () => {
        const cats = await (await fetch('/api/categories')).json();
        const c = cats.find((x) => x.nom === 'Épargne');
        const r = await fetch('/api/sous-categories', {method: 'POST', headers: {'X-Pecule': '1',
          'Content-Type': 'application/json'}, body: JSON.stringify({categorie_id: c.id, nom: 'Livret Exemple'})});
        if (!r.ok) throw new Error(await r.text()); }""")
    page.reload()
    page.wait_for_selector("#ep-ajouter")
    page.fill("#ep-ajouter [name=titulaire]", "Personne B")
    page.select_option("#ep-ajouter [name=couple]", label="Épargne / Livret Exemple")
    page.click("#ep-ajouter button[type=submit]")
    attendre(lambda: page.locator("#ep-table tbody tr").count() == 2)
    assert "Personne B" in page.inner_text("#ep-table tbody")
    page.locator("#ep-table tbody tr", has_text="Personne B").locator("button[data-action=supprimer]").click()
    attendre(lambda: page.locator("#ep-table tbody tr").count() == 1)

    # Le tableau de bord montre l'épargne estimée
    estime = page.evaluate("async () => (await (await fetch('/api/epargne?annee=2026')).json()).estime_aujourd_hui")
    page.goto(page.url.split("#")[0] + "#/tableau-de-bord")
    page.wait_for_selector(".tb-tuile[data-indicateur=epargne_estimee]")
    tuile = page.inner_text(".tb-tuile[data-indicateur=epargne_estimee]")
    assert estime and "€" in tuile and "lot 4" not in tuile
    assert erreurs == []


def test_epargne_solde_a_date(ouvrir):
    """Reprendre un livret en cours d'année : un solde à une date, dont Pécule déduit le solde au 1er janvier."""
    page, erreurs, _capturer = ouvrir("epargne", "#ep-table tbody tr")
    page.click("#ep-table tbody tr [data-action=solde-a-date]")
    page.fill("#ep-solde-date [name=date]", "2026-11-30")
    page.fill("#ep-solde-date [name=solde]", "5 230,00")
    page.click("#ep-solde-date button[type=submit]")
    attendre(lambda: "déduit du 30/11" in page.inner_text("#ep-table tbody tr"))
    livret = page.evaluate("async () => (await (await fetch('/api/epargne?annee=2026')).json()).livrets[0]")
    assert livret["soldes_a_date"] == [{"date": "2026-11-30", "solde": 523000}]
    assert livret["origine_debut"] == "déduit du 30/11"
    # la saisie se retire : retour à l'origine d'avant
    page.click("#ep-table tbody tr [data-action=solde-a-date]")
    page.click("#ep-solde-date [data-action=retirer-solde][data-date='2026-11-30']")
    attendre(lambda: "déduit du" not in page.inner_text("#ep-table tbody tr"))
    page.set_viewport_size({"width": 375, "height": 800})
    page.click("#ep-table tbody tr [data-action=solde-a-date]")
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs


def test_epargne_type_taux_et_titulaire(ouvrir):
    """Un livret a un type, un taux propre facultatif et un titulaire choisi parmi le foyer ou tapé (un enfant)."""
    page, erreurs, _capturer = ouvrir("epargne", "#ep-table tbody tr")
    page.evaluate("""async () => {
        const cats = await (await fetch('/api/categories')).json();
        const c = cats.find((x) => x.nom === 'Épargne');
        const r = await fetch('/api/sous-categories', {method: 'POST', headers: {'X-Pecule': '1',
          'Content-Type': 'application/json'}, body: JSON.stringify({categorie_id: c.id, nom: 'Livret Exemple'})});
        if (!r.ok) throw new Error(await r.text()); }""")
    page.reload()
    page.wait_for_selector("#ep-ajouter")
    proposes = page.eval_on_selector_all("#ep-titulaires option", "os => os.map((o) => o.value)")
    assert "Personne A" in proposes and "Personne B" in proposes
    assert page.get_attribute("#ep-ajouter [name=titulaire]", "list") == "ep-titulaires"
    page.fill("#ep-ajouter [name=titulaire]", "Enfant Exemple")
    page.select_option("#ep-ajouter [name=type]", "Livret enfant")
    page.fill("#ep-ajouter [name=taux]", "3,5")
    page.select_option("#ep-ajouter [name=couple]", label="Épargne / Livret Exemple")
    page.click("#ep-ajouter button[type=submit]")
    attendre(lambda: page.locator("#ep-table tbody tr").count() == 2)
    ligne = page.locator("#ep-table tbody tr", has_text="Enfant Exemple")
    assert re.search(r"Livret enfant · 3,5\s%", ligne.inner_text())
    livret = page.evaluate("""async () => (await (await fetch('/api/epargne?annee=2026')).json()).livrets
        .find((l) => l.titulaire === 'Enfant Exemple')""")
    assert (livret["type"], livret["taux_propre"]) == ("Livret enfant", 0.035)
    par = page.inner_text("#ep-par-titulaire")
    assert "Enfant Exemple" in par and "Personne A" in par

    # modifier : le formulaire reprend le type et le taux ; vider le taux revient au taux des Hypothèses
    ligne.locator("button[data-action=modifier]").click()
    assert page.input_value("#ep-modifier [name=type]") == "Livret enfant"
    assert page.input_value("#ep-modifier [name=taux]") == "3,5"
    page.fill("#ep-modifier [name=taux]", "")
    page.click("#ep-modifier button[type=submit]")
    attendre(lambda: "3,5" not in page.locator("#ep-table tbody tr", has_text="Enfant Exemple").inner_text())
    page.set_viewport_size({"width": 375, "height": 800})
    page.locator("#ep-table tbody tr", has_text="Enfant Exemple").locator("button[data-action=modifier]").click()
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs


def test_epargne_nom_usuel_et_nouvelle_sous_categorie(ouvrir):
    """Toutes les sous-catégories d'épargne sont prises : le formulaire en crée une nouvelle, nommée d'après le livret."""
    page, erreurs, _capturer = ouvrir("epargne", "#ep-table tbody tr")
    assert page.locator("form#ep-ajouter").count() == 1
    assert page.locator("#ep-ajouter [name=nouvelle_sc]").is_visible()
    page.fill("#ep-ajouter [name=nom]", "Livret Exemple 2")
    page.fill("#ep-ajouter [name=titulaire]", "Enfant Exemple")
    page.select_option("#ep-ajouter [name=type]", "Livret A")
    assert page.input_value("#ep-ajouter [name=nouvelle_sc]") == "Livret Exemple 2"
    page.click("#ep-ajouter button[type=submit]")
    attendre(lambda: page.locator("#ep-table tbody tr").count() == 2)
    ligne = page.locator("#ep-table tbody tr", has_text="Livret Exemple 2").inner_text()
    assert "Enfant Exemple · Livret A" in ligne and "Épargne / Livret Exemple 2" in ligne
    r = page.evaluate("async () => (await (await fetch('/api/epargne?annee=2026')).json())")
    assert {"categorie": "Épargne", "sous_categorie": "Livret Exemple 2"} in r["sous_categories_epargne"]
    # une sous-catégorie libre se choisit encore dans la liste ; le champ de la nouvelle se cache alors
    page.evaluate("""async () => {
        const cats = await (await fetch('/api/categories')).json();
        const c = cats.find((x) => x.nom === 'Épargne');
        await fetch('/api/sous-categories', {method: 'POST', headers: {'X-Pecule': '1', 'Content-Type': 'application/json'},
          body: JSON.stringify({categorie_id: c.id, nom: 'Livret Libre'})}); }""")
    page.reload()
    page.wait_for_selector("form#ep-ajouter")
    page.select_option("#ep-ajouter [name=couple]", label="Épargne / Livret Libre")
    assert not page.locator("#ep-ajouter [name=nouvelle_sc]").is_visible()
    page.select_option("#ep-ajouter [name=couple]", label="＋ Nouvelle sous-catégorie…")
    assert page.locator("#ep-ajouter [name=nouvelle_sc]").is_visible()
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs


def test_epargne_plafond(ouvrir):
    """Le type propose son plafond réglementaire ; le tableau dit ce qu'il reste avant le plafond, ou le dépassement."""
    page, erreurs, _capturer = ouvrir("epargne", "#ep-table tbody tr")
    page.select_option("#ep-ajouter [name=type]", "Livret A")
    assert page.input_value("#ep-ajouter [name=plafond]") == "22950,00"
    page.select_option("#ep-ajouter [name=type]", "Livret enfant")
    assert page.input_value("#ep-ajouter [name=plafond]") == ""
    page.fill("#ep-ajouter [name=plafond]", "5 000")
    page.select_option("#ep-ajouter [name=type]", "Livret A")
    assert page.input_value("#ep-ajouter [name=plafond]") == "5 000"   # tapé : on n'y touche plus

    # le livret de démonstration, plafonné sous son solde estimé : le dépassement se voit
    ligne = page.locator("#ep-table tbody tr").first
    ligne.locator("button[data-action=modifier]").click()
    page.fill("#ep-modifier [name=plafond]", "1 000,00")
    page.click("#ep-modifier button[type=submit]")
    attendre(lambda: "dépasse le plafond" in page.locator("#ep-table tbody tr").first.inner_text())
    livret = page.evaluate("async () => (await (await fetch('/api/epargne?annee=2026')).json()).livrets[0]")
    assert livret["plafond"] == 100000 and livret["reste_plafond"] < 0
    assert page.locator("#ep-table tbody tr").first.locator(".ep-plafond svg").count() == 1
    page.locator("#ep-table tbody tr").first.locator("button[data-action=modifier]").click()
    page.fill("#ep-modifier [name=plafond]", "99 999,00")
    page.click("#ep-modifier button[type=submit]")
    attendre(lambda: "avant le plafond" in page.locator("#ep-table tbody tr").first.inner_text())
    assert not erreurs


def test_la_page_quittee_ne_repeint_pas_la_suivante(ouvrir):
    """L'adresse change alors que la page d'avant finit de se charger : c'est la nouvelle adresse qui s'affiche."""
    page, _, _ = ouvrir("epargne", "#ep-table tbody tr")
    page.click("#ep-table tbody tr th a")
    page.wait_for_selector("#lv-tuiles")
    page.evaluate("""() => {
        const livret = performance.getEntriesByType("resource").map((r) => r.name).find((n) => n.includes("/pages/livret.js"));
        import(livret).then(() => { location.hash = "#/livret?id=999"; });   // juste avant que la page reprenne la main
        dispatchEvent(new HashChangeEvent("hashchange"));
    }""")
    attendre(lambda: "n'existe plus" in page.inner_text("#page"))
    page.wait_for_load_state("networkidle")
    assert "n'existe plus" in page.inner_text("#page")


def test_livret_tableau_de_bord(ouvrir):
    """Chaque livret a sa page : sous « Épargne » dans le menu, une fois déplié, et en cliquant son nom dans le tableau."""
    page, erreurs, capturer = ouvrir("epargne", "#ep-table tbody tr")
    sous = page.locator("#nav a.nav-sous[href^='#/livret']")
    attendre(lambda: sous.count() == 1)
    assert not sous.first.is_visible()
    page.click("#nav [data-plier='liste-epargne']")
    attendre(lambda: sous.first.inner_text().strip() == "Personne A")
    assert sous.first.get_attribute("href").startswith("#/livret?id=")

    page.click("#ep-table tbody tr th a")
    page.wait_for_selector("#lv-tuiles")
    assert "#/livret?id=" in page.url
    assert page.inner_text("h1") == "Personne A"
    assert page.locator("#lv-tuiles .tb-tuile").count() == 4
    assert sous.first.get_attribute("aria-current") == "page"
    assert page.locator("#lv-graphique canvas").count() == 1
    assert page.locator("#lv-projection tbody tr").count() == 10
    assert page.locator("#lv-mouvements li").count() > 0
    assert page.input_value("#lv-simulation [name=versement]") != ""

    # simuler un autre versement mensuel : la projection suit
    page.fill("#lv-simulation [name=versement]", "300")
    page.click("#lv-simulation button[type=submit]")
    attendre(lambda: re.search(r"3\s600,00", page.inner_text("#lv-projection tbody tr:first-child")) is not None)
    capturer("livret")

    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375

    # un livret disparu : un message et le chemin du retour
    page.evaluate("location.hash = '#/livret?id=999'")
    attendre(lambda: "n'existe plus" in page.inner_text("#page"))
    assert page.locator("#page a[href='#/epargne']").count() == 1
    assert not erreurs


def test_charge_qui_alimente_un_livret(ouvrir):
    """Une charge (argent de poche viré au livret d'un enfant) alimente un livret : le livret voit ses versements à venir."""
    page, erreurs, _capturer = ouvrir("charges", "#rc-table tbody tr[data-id]")
    livret = page.evaluate("async () => (await (await fetch('/api/livrets')).json())[0]")
    page.click("#rc-ajouter")
    page.wait_for_selector("#rc-nouveau form.rc-form")
    f = "#rc-nouveau form.rc-form"
    page.fill(f"{f} [name=libelle]", "Argent de poche exemple")
    page.fill(f"{f} [name=montant]", "10")
    page.select_option(f"{f} [name=periodicite]", "Mensuel")
    page.fill(f"{f} [name=jour]", "28")
    page.fill(f"{f} [name=libelle_bancaire]", "POCHE EXEMPLE")
    page.select_option(f"{f} [name=livret_id]", str(livret["id"]))
    page.click(f"{f} [type=submit]")
    attendre(lambda: page.locator("#rc-table tbody tr[data-id]", has_text="Argent de poche exemple").count() == 1)
    ligne = page.locator("#rc-table tbody tr[data-id]", has_text="Argent de poche exemple")
    assert f"livret : {livret['titulaire']}" in ligne.inner_text()
    charge = page.evaluate("""async () => (await (await fetch('/api/charges')).json())
        .find((c) => c.libelle === 'Argent de poche exemple')""")
    assert charge["livret_id"] == livret["id"]

    # le formulaire de modification reprend le livret
    ligne.click()
    assert page.input_value("#rc-table form.rc-form [name=livret_id]") == str(livret["id"])

    # le tableau de bord du livret montre le versement prévu
    page.evaluate(f"location.hash = '#/livret?id={livret['id']}'")
    page.wait_for_selector("#lv-prevus")
    prevus = page.inner_text("#lv-prevus")
    assert "Argent de poche exemple" in prevus and "prochain le" in prevus
    assert not erreurs
