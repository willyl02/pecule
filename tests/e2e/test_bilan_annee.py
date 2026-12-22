"""Le bilan de l'année : ouvert depuis le Bilan, imprimable en deux pages A4, sur la démo."""


def test_bilan_de_l_annee(ouvrir):
    page, erreurs, capturer = ouvrir("bilan", "#bi-annee")
    page.click("#bi-annee")
    page.wait_for_selector("#ba-tuiles")
    assert page.inner_text("h1") == "Bilan de l'année 2026"
    assert "De janvier à novembre 2026" in page.inner_text(".ba-phrase")
    assert page.locator("#ba-mois tbody tr").count() == 11
    for id in ("ba-depenses", "ba-revenus", "ba-natures", "ba-grosses", "ba-patrimoine", "ba-credits"):
        assert page.locator(f"#{id} tbody tr").count() >= 1, id
    assert "en 3 fois" in page.inner_text("#ba-grosses")
    capturer("bilan_annee")
    page.evaluate("window.print = () => { window.imprime = true; }")
    page.click("#ba-imprimer")
    assert page.evaluate("window.imprime") is True
    page.emulate_media(media="print", color_scheme="dark")
    assert not page.is_visible("#rail") and not page.is_visible("#ba-imprimer")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
    pdf = page.pdf(prefer_css_page_size=True)
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") <= 2 and pdf.startswith(b"%PDF")
    assert erreurs == []


def test_annee_sans_operation(ouvrir):
    page, erreurs, _ = ouvrir("bilan-annee?annee=2020", ".ba-page")
    assert "Aucune opération en 2020" in page.inner_text(".ba-page")
    assert erreurs == []
