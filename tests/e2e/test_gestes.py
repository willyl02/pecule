"""Masquer les montants, raccourcis clavier, barre du bas au téléphone, recherche dans l'aide, temps de travail, et le
classement d'une opération à la fois."""
import re

import pytest

from outils import PC, TELEPHONE, attendre

from pecule import config, db

MONTANT = re.compile(r"\d\s?€")


def _a_classer(n=3, libelle="CB FABRIQUE EXEMPLE 12{i:02d}"):
    """Ajoute des opérations à classer à la base de la démo."""
    conn = db.connecter(config.chemin_base())
    compte = conn.execute("SELECT compte FROM operations LIMIT 1").fetchone()[0]
    conn.execute("UPDATE operations SET categorie = 'Divers' WHERE categorie = 'À classer'")
    conn.executemany("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte)"
                     " VALUES (?, 'Dépense', 'À classer', 'À classer', ?, ?, ?)",
                     [(f"2026-11-{20 + i}", libelle.format(i=i), 1000 + i, compte) for i in range(1, n + 1)])
    conn.close()


def test_masquer_les_montants(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".tb-tuiles .montant")
    assert MONTANT.search(page.inner_text("#page"))
    page.keyboard.press("m")
    page.wait_for_selector(".bar [data-oeil][aria-pressed=true]")
    page.wait_for_selector(".tb-tuiles .montant:has-text('•••')")
    page.wait_for_timeout(600)
    assert not MONTANT.search(page.inner_text("#page"))
    for adresse, attendu in (("journal", ".journal tr[data-id]"), ("bilan", "#page .card"), ("credits", "#page .card"),
                             ("prevision", "#page .card")):
        page.goto(f"{page.url.split('#')[0]}#/{adresse}")
        page.wait_for_selector(attendu)
        page.wait_for_timeout(500)
        trouve = MONTANT.search(page.inner_text("#page"))
        assert not trouve, f"{adresse} : {page.inner_text('#page')[max(0, trouve.start() - 60):trouve.end() + 10]}"
    capturer("montants-masques")
    page.reload()                                                   # le choix reste sur l'appareil
    page.wait_for_selector("#page .card")
    assert page.evaluate("document.documentElement.dataset.discret") == "oui"
    page.click(".bar [data-oeil]")
    attendre(lambda: MONTANT.search(page.inner_text("#page")))
    assert erreurs == []


def test_les_raccourcis(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".tb-tuiles")
    page.keyboard.press("?")
    page.wait_for_selector("#raccourcis[open]")
    assert "Aller à une page" in page.inner_text("#raccourcis")
    page.keyboard.press("Escape")
    page.wait_for_selector("#raccourcis", state="detached")
    page.keyboard.press("g")
    page.keyboard.press("j")
    page.wait_for_selector(".journal tr[data-id]")
    page.keyboard.press("n")
    page.wait_for_selector("#page form [name=libelle]")
    page.fill("#page form [name=libelle]", "gtm")                   # dans un champ, les raccourcis se taisent
    assert "#/journal" in page.url and not page.query_selector("html[data-discret]")
    page.locator("h1").first.click()
    page.keyboard.press("/")
    page.wait_for_selector("#palette:not([hidden])")
    page.fill("#palette-input", "sauvegarde")
    page.wait_for_selector("#palette-list li:has-text('sauvegarde')")
    page.keyboard.press("Escape")
    assert erreurs == []


def test_la_recherche_dans_l_aide(ouvrir):
    page, erreurs, _ = ouvrir("aide", "#aide-chercher")
    total = page.locator("details.card").count()
    page.fill("#aide-chercher", "livret")
    visibles = page.locator("details.card:visible").count()
    assert 0 < visibles < total and "sujet" in page.inner_text("#aide-compte")
    page.fill("#aide-chercher", "zzzz")
    assert page.locator("details.card:visible").count() == 0
    page.fill("#aide-chercher", "")
    assert page.locator("details.card:visible").count() == total
    titre = page.locator("details.card summary b").nth(5).text_content()
    page.evaluate("(t) => { location.hash = '#/aide?' + new URLSearchParams({ sujet: t }); }", titre)
    page.wait_for_function("(t) => [...document.querySelectorAll('details.card[open] summary b')].some((b) => b.textContent === t)", arg=titre)
    assert erreurs == []


def test_la_barre_du_bas(ouvrir):
    _ = ouvrir("tableau-de-bord", ".tb-tuiles")
    page, erreurs, _ = _
    assert not page.is_visible("#barre-bas")
    page.set_viewport_size(TELEPHONE)
    assert page.locator("#barre-bas span").all_inner_texts() == ["Accueil", "Journal", "À classer", "Comptes", "Menu"]
    page.click("#barre-bas a:has-text('Journal')")
    page.wait_for_selector(".journal tr[data-id]")
    assert page.get_attribute("#barre-bas a:has-text('Journal')", "aria-current") == "page"
    page.click("#barre-bas [data-menu]")
    page.wait_for_selector("#rail.open")
    page.set_viewport_size(PC)
    assert erreurs == []


def test_une_depense_en_temps_de_travail(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-travail")
    page.fill("#st-travail [name=salaire]", "1516,67")
    page.fill("#st-travail [name=heures]", "35")
    page.click("#st-travail button")                                # 10 € de l'heure
    page.wait_for_selector(".toast:has-text('Enregistré')")
    _a_classer(1)
    page.goto(f"{page.url.split('#')[0]}#/journal?texte=FABRIQUE")
    page.click(".journal tr[data-id] .j-act button")
    page.wait_for_selector(".j-histoire:has-text('de ton travail')")
    assert "1 h 00" not in page.inner_text(".j-histoire") and "1 h" in page.inner_text(".j-histoire")
    assert erreurs == []


@pytest.mark.parametrize("au_clavier", [True, False])
def test_classer_une_operation_a_la_fois(ouvrir, au_clavier):
    _a_classer(3)
    page, erreurs, capturer = ouvrir("classer", "#cs-fiche")
    assert "3 opérations à classer" in page.inner_text(".head-sub")
    assert page.inner_text("#nav a:has-text('À classer') .pastille-n") == "3"
    assert page.locator(".cs-proposition").count() == 3
    if not au_clavier:
        capturer("a-classer")
        page.check("#cs-retenir")
        page.click(".cs-proposition >> nth=0")
        page.wait_for_selector(".cs-fin")                           # la règle a rangé les deux autres
        assert "avec 2 autres" in page.inner_text(".cs-annuler")
        page.click(".cs-annuler")
        page.wait_for_selector("#cs-fiche")
        assert "3 opérations à classer" in page.inner_text(".head-sub")
    else:
        page.keyboard.press("1")
        page.wait_for_selector(".head-sub:has-text('2 opérations à classer')")
        page.wait_for_selector("#nav a .pastille-n:has-text('2')")
        avant = page.inner_text("#cs-fiche")
        page.keyboard.press("s")
        attendre(lambda: page.inner_text("#cs-fiche") != avant)
        page.select_option("#cs-autre [name=categorie]", index=1)
        page.click("#cs-autre button")
        page.wait_for_selector(".head-sub:has-text('1 opération à classer')")
        page.wait_for_selector(".cs-fin:has-text('Les revoir'), .cs-fin, #cs-fiche")
        page.locator("h1").click()
        page.keyboard.press("z")
        page.wait_for_selector(".head-sub:has-text('2 opérations à classer')")
    assert erreurs == []
