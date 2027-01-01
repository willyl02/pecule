"""Rappels : la cloche, ce qui attend, l'année à venir, les garanties, l'agenda."""
from pathlib import Path

from outils import attendre


def _attente(page):
    return page.locator("#ra-attente .at-ligne").count()


def test_la_page_rappels(ouvrir):
    page, erreurs, capturer = ouvrir("rappels", "#ra-attente .at-ligne")
    assert "à classer" in page.inner_text("#ra-attente") and "Entretien chaudière" in page.inner_text("#ra-dates")
    avant = _attente(page)
    attendre(lambda: page.inner_text(".bar [data-cloche]").strip() == str(avant))
    # Un rappel tous les deux ans, dans trois jours : il arrive dans les dates et dans « À traiter ».
    page.click("#ra-nouveau")
    page.click("#ra-dialogue button:has-text('Contrôle technique')")
    assert page.input_value("#ra-dialogue [name=rythme]") == "24"
    page.fill("#ra-dialogue [name=depart]", "2026-12-18")
    page.fill("#ra-dialogue [name=montant]", "80")
    page.click("#ra-dialogue [type=submit]")
    page.wait_for_selector("#ra-dates .ra-date:has-text('Contrôle technique')")
    assert "80,00" in page.inner_text("#ra-dates .ra-date:has-text('Contrôle technique')")
    assert _attente(page) == avant + 1 and page.inner_text(".bar [data-cloche]").strip() == str(avant + 1)
    capturer("rappels")
    page.click("#ra-attente [data-fait]")
    attendre(lambda: _attente(page) == avant)
    page.click(".toast-action")                                     # Annuler
    attendre(lambda: _attente(page) == avant + 1)
    page.click("#ra-attente .at-ligne:has-text('Contrôle technique') [data-tard]")
    attendre(lambda: _attente(page) == avant)
    page.click(".at-caches")
    attendre(lambda: _attente(page) == avant + 1)
    page.click("#ra-dates [data-modifier]")
    page.click("#ra-dialogue [data-supprimer]")
    attendre(lambda: _attente(page) == avant)
    assert erreurs == []


def test_une_garantie_depuis_le_journal_puis_l_agenda(ouvrir):
    page, erreurs, capturer = ouvrir("journal?type=D%C3%A9pense", ".journal tr[data-id]")
    page.click(".journal tr[data-id] .j-act button")
    page.click(".j-form a:has-text('Garantie')")
    page.wait_for_selector("#ra-dialogue[open]")
    assert page.input_value("#ra-dialogue [name=vendeur]") and page.input_value("#ra-dialogue [name=duree]") == "2"
    page.fill("#ra-dialogue [name=objet]", "Four Exemple")
    page.click("#ra-dialogue [type=submit]")
    page.wait_for_selector("#ra-garanties .ra-garantie:has-text('Four Exemple')")
    assert page.url.endswith("#/rappels")
    capturer("rappels-garantie")
    page.click("#ra-agenda")
    with page.expect_download() as fichier:
        page.click("#ra-dialogue [type=submit]")
    assert fichier.value.suggested_filename == "pecule.ics"
    texte = Path(fichier.value.path()).read_text(encoding="utf-8")
    assert texte.startswith("BEGIN:VCALENDAR") and "Dernière mensualité" in texte and "€" not in texte
    assert erreurs == []


def test_le_raccourci_et_la_tuile(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".tb-tuiles")
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.click("#tb-catalogue [data-ajouter='a-traiter']")
    page.wait_for_selector("section[data-carte='a-traiter'] .at-ligne")
    page.click("#tb-terminer")
    page.keyboard.press("g")
    page.keyboard.press("d")
    page.wait_for_selector("#ra-attente .at-ligne")
    assert page.inner_text("h1") == "Rappels"
    assert erreurs == []


def test_les_liens_vers_les_charges(ouvrir):
    page, erreurs, _ = ouvrir("charges?recurrences=1", "#rc-plan:not([hidden])")
    attendre(lambda: page.locator("#rc-plan .msg").count() == 0)
    page.goto(f"{page.url.split('#')[0]}#/charges?texte=Loyer")
    attendre(lambda: page.locator("#rc-tableau input").first.input_value() == "Loyer")
    assert not erreurs
