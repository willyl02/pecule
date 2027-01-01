"""0.9.1 : la hauteur d'une tuile au dixième (roue crantée, comme Foulée) et la barre d'imports du Tableau de bord.
Les PDF sont inventés (tests/pdf/fabrique.py) et écrits dans tmp_path."""
import json

from outils import attendre

from tests.pdf import fabrique as F


def _vue_api(page):
    return page.evaluate("async () => (await (await fetch('/api/tableau-de-bord/cartes')).json()).vue.tuiles")


def _definir(page, valeur):
    page.evaluate("""(v) => import('/static/js/api.js').then((m) => m.post('/api/preferences', {cle: 'tableau_de_bord', valeur: v}))""",
                  json.dumps(valeur))


def _pdf(tmp_path, nom, lignes):
    chemin = tmp_path / nom
    chemin.write_bytes(F.pdf(lignes))
    return str(chemin)


def test_taille_dans_la_roue_crantee(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir(page, {"version": 2, "tuiles": [{"type": "douze-mois", "w": 12, "h": 0}]})
    page.reload()
    page.wait_for_selector("#tb-cartes > [data-carte='douze-mois'] #tb-mois")
    page.click("#tb-modifier")
    page.click("#tb-cartes > [data-carte='douze-mois'] [data-outil='regler']")
    page.wait_for_selector("#tb-reglage[open]")
    reglage = "#tb-reglage .tb-taille"
    assert page.input_value(f"{reglage} select[name=w]") == "12"
    assert page.is_checked(f"{reglage} input[name=auto]") and page.input_value(f"{reglage} input[name=h]") == ""
    assert page.eval_on_selector_all(f"{reglage} select[name=w] option", "l => l.map((o) => o.textContent)") == [
        "25 %", "33 %", "50 %", "66 %", "75 %", "100 %"]
    # « + » depuis Auto part de 3 rangées ; on tape ensuite une hauteur au dixième
    page.click(f"{reglage} [data-pas='1']")
    assert page.input_value(f"{reglage} input[name=h]") == "3.1" and not page.is_checked(f"{reglage} input[name=auto]")
    page.fill(f"{reglage} input[name=h]", "2.4")
    page.select_option(f"{reglage} select[name=w]", "6")
    page.click("#tb-reglage button[type=submit]")
    attendre(lambda: _vue_api(page)[0]["h"] == 2.4)
    assert _vue_api(page)[0]["w"] == 6
    page.wait_for_selector("#tb-cartes > [data-carte='douze-mois'] [data-valeur='hauteur']")
    assert page.inner_text("#tb-cartes > [data-carte='douze-mois'] [data-valeur='hauteur']").endswith("2,4")
    mesures = page.evaluate("""() => { const t = document.querySelector('#tb-cartes > .tuile');
        const ecart = parseFloat(getComputedStyle(document.querySelector('#tb-cartes')).rowGap) || 0;
        return {h: t.getBoundingClientRect().height, attendu: 2.4 * 120 + 1.4 * ecart}; }""")
    assert abs(mesures["h"] - mesures["attendu"]) < 1.5
    # une hauteur hors bornes est refusée sans rien enregistrer ; « Auto » remet la hauteur automatique
    page.click("#tb-cartes > [data-carte='douze-mois'] [data-outil='regler']")
    page.wait_for_selector("#tb-reglage[open]")
    assert page.input_value(f"{reglage} input[name=h]") == "2.4"
    page.fill(f"{reglage} input[name=h]", "9")
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-reglage .msg:not([hidden])")
    assert "au dixième" in page.inner_text("#tb-reglage .msg") and _vue_api(page)[0]["h"] == 2.4
    page.check(f"{reglage} input[name=auto]")
    assert page.input_value(f"{reglage} input[name=h]") == ""
    page.click("#tb-reglage button[type=submit]")
    attendre(lambda: _vue_api(page)[0]["h"] == 0)
    assert not erreurs


def test_barre_d_imports(ouvrir, tmp_path):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    barre = ".tb-page > .tb-imports"
    assert page.eval_on_selector_all(f"{barre} [data-import]", "l => l.map((b) => b.textContent.trim())") == [
        "Relevés CSV", "PayPal", "Facture d'eau", "Facture d'électricité", "Impôts et taxes",
        "Bulletins de paie"]
    # tout en haut de la page, avant le titre
    assert page.evaluate("() => document.querySelector('.tb-page').firstElementChild.classList.contains('tb-imports')")
    capturer("tableau-de-bord-imports")
    with page.expect_file_chooser() as choix:
        page.click(f"{barre} [data-import='paypal']")
    assert page.get_attribute("#tb-fichiers", "accept") == ".csv,text/csv"
    with page.expect_file_chooser() as choix:
        page.click(f"{barre} [data-import='impots']")
    assert page.get_attribute("#tb-fichiers", "accept") == ".pdf,application/pdf"
    choix.value.set_files(_pdf(tmp_path, "avis.pdf", F.AVIS_IMPOT))
    page.wait_for_selector("#im-documents .lp-document.lp-pret")
    assert page.evaluate("location.hash") == "#/importer"
    assert "Avis d'impôt 2026 sur les revenus 2025" in page.inner_text("#im-documents")
    assert not erreurs


def test_barre_d_imports_au_telephone(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.set_viewport_size({"width": 375, "height": 800})
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    for boite in [b.bounding_box() for b in page.locator(".tb-imports [data-import]").all()]:
        assert boite["x"] >= 0 and boite["x"] + boite["width"] <= 375
    page.set_input_files("#tb-fichiers", _pdf(tmp_path, "tf.pdf", F.AVIS_TAXE_FONCIERE))
    page.wait_for_selector("#im-documents .lp-document.lp-pret")
    assert not erreurs
