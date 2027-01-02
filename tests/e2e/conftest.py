"""Rubaro lancé pour de vrai (uvicorn sur un port libre, base vide dans un dossier temporaire) et Chromium.

Sans Chromium, ces tests sont sautés : « uv run playwright install chromium » l'installe.
"""
import os
from pathlib import Path

import pytest
import time_machine

from outils import AUJOURDHUI, PC, TELEPHONE, dater

from pecule import desktop
from pecule.web.app import create_app

CHROMIUM_SYSTEME = Path("/opt/pw-browsers/chromium")   # celui des conteneurs de développement, s'il existe


@pytest.fixture(scope="session")
def navigateur():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        essais = [{}]
        chemin = os.environ.get("PECULE_CHROMIUM") or (str(CHROMIUM_SYSTEME) if CHROMIUM_SYSTEME.exists() else None)
        if chemin:
            essais.append({"executable_path": chemin})
        lance = None
        for options in essais:
            try:
                lance = p.chromium.launch(**options)
                break
            except Exception:  # navigateur absent ou d'une autre version : on essaie le suivant
                continue
        if lance is None:
            pytest.skip("Chromium introuvable : uv run playwright install chromium")
        yield lance
        lance.close()


def _debordants(page):
    """Les éléments les plus extérieurs qui dépassent à droite de l'écran : de quoi corriger sans deviner."""
    return page.evaluate("""() => {
        const bord = document.documentElement.clientWidth;
        const dehors = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > bord + 0.5; };
        const nom = (e) => `${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''}${[...e.classList].map((c) => '.' + c).join('')}`;
        const liste = [...document.querySelectorAll('body *')].filter((e) => dehors(e) && !(e.parentElement && dehors(e.parentElement)));
        return `écran ${bord} px ; ` + liste.slice(0, 6).map((e) => `${nom(e)} (${Math.round(e.getBoundingClientRect().right)} px, ${
          getComputedStyle(e).position}) dans ${nom(e.parentElement)} « ${(e.textContent || '').trim().slice(0, 40)} »`).join(' ; ');
    }""")


@pytest.fixture(autouse=True)
def en_decembre_2026():
    """Le foyer de la démo s'arrête fin novembre 2026 : ces tests vivent toujours deux semaines plus tard, quelle que soit
    la date du PC (le navigateur aussi, voir outils.dater)."""
    with time_machine.travel(AUJOURDHUI, tick=True):
        yield


@pytest.fixture(autouse=True)
def sans_github(monkeypatch):
    """L'alerte de mise à jour ne demande rien à GitHub pendant les tests : Rubaro est à jour, sauf si un test dit
    autre chose (updates.ALERTE remplacée)."""
    from pecule import updates
    monkeypatch.setattr(updates, "ALERTE", updates.Alerte(source=lambda canal: {"retard": False}))


class FauxClaude:
    """Répond sans réseau, comme l'API de Claude (une vraie BetaMessage) : « reponses » se règle par test."""

    def __init__(self):
        self.beta = self.messages = self
        self.reponses = []
        self.requetes = []

    def create(self, **kw):
        from anthropic.types.beta import BetaMessage
        self.requetes.append(kw)
        r = self.reponses.pop(0) if self.reponses else "Vous avez épargné **1 234 €** cette année.\n\n- Livret A\n- PEL"
        if isinstance(r, Exception):
            raise r
        return BetaMessage.model_validate({
            "id": "msg_1", "type": "message", "role": "assistant", "model": kw["model"],
            "content": [{"type": "text", "text": r}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}})


@pytest.fixture(autouse=True)
def faux_claude(monkeypatch):
    """Aucune question ne part chez Anthropic pendant les tests."""
    from pecule import assistant
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    faux = FauxClaude()
    monkeypatch.setattr(assistant, "fabrique_client", lambda cle: faux)
    return faux


@pytest.fixture
def appli(tmp_path, monkeypatch):
    """L'adresse de Rubaro, sur une base vide ; rien n'est écrit hors de tmp_path (sauvegardes comprises)."""
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path / "maison"))
    sock = desktop.reserver_port(0)
    serveur = desktop.ServeurWeb(create_app(), sock)
    serveur.demarrer()
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    serveur.arreter()


@pytest.fixture
def demo(tmp_path, monkeypatch):
    """L'adresse de Rubaro sur la base de démonstration (le foyer fictif repris, deux personnes), lancée comme
    « pecule --demo » mais dans tmp_path. Les pages du lot 4 sont montrées même avant que le lot soit publié."""
    from pecule.cli import preparer_demo
    from pecule.web import navigation

    for variable in ("PECULE_DATA", "PECULE_DEMO"):   # preparer_demo les pose : monkeypatch les rendra à la fin
        monkeypatch.setenv(variable, "")
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path / "maison"))
    monkeypatch.setattr(navigation, "LOT_LIVRE", max(navigation.LOT_LIVRE, 6))
    preparer_demo(tmp_path / "donnees")
    sock = desktop.reserver_port(0)
    serveur = desktop.ServeurWeb(create_app(), sock)
    serveur.demarrer()
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    serveur.arreter()


@pytest.fixture
def ouvrir(navigateur, demo, tmp_path):
    """Ouvre une page de la démo sur l'année 2026 ; rend (page, erreurs JS, capturer)."""
    captures = Path(os.environ.get("PECULE_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    pages = []

    def _ouvrir(chemin, attendre):
        page = navigateur.new_page(viewport=PC, reduced_motion="reduce")   # graphiques sans animation : captures nettes
        dater(page)
        page.set_default_timeout(20000)
        erreurs = []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{demo}/#/reglages")
        page.wait_for_selector("#annee option", state="attached")
        page.select_option("#annee", "2026")
        page.goto(f"{demo}/#/{chemin}")
        page.wait_for_selector(attendre)
        pages.append(page)

        def capturer(nom):
            for theme in ("light", "dark"):
                page.emulate_media(color_scheme=theme)
                page.wait_for_timeout(200)
                page.screenshot(path=captures / f"{nom}-{theme}-pc.png", full_page=True)
                page.set_viewport_size(TELEPHONE)
                page.wait_for_timeout(250)
                page.screenshot(path=captures / f"{nom}-{theme}-telephone.png", full_page=True)
                largeur = page.evaluate("document.documentElement.scrollWidth")
                assert largeur <= TELEPHONE["width"], f"{nom} : la page déborde sur téléphone ({largeur} px) : {_debordants(page)}"
                page.set_viewport_size(PC)
            # revenir en clair redessine la page : attendre qu'elle le soit, sinon la suite écrit dans celle qui s'en va
            page.evaluate("document.querySelector('#page > div > *').dataset.capture = '1'")
            page.emulate_media(color_scheme="light")
            page.wait_for_function("document.documentElement.dataset.theme || (!document.querySelector('[data-capture]') && document.querySelector('#page > div > *'))")

        return page, erreurs, capturer

    yield _ouvrir
    for page in pages:
        page.close()
