"""Application de bureau : Rubaro tourne en arrière-plan, avec son icône près de l'horloge (repris de Foulée).

C'est ce que lancent le menu Démarrer, le raccourci du Bureau et l'ouverture de session (« pecule ») :
- l'interface tourne dans ce processus, sur http://127.0.0.1:8771 (ce PC seulement ; Tailscale la relaie vers les
  téléphones, voir telephone.py) ;
- l'icône près de l'horloge : Ouvrir Rubaro, Sauvegarder maintenant, Lancer au démarrage de Windows, Quitter ;
- une sauvegarde par jour d'utilisation (au démarrage, puis chaque heure si le PC reste allumé) ;
- une seule copie à la fois : relancer Rubaro ouvre simplement l'interface.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__, config, db, sauvegardes, updates

LOG = logging.getLogger("pecule.bureau")

MUTEX = "Local\\Pecule"
FICHIER_INSTANCE = "instance.json"
CLE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
CLE_APPROUVE = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALEUR_RUN = "Pecule"
VERIFIER_SAUVEGARDE = 3600   # secondes : la sauvegarde du jour est vérifiée chaque heure
NAVIGATEURS_APPLI = (("Microsoft", "Edge", "msedge.exe"), ("Google", "Chrome", "chrome.exe"))


def url_pour(port: int, page: str = "") -> str:
    """L'adresse de l'interface ; `page` est une route de l'interface (« reglages?section=telephone »)."""
    return f"http://127.0.0.1:{port}/" + (f"#/{page.lstrip('#/')}" if page else "")


# ------------------------------------------------------------ une seule copie
def nom_du_verrou() -> str:
    """Le verrou système ; propre au dossier de données quand il est imposé (démo, tests)."""
    impose = os.environ.get("PECULE_DATA")
    if not impose:
        return MUTEX
    return f"{MUTEX}-{hashlib.sha1(os.path.abspath(impose).encode()).hexdigest()[:12]}"


class InstanceUnique:
    """Un « mutex » nommé sous Windows, un fichier verrouillé ailleurs."""

    def __init__(self) -> None:
        self._poignee = None
        self._fichier = None

    def acquerir(self) -> bool:
        if sys.platform == "win32":  # pragma: no cover - Windows
            import ctypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            poignee = kernel32.CreateMutexW(None, False, nom_du_verrou())
            if not poignee:
                return True  # impossible de vérifier : on ne bloque pas
            if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                kernel32.CloseHandle(ctypes.c_void_p(poignee))
                return False
            self._poignee = poignee
            return True
        import fcntl

        fichier = open(config.dossier_donnees() / "pecule.lock", "w")  # reste ouvert : le verrou dure avec l'appli
        try:
            fcntl.flock(fichier, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fichier.close()
            return False
        self._fichier = fichier
        return True

    def liberer(self) -> None:
        if self._poignee:  # pragma: no cover - Windows
            import ctypes

            ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(self._poignee))
            self._poignee = None
        if self._fichier:
            self._fichier.close()
            self._fichier = None


def fichier_instance() -> Path:
    return config.dossier_donnees() / FICHIER_INSTANCE


def lire_instance() -> dict | None:
    """Où tourne la copie déjà lancée (numéro de processus, port)."""
    try:
        donnees = json.loads(fichier_instance().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return donnees if isinstance(donnees, dict) and isinstance(donnees.get("port"), int) else None


def ecrire_instance(port: int) -> None:
    chemin = fichier_instance()
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_text(json.dumps({"pid": os.getpid(), "port": port, "version": __version__}), encoding="utf-8")
    os.replace(temporaire, chemin)


def effacer_instance() -> None:
    info = lire_instance()
    if info and info.get("pid") == os.getpid():
        fichier_instance().unlink(missing_ok=True)


def quitter_copie_en_cours(attente: float = 20) -> bool:
    """Demande à la copie lancée de se fermer et attend qu'elle l'ait fait (l'installateur, avant de remplacer le
    programme). Rend False si rien ne tournait ou si elle ne s'est pas fermée à temps."""
    import urllib.error
    import urllib.request

    info = lire_instance()
    if info is None:
        return False
    demande = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/app/quitter", data=b"", method="POST",
                                     headers={"X-Pecule": "1"})
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(demande, timeout=5).close()
    except (urllib.error.URLError, OSError):
        LOG.info("Aucune copie de Rubaro ne répond sur le port %s", info["port"])
        return False
    limite = time.monotonic() + attente
    while time.monotonic() < limite:
        if lire_instance() is None:
            return True
        time.sleep(0.2)
    return False


# ------------------------------------------------- ouvrir l'interface
def navigateur_appli() -> str | None:
    """Edge (toujours là sous Windows 10 et 11), sinon Chrome ; PECULE_NAVIGATEUR_APP pour les tests."""
    impose = os.environ.get("PECULE_NAVIGATEUR_APP")
    if impose is not None:
        return impose if impose and Path(impose).exists() else None
    if sys.platform != "win32":
        return None
    bases = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432", "LOCALAPPDATA")]
    for editeur, produit, exe in NAVIGATEURS_APPLI:  # pragma: no cover - Windows
        trouve = _chemin_appli(exe)
        if trouve:
            return trouve
        for base in filter(None, bases):
            chemin = Path(base) / editeur / produit / "Application" / exe
            if chemin.exists():
                return str(chemin)
    return None


def _chemin_appli(exe: str) -> str | None:  # pragma: no cover - Windows
    try:
        import winreg

        for racine in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(racine, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as cle:
                    valeur = winreg.QueryValue(cle, None)
                if valeur and Path(valeur.strip('"')).exists():
                    return valeur.strip('"')
            except OSError:
                continue
    except ImportError:
        pass
    return None


def ouvrir_url(url: str) -> None:
    """Dans une fenêtre à part (mode application d'Edge, sans barre d'adresse ni onglets), sinon le navigateur."""
    exe = navigateur_appli()
    if exe:
        try:
            options = {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)} if sys.platform == "win32" else {}
            subprocess.Popen([exe, f"--app={url}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, **options)
            return
        except OSError as exc:
            LOG.warning("Fenêtre à part impossible (%s) : onglet du navigateur à la place", exc)
    webbrowser.open(url)


# ------------------------------------------------------------------- réseau
def reserver_port(prefere: int, essais: int = 20) -> socket.socket:
    """Réserve un port sur 127.0.0.1 : le port habituel, sinon un des suivants s'il est pris (0 : au hasard)."""
    for port in ([0] if prefere == 0 else range(prefere, prefere + essais)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows : personne d'autre sur ce port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((config.HOTE, port))
        except OSError:
            sock.close()
            continue
        return sock
    raise OSError(f"Aucun port libre entre {prefere} et {prefere + essais - 1} : un autre programme les occupe.")


class ServeurWeb:
    """L'interface (uvicorn) dans un fil d'exécution à part."""

    def __init__(self, app, sock: socket.socket) -> None:
        import uvicorn

        # log_config=None : les messages vont dans le journal de Rubaro (pas de console ici)
        self.serveur = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="warning", access_log=False,
                                                     proxy_headers=False, lifespan="off"))
        self.fil = threading.Thread(target=self.serveur.run, kwargs={"sockets": [sock]}, name="pecule-web",
                                    daemon=True)

    def demarrer(self, delai: float = 30) -> None:
        self.fil.start()
        limite = time.monotonic() + delai
        while not self.serveur.started:
            if not self.fil.is_alive() or time.monotonic() > limite:
                raise RuntimeError("L'interface n'a pas pu démarrer (voir le journal pecule.log).")
            time.sleep(0.05)

    def arreter(self) -> None:
        self.serveur.should_exit = True
        if self.fil.is_alive() and threading.current_thread() is not self.fil:
            self.fil.join(10)


# ------------------------------------------------- démarrage avec Windows
def executable_sans_console() -> str:
    """Le programme à lancer sans fenêtre noire : Pecule.exe (installé), sinon pythonw.exe."""
    executable = Path(sys.executable)
    for nom in ("Pecule.exe", "pythonw.exe"):
        candidat = executable.with_name(nom)
        if candidat.exists():
            return str(candidat)
    return str(executable)


def commande_demarrage() -> str:
    return subprocess.list2cmdline([executable_sans_console(), "-m", "pecule", "--at-login"])


def demarrage_possible() -> bool:
    return sys.platform == "win32" and not config.est_demo()


def demarrage_actif() -> bool:  # pragma: no cover - Windows
    """Rubaro se lance-t-il à l'ouverture de session (et Windows ne l'a-t-il pas désactivé) ?"""
    if not demarrage_possible():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_RUN) as cle:
            valeur, _ = winreg.QueryValueEx(cle, VALEUR_RUN)
    except OSError:
        return False
    if not valeur:
        return False
    try:  # désactivé depuis le Gestionnaire des tâches (onglet « Démarrage ») ?
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_APPROUVE) as cle:
            etat, _ = winreg.QueryValueEx(cle, VALEUR_RUN)
        return not (isinstance(etat, bytes) and etat and etat[0] % 2 == 1)
    except OSError:
        return True


def regler_demarrage(actif: bool) -> None:  # pragma: no cover - Windows
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE_RUN) as cle:
        if actif:
            winreg.SetValueEx(cle, VALEUR_RUN, 0, winreg.REG_SZ, commande_demarrage())
        else:
            try:
                winreg.DeleteValue(cle, VALEUR_RUN)
            except FileNotFoundError:
                pass
    try:  # on efface aussi un éventuel « désactivé » du Gestionnaire des tâches
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_APPROUVE, 0, winreg.KEY_SET_VALUE) as cle:
            winreg.DeleteValue(cle, VALEUR_RUN)
    except OSError:
        pass


# ------------------------------------------------- sauvegarde du jour
def sauvegarde_quotidienne(chemin_base: Path, avertir: Callable[[str], None] | None = None) -> Path | None:
    """La sauvegarde du jour si elle n'est pas encore faite ; un échec est signalé, jamais bloquant."""
    conn = db.connecter(chemin_base)
    try:
        return sauvegardes.sauvegarde_du_jour(conn)
    except sauvegardes.SauvegardeImpossible as exc:
        LOG.warning("Sauvegarde du jour impossible : %s", exc)
        if avertir:
            avertir(f"Sauvegarde du jour impossible : {exc}")
        return None
    finally:
        conn.close()


class SauvegardeQuotidienne:
    """Au démarrage, puis chaque heure : le PC reste allumé des jours, il faut une sauvegarde par jour."""

    def __init__(self, chemin_base: Path, avertir: Callable[[str], None], periode: float = VERIFIER_SAUVEGARDE):
        self.chemin_base, self.avertir, self.periode = chemin_base, avertir, periode
        self.arrete = threading.Event()
        self.fil = threading.Thread(target=self._boucle, name="pecule-sauvegarde", daemon=True)
        self._signale = None   # un avertissement par jour, pas un par heure

    def _boucle(self) -> None:
        while not self.arrete.is_set():
            try:
                sauvegarde_quotidienne(self.chemin_base, self._avertir_une_fois)
            except Exception:  # la sauvegarde automatique ne doit jamais arrêter l'application
                LOG.exception("Sauvegarde du jour impossible")
            if self.arrete.wait(self.periode):
                return

    def _avertir_une_fois(self, message: str) -> None:
        jour = time.strftime("%Y-%m-%d")
        if self._signale != jour:
            self._signale = jour
            self.avertir(message)

    def demarrer(self) -> None:
        self.fil.start()

    def arreter(self) -> None:
        self.arrete.set()
        if self.fil.is_alive() and threading.current_thread() is not self.fil:
            self.fil.join(30)


# --------------------------------------------------------------- l'appli
def afficher_erreur(message: str) -> None:
    """Message visible même sans console (lancement depuis le menu Démarrer)."""
    LOG.error(message)
    if sys.platform == "win32":  # pragma: no cover - Windows
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Rubaro", 0x10 | 0x40000)  # erreur, premier plan
    else:
        print(message, file=sys.stderr)


def icone_disponible() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import pystray  # noqa: F401
    except Exception:  # bibliothèque absente ou cassée : l'interface reste utilisable
        LOG.exception("Icône près de l'horloge indisponible")
        return False
    return True


class Bureau:
    def __init__(self, *, port: int = config.PORT, ouvrir: bool = True, icone: bool = True,
                 apres_mise_a_jour: bool = False) -> None:
        self.port_prefere = port
        self.ouvrir = ouvrir
        self.avec_icone = icone
        self.apres_mise_a_jour = apres_mise_a_jour
        self.port: int | None = None
        self.web: ServeurWeb | None = None
        self.icone = None
        self.sauvegarde: SauvegardeQuotidienne | None = None
        self.pret = threading.Event()
        self._arrete = threading.Event()
        self._verrou = threading.Lock()

    def url(self, page: str = "") -> str:
        return url_pour(self.port or self.port_prefere, page)

    def ouvrir_interface(self, page: str = "") -> None:
        ouvrir_url(self.url(page))

    def notifier(self, message: str) -> None:
        LOG.info("Notification : %s", message)
        if self.icone is not None:
            try:
                self.icone.notify(message, "Rubaro")
            except Exception:  # notifications coupées dans Windows : sans importance
                LOG.debug("Notification impossible", exc_info=True)

    def sauvegarder_maintenant(self) -> None:
        def faire() -> None:
            conn = db.connecter(config.chemin_base())
            try:
                copie = sauvegardes.sauvegarder(conn, "manuelle")
                self.notifier(f"Sauvegarde faite : {copie.name}")
            except sauvegardes.SauvegardeImpossible as exc:
                self.notifier(f"Sauvegarde impossible : {exc}")
            finally:
                conn.close()
        threading.Thread(target=faire, name="pecule-sauvegarde-bouton", daemon=True).start()

    def basculer_demarrage(self) -> None:  # pragma: no cover - Windows
        try:
            regler_demarrage(not demarrage_actif())
        except OSError as exc:
            self.notifier(f"Réglage impossible : {exc}")

    def arreter(self) -> None:
        """Arrête tout proprement (menu Quitter, mise à jour, désinstallation)."""
        with self._verrou:
            if self._arrete.is_set():
                return
            self._arrete.set()
        LOG.info("Arrêt de Rubaro")
        if self.sauvegarde:
            self.sauvegarde.arreter()
        if self.web:
            self.web.arreter()
        if self.icone is not None:
            try:
                self.icone.stop()
            except Exception:
                LOG.debug("Icône déjà fermée", exc_info=True)

    def lancer(self) -> int:
        from .web.app import create_app

        sock = reserver_port(self.port_prefere)
        self.port = sock.getsockname()[1]
        os.environ["PECULE_PORT"] = str(self.port)   # telephone.py relaie ce port-là
        app = create_app()
        app.state.quitter = self.arreter
        updates.regler_sortie(self.arreter)   # une mise à jour ferme Rubaro proprement
        self.web = ServeurWeb(app, sock)
        self.web.demarrer()
        ecrire_instance(self.port)
        LOG.info("Rubaro %s prêt sur %s", __version__, self.url())
        self.sauvegarde = SauvegardeQuotidienne(config.chemin_base(), self.notifier)
        self.sauvegarde.demarrer()
        from . import assistant, banque
        assistant.PLANIFICATEUR.demarrer(config.chemin_base())   # l'analyse du bilan faite toute seule, si réglée
        banque.LECTEUR.demarrer(config.chemin_base())            # la banque lue toute seule, si elle est reliée
        self.pret.set()
        if self.ouvrir:
            self.ouvrir_interface()
        try:
            if self.avec_icone and icone_disponible():
                try:
                    self._icone()  # rend la main quand on quitte
                except Exception:  # session sans bureau, Explorer redémarré… : on continue sans icône
                    LOG.exception("Icône près de l'horloge impossible : Rubaro continue sans elle")
                    self.icone = None
            while not self._arrete.wait(0.5):
                pass
        finally:
            self.arreter()
            effacer_instance()
        return 0

    def _icone(self) -> None:  # pragma: no cover - Windows
        import pystray

        from .icone import dessiner

        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir Rubaro", lambda icone, item: self.ouvrir_interface(), default=True),
            pystray.MenuItem("Sauvegarder maintenant", lambda icone, item: self.sauvegarder_maintenant()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Lancer au démarrage de Windows", lambda icone, item: self.basculer_demarrage(),
                             checked=lambda item: demarrage_actif(), visible=demarrage_possible()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter Rubaro", lambda icone, item: self.arreter()),
        )
        titre = f"Rubaro {__version__}" + (" — démo" if config.est_demo() else "")
        self.icone = pystray.Icon("Pecule", dessiner(64), titre, menu)

        def pret(icone) -> None:
            icone.visible = True
            if self.apres_mise_a_jour:
                self.notifier(f"Rubaro {__version__} est installé.")

        self.icone.run(setup=pret)


def journaliser() -> None:
    """Le journal de l'application : pecule.log dans le dossier de données (pas de console sous pythonw)."""
    racine = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in racine.handlers):
        return
    gestionnaire = RotatingFileHandler(config.dossier_donnees() / "pecule.log", maxBytes=1_000_000, backupCount=3,
                                       encoding="utf-8")
    gestionnaire.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    racine.addHandler(gestionnaire)
    racine.setLevel(logging.INFO)


def main(*, port: int, at_login: bool, after_update: bool, no_browser: bool, no_tray: bool) -> int:
    journaliser()
    instance = InstanceUnique()
    if not instance.acquerir():
        # Déjà lancé : on se contente d'ouvrir l'interface de la copie qui tourne
        if not (at_login or after_update or no_browser):
            info = lire_instance()
            ouvrir_url(url_pour(info["port"] if info else port))
        return 0
    try:
        return Bureau(port=port, ouvrir=not (at_login or after_update or no_browser), icone=not no_tray,
                      apres_mise_a_jour=after_update).lancer()
    except Exception as exc:
        LOG.exception("Rubaro n'a pas pu démarrer")
        afficher_erreur(f"Rubaro n'a pas pu démarrer :\n\n{exc}\n\nDétails dans "
                        f"{config.dossier_donnees() / 'pecule.log'}")
        return 1
    finally:
        instance.liberer()
