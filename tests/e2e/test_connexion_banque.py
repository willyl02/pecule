"""Relier sa banque : le guide pas à pas, puis ce qu'elle annonce dans Comptes, à côté des relevés."""
import pytest

from fausse_banque import APPLICATION, BANQUE, RETOUR, il_y_a, installer, op, pem
from pecule import banque, banque_api, config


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
    assert "1 opération plus ancienne" in texte and "comptent déjà" in page.text_content("#bq-attente")
    assert page.locator(".bq-solde").count() == 1
    fiche = page.inner_text("#co-comptes [data-compte]:has(.bq-solde)")
    assert "solde de la banque" in fiche and "lu le" in fiche
    assert "Banque lue le" in page.inner_text("#badge-banque") and " à " in page.inner_text("#badge-banque")
    assert "Relevés au" in page.inner_text("#badge-journal")
    capturer("banque-comptes")
    page.click("#co-comptes [data-compte]:has(.bq-solde)")
    page.wait_for_selector("#co-mouvements .bq-notes")
    service.operations["courant"].pop(0)
    page.click("[data-action=lire-banque]")
    page.wait_for_selector("#bq-attente >> text=1 opération,")
    capturer("banque-compte")
    page.evaluate("location.hash = '#/tableau-de-bord'")
    page.wait_for_selector("#tb-rapprochement [data-verification]")                  # la banque est lue : plus rien à saisir
    assert page.locator("#tb-rapprochement [name=solde_releve], #tb-rapprochement [data-valider]").count() == 0
    page.click("#tb-rapprochement [data-caler]")
    page.wait_for_selector("#tb-rapprochement .tb-ecart-nul")
    assert "rien à valider" in page.inner_text("#tb-rapprochement")
    page.wait_for_function("() => window.echarts?.getInstanceByDom(document.querySelector('#tb-g-solde'))?.getOption()?.legend?.length")
    couleurs = page.evaluate("""() => { const g = window.echarts.getInstanceByDom(document.querySelector('#tb-g-solde'));
      return [g.getOption().legend[0].textStyle.color, getComputedStyle(document.body).getPropertyValue('--ink-2').trim()]; }""")
    assert couleurs[0] == couleurs[1]
    page.evaluate("location.hash = '#/journal?pointee=false&annee=toutes'")          # un ancien lien : rien n'est caché
    page.wait_for_selector("#j-table tbody tr[data-id]")
    page.wait_for_function("() => !location.hash.includes('pointee')")
    for cache in ("#j-table .j-pt", "#j-table .j-case", "#j-tout-pointer", "[name=pointee]"):
        assert page.locator(f"{cache} >> visible=true").count() == 0, cache
    capturer("banque-journal")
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


def test_le_temoin_lit_la_banque_et_reconnait_un_virement(ouvrir, service):
    service.active = True
    page, erreurs, capturer = ouvrir("reglages?section=banque", "#bq-guide")
    assert page.locator("#rail [data-temoin]").is_hidden()
    _sans_fenetre(page)
    _cle(page)
    page.wait_for_selector(f"#bq-choisir option:has-text('{BANQUE}')", state="attached")
    page.select_option("#bq-choisir select", BANQUE)
    page.click("#bq-choisir button")
    page.wait_for_selector("#bq-accord")
    page.fill("#bq-retour input", f"{RETOUR}?code=abc&state={service.dernier['state']}")
    page.click("#bq-retour button")
    page.wait_for_selector("#rail .tm-ok")
    assert "encore 3 lectures sur 4" in page.inner_text("[data-connexion]")
    page.evaluate("""async () => {                                     // un logo carré, inventé : le témoin se range à sa droite
        const c = Object.assign(document.createElement('canvas'), { width: 64, height: 64 }), x = c.getContext('2d');
        x.fillStyle = '#4a6fa5'; x.fillRect(0, 0, 64, 64);
        const corps = new FormData();
        corps.append('nom', 'Banque Exemple');
        corps.append('fichier', await new Promise((ok) => c.toBlob(ok, 'image/png')), 'logo.png');
        const entetes = { 'X-Pecule': '1' };
        const { id } = await (await fetch('/api/logos', { method: 'POST', headers: entetes, body: corps })).json();
        await fetch('/api/logos/choix', { method: 'PUT', headers: { ...entetes, 'Content-Type': 'application/json' }, body: JSON.stringify({ id }) }); }""")
    page.reload()
    page.wait_for_selector("#rail .logo-banque img")
    page.wait_for_selector("#rail .tm-ok")
    tete = page.evaluate("""() => { const d = (s) => document.querySelector('#rail ' + s).getBoundingClientRect();
        return [d('.logo-banque img').right, d('.tm-point').left, d('.tm-lire').right, d('.rail-tete').right]; }""")
    assert tete[0] < tete[1] and tete[2] <= tete[3] + 1
    livret, compte = page.evaluate("""async () => {
        const { bouts } = await (await fetch('/api/mes-comptes')).json(), { connexions } = await (await fetch('/api/banque')).json();
        return [bouts.find((b) => b.genre === 'livret').ref, connexions[0].comptes[0].ref]; }""")
    page.evaluate("""([de, vers, date]) => fetch('/api/virements', { method: 'POST', headers: { 'X-Pecule': '1', 'Content-Type': 'application/json' },
        body: JSON.stringify({ de, vers, montant: 54321, date }) })""", [livret, compte, il_y_a(1).isoformat()])
    page.evaluate("location.hash = '#/comptes'")
    page.wait_for_selector("#co-liste [data-statut='attendu']")

    service.operations["courant"].append(op(il_y_a(0), 54321, "VIR INTERNE EXEMPLE", statut="OTHR"))     # seulement annoncé
    page.click("#rail .tm-lire")                                     # le bouton à côté du témoin : la page suit toute seule
    page.wait_for_selector(".toast >> text=Un virement attendu y est")
    page.wait_for_selector("#co-liste [data-statut='à la banque']")
    assert "VIR INTERNE EXEMPLE" in page.inner_text("#co-liste [data-banque=arrivee]")
    assert page.inner_text("#rail .tm-lire i") == "2"
    capturer("banque-temoin")
    page.evaluate("(r) => { location.hash = `#/livret?id=${r.split(':')[1]}`; }", livret)
    page.wait_for_selector("#lv-virements [data-statut='à la banque']")
    assert "-543,21" in page.inner_text("#lv-apres").replace("\u2212", "-")
    capturer("banque-livret")

    service.operations["courant"][-1]["status"] = "BOOK"             # débité : la banque compte, sans attendre le relevé
    page.click("#rail .tm-lire")
    page.wait_for_selector("#lv-virements", state="detached")        # retrouvé : plus rien en cours, le solde du livret l'a compté
    assert page.inner_text("#rail .tm-lire i") == "1"

    service.erreur = banque_api.ErreurBanque("La banque ne permet que quelques lectures par jour.", "limite")
    page.click("#rail .tm-lire")
    page.wait_for_selector("#rail .tm-attention")
    assert page.is_disabled("#rail .tm-lire") and "prochaine lecture possible" in page.get_attribute("#rail .tm-lire", "title")
    page.click("#rail .tm-point")
    page.wait_for_selector("[data-connexion] [data-action=lire][disabled]")
    assert [e for e in erreurs if "400" not in e] == []


def test_les_reglages_et_le_journal(ouvrir, service):
    """La banque d'abord, puis les relevés d'abord : les lignes de la banque vont et viennent du Journal."""
    service.active = True
    page, erreurs, capturer = ouvrir("reglages?section=banque", "#bq-guide")
    _sans_fenetre(page)
    _cle(page)
    page.wait_for_selector(f"#bq-choisir option:has-text('{BANQUE}')", state="attached")
    page.select_option("#bq-choisir select", BANQUE)
    page.click("#bq-choisir button")
    page.wait_for_selector("#bq-accord")
    page.fill("#bq-retour input", f"{RETOUR}?code=abc&state={service.dernier['state']}")
    page.click("#bq-retour button")
    page.wait_for_selector("#bq-comportement")
    assert page.is_checked("input[name=mode][value=banque]") and page.is_checked("input[name=rythme][value='3']")
    capturer("banque-reglages")
    page.evaluate("location.hash = '#/journal'")
    page.wait_for_selector("#j-table .tag:text-is('banque')")
    capturer("banque-journal")
    page.evaluate("location.hash = '#/reglages?section=banque'")
    page.click("#bq-comportement label:has-text('1 fois par jour')")
    page.wait_for_selector(".toast >> text=Rythme enregistré")
    page.wait_for_selector("[data-connexion] >> text=Toute seule à 8 h, quand")
    page.click("#bq-comportement label:has-text('3 fois par jour')")
    page.wait_for_selector("[data-connexion] >> text=Toute seule à 7 h, 13 h et 19 h")
    page.locator("#bq-comportement select[name=heures]").nth(1).select_option("12:30")
    page.wait_for_selector(".toast >> text=Heures enregistrées")
    page.wait_for_selector("[data-connexion] >> text=Toute seule à 7 h, 12 h 30 et 19 h")
    page.click("#bq-comportement label:has-text(\"Les relevés d'abord\")")
    page.wait_for_selector(".toast >> text=Les soldes suivent maintenant tes relevés")
    assert page.locator("#bq-comportement input[name=mode]:checked").input_value() == "releves"
    page.wait_for_selector("#badge-journal >> text=Journal à jour au")
    page.evaluate("location.hash = '#/journal'")
    page.wait_for_selector("#j-table tr[data-id]")
    assert page.locator("#j-table .tag:text-is('banque')").count() == 0
    page.evaluate("location.hash = '#/comptes'")
    page.wait_for_selector("#bq-attente >> text=Elles ne comptent dans aucun calcul", state="attached")
    assert not erreurs
