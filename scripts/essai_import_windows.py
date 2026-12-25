"""Essai temporaire (branche jetable) : importer 3 CSV depuis le Tableau de bord, sous Windows, avec le vrai Edge en
mode application et la vraie fenêtre « Ouvrir ». Relevés inventés, écrits dans Téléchargements et marqués « venus
d'Internet ». Chaque ligne du bilan dit si l'aperçu s'est affiché, et sinon l'erreur exacte du navigateur."""
import argparse
import logging
import os
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import date, timedelta
from itertools import count
from pathlib import Path

from playwright.sync_api import sync_playwright

from pecule.demo.foyer import NUMERO_COMPTE
from pecule.demo.releves import csv_carte, csv_compte
from pecule.imports.releves import LigneBanque

D, F = date(2026, 12, 1), date(2026, 12, 20)
SERIE = count(1)


def lignes(n, prefixe, regle=None):
    return [LigneBanque(numero_ligne=i + 2, date=D + timedelta(days=i * 19 // max(n - 1, 1)),
                        libelle=f"CB EXEMPLE {prefixe}{i:04d}", montant=-(500 + i), reference=f"{prefixe}-{i}",
                        cat_banque="Divers", sc_banque="Divers", date_valeur=regle) for i in range(n)]


def fabriquer(dossier: Path) -> list[Path]:
    """Trois relevés neufs (un dossier par lot), marqués comme un téléchargement."""
    lot = dossier / f"lot-{next(SERIE)}"
    lot.mkdir(parents=True)
    reglement = date(2027, 1, 4)
    chemins = []
    for nom, contenu in (csv_compte(NUMERO_COMPTE, D, F, lignes(45, "C")),
                         csv_carte("1111", D, F, lignes(35, "K", reglement)),
                         csv_carte("2222", D, F, lignes(3, "L", reglement))):
        (lot / nom).write_bytes(contenu)
        if sys.platform == "win32":
            with open(f"{lot / nom}:Zone.Identifier", "w") as f:
                f.write("[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=https://banque.exemple/releves\r\n")
        chemins.append(lot / nom)
    return chemins


class Observateur:
    """Ce que voit le navigateur : requêtes envoyées, réponses, échecs réseau et leur code exact."""

    def __init__(self, page, url):
        self.url, self.noms, self.notes = url, {}, []
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.send("Network.enable")
        self.cdp.on("Network.requestWillBeSent", self._envoi)
        self.cdp.on("Network.responseReceived", lambda e: self._note(e, str(e["response"]["status"])))
        self.cdp.on("Network.loadingFailed", lambda e: self._note(e, f"ÉCHEC {e['errorText']} annulée={e.get('canceled')}"))
        page.on("console", lambda m: self.notes.append(f"console {m.type} : {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: self.notes.append(f"erreur JS : {e}"))

    def _envoi(self, e):
        self.noms[e["requestId"]] = f"{e['request']['method']} {e['request']['url'].replace(self.url, '')}"

    def _note(self, e, texte):
        nom = self.noms.get(e["requestId"], "?")
        if "/api/" in nom:
            self.notes.append(f"{nom} → {texte}")


def fenetre_ouvrir(chemins, attente, captures, nom):
    """La vraie fenêtre « Ouvrir » : le dossier, puis les trois noms entre guillemets, puis Ouvrir."""
    from pywinauto import Desktop
    fen = Desktop(backend="win32").window(class_name="#32770", visible_only=True)
    fen.wait("visible", timeout=25)
    champ = fen.child_window(class_name="Edit", control_id=1148)
    bouton = fen.child_window(class_name="Button", control_id=1)
    champ.set_edit_text(str(chemins[0].parent))
    bouton.click()
    time.sleep(1.5)
    champ.set_edit_text(" ".join(f'"{c.name}"' for c in chemins))
    time.sleep(attente)
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(captures / f"{nom}-fenetre.png")
    except Exception as e:
        print("   capture impossible :", e)
    bouton.click()


def essai(page, obs, url, nom, depart, chemins, choisir, captures):
    obs.notes.clear()
    page.evaluate("document.querySelectorAll('.toast').forEach((t) => t.remove())")
    if depart == "tableau":
        page.evaluate("location.hash = '#/tableau-de-bord'")
        page.wait_for_selector(".tb-imports [data-import=releves]")
        page.wait_for_timeout(2500)
        cible = "[data-import=releves]"
    else:
        page.evaluate("location.hash = '#/importer'")
        page.wait_for_selector("#im-journal > *")
        page.wait_for_timeout(1500)
        page.evaluate("document.querySelector('#im-apercu').innerHTML = ''")
        cible = "#im-depot"
    obs.notes.clear()
    choisir(page, cible, chemins)
    t = time.time()
    etat = "délai dépassé"
    try:
        page.wait_for_selector(".im-carte, .toast.erreur, .msg:has-text(\"n'a pas pu\")", timeout=15000)
        etat = "APERÇU" if page.locator(".im-carte").count() else "ÉCHEC"
    except Exception:
        pass
    page.wait_for_timeout(700)
    messages = page.locator(".toast.erreur, .msg").all_inner_texts()
    print(f"{nom:34} {depart:9} {etat:14} {time.time() - t:5.2f}s {messages}", flush=True)
    if etat != "APERÇU":
        for n in obs.notes:
            print("      ", n)
        page.screenshot(path=captures / f"{nom}-{depart}.png")
    else:
        echecs = [n for n in obs.notes if "ÉCHEC" in n or "console" in n or "erreur JS" in n]
        if echecs:
            print("       (mais)", echecs)
    return etat


def serveur_demo(dossier):
    from pecule import desktop, updates
    from pecule.cli import preparer_demo
    from pecule.web.app import create_app
    updates.ALERTE = updates.Alerte(source=lambda canal: {"retard": False})
    preparer_demo(dossier)
    sock = desktop.reserver_port(0)
    serveur = desktop.ServeurWeb(create_app(), sock)
    logging.getLogger("uvicorn.error").setLevel(5)
    serveur.demarrer()
    return f"http://127.0.0.1:{sock.getsockname()[1]}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url")
    p.add_argument("--captures", default="caps")
    a = p.parse_args()
    captures = Path(a.captures)
    captures.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=captures / "serveur.log", encoding="utf-8",
                        format="%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s", datefmt="%H:%M:%S")
    tmp = Path(tempfile.mkdtemp(prefix="essai-"))
    url = a.url or serveur_demo(tmp / "donnees")
    telecharges = Path(os.environ.get("USERPROFILE", tmp)) / "Downloads"
    telecharges.mkdir(exist_ok=True)

    def intercepte(attente):
        def choisir(page, cible, chemins):
            with page.expect_file_chooser() as c:
                page.click(cible)
            page.wait_for_timeout(attente * 1000)
            c.value.set_files([str(x) for x in chemins])
        return choisir

    with sync_playwright() as pw:
        print("== 1. fenêtre de fichiers simulée", flush=True)
        for canal in (["msedge", "chrome"] if sys.platform == "win32" else [None]):
            try:
                options = {"channel": canal} if canal else {"executable_path": "/opt/pw-browsers/chromium"}
                nav = pw.chromium.launch(headless=sys.platform != "win32", **options)
                print(canal, nav.version, flush=True)
                page = nav.new_page()
                obs = Observateur(page, url)
                page.goto(f"{url}/#/tableau-de-bord")
                for attente in (0, 7):
                    lot = fabriquer(telecharges)
                    for depart in ("tableau", "importer"):
                        essai(page, obs, url, f"{canal}-simule-{attente}s", depart, lot, intercepte(attente), captures)
                nav.close()
            except Exception:
                traceback.print_exc()
        if sys.platform != "win32":
            return
        print("== 2. vraie fenêtre « Ouvrir », Edge en mode application", flush=True)
        from pecule import desktop
        exe = desktop.navigateur_appli()
        subprocess.Popen([exe, f"--app={url}/#/tableau-de-bord", "--remote-debugging-port=9333",
                          f"--user-data-dir={tmp / 'profil'}", "--no-first-run", "--no-default-browser-check",
                          f"--log-net-log={(captures / 'netlog.json').resolve()}"])
        nav = None
        for _ in range(40):
            try:
                nav = pw.chromium.connect_over_cdp("http://127.0.0.1:9333")
                break
            except Exception:
                time.sleep(0.5)
        page = None
        for _ in range(40):
            page = next((x for c in nav.contexts for x in c.pages if x.url.startswith(url)), None)
            if page:
                break
            time.sleep(0.5)
        print(exe, nav.version, page.url, flush=True)
        page.set_default_timeout(20000)
        obs = Observateur(page, url)
        for tour, (ordre, attente) in enumerate(((("tableau", "importer"), 8), (("importer", "tableau"), 8),
                                                 (("tableau", "importer"), 1), (("tableau", "tableau"), 20)), 1):
            lot = fabriquer(telecharges)
            for depart in ordre:
                def choisir(page, cible, chemins):
                    page.click(cible)
                    fenetre_ouvrir(chemins, attente, captures, f"reel-{tour}-{depart}")
                try:
                    essai(page, obs, url, f"reel-{tour}-attente-{attente}s", depart, lot, choisir, captures)
                except Exception:
                    traceback.print_exc()
                    page.screenshot(path=captures / f"exception-{tour}-{depart}.png")
        nav.close()


if __name__ == "__main__":
    main()
    os._exit(0)
