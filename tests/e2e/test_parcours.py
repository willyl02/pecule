"""Le parcours complet du lot 1, dans un vrai navigateur : premier lancement, les deux personnes, reprise d'un faux
classeur et comparaison toute verte, import de relevés de décembre, pointage, reclassement d'un libellé avec aperçu,
sauvegarde puis restauration. Chaque écran est capturé en largeur PC et téléphone (375 px), sans débordement."""
import os
import time
from datetime import date
from pathlib import Path

from pecule.demo.classeur import fabriquer, valeurs_tableau_de_bord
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
    fabriquer(classeur, foyer, valeurs_calculees=valeurs_tableau_de_bord(foyer, 2026))
    releves = _releves(tmp_path)

    page = navigateur.new_page(viewport=PC)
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
    assert total("&pointee=false") == a_pointer - 2
    assert total("&categorie=Shopping&sous_categorie=Livres&texte=librairie%20des%20quais") == 2
    assert len(api("/api/personnes")) == 2
    capturer("apres-restauration")

    # 7. L'Aide : les gestes du lot 1, et ce qui arrive ensuite (lu dans le menu)
    page.goto(f"{appli}/#/aide")
    page.wait_for_selector(".aide-avenir")
    assert page.locator(".aide-guide details").count() >= 10
    assert "Lot 2" in page.inner_text(".aide-avenir") and "Tableau de bord" in page.inner_text(".aide-avenir")
    page.locator(".aide-guide details").nth(3).locator("summary").click()   # Importer les relevés
    capturer("aide")

    assert erreurs == []
