"""Relier sa banque : le guide pas à pas, puis ce qu'elle annonce dans Comptes, à côté des relevés."""
import pytest

from fausse_banque import APPLICATION, BANQUE, RETOUR, il_y_a, installer, op, pem
from pecule import banque, config


@pytest.fixture
def service(demo, monkeypatch):
    banque._ATTENTES.clear()
    monkeypatch.setattr(config, "est_demo", lambda: False)        # sur la base de démonstration, mais comme chez quelqu'un
    faux = installer(monkeypatch, active=False)
    faux.operations["courant"] = [op(il_y_a(1), -4210, "MAGASIN EXEMPLE", statut="OTHR"), op(il_y_a(0), -1999, "PRLV ABONNEMENT EXEMPLE"),
                                  op(il_y_a(40), -123457, "VIR TRES ANCIEN EXEMPLE")]
    return faux


def _cle(page):
    page.set_input_files("#bq-cle", {"name": f"{APPLICATION}.pem", "mimeType": "application/x-pem-file", "buffer": pem().encode()})
    page.wait_for_selector("#bq-guide [data-etape='2'].fait")


def _sans_fenetre(page):
    page.evaluate("() => { window.open = (url) => { window.ouvert = url; return null; }; }")


def test_relier_sa_banque_puis_la_lire(ouvrir, service):
    page, erreurs, capturer = ouvrir("comptes", "#bq-inviter")
    page.click("#bq-inviter a")
    page.wait_for_selector("#bq-guide")
    assert RETOUR in page.inner_text("[data-etape='1']")
    capturer("banque-guide")
    _sans_fenetre(page)
    _cle(page)
    assert page.locator("[data-etape='3'] details[open]").count() == 1
    page.click("[data-action=verifier]")
    page.wait_for_selector(".toast >> text=aucun compte relié")
    service.active = True
    page.click("[data-action=verifier]")
    page.wait_for_selector("[data-etape='3'].fait")
    page.wait_for_selector(f"#bq-choisir option:has-text('{BANQUE}')", state="attached")
    page.select_option("#bq-choisir select", BANQUE)
    page.click("#bq-choisir button")
    page.wait_for_selector("#bq-accord")
    assert page.evaluate("window.ouvert") == "https://banque.exemple/accord"
    capturer("banque-accord")
    page.fill("#bq-retour input", f"{RETOUR}?code=abc&state={service.dernier['state']}")
    page.click("#bq-retour button")
    page.wait_for_selector("[data-connexion] >> text=Lue le")
    assert page.input_value("[data-connexion] select[data-compte]").startswith("compte:")
    capturer("banque-reliee")

    page.click(".st-intro a[href='#/comptes']")
    page.wait_for_selector("#bq-attente")
    texte = page.inner_text("#bq-attente")
    assert "MAGASIN EXEMPLE" in texte and "annoncée" in texte and "2 opérations" in texte
    assert "1 opération plus ancienne" in texte
    assert page.locator(".bq-solde").count() == 1
    capturer("banque-comptes")
    page.click("#co-comptes [data-compte]:has(.bq-solde)")
    page.wait_for_selector("#bq-tuile")
    service.operations["courant"].pop(0)
    page.click("[data-action=lire-banque]")
    page.wait_for_selector("#bq-attente >> text=1 opération,")
    capturer("banque-compte")
    page.evaluate("location.hash = '#/tableau-de-bord'")
    page.wait_for_selector(".tb-lu-banque")
    assert not erreurs


def test_la_suite_arrive_toute_seule_et_l_acces_se_renouvelle(ouvrir, service, demo, navigateur):
    import sqlite3
    reseau = "pc.exemple.ts.net"
    with sqlite3.connect(config.chemin_base()) as c:
        c.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', ?)", (reseau,))
    service.active, service.retours = True, [f"https://{reseau}/banque/retour"]
    page, erreurs, _ = ouvrir("reglages?section=banque", "#bq-guide")
    _sans_fenetre(page)
    _cle(page)
    page.wait_for_selector(f"#bq-choisir option:has-text('{BANQUE}')", state="attached")
    page.select_option("#bq-choisir select", BANQUE)
    page.click("#bq-choisir button")
    page.wait_for_selector("#bq-accord")
    assert not page.is_visible("#bq-retour")
    onglet = navigateur.new_page()                                   # là où la banque renvoie
    onglet.goto(f"{demo}/banque/retour?code=abc&state={service.dernier['state']}")
    assert "C'est fait" in onglet.inner_text("h1")
    onglet.close()
    page.wait_for_selector("[data-connexion] >> text=Lue le")
    page.click("[data-action=renouveler]")
    page.wait_for_selector("[data-connexion] #bq-accord")
    page.click("[data-action=abandonner]")
    page.wait_for_selector("[data-action=deconnecter]")
    page.click("[data-action=deconnecter]")
    page.wait_for_selector("h3:has-text('Relier ma banque')")
    assert not erreurs


def test_la_page_redessinee_pendant_la_reponse_montre_quand_meme_la_banque(ouvrir, service):
    """Windows passe du clair au sombre pendant que la banque répond : la réponse s'affiche dans la page redessinée."""
    page, erreurs, _ = ouvrir("reglages?section=banque", "#bq-guide")
    _sans_fenetre(page)
    _cle(page)
    service.active = True
    page.click("[data-action=verifier]")
    page.wait_for_selector(f"#bq-choisir option:has-text('{BANQUE}')", state="attached")
    page.select_option("#bq-choisir select", BANQUE)
    page.click("#bq-choisir button")
    page.wait_for_selector("#bq-accord")
    page.evaluate("""() => { const vrai = window.fetch;
        window.fetch = async (url, o) => { const r = await vrai(url, o);
          if (String(url).includes('/banque/retour')) await new Promise((ok) => { window.repondre = ok; }); return r; }; }""")
    page.fill("#bq-retour input", f"{RETOUR}?code=abc&state={service.dernier['state']}")
    page.evaluate("document.querySelector('#bq-accord').dataset.ancien = '1'")
    page.click("#bq-retour button")
    page.wait_for_function("() => Boolean(window.repondre)")
    page.emulate_media(color_scheme="dark")
    page.wait_for_function("!document.querySelector('[data-ancien]') && document.querySelector('.st-intro')")
    page.evaluate("window.repondre()")
    page.wait_for_selector("[data-connexion] >> text=Lue le", timeout=6000)
    assert erreurs == []
