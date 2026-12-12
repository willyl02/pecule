"""0.9.3 : la tuile « Demander à Claude » en tête du Tableau de bord, et ses réglages. Claude est simulé (conftest)."""
from pecule import assistant

CLE = "sk-ant-api03-" + "z" * 40 + "WXYZ"


def test_tuile_en_tete_sans_cle(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".cl-fil")
    premiere = page.locator(".tuile").first
    assert premiere.get_attribute("data-carte") == "assistant"
    assert "Demander à Claude" in premiere.locator("h2").inner_text()
    assert page.locator(".cl-modele").inner_text().strip() == "Claude Opus 5.5"
    assert page.locator(".cl-ecrire textarea").is_disabled()
    lien = page.locator(".cl-vide a[href*='section=claude']")
    assert lien.count() == 1
    assert not erreurs, erreurs


def test_question_reponse_et_nouvelle_conversation(ouvrir, faux_claude):
    assistant.enregistrer_cle(CLE)
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".cl-suggestion")
    page.locator(".cl-suggestion").first.click()
    page.wait_for_selector(".cl-msg.claude:not(.cl-attente)")
    bulles = page.locator(".cl-msg")
    assert bulles.count() == 2
    assert bulles.nth(0).inner_text().startswith("Combien avons-nous épargné")
    reponse = bulles.nth(1)
    assert reponse.locator("b").inner_text() == "1 234 €" and reponse.locator("li").count() == 2
    assert "Claude Opus 5.5" in reponse.locator(".cl-qui").inner_text()
    # au clavier : Entrée envoie
    faux_claude.reponses.append("Deuxième réponse.")
    page.fill(".cl-ecrire textarea", "Et le mois dernier ?")
    page.press(".cl-ecrire textarea", "Enter")
    page.wait_for_function("document.querySelectorAll('.cl-msg.claude:not(.cl-attente)').length === 2")
    assert page.locator(".cl-msg").count() == 4
    # l'historique est rejoué à Claude
    assert len(faux_claude.requetes[-1]["messages"]) == 3
    capturer("assistant-conversation")
    # rechargée, la conversation est toujours là
    page.reload()
    page.wait_for_selector(".cl-msg.claude")
    assert page.locator(".cl-msg").count() == 4
    page.click("[data-action=nouvelle]")
    page.wait_for_selector(".cl-suggestion")
    assert page.locator(".cl-msg").count() == 0
    assert not erreurs, erreurs


def test_erreur_garde_la_question(ouvrir, faux_claude):
    assistant.enregistrer_cle(CLE)
    faux_claude.reponses.append(assistant.AssistantErreur("Impossible de joindre Claude : vérifie la connexion."))
    page, erreurs, _ = ouvrir("tableau-de-bord", ".cl-suggestion")
    page.fill(".cl-ecrire textarea", "Combien ?")
    page.click(".cl-envoyer")
    page.wait_for_selector(".cl-msg.erreur")
    assert "joindre Claude" in page.locator(".cl-msg.erreur").inner_text()
    assert page.input_value(".cl-ecrire textarea") == "Combien ?"
    assert page.locator(".cl-msg.moi").count() == 0
    assert [e for e in erreurs if "400" not in e] == []


def test_reglages_cle_modele_et_analyse(ouvrir):
    page, erreurs, capturer = ouvrir("reglages?section=claude", "#cl-pecule")
    page.fill("#cl-cle input[name=cle]", "pas une clé")
    page.click("#cl-cle button[type=submit]")
    page.wait_for_selector(".toast, [role=status]", state="attached")
    assert assistant.cle_api() is None
    page.fill("#cl-cle input[name=cle]", CLE)
    page.click("#cl-cle button[type=submit]")
    page.wait_for_selector("text=Clé enregistrée (…WXYZ)")
    assert assistant.cle_api() == CLE and CLE not in page.content()
    page.check("input[name=modele][value=claude-sonnet-5-5]")
    page.wait_for_function("fetch('/api/assistant').then(r => r.json()).then(a => a.modele === 'claude-sonnet-5-5')")
    page.fill("input[name=jour]", "12")
    page.dispatch_event("input[name=jour]", "change")
    page.wait_for_function("fetch('/api/assistant').then(r => r.json())"
                           ".then(a => a.analyse.mode === 'mois' && a.analyse.jour === 12)")
    assert page.is_checked("input[name=mode][value=mois]")
    capturer("reglages-claude-pecule")
    # le modèle choisi s'affiche en tête de la tuile
    page.goto(page.url.split("#")[0] + "#/tableau-de-bord")
    page.wait_for_selector(".cl-modele")
    assert page.locator(".cl-modele").inner_text().strip() == "Claude Sonnet 5.5"
    page.goto(page.url.split("#")[0] + "#/reglages?section=claude")
    page.click("[data-action=oublier]")
    page.wait_for_selector("text=Pas encore de clé d'API")
    assert assistant.cle_api() is None
    assert [e for e in erreurs if "400" not in e] == []   # la clé refusée, au début


def _claude_desktop_installe(monkeypatch, relie=False):
    """Claude Desktop « installé » (son dossier existe), éventuellement relié ; son ouverture est notée, pas faite."""
    import json
    from pecule import claude_desktop
    chemin = claude_desktop.chemins_config()[0]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if relie:
        chemin.write_text(json.dumps({"mcpServers": {"pecule": claude_desktop.entree()}}), encoding="utf-8")
    ouverts = []
    monkeypatch.setattr(claude_desktop, "ouvrir", lambda: ouverts.append(1))
    return ouverts


def test_pas_de_raccourci_sans_claude_desktop(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".cl-fil")
    assert page.locator(".rail [data-raccourci-claude]").is_hidden()
    assert page.locator(".cl-desktop").count() == 0
    assert not erreurs, erreurs


def test_raccourci_claude_desktop_et_sa_coche(ouvrir, monkeypatch):
    ouverts = _claude_desktop_installe(monkeypatch)
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".cl-fil")
    raccourci = page.locator(".rail [data-raccourci-claude]")
    raccourci.wait_for()
    assert raccourci.get_attribute("aria-label") == "Ouvrir Claude Desktop"
    assert raccourci.locator(".rc-question").inner_text() == "?"
    raccourci.click()
    page.wait_for_selector("text=relie-le dans Réglages")
    assert ouverts == [1]
    # la tuile, sans clé, propose de relier Claude Desktop
    assert page.locator(".cl-desktop a[href*='section=claude']").inner_text().strip() == "Relier Pécule à Claude Desktop"
    capturer("raccourci-claude")
    page.goto(page.url.split("#")[0] + "#/reglages?section=claude")
    coche = page.locator("#cl-raccourci")
    coche.wait_for()
    assert coche.is_checked()
    coche.uncheck()
    page.wait_for_function("document.querySelector('.rail [data-raccourci-claude]').hidden")
    page.reload()
    page.wait_for_selector("#cl-raccourci")
    assert not page.is_checked("#cl-raccourci") and raccourci.is_hidden()
    page.check("#cl-raccourci")
    raccourci.wait_for()
    assert not erreurs, erreurs


def test_tuile_sans_cle_ouvre_claude_desktop_relie(ouvrir, monkeypatch):
    ouverts = _claude_desktop_installe(monkeypatch, relie=True)
    page, erreurs, _ = ouvrir("tableau-de-bord", ".cl-desktop")
    page.click(".cl-desktop [data-action=desktop]")
    page.wait_for_selector("text=Claude Desktop s'ouvre : demande-lui")
    assert ouverts == [1]
    assert not erreurs, erreurs
