"""Lot 9 « Mes tuiles » dans le navigateur, sur la démo : l'Apparence, puis les tuiles du Tableau de bord."""
from outils import attendre

from pecule import apparence, palettes

JETONS = ["--page", "--surface", "--surface-2", "--ink", "--ink-2", "--muted", "--hair", "--base", "--btn-ink",
          "--btn-text", "--accent", "--accent-ink"]


def _var(page, nom):
    return page.evaluate("(n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", nom)


def _en_ligne(page):
    """Les jetons posés en ligne sur <html> (ceux d'un style autre que Pécule)."""
    return page.evaluate("""() => { const s = document.documentElement.style; const r = {};
        for (let i = 0; i < s.length; i++) r[s[i]] = s.getPropertyValue(s[i]).trim(); return r; }""")


def _base(mode, style):
    return apparence.STYLES[mode][style]["base"]


def _preference(page, cle, valeur):
    page.evaluate("""([c, v]) => import('/static/js/api.js').then((m) => m.post('/api/preferences', {cle: c, valeur: v}))""",
                  [cle, valeur])


def _theme(page, valeur):
    page.click(f".segmented[data-cle='theme'] [data-valeur='{valeur}']")


# --- l'Apparence ------------------------------------------------------------------------------------------------------

def test_choisir_un_style_sombre(ouvrir):
    page, erreurs, capturer = ouvrir("reglages?section=affichage", "#st-style-sombre")
    _theme(page, "sombre")
    page.click("#st-style-sombre [data-style='ardoise']")
    attendre(lambda: _var(page, "--surface") == _base("sombre", "ardoise")["surface"])
    attendus = apparence.jetons(_base("sombre", "ardoise"), True)
    assert _var(page, "--surface-2") == attendus["--surface-2"]
    assert _en_ligne(page) == attendus
    assert page.get_attribute("#st-style-sombre [data-style='ardoise']", "aria-pressed") == "true"
    # au rechargement, le script d'index.html pose les jetons avant le premier dessin (pas d'éclair du style Pécule)
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => { window.__premier =
        getComputedStyle(document.documentElement).getPropertyValue('--surface').trim(); });""")
    page.reload()
    page.wait_for_selector("#st-style-sombre")
    assert page.evaluate("window.__premier") == _base("sombre", "ardoise")["surface"]
    assert _en_ligne(page) == attendus
    capturer("reglages-apparence")
    assert not erreurs


def test_style_suit_le_theme(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    page.click("#st-style-clair [data-style='sable']")
    attendre(lambda: _var(page, "--surface") == _base("clair", "sable")["surface"])
    page.click("#st-style-sombre [data-style='encre']")
    attendre(lambda: page.get_attribute("#st-style-sombre [data-style='encre']", "aria-pressed") == "true")
    assert _en_ligne(page) == apparence.jetons(_base("clair", "sable"), False)
    _theme(page, "sombre")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("sombre", "encre"), True))
    _theme(page, "auto")                                  # thème du système, sombre ici
    page.emulate_media(color_scheme="dark")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("sombre", "encre"), True))
    page.emulate_media(color_scheme="light")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("clair", "sable"), False))
    page.click("#st-style-clair [data-style='pecule']")
    page.click("#st-style-sombre [data-style='pecule']")
    attendre(lambda: _en_ligne(page) == {})
    assert _var(page, "--surface") == _base("clair", "pecule")["surface"]
    attendre(lambda: page.evaluate("localStorage.getItem('pecule-apparence-jetons')") is None)
    assert not erreurs


def test_style_personnalise(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    page.click("#st-style-clair [data-style='perso']")
    editeur = "#st-perso-clair"
    page.wait_for_selector(f"{editeur} input[name=ink]")
    page.fill(f"{editeur} input[name=ink]", "#cccccc")
    attendre(lambda: page.locator(f"{editeur} .st-problemes li").count() > 0)
    assert "Le texte est trop pâle sur les cartes" in page.inner_text(f"{editeur} .st-problemes")
    assert page.is_disabled(f"{editeur} button.st-enregistrer")
    page.fill(f"{editeur} input[name=ink]", "#222222")
    attendre(lambda: page.locator(f"{editeur} .st-problemes li").count() == 0
             and not page.is_disabled(f"{editeur} button.st-enregistrer"))
    page.click(f"{editeur} button.st-enregistrer")
    attendre(lambda: _var(page, "--ink") == "#222222")
    assert page.get_attribute("#st-style-clair [data-style='perso']", "aria-pressed") == "true"
    assert not erreurs


def test_accent_du_lot_7_garde(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    _preference(page, "accent", "rose")
    page.reload()
    page.wait_for_selector("#st-style-clair")
    attendre(lambda: _var(page, "--accent") == palettes.ACCENTS["rose"]["clair"][0])
    assert page.locator("#st-accents").count() == 0          # l'accent n'est plus proposé
    page.click("#st-style-clair [data-style='ciel']")
    attendre(lambda: _var(page, "--accent") == _base("clair", "ciel")["accent"])
    page.click("#st-style-clair [data-style='pecule']")
    attendre(lambda: _var(page, "--accent") == _base("clair", "pecule")["accent"])
    assert not erreurs


def test_apparence_au_telephone(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    page.set_viewport_size({"width": 375, "height": 800})
    page.click("#st-style-sombre [data-style='perso']")
    page.wait_for_selector("#st-perso-sombre input[name=page]")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert page.locator("#st-style-clair [data-style]").count() == 5
    assert page.locator("#st-style-sombre [data-style]").count() == 5
    assert not erreurs
