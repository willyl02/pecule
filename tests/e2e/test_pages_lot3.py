"""Budgets du mois, cagnotte des dépenses prévues et « Que faire de cette prime ? », sur la démo."""
from outils import attendre

PRIMES = """async () => {
  const h = {'X-Pecule': '1', 'Content-Type': 'application/json'};
  const put = (url, corps) => fetch(url, { method: 'PUT', headers: h, body: JSON.stringify(corps) });
  await put('/api/revenus/1', { variable: true });
  const m = Array(12).fill(null); m[4] = 350000; m[10] = 420000;
  return (await put('/api/revenus/1/mois', { annee: 2026, montants: m })).status;
}"""


def test_budgets_du_mois(ouvrir):
    page, erreurs, capturer = ouvrir("budget", "[data-carte='budgets-mois'] .bd-ligne")
    carte = page.locator("section[data-carte='budgets-mois']")
    assert "rien n'est encore compté pour décembre 2026" in carte.inner_text()   # le journal de la démo s'arrête en novembre
    carte.locator("[data-nav='-1']").click()
    page.wait_for_function("document.querySelector(\"[data-carte='budgets-mois'] .tb-nav-libelle\").textContent === 'novembre 2026'")
    assert "Dépassé" in carte.inner_text() and "Tenu" in carte.inner_text()
    carte.locator("[data-nav='0']").click()
    page.wait_for_function("document.querySelector(\"[data-carte='budgets-mois'] .tb-nav-libelle\").textContent === 'décembre 2026'")
    ligne = carte.locator(".bd-ligne[data-categorie='Courses']")
    ligne.locator("[data-budget]").click()
    ligne.locator("input").fill("700")
    ligne.locator("input").press("Enter")
    attendre(lambda: "700,00" in ligne.inner_text().replace("\xa0", " "))
    capturer("budgets_du_mois")
    assert erreurs == []


def test_cagnotte_et_prime(ouvrir):
    page, erreurs, capturer = ouvrir("charges", "[data-carte='cagnotte'] [data-idee]")
    assert page.evaluate(PRIMES) == 200
    page.reload()
    carte = page.locator("section[data-carte='cagnotte']")
    def remplir(montant, mois, annee):
        page.locator("#cg-form [name=montant]").fill(montant)
        page.locator("#cg-form [name=mois]").select_option(mois)
        page.locator("#cg-form [name=annee]").select_option(annee)
        page.locator("#cg-form [type=submit]").click()
        page.locator("#cg-form").wait_for(state="detached")
    carte.locator("[data-idee='Vacances']").click()
    assert page.locator("#cg-form [name=libelle]").input_value() == "Vacances"
    remplir("240", "3", "2027")
    carte.locator(".cg-reponse .cg-grand", has_text="60 € par mois jusqu'en mars 2027, puis plus rien").wait_for()
    carte.locator("[data-ajouter-depense]").click()
    page.locator("#cg-form [name=libelle]").fill("Révision Exemple")
    remplir("300", "12", "")
    revision = carte.locator("[data-depense]", has_text="Révision Exemple")
    assert "décembre 2026, chaque année" in revision.inner_text()
    capturer("cagnotte-mois")
    page.once("dialog", lambda b: b.accept())
    revision.locator("[data-payer]").click()
    attendre(lambda: "décembre 2027" in revision.inner_text())
    revision.locator("[data-modifier]").click()
    remplir("350", "11", "2027")
    attendre(lambda: "350,00" in revision.inner_text() and "novembre 2027" in revision.inner_text())
    page.once("dialog", lambda b: b.accept())
    revision.locator("[data-retirer]").click()
    attendre(lambda: carte.locator("[data-depense]").count() == 1)
    carte.locator("[data-mode=primes]").click()
    carte.locator(".cg-primes").wait_for()
    assert "D'ici la prime de mai 2027" in carte.inner_text()
    carte.locator("[data-regler]").click()
    page.locator("#cg-form [name=montant]").fill("500")
    page.locator("#cg-form [type=submit]").click()
    attendre(lambda: "la cagnotte suffit" in carte.inner_text())
    page.mouse.move(0, 0)                                                        # referme la bulle du graphique voisin
    capturer("cagnotte")
    carte.locator("a", has_text="Qu'en faire").last.click()
    prime = page.locator("section[data-carte='prime']")
    prime.locator(".pr-conseil").wait_for()
    assert prime.locator("[data-prime='2027-11']").get_attribute("aria-pressed") == "true"
    # une prime à venir : les crédits à leur solde de ce mois-là, à côté de celui d'aujourd'hui
    assert "solde prévu fin novembre 2027" in prime.locator("[data-solde-prevu]").inner_text()
    assert "restera" in prime.locator(".pr-options").inner_text() and "aujourd'hui)" in prime.locator(".pr-options").inner_text()
    capturer("prime-a-venir")
    page.wait_for_timeout(800)                                                   # la capture redessine la page : après la saisie, elle l'effacerait
    prime = page.locator("section[data-carte='prime']")
    prime.locator("[name=montant]").fill("1500")
    prime.locator("[data-prime='']").click()
    attendre(lambda: "1 500,00 €" in prime.locator(".pr-conseil h3").inner_text().replace("\xa0", " "))
    assert ", en" not in prime.locator(".pr-conseil h3").inner_text() and "Vaut le coup" in prime.inner_text()
    assert prime.locator("[data-solde-prevu]").count() == 0
    capturer("prime")
    assert erreurs == []


def test_qui_achete_quoi(ouvrir):
    page, erreurs, capturer = ouvrir("budget", "section[data-carte='qui-achete'] .qa-table")
    carte = page.locator("section[data-carte='qui-achete']")
    assert "novembre 2026" in carte.inner_text()                                 # le dernier mois du journal
    valeurs = lambda: [t.inner_text() for t in carte.locator(".tb-valeur").all()]
    avant = valeurs()
    carte.locator(".qa-qui summary").click()
    choix = carte.locator(".qa-qui li", has_text="Carte 2222").locator("select")
    choix.select_option(label="Commun")
    attendre(lambda: valeurs()[1].startswith("0,00"))
    carte.locator(".qa-qui li", has_text="Carte 2222").locator("select").select_option(label="Personne B")
    attendre(lambda: valeurs() == avant)
    carte.locator("[data-periode='annee']").click()
    attendre(lambda: carte.locator(".tb-nav-libelle").inner_text() == "2026")
    carte.locator("[data-periode='mois']").click()
    attendre(lambda: "novembre 2026" in carte.inner_text())
    capturer("qui_achete")
    carte.locator(".qa-table a", has_text="Sorties").first.click()
    page.wait_for_selector("#j-table tbody tr")
    assert page.locator("#j-filtres [name=categorie]").input_value() == "Sorties"
    assert erreurs == []


def test_rappel_et_resume_d_import(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-rappel .tb-alerte-decouvert")
    assert "Les relevés s'arrêtent au 30/11/2026" in page.locator("#tb-rappel").inner_text()
    assert "en-retard" in page.get_attribute("#badge-journal", "class")
    page.locator("#tb-rappel button").click()
    attendre(lambda: page.locator("#tb-rappel").inner_text() == "")
    page.reload()
    page.wait_for_selector("[data-carte='indicateurs']")
    page.wait_for_timeout(500)
    assert page.locator("#tb-rappel").inner_text() == ""                         # plus tard : trois jours de calme
    page.click("#badge-journal")
    page.wait_for_selector("#ri-resume")
    assert "Attendus, pas encore vus" in page.inner_text("#ri-resume")
    assert page.locator("#ri-resume .tb-valeur").first.inner_text() == "38"
    page.locator("#im-rappel select").select_option("0")
    attendre(lambda: "en-retard" not in page.get_attribute("#badge-journal", "class"))
    capturer("resume_import")
    assert erreurs == []
