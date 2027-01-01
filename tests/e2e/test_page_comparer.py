"""Comparer deux périodes, et les deux tuiles du mois : dépenses cumulées, frise."""
from outils import attendre, dessine, series


def test_comparer_un_mois(ouvrir):
    page, erreurs, capturer = ouvrir("comparer", ".co-table tbody tr")
    assert "Novembre 2026" in page.inner_text(".tb-tuiles") and "Octobre 2026" in page.inner_text(".tb-tuiles")
    page.click(".co-table [data-plier]")
    page.wait_for_selector(".co-sous:not([hidden])")
    capturer("comparer")
    page.click("[data-par='commerce']")
    page.wait_for_selector(".co-table th:has-text('Commerce')")
    capturer("comparer-commerces")
    assert page.url.endswith("#/comparer?mois=2026-11&par=commerce")
    page.click("#co-choix [data-nav='-1']")
    attendre(lambda: "Octobre 2026" in page.inner_text(".tb-tuile >> nth=0"))
    page.select_option("#co-choix [name=avec]", "moyenne-3")
    attendre(lambda: "Moyenne de 3 mois" in page.inner_text(".tb-tuiles"))
    page.click("#co-choix [data-type='Revenu']")
    attendre(lambda: "reçus" in page.inner_text(".tb-tuiles"))
    adresse = page.url
    page.reload()                                                   # l'adresse garde les choix
    page.wait_for_selector(".co-table tbody tr")
    assert page.url == adresse and page.input_value("#co-choix [name=avec]") == "moyenne-3"
    page.click("#co-choix [data-vue='dates']")
    page.wait_for_selector("#co-choix [name=du]")
    assert page.input_value("#co-choix [name=du]") == "2026-10-01"
    page.click("#co-choix [data-vue='annee']")
    attendre(lambda: "2026" in page.inner_text(".tb-tuile >> nth=0"))
    page.wait_for_selector("#co-choix [name=jusqu_ici]")            # l'année n'est pas finie
    assert erreurs == []


def test_un_montant_mene_a_ses_operations(ouvrir):
    page, erreurs, _ = ouvrir("comparer", ".co-table tbody tr")
    montant = page.inner_text(".co-table tbody tr >> nth=0 >> td.num >> nth=1").strip()
    page.click(".co-table tbody tr >> nth=0 >> td.num >> nth=1 >> a")
    page.wait_for_selector(".journal tr[data-id]")
    assert "du=2026-11-01" in page.url and "au=2026-11-30" in page.url
    euros = int("".join(c for c in montant if c.isdigit()))
    attendre(lambda: str(euros) in "".join(c for c in page.inner_text("#j-resume") if c.isdigit() or c == ","))
    page.click("#j-effacer")
    attendre(lambda: "du=" not in page.url and page.input_value("#j-filtres [name=du]") == "")
    assert erreurs == []


def test_les_tuiles_du_mois(ouvrir):
    page, erreurs, capturer = ouvrir("graphiques", "section[data-carte='frise-mois'] .fr-graphique canvas")
    cumul, frise = "section[data-carte='depenses-cumulees']", "section[data-carte='frise-mois']"
    attendre(lambda: dessine(page, f"{cumul} .tb-graphique") and dessine(page, f"{frise} .fr-graphique"))
    assert [s["type"] for s in series(page, f"{cumul} .tb-graphique")] == ["line"] * 3
    assert "Sur tout le mois" in page.inner_text(f"{cumul} .co-resume")
    page.click(f"{frise} [data-nav='-1']")
    attendre(lambda: "novembre 2026" in page.inner_text(frise))
    page.click(f"{cumul} [data-nav='1']")
    attendre(lambda: "décembre 2026" in page.inner_text(cumul))
    assert "Pas encore d'opération" in page.inner_text(f"{cumul} .co-resume")
    capturer("graphiques-mois")
    assert erreurs == []
