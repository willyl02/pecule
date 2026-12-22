"""Budgets du mois, cagnotte des charges annuelles et « Que faire de cette prime ? », sur la démo."""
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
    page, erreurs, capturer = ouvrir("charges", "[data-carte='cagnotte'] .cg-mois")
    assert page.evaluate(PRIMES) == 200
    page.reload()
    carte = page.locator("section[data-carte='cagnotte']")
    carte.locator(".cg-primes").wait_for()
    assert "D'ici la prime de mai 2027" in carte.inner_text()
    carte.locator("[data-regler]").click()
    page.locator("#cg-form [name=montant]").fill("500")
    page.locator("#cg-form [type=submit]").click()
    attendre(lambda: "la cagnotte suffit" in carte.inner_text())
    capturer("cagnotte")
    carte.locator("a", has_text="Qu'en faire").last.click()
    prime = page.locator("section[data-carte='prime']")
    prime.locator(".pr-conseil").wait_for()
    assert prime.locator("[data-prime='2027-11']").get_attribute("aria-pressed") == "true"
    prime.locator("[name=montant]").fill("1500")
    prime.locator("[data-prime='']").click()
    attendre(lambda: "1 500,00 €" in prime.locator(".pr-conseil h3").inner_text().replace("\xa0", " "))
    assert ", en" not in prime.locator(".pr-conseil h3").inner_text() and "Vaut le coup" in prime.inner_text()
    capturer("prime")
    assert erreurs == []
