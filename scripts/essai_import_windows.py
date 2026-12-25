"""Essai temporaire (branche jetable) : importer 3 CSV depuis le Tableau de bord, sous Windows, avec le vrai Edge en
mode application et la vraie fenêtre « Ouvrir ». Relevés inventés, écrits dans Téléchargements et marqués « venus
d'Internet ». Chaque ligne du bilan dit si l'aperçu s'est affiché, et sinon l'erreur exacte du navigateur."""
import argparse
import logging
import os
import subprocess
import sys
import tempfile
import threading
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


def trouver_fenetre():
    """La fenêtre de fichiers : la seule boîte de dialogue qui a une case « Nom du fichier » (contrôle 1148)."""
    from pywinauto import Desktop, findwindows
    vues = set()
    for _ in range(100):
        for h in findwindows.find_windows(class_name="#32770", visible_only=True, top_level_only=True):
            w = Desktop(backend="win32").window(handle=h)
            vues.add(w.window_text())
            if w.child_window(class_name="Edit", control_id=1148).exists(timeout=0):
                return w
        time.sleep(0.2)
    raise RuntimeError(f"fenêtre « Ouvrir » introuvable ; boîtes vues : {vues}")


CENTRE = """(s) => { const r = document.querySelector(s).getBoundingClientRect(), b = (outerWidth - innerWidth) / 2;
    return [(screenX + b + r.x + r.width / 2) * devicePixelRatio,
            (screenY + outerHeight - innerHeight - b + r.y + r.height / 2) * devicePixelRatio]; }"""


GUETTER = """() => { window.recus = []; if (window.guette) return; window.guette = true;
    for (const t of ["dragenter", "drop"]) addEventListener(t, (e) => {
      const ou = e.target.closest?.(".tb-imports, #im-depot");
      window.recus.push(`${t} sur ${ou ? (ou.id || ou.className) : e.target.nodeName + "." + e.target.className} à ${e.clientX},${e.clientY}`
        + (t === "drop" ? ` : ${e.dataTransfer.files.length} fichier(s)` : "")); }, true); }"""


def glisser(page, obs, cible, chemins):
    """Les trois fichiers sélectionnés dans l'Explorateur, tirés à la souris jusque dans Pécule."""
    import win32gui
    from pywinauto import Desktop, keyboard, mouse
    fenetre = obs.cdp.send("Browser.getWindowForTarget")["windowId"]
    obs.cdp.send("Browser.setWindowBounds", {"windowId": fenetre, "bounds": {"windowState": "normal"}})
    obs.cdp.send("Browser.setWindowBounds", {"windowId": fenetre,
                                             "bounds": {"left": 0, "top": 0, "width": 1000, "height": 460}})
    lot = chemins[0].parent
    subprocess.Popen(["explorer.exe", str(lot)])
    exp = Desktop(backend="uia").window(title_re=rf"^{lot.name}( .*)?$", class_name="CabinetWClass")
    exp.wait("visible", timeout=25)
    win32gui.MoveWindow(exp.wrapper_object().handle, 0, 465, 1000, 300, True)
    page.wait_for_timeout(1500)
    elements = [e for e in exp.descendants(control_type="ListItem")]
    if len(elements) < 3:
        raise RuntimeError(f"Explorateur : {[e.window_text() for e in elements]}")
    elements[0].click_input()
    keyboard.send_keys("^a")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(6000)
    page.evaluate(GUETTER)
    for tentative in range(1, 5):
        r = elements[0].rectangle()
        x0, y0 = r.left + 45, r.mid_point().y
        x1, y1 = (round(v) for v in page.evaluate(CENTRE, cible))
        mouse.press(coords=(x0, y0))
        for i in range(1, 26):
            mouse.move(coords=(x0 + (x1 - x0) * i // 25, y0 + (y1 - y0) * i // 25))
            time.sleep(0.03)
        time.sleep(0.4)
        mouse.release(coords=(x1, y1))
        page.wait_for_timeout(500)
        recus = page.evaluate("window.recus")
        print(f"       tentative {tentative}, de {x0},{y0} à {x1},{y1} :", recus[-3:], flush=True)
        if any(x.startswith("drop sur") for x in recus):
            break
        page.screenshot(path=f"caps/glisse-rate-{tentative}.png")
    win32gui.PostMessage(exp.wrapper_object().handle, 0x0010, 0, 0)


def verrouiller(chemins, duree):
    """Comme un antivirus qui garde les fichiers pour lui un instant : ouverts sans partage, puis rendus."""
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    poignees = [k.CreateFileW(str(c), 0x80000000, 0, None, 3, 0, None) for c in chemins]
    assert all(h not in (None, ctypes.c_void_p(-1).value) for h in poignees), ctypes.get_last_error()

    def rendre():
        time.sleep(duree)
        for h in poignees:
            k.CloseHandle(h)
    threading.Thread(target=rendre).start()


def fenetre_ouvrir(chemins, attente, captures, nom):
    """La vraie fenêtre « Ouvrir » : le dossier, puis les trois noms entre guillemets, puis Ouvrir."""
    fen = trouver_fenetre()
    champ = fen.child_window(class_name="Edit", control_id=1148)
    bouton = fen.child_window(class_name="Button", control_id=1)
    time.sleep(1)
    for _ in range(6):   # le dossier d'abord : la case se vide quand la fenêtre y est
        champ.set_edit_text(str(chemins[0].parent))
        bouton.click()
        time.sleep(1.2)
        if not champ.window_text():
            break
    for _ in range(4):
        champ.set_edit_text(" ".join(f'"{c.name}"' for c in chemins))
        time.sleep(attente)
        bouton.click()
        time.sleep(0.8)
        if not fen.exists(timeout=0):
            return
    raise RuntimeError("la fenêtre « Ouvrir » ne se ferme pas")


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
        page.wait_for_selector(".im-carte, .toast.erreur, .im-pas-partis", timeout=15000)
        etat = "APERÇU" if page.locator(".im-carte").count() else "ÉCHEC"
    except Exception:
        pass
    page.wait_for_timeout(700)
    messages = page.locator(".toast.erreur, .im-pas-partis").all_inner_texts()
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
        print("== 1. fichiers tenus par un autre programme au moment du choix", flush=True)
        nav = pw.chromium.launch(headless=False, channel="msedge")
        page = nav.new_page()
        obs = Observateur(page, url)
        page.goto(f"{url}/#/tableau-de-bord")
        for verrou in (0.7, 3, 6):
            for depart in ("tableau", "importer"):
                def choisir(page, cible, chemins):
                    with page.expect_file_chooser() as c:
                        page.click(cible)
                    page.wait_for_timeout(600)
                    verrouiller(chemins, verrou)
                    c.value.set_files([str(x) for x in chemins])
                essai(page, obs, url, f"verrou-{verrou}s", depart, fabriquer(telecharges), choisir, captures)
                page.wait_for_timeout(max(0, verrou * 1000 - 700))
        nav.close()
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
        for tour, (ordre, attente) in enumerate(((("tableau",), 1),), 1):
            lot = fabriquer(telecharges)
            for depart in ordre:
                def choisir(page, cible, chemins):
                    page.click(cible)
                    fenetre_ouvrir(chemins, attente, captures, f"reel-{tour}-{depart}")
                try:
                    essai(page, obs, url, f"reel-{tour}-attente-{attente}s", depart, lot, choisir, captures)
                except Exception:
                    traceback.print_exc()
        print("== 3. glisser-déposer depuis l'Explorateur", flush=True)
        for tour, ordre in enumerate((("tableau", "importer"), ("importer", "tableau")), 1):
            lot = fabriquer(telecharges)
            for depart in ordre:
                def choisir(page, cible, chemins):
                    glisser(page, obs, ".tb-imports" if depart == "tableau" else "#im-depot", chemins)
                try:
                    essai(page, obs, url, f"glisse-{tour}", depart, lot, choisir, captures)
                except Exception:
                    traceback.print_exc()
        nav.close()


if __name__ == "__main__":
    main()
    os._exit(0)
