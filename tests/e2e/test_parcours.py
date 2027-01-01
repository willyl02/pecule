"""Le parcours complet, dans un vrai navigateur : premier lancement, les deux personnes, reprise d'un faux classeur et
comparaison toute verte, import de relevés de décembre, pointage, reclassement d'un libellé avec aperçu, sauvegarde
puis restauration, les cinq pages du lot 2, les cinq du lot 3, les trois du lot 4 et celles de la maison, l'Aide.
Chaque écran est capturé en largeur PC et téléphone (375 px), sans débordement. Et la recherche Ctrl+K, qui trouve une
charge."""
import os
import time
from datetime import date
from pathlib import Path

from outils import dater

from pecule.demo.classeur import fabriquer, valeurs_de_la_demo
from pecule.demo.foyer import NUMERO_COMPTE, FoyerFictif
from pecule.demo.releves import csv_carte, csv_compte
from pecule.imports.releves import LigneBanque

PC, TELEPHONE = {"width": 1280, "height": 900}, {"width": 375, "height": 812}
DEBUT, FIN = date(2026, 12, 1), date(2026, 12, 3)
REGLEMENT = date(2027, 1, 4)


def _ligne(n, jour, libelle, montant, ref, valeur=None):
    return LigneBanque(numero_ligne=n, date=jour, libelle=libelle, montant=montant, reference=ref,
                       cat_banque="Divers", sc_banque="Divers", date_valeur=valeur)


def _releves(dossier: Path) -> list[Path]:
    """Un relevé du compte et un de la carte 1111, du 1er au 3 décembre (après le classeur, qui finit en novembre)."""
    compte = csv_compte(NUMERO_COMPTE, DEBUT, FIN, [
        _ligne(2, date(2026, 12, 1), "PRLV ABONNEMENT EXEMPLE 12", -1999, "E2E-C1"),
        _ligne(3, date(2026, 12, 2), "CB LIBRAIRIE DES QUAIS 0212", -2450, "E2E-C2"),
        _ligne(4, date(2026, 12, 3), "VIR SALAIRE EXEMPLE DECEMBRE", 210000, "E2E-C3")])
    carte = csv_carte("1111", DEBUT, FIN, [
        _ligne(2, date(2026, 12, 1), "CB CAFE DES AMIS 0112", -380, "E2E-K1", REGLEMENT),
        _ligne(3, date(2026, 12, 2), "CB LIBRAIRIE DES QUAIS 0212", -1290, "E2E-K2", REGLEMENT)])
    chemins = []
    for nom, contenu in (compte, carte):
        (dossier / nom).write_bytes(contenu)
        chemins.append(dossier / nom)
    return chemins


def _attendre(condition, delai=20):
    limite = time.monotonic() + delai
    while True:
        resultat = condition()
        if resultat:
            return resultat
        assert time.monotonic() < limite, "délai dépassé"
        time.sleep(0.1)


def test_parcours_complet(navigateur, appli, tmp_path):
    captures = Path(os.environ.get("PECULE_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    foyer = FoyerFictif()
    classeur = tmp_path / "faux-classeur.xlsm"
    fabriquer(classeur, foyer, valeurs_calculees=valeurs_de_la_demo(foyer, 2026))
    releves = _releves(tmp_path)

    page = navigateur.new_page(viewport=PC)
    dater(page)
    page.set_default_timeout(20000)
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
    page.on("dialog", lambda d: d.accept())   # les confirmations (reclasser, restaurer)

    def api(chemin):
        return page.evaluate("async (c) => { const r = await fetch(c); return r.json(); }", chemin)

    def total(requete=""):
        return api(f"/api/operations?par_page=1{requete}")["total"]

    n = 0

    def capturer(nom):
        nonlocal n
        n += 1
        page.screenshot(path=captures / f"{n:02d}-{nom}-pc.png", full_page=True)
        page.set_viewport_size(TELEPHONE)
        page.wait_for_timeout(150)
        page.screenshot(path=captures / f"{n:02d}-{nom}-telephone.png", full_page=True)
        largeur = page.evaluate("document.documentElement.scrollWidth")
        assert largeur <= TELEPHONE["width"], f"{nom} : la page déborde sur téléphone ({largeur} px)"
        page.set_viewport_size(PC)

    # 1. Premier lancement : la personne de ce PC, puis la seconde dans Réglages → Personnes
    page.goto(appli)
    page.wait_for_selector("#premiere")
    capturer("bienvenue")
    page.fill("#premiere [name=nom]", "Personne A")
    page.fill("#premiere [name=login]", "a@exemple.fr")
    page.click("#premiere [type=submit]")
    page.wait_for_selector("body:not(.installation) #badge-journal", state="attached")   # caché : journal vide
    page.goto(f"{appli}/#/reglages?section=personnes")
    page.click("#ajouter")
    page.fill("#personnes form:last-child [name=nom]", "Personne B")
    page.fill("#personnes form:last-child [name=logins]", "b@exemple.fr")
    page.click("#personnes form:last-child [type=submit]")
    _attendre(lambda: len(api("/api/personnes")) == 2)
    assert sorted(p["nom"] for p in api("/api/personnes")) == ["Personne A", "Personne B"]
    capturer("personnes")

    # 2. Reprise du faux classeur, puis comparaison : tout est identique
    page.goto(f"{appli}/#/reglages?section=reprise")
    page.set_input_files(".sv-fichier input", str(classeur))
    page.wait_for_selector(".rp-apercu [data-oui]")
    capturer("reprise-apercu")
    page.click(".rp-apercu [data-oui]")
    page.wait_for_selector(".rp-rapport")
    assert total() == len(foyer.operations)
    page.click("#rp-comparer")
    page.wait_for_selector(".cp-table")
    assert page.locator(".cp-different").count() == 0
    assert page.locator(".cp-egal").count() >= 30
    capturer("comparaison")

    # 3. Import d'un relevé du compte et d'un de la carte : le journal avance au 3 décembre
    page.goto(f"{appli}/#/importer")
    page.wait_for_selector("#im-depot")
    assert "30/11/2026" in page.text_content("#badge-journal")
    page.set_input_files("#im-depot input", [str(r) for r in releves])
    page.wait_for_selector(".im-carte")
    capturer("import-apercu")
    page.click("[data-importer]")
    page.wait_for_selector(".im-rapport")
    _attendre(lambda: "03/12/2026" in page.text_content("#badge-journal"))
    assert total() == len(foyer.operations) + 5
    capturer("import-rapport")

    # 4. Le journal montre les nouvelles lignes ; on en pointe deux
    page.goto(f"{appli}/#/journal")
    page.wait_for_selector("#j-table tbody tr[data-id]")
    page.select_option("#j-filtres [name=annee]", "2026")
    _attendre(lambda: "SALAIRE EXEMPLE DECEMBRE" in page.inner_text("#j-table tbody tr[data-id] >> nth=0"))
    a_pointer = total("&pointee=false")
    page.locator("[data-choisir]").nth(0).check()
    page.locator("[data-choisir]").nth(1).check()
    page.click("[data-pointer-selection=true]")
    page.wait_for_selector("#j-selection", state="hidden")
    _attendre(lambda: total("&pointee=false") == a_pointer - 2)
    restent, du_mois = total("&pointee=false"), total("&pointee=false&mois=11&annee=2026")
    page.select_option("#j-filtres [name=mois]", "11")
    page.wait_for_selector(f"#j-tout-pointer >> text=Tout pointer ({du_mois})")
    page.once("dialog", lambda d: d.accept())
    page.click("#j-tout-pointer")                       # seulement ce que le filtre montre
    page.wait_for_selector("#j-tout-pointer", state="hidden")
    _attendre(lambda: total("&pointee=false") == restent - du_mois)
    page.select_option("#j-filtres [name=mois]", "")
    capturer("journal")

    # 5. Reclasser un libellé, avec l'aperçu de ce qui sera touché
    page.goto(f"{appli}/#/reglages?section=classement")
    page.wait_for_selector(".cl-liste")   # la section est prête
    page.click("[data-vue=reclasser]")
    page.fill("#reclasser [name=texte]", "librairie des quais")
    _attendre(lambda: "2 lignes" in page.inner_text("#reclasser .cl-apercu"))
    page.fill("#reclasser [name=nouvelle_categorie]", "Shopping")
    page.fill("#reclasser [name=nouvelle_sous_categorie]", "Livres")
    capturer("reclasser")
    page.click("#reclasser [type=submit]")
    _attendre(lambda: total("&categorie=Shopping&sous_categorie=Livres&texte=librairie%20des%20quais") == 2)

    # 6. Sauvegarder, changer quelque chose, restaurer : les données d'avant reviennent
    page.goto(f"{appli}/#/reglages?section=sauvegardes")
    page.click("#sv-maintenant")
    page.locator(".sv-ligne", has_text="À la demande").wait_for()
    capturer("sauvegardes")
    page.goto(f"{appli}/#/journal")
    page.click("#j-ajouter")
    page.fill("#j-saisie [name=libelle]", "ESPECES MARCHE DU SAMEDI")
    page.fill("#j-saisie [name=montant]", "12,50")
    page.click("#j-saisie [type=submit]")
    page.wait_for_selector("#j-saisie", state="hidden")
    assert total() == len(foyer.operations) + 6
    page.goto(f"{appli}/#/reglages?section=sauvegardes")
    page.locator(".sv-ligne", has_text="À la demande").first.locator("button[data-nom]").click()
    page.wait_for_selector(".sv-confirmation [data-oui]")
    with page.expect_event("load"):
        page.click(".sv-confirmation [data-oui]")
    page.wait_for_selector(".sv-ligne")
    assert total() == len(foyer.operations) + 5
    assert total("&texte=MARCHE DU SAMEDI") == 0
    assert total("&pointee=false") == restent - du_mois
    assert total("&categorie=Shopping&sous_categorie=Livres&texte=librairie%20des%20quais") == 2
    assert len(api("/api/personnes")) == 2
    capturer("apres-restauration")

    # 7. Les pages du lot 2 sur le classeur repris : chacune s'affiche, sans erreur ni débordement
    for chemin, pret in (("tableau-de-bord", ".tb-tuiles .tb-tuile"), ("prevision", "#pv-table"),
                         ("charges", "#rc-table tbody tr[data-id]"), ("revenus", "#rc-table tbody tr[data-id]"),
                         ("echelonnes", ".ec-plan")):
        page.goto(f"{appli}/#/{chemin}")
        page.wait_for_selector(pret)
        capturer(chemin)
    page.goto(f"{appli}/#/tableau-de-bord")
    page.wait_for_selector("#tb-projection")
    assert "Projection du mois" in page.inner_text("#tb-projection")
    assert len(api("/api/charges")) == len(foyer.charges) and len(api("/api/revenus")) == len(foyer.revenus)

    # 7 bis. Les pages du lot 3 (Comprendre) sur le classeur repris
    for chemin, pret in (("analyse", "#an-table tbody tr"), ("tendances", "#td-pareto-table tbody tr"),
                         ("explorateur", "#ex-total[data-valeur]"), ("budget", "#bu-table tbody tr"),
                         ("graphiques", "#gr-cascade canvas")):
        page.goto(f"{appli}/#/{chemin}")
        page.wait_for_selector(pret)
        capturer(chemin)

    # 7 ter. Les pages du lot 4 sur le classeur repris : les cartes, PayPal, la surveillance, le livret repris
    for chemin, pret in (("cartes-paypal", "#ca-synthese tbody tr"), ("cartes-paypal?vue=paypal", "#pp-table tbody tr"),
                         ("surveillance", "#sv-non-ventiles"), ("epargne", "#ep-table tbody tr")):
        page.goto(f"{appli}/#/{chemin}")
        page.wait_for_selector(pret)
        capturer(chemin.replace("?vue=", "-"))
        if chemin == "surveillance":   # à la date du dernier relevé importé (le 3 décembre)
            assert "au 03/12/2026, date de la dernière opération du journal" in page.inner_text("#sv-au")
    assert page.locator("#ep-table tbody tr").count() == len(foyer.livrets)

    # 7 quater. La maison (lot 5) sur le classeur repris : une facture projetée, les trois onglets de la fiscalité
    for chemin, pret in (("eau", "#ma-factures tbody tr.ma-projetee"), ("electricite", "#ma-factures tbody tr.ma-projetee"),
                         ("fiscalite", "#tf-annees tbody tr"), ("fiscalite?onglet=locale", "#fl-logement tbody tr"),
                         ("fiscalite?onglet=impot", "#ir-historique tbody tr")):
        page.goto(f"{appli}/#/{chemin}")
        page.wait_for_selector(pret)
        capturer(chemin.replace("?onglet=", "-"))
    assert page.locator("#ir-historique tbody tr").count() == len(foyer.maison["impot"])
    assert "Tous les contrôles sont OK" in page.inner_text("#ir-bandeau")

    # 7 quinquies. Voir clair (lot 6) : le reste à vivre, le calendrier, le patrimoine, le bilan du mois
    for chemin, pret in (("tableau-de-bord", "#tb-reste"), ("charges", "#rc-calendrier .rc-cal-grille"),
                         ("patrimoine", "#ep-patrimoine #pa-tuiles"), ("bilan", "#bi-tuiles")):
        page.goto(f"{appli}/#/{chemin}")
        page.wait_for_selector(pret)
        capturer(f"voir-clair-{chemin}")
    assert "Reste à vivre ce mois-ci" in page.evaluate("fetch('/api/tableau-de-bord?annee=2026').then((r) => r.json())"
                                                       ".then((d) => d.projection ? 'Reste à vivre ce mois-ci' : '')")

    # 7 sexies. À ma façon (lot 7) : une carte de Graphiques sur le Tableau de bord, la palette « Forêt »
    page.goto(f"{appli}/#/tableau-de-bord")
    page.wait_for_selector("#tb-modifier")
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.click("#tb-catalogue [data-ajouter='rythme']")
    page.wait_for_selector("#tb-cartes [data-carte='rythme'] .carte-origine")
    page.click("#tb-terminer")
    page.goto(f"{appli}/#/reglages?section=affichage")
    page.click("#st-palettes [data-valeur='foret']")
    _attendre(lambda: page.evaluate("document.documentElement.dataset.palette") == "foret")
    page.click("#st-palettes [data-valeur='pecule']")

    # 8. L'Aide : les gestes de tous les lots, et le menu avec les noms qui ont changé
    page.goto(f"{appli}/#/aide")
    page.wait_for_selector(".aide-guide details")
    assert "les gestes, pas à pas" in page.inner_text(".head-sub")
    assert page.locator(".aide-guide details").count() >= 28
    titres = [t.strip() for t in page.locator(".aide-guide summary").all_inner_texts()]
    for titre in ("Le tableau de bord", "La prévision", "Les charges", "Les revenus", "Les paiements en plusieurs fois",
                  "L'analyse", "Les tendances", "L'explorateur", "Le budget", "Les graphiques",
                  "Les cartes à débit différé", "Le relevé PayPal", "Ce qui est à vérifier", "L'épargne", "Le menu",
                  "Eau et électricité", "La taxe foncière et la fiscalité locale", "L'impôt sur le revenu",
                  "Le reste à vivre du mois", "Le calendrier des prélèvements", "Le patrimoine",
                  "Le bilan du mois et l'analyse de Claude", "Composer ton Tableau de bord",
                  "Lire une facture ou un avis en PDF", "Poser tes questions à Claude",
                  "Les tuiles Courbe et Chiffre", "Changer l'apparence"):
        assert titre in titres, titre
    assert titres.index("L'impôt sur le revenu") < titres.index("Poser tes questions à Claude")
    assert titres.index("Le bilan du mois et l'analyse de Claude") < titres.index("Poser tes questions à Claude")
    def texte(titre):
        fiche = page.locator(".aide-guide details").filter(has=page.locator("summary", has_text=titre))
        return fiche.evaluate("(d) => d.textContent")
    assert "dernière opération du journal" in texte("Ce qui est à vérifier")
    menu = page.evaluate("async () => (await (await fetch('/api/navigation')).json())")
    assert all(g["groupe"] in texte("Le menu") for g in menu) and all(p["avant"] in texte("Le menu") for g in menu for p in g["pages"])
    assert "Hypothèses" in texte("L'épargne") and "reporté" in texte("L'épargne")
    claude = page.locator(".aide-guide details", has_text="Poser tes questions à Claude")
    assert "part dans la conversation" in claude.evaluate("(d) => d.textContent")
    assert "sauf écrire l'analyse du bilan du mois" in claude.evaluate("(d) => d.textContent")
    assert "Bilan du mois" in texte("Le bilan du mois et l'analyse de Claude")
    assert all(m in " ".join(texte("Le bilan du mois et l'analyse de Claude").split())
               for m in ("Faire l'analyse maintenant", "Dès qu'un mois complet est importé", "Chaque mois"))
    messagerie = " ".join(texte("Poser tes questions à Claude").split())
    assert all(m in messagerie for m in ("Demander à Claude", "clé d'API", "console.anthropic.com", "Opus", "Haiku",
                                         "Nouvelle conversation", "hors de la base",
                                         "abonnement Claude", "Afficher le raccourci Claude Desktop"))
    assert "solde à garder" in texte("Le reste à vivre du mois")
    assert titres.index("Le tableau de bord") < titres.index("Composer ton Tableau de bord")
    composer = texte("Composer ton Tableau de bord")
    assert all(m in composer for m in ("Modifier la vue", "Ajouter une tuile", "roue crantée", "largeur", "hauteur",
                                       "glisse", "au dixième", "taille"))
    assert "Impôts et taxes" in texte("Importer les relevés")
    assert titres.index("Composer ton Tableau de bord") < titres.index("Les tuiles Courbe et Chiffre")
    libres = texte("Les tuiles Courbe et Chiffre")
    assert all(m in libres for m in ("Libellé contenant", "sous-catégorie", "livret", "un an plus tôt", "introuvable"))
    apparence = texte("Changer l'apparence")
    assert all(m in apparence for m in ("Personnalisé", "Sable", "Ardoise", "palette", "contraste"))
    assert "index" in texte("Eau et électricité") and "exceptionnelle" in texte("Eau et électricité")
    assert "levées" in texte("La taxe foncière et la fiscalité locale")
    pdf = texte("Lire une facture ou un avis en PDF")
    assert "Lire un PDF" in pdf and "jamais" in pdf and "exemple" in pdf
    assert titres.index("L'impôt sur le revenu") < titres.index("Lire une facture ou un avis en PDF")
    assert "un euro" in texte("L'impôt sur le revenu")
    bascule = page.locator(".aide details", has_text="Quand quitter le classeur")
    assert "cinq lots" in bascule.evaluate("(d) => d.textContent")
    page.locator(".aide-guide details").nth(3).locator("summary").click()   # Importer les relevés
    capturer("aide")

    assert erreurs == []


def test_recherche_trouve_une_charge(navigateur, demo):
    page = navigateur.new_page(viewport=PC)
    dater(page)
    page.set_default_timeout(20000)
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{demo}/#/journal")
    page.wait_for_selector("#j-table")
    page.keyboard.press("Control+k")
    page.fill("#palette-input", "chaudi")
    choix = page.locator("#palette-list li[data-i]", has_text="Entretien chaudière")
    _attendre(lambda: choix.count() == 1)
    assert "Charges" in page.locator("#palette-list .palette-titre").all_text_contents()
    choix.click()
    page.wait_for_selector("#rc-table tbody tr[data-id]")
    assert page.evaluate("location.hash").startswith("#/charges?texte=")
    assert page.input_value("#rc-filtres [name=texte]") == "Entretien chaudière"
    _attendre(lambda: page.locator("#rc-table tbody tr[data-id]").count() == 1)
    assert erreurs == []
    page.close()
