"""Les relevés choisis dans la barre d'imports du Tableau de bord arrivent sur la page Importer, aperçu affiché, du
premier coup : même si le navigateur perd un envoi en route, et même si les fichiers bougent sur le disque juste après
avoir été choisis. Les relevés sont inventés (pecule.demo.releves) et écrits dans tmp_path."""
import os
import re
from datetime import date
from pathlib import Path

import pytest

from outils import TELEPHONE, attendre

from pecule.demo.foyer import NUMERO_COMPTE
from pecule.demo.releves import csv_carte, csv_compte
from pecule.imports.releves import LigneBanque
from tests.pdf import fabrique as F

DEBUT, FIN, REGLEMENT = date(2026, 12, 1), date(2026, 12, 3), date(2027, 1, 4)
APERCU = "**/api/imports/apercu"


def _ligne(n, libelle, montant, reference, valeur=None):
    return LigneBanque(numero_ligne=n + 1, date=date(2026, 12, n), libelle=libelle, montant=montant,
                       reference=reference, cat_banque="Divers", sc_banque="Divers", date_valeur=valeur)


@pytest.fixture
def releves(tmp_path):
    """Trois relevés du 1er au 3 décembre, comme on les télécharge d'un coup : le compte et les deux cartes."""
    lots = (csv_compte(NUMERO_COMPTE, DEBUT, FIN, [_ligne(1, "PRLV ABONNEMENT EXEMPLE", -1999, "TB-C1"),
                                                   _ligne(2, "CB LIBRAIRIE EXEMPLE", -2450, "TB-C2")]),
            csv_carte("1111", DEBUT, FIN, [_ligne(1, "CB CAFE EXEMPLE", -380, "TB-K1", REGLEMENT)]),
            csv_carte("2222", DEBUT, FIN, [_ligne(3, "CB FLEURISTE EXEMPLE", -1290, "TB-L1", REGLEMENT)]))
    chemins = []
    for nom, contenu in lots:
        chemins.append(tmp_path / nom)
        chemins[-1].write_bytes(contenu)
    return chemins


@pytest.fixture
def captures(tmp_path):
    dossier = Path(os.environ.get("PECULE_CAPTURES") or tmp_path / "captures")
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


def _choisir(page, chemins, bouton="releves"):
    with page.expect_file_chooser() as choix:
        page.click(f".tb-imports [data-import='{bouton}']")
    choix.value.set_files([str(c) for c in chemins])


def _apercu(page):
    page.wait_for_selector("#im-apercu .im-carte")
    assert page.evaluate("location.hash") == "#/importer"
    return page.locator("#im-apercu .im-fichier").count()


def test_trois_releves_du_premier_coup(ouvrir, releves):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    page.wait_for_load_state("networkidle")
    demandes = []
    page.on("request", lambda r: demandes.append(r.url.rsplit("/api/", 1)[1]) if "/api/" in r.url else None)
    _choisir(page, releves)
    assert _apercu(page) == 3
    assert demandes[0] == "imports/apercu"   # l'envoi part seul, au moment du choix, avant de changer de page
    assert "Importer 4 lignes" in page.inner_text("#im-apercu [data-importer]")
    assert page.locator(".toast.erreur").count() == 0
    assert not erreurs


@pytest.mark.parametrize("chemin, zone", [("tableau-de-bord", ".tb-imports"), ("importer", "#im-depot")])
def test_deposer_trois_releves(ouvrir, releves, chemin, zone):
    """Les fichiers glissés de l'Explorateur suivent le même chemin que ceux qu'on choisit, sur les deux pages."""
    page, erreurs, _ = ouvrir(chemin, zone)
    depot = page.evaluate_handle("""(fichiers) => {
        const d = new DataTransfer();
        for (const [nom, texte] of fichiers) d.items.add(new File([texte], nom, { type: "text/csv" }));
        return d; }""", [[c.name, c.read_bytes().decode("latin-1")] for c in releves])
    page.dispatch_event(zone, "dragover", {"dataTransfer": depot})
    assert "survol" in page.get_attribute(zone, "class")
    page.dispatch_event(zone, "drop", {"dataTransfer": depot})
    assert _apercu(page) == 3
    assert not erreurs, erreurs


def test_un_envoi_perdu_est_refait(ouvrir, releves):
    """Le navigateur perd la connexion au premier envoi : Pécule renvoie, sans rien demander."""
    page, _, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    envois = []

    def premier_perdu(route):
        envois.append(route.request.method)
        route.abort("connectionreset") if len(envois) == 1 else route.continue_()

    page.route(APERCU, premier_perdu)
    _choisir(page, releves)
    assert _apercu(page) == 3
    assert envois == ["POST", "POST"]
    assert page.locator(".toast.erreur").count() == 0


def test_si_le_tableau_de_bord_n_y_arrive_pas_la_page_importer_reprend(ouvrir, releves):
    """Rien ne part du Tableau de bord : la page Importer s'ouvre et renvoie elle-même les fichiers, sans rien demander."""
    page, _, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    depuis = []

    def refuser_du_tableau_de_bord(route):
        depuis.append(page.url.rsplit("#/", 1)[1])
        route.abort("connectionreset") if depuis[-1] == "tableau-de-bord" else route.continue_()

    page.route(APERCU, refuser_du_tableau_de_bord)
    _choisir(page, releves)
    assert _apercu(page) == 3
    assert depuis == ["tableau-de-bord"] * 4 + ["importer"]
    assert page.locator(".toast.erreur").count() == 0


def test_les_fichiers_sont_lus_des_qu_ils_sont_choisis(ouvrir, releves, captures):
    """Un fichier déplacé, effacé ou repris par un antivirus juste après avoir été choisi ne gêne plus l'envoi."""
    page, _, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    page.evaluate("""() => {
        const vrai = window.fetch;
        window.partir = new Promise((ok) => { window.lacher = ok; });
        window.fetch = async (url, options) => {
          if (String(url).endsWith("/imports/apercu")) { window.retenu = true; await window.partir; }
          return vrai(url, options);
        };
    }""")
    _choisir(page, releves)
    page.wait_for_function("() => window.retenu")
    assert page.inner_text(".tb-imports-aide") == "Lecture de tes 3 fichiers…"   # on reste ici, et ça se voit
    assert page.locator(".tb-imports [data-import]:disabled").count() == 5
    page.screenshot(path=captures / "tableau-de-bord-lecture-pc.png")
    page.set_viewport_size(TELEPHONE)
    assert page.locator(".tb-imports-aide").is_visible()
    attendre(lambda: page.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["width"])
    page.screenshot(path=captures / "tableau-de-bord-lecture-telephone.png")
    for chemin in releves:
        Path(chemin).unlink()
    page.evaluate("window.lacher()")
    assert _apercu(page) == 3
    assert page.locator(".toast.erreur").count() == 0


def test_si_rien_ne_passe_les_fichiers_sont_gardes(ouvrir, releves, captures):
    """Pécule injoignable : un message clair (jamais « Failed to fetch »), et « Réessayer » reprend les mêmes fichiers,
    même partis du disque entre-temps."""
    page, _, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    page.route(APERCU, lambda route: route.abort("connectionrefused"))
    _choisir(page, releves)
    page.wait_for_selector("#im-apercu [data-reessayer]")
    texte = page.inner_text("#im-apercu")
    assert "envoyer tes 3 fichiers à Pécule" in texte and "gardés en mémoire" in texte
    assert "Failed to fetch" not in page.inner_text("body")
    page.screenshot(path=captures / "import-reessayer-pc.png")
    page.set_viewport_size(TELEPHONE)
    attendre(lambda: page.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["width"])
    page.screenshot(path=captures / "import-reessayer-telephone.png")
    for chemin in releves:
        chemin.unlink()
    page.unroute(APERCU)
    page.click("#im-apercu [data-reessayer]")
    assert _apercu(page) == 3


def test_un_fichier_disparu_se_choisit_a_nouveau(ouvrir, releves):
    """Un fichier que le navigateur ne peut plus lire : Pécule le dit, et un bouton rouvre le choix des fichiers."""
    page, _, _ = ouvrir("importer", "#im-depot")
    with page.expect_file_chooser() as choix:
        page.click("#im-depot")
    page.evaluate("""() => {
        const vrai = File.prototype.arrayBuffer;
        File.prototype.arrayBuffer = function () {   // la copie en mémoire échoue, comme sur un fichier verrouillé
          return window.verrou === false ? vrai.call(this) : Promise.reject(new DOMException("", "NotReadableError")); };
    }""")
    page.route(APERCU, lambda route: route.abort("failed"))
    choix.value.set_files(str(releves[0]))
    page.wait_for_selector("#im-apercu [data-rechoisir]")
    texte = page.inner_text("#im-apercu")
    assert "envoyer ton fichier à Pécule" in texte and "choisis-le à nouveau" in texte
    page.unroute(APERCU)
    with page.expect_file_chooser() as choix:
        page.click("[data-rechoisir]")
    choix.value.set_files([str(c) for c in releves])
    assert _apercu(page) == 3


def test_un_releve_refuse_garde_son_message(ouvrir, tmp_path):
    """Une vraie réponse du serveur (ici un refus) n'est pas renvoyée : son message s'affiche tel quel, une fois."""
    page, _, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='releves']")
    envois = []

    def refuser(route):
        envois.append(1)
        route.fulfill(status=400, content_type="application/json", body='{"detail": "Relevé trop gros."}')

    page.route(APERCU, refuser)
    chemin = tmp_path / "exemple.csv"
    chemin.write_text("a;b\r\n1;2\r\n")
    _choisir(page, [chemin])
    page.wait_for_selector(".toast.erreur")
    assert page.inner_text(".toast.erreur") == "Relevé trop gros."
    assert envois == [1] and page.locator("[data-reessayer]").count() == 0


def test_page_importer_et_pdf_aussi(ouvrir, releves, tmp_path):
    """Le même soin sur la page Importer elle-même, et pour les PDF (factures, avis)."""
    page, _, _ = ouvrir("importer", "#im-depot")
    envois = []

    def premier_perdu(route):
        adresse = route.request.url.rsplit("/api/", 1)[1]
        envois.append(adresse)
        route.abort("connectionreset") if envois.count(adresse) == 1 else route.continue_()

    page.route(re.compile(r"/api/(imports/apercu|documents/lire)$"), premier_perdu)
    avis = tmp_path / "avis.pdf"
    avis.write_bytes(F.pdf(F.AVIS_IMPOT))
    page.set_input_files("#im-depot input", [*map(str, releves), str(avis)])
    assert _apercu(page) == 3
    page.wait_for_selector("#im-documents .lp-document.lp-pret")
    attendre(lambda: sorted(envois) == ["documents/lire"] * 2 + ["imports/apercu"] * 2)
    assert page.locator(".toast.erreur").count() == 0
