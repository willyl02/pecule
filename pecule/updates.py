"""Mises à jour de Pécule, sur le canal stable ou bêta (repris de Foulée, sans jeton : le dépôt est public).

Installé par Pecule-Setup.exe (« exe ») : Pécule cherche sur GitHub la dernière version publiée du canal,
télécharge son installateur, vérifie son empreinte SHA-256, fait une sauvegarde, puis lance l'installateur en mode
silencieux ; il remplace le programme et relance Pécule. Lancé depuis le code source (« dev ») : git pull.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import requests

from . import __version__, config, db, sauvegardes

LOG = logging.getLogger("pecule.mises_a_jour")

REPO = "willyl02/pecule"
API = "https://api.github.com"
CANAUX = ("stable", "beta")
MOTIF = re.compile(r"^Pecule-Setup-(\d+\.\d+\.\d+(?:b\d+)?)\.exe$")
EMPREINTES = "SHA256SUMS.txt"
_VERSION = re.compile(r"^v?(\d+)\.(\d+)(?:\.(\d+))?(?:[-.]?(a|alpha|b|beta|rc)[-.]?(\d+)?)?$", re.IGNORECASE)
_RANG_PRE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "rc": 2}


class ErreurMiseAJour(ValueError):
    """Mise à jour impossible, expliquée en français."""


def lire_version(texte: str) -> tuple[int, int, int, int, int]:
    """« 0.4.0b1 » → (0, 4, 0, 1, 1). Une version finale passe après ses pré-versions."""
    m = _VERSION.match(texte.strip())
    if not m:
        raise ValueError(f"Version illisible : {texte}")
    majeure, mineure, correctif = int(m[1]), int(m[2]), int(m[3] or 0)
    if m[4]:
        return majeure, mineure, correctif, _RANG_PRE[m[4].lower()], int(m[5] or 0)
    return majeure, mineure, correctif, 9, 0


def mode() -> str:
    """« exe » (installé par Pecule-Setup.exe) ou « dev » (lancé depuis le code source)."""
    return "exe" if config.est_installe() and sys.platform == "win32" else "dev"


# ---------------------------------------------------------------- GitHub
def _get(url: str, *, binaire: bool = False, **kwargs) -> requests.Response:
    entetes = {"Accept": "application/octet-stream" if binaire else "application/vnd.github+json",
               "User-Agent": f"Pecule/{__version__}", "X-GitHub-Api-Version": "2022-11-28"}
    return requests.get(url, headers=entetes, **kwargs)


def _expliquer(reponse) -> ErreurMiseAJour:
    if reponse.status_code == 404:
        return ErreurMiseAJour("GitHub ne trouve pas le dépôt de Pécule (il est peut-être encore privé) : "
                               "réessaie plus tard.")
    if reponse.status_code == 403 and reponse.headers.get("X-RateLimit-Remaining") == "0":
        return ErreurMiseAJour("Trop de demandes à GitHub pour l'instant : réessaie dans une heure.")
    return ErreurMiseAJour(f"GitHub a répondu {reponse.status_code}.")


def publications() -> list[dict]:
    try:
        reponse = _get(f"{API}/repos/{REPO}/releases", params={"per_page": 30}, timeout=20)
    except requests.RequestException as exc:
        raise ErreurMiseAJour(f"GitHub injoignable ({exc.__class__.__name__}) : vérifie la connexion Internet.") from exc
    if reponse.status_code != 200:
        raise _expliquer(reponse)
    donnees = reponse.json()
    return donnees if isinstance(donnees, list) else []


def _nouveautes(texte: str | None) -> list[str]:
    """Les nouveautés d'une version, une par ligne, sans la mise en forme ; rien après une ligne « --- »."""
    lignes = []
    for ligne in (texte or "").splitlines():
        t = ligne.strip()
        if t.startswith("---"):
            break
        if not t or t.startswith("#") or t.startswith("<!--"):
            continue
        lignes.append(re.sub(r"^[-*+]\s+|\*\*|`", "", t))
    return lignes[:20]


def choisir(publiees: list[dict], canal: str) -> dict | None:
    """La version la plus récente du canal qui a bien son installateur et ses empreintes."""
    meilleure = None
    for pub in publiees:
        if pub.get("draft") or (pub.get("prerelease") and canal != "beta"):
            continue
        try:
            cle = lire_version(pub.get("tag_name", ""))
        except ValueError:
            continue
        actifs = pub.get("assets") or []
        installateur = next((a for a in actifs if MOTIF.match(a.get("name", ""))), None)
        empreintes = next((a for a in actifs if a.get("name") == EMPREINTES), None)
        if installateur and empreintes and (meilleure is None or cle > meilleure["cle"]):
            meilleure = {"cle": cle, "version": pub["tag_name"].lstrip("vV"), "publication": pub,
                         "installateur": installateur, "empreintes": empreintes}
    return meilleure


def check(canal: str) -> dict:
    """Compare la version installée à la dernière publiée sur le canal."""
    if canal not in CANAUX:
        raise ErreurMiseAJour(f"Canal inconnu : {canal}")
    meilleure = choisir(publications(), canal)
    installee = __version__
    if meilleure is None:
        return {"installee": installee, "disponible": None, "retard": False, "canal": canal, "nouveautes": [],
                "message": "Aucune version publiée sur ce canal pour l'instant."}
    retard = meilleure["cle"] > lire_version(installee)
    est_beta = bool(meilleure["publication"].get("prerelease"))
    if retard:
        beta = " (bêta)" if est_beta else ""
        message = f"Version {meilleure['version']}{beta} disponible."
    elif meilleure["cle"] < lire_version(installee) and canal == "stable":
        message = (f"Tu utilises une bêta ({installee}) : tu repasseras sur le canal stable dès qu'une version "
                   f"stable plus récente sortira (dernière : {meilleure['version']}).")
    else:
        message = f"Pécule est à jour (version {installee})."
    return {"installee": installee, "disponible": meilleure["version"], "retard": retard, "canal": canal, "beta": est_beta,
            "nouveautes": _nouveautes(meilleure["publication"].get("body")) if retard else [],
            "publiee_le": (meilleure["publication"].get("published_at") or "")[:10], "message": message,
            "_meilleure": meilleure}


def _empreinte_attendue(actif: dict, nom: str) -> str:
    reponse = _get(actif["url"], binaire=True, timeout=30)
    if reponse.status_code != 200:
        raise _expliquer(reponse)
    for ligne in reponse.text.splitlines():
        morceaux = ligne.strip().split()
        if len(morceaux) >= 2 and morceaux[-1].lstrip("*") == nom:
            return morceaux[0].lower()
    raise ErreurMiseAJour("Empreinte de l'installateur introuvable : mise à jour annulée par prudence.")


def download(meilleure: dict, dossier: Path, progression: Callable[[float], None] | None = None) -> Path:
    """Télécharge l'installateur et vérifie son empreinte SHA-256 avant de le garder."""
    actif = meilleure["installateur"]
    attendue = _empreinte_attendue(meilleure["empreintes"], actif["name"])
    cible = Path(dossier) / actif["name"]
    empreinte = hashlib.sha256()
    try:
        with _get(actif["url"], binaire=True, stream=True, timeout=60) as reponse:
            if reponse.status_code != 200:
                raise _expliquer(reponse)
            total = int(reponse.headers.get("Content-Length") or actif.get("size") or 0)
            fait = 0
            with open(cible, "wb") as sortie:
                for morceau in reponse.iter_content(chunk_size=256 * 1024):
                    sortie.write(morceau)
                    empreinte.update(morceau)
                    fait += len(morceau)
                    if progression and total:
                        progression(min(fait / total, 1.0))
    except requests.RequestException as exc:
        cible.unlink(missing_ok=True)
        raise ErreurMiseAJour(f"Téléchargement interrompu ({exc.__class__.__name__}) : réessaie.") from exc
    if empreinte.hexdigest() != attendue:
        cible.unlink(missing_ok=True)
        raise ErreurMiseAJour("Le fichier téléchargé ne correspond pas à son empreinte : mise à jour annulée.")
    return cible


def launch_installer(chemin: Path, conn: sqlite3.Connection | None = None) -> None:
    """Sauvegarde (sans elle, pas d'installation), puis l'installateur en mode silencieux ; il remplace le
    programme et relance Pécule."""
    propre = conn is None
    conn = conn or db.connecter(config.chemin_base())
    try:
        sauvegardes.sauvegarder(conn, "avant-mise-a-jour")
    finally:
        if propre:
            conn.close()
    journal = config.dossier_donnees() / "installation.log"
    options = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(chemin), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={journal}"],
                     creationflags=options, close_fds=True)


# ------------------------------------------------- sortie de l'application
_sortie: Callable[[], None] | None = None


def regler_sortie(fermer: Callable[[], None]) -> None:
    """L'application de bureau dit comment se fermer proprement avant une mise à jour."""
    global _sortie
    _sortie = fermer


def _sortir_bientot(delai: float = 2.0) -> None:
    def partir() -> None:
        if _sortie:
            _sortie()
            time.sleep(3)
        os._exit(0)  # libère les fichiers que l'installateur doit remplacer

    threading.Timer(delai, partir).start()


# ------------------------------------------------------- travail en cours
class Alerte:
    """L'alerte « Une nouvelle version est disponible ! » : la dernière vérification de chaque canal, gardée 3 heures
    (30 minutes après un échec) pour ne pas interroger GitHub à chaque page ; une vérification depuis les Réglages
    la remplace aussitôt."""

    DUREE, APRES_ECHEC = 3 * 3600, 30 * 60

    def __init__(self, horloge: Callable[[], float] = time.time, source: Callable[[str], dict] | None = None) -> None:
        self._horloge = horloge
        self._source = source   # par défaut, check (lu à l'appel)
        self._verrou = threading.Lock()
        self._cache: dict[str, tuple[float, dict | None]] = {}

    @staticmethod
    def _propre(info: dict) -> dict:
        return {k: v for k, v in info.items() if k not in ("_meilleure", "message")}

    def noter(self, canal: str, info: dict) -> None:
        with self._verrou:
            self._cache[canal] = (self._horloge() + self.DUREE, self._propre(info))

    def lire(self, canal: str) -> dict | None:
        """La dernière vérification du canal (GitHub est redemandé si elle a expiré) ; None si GitHub ne répond pas."""
        with self._verrou:
            garde = self._cache.get(canal)
        if garde and garde[0] > self._horloge():
            return dict(garde[1]) if garde[1] else None
        try:
            info = (self._source or check)(canal)
        except Exception as exc:   # hors ligne, GitHub limité… : l'alerte attendra la prochaine fois
            LOG.info("Alerte de mise à jour : %s", exc)
            with self._verrou:
                self._cache[canal] = (self._horloge() + self.APRES_ECHEC, None)
            return None
        self.noter(canal, info)
        return self._propre(info)


ALERTE = Alerte()


class Travail:
    """Vérification ou installation lancée depuis les Réglages, suivie par sondage."""

    def __init__(self) -> None:
        self._verrou = threading.Lock()
        self._etat: dict | None = None
        self._fil: threading.Thread | None = None

    def etat(self) -> dict | None:
        with self._verrou:
            return dict(self._etat) if self._etat else None

    def _regler(self, statut: str, message: str, **plus: object) -> None:
        with self._verrou:
            self._etat = {"statut": statut, "message": message, **plus}

    def lancer(self, action: str, canal: str) -> None:
        if self._fil and self._fil.is_alive():
            raise ErreurMiseAJour("Une vérification ou une installation est déjà en cours.")
        self._regler("en_cours", "C'est parti…")
        self._fil = threading.Thread(target=self._faire, args=(action, canal), name="pecule-mise-a-jour", daemon=True)
        self._fil.start()

    def _faire(self, action: str, canal: str) -> None:
        try:
            self._regler("en_cours", "Recherche d'une nouvelle version sur GitHub…", canal=canal)
            info = check(canal)
            ALERTE.noter(canal, info)
            meilleure = info.pop("_meilleure", None)
            message = info.pop("message")
            if action == "verifier" or not info["retard"] or meilleure is None:
                self._regler("verifie", message, **info)
                return
            dossier = Path(tempfile.mkdtemp(prefix="pecule-maj-"))
            self._regler("en_cours", f"Téléchargement de Pécule {info['disponible']}…", **info)
            chemin = download(meilleure, dossier, progression=lambda f: self._regler(
                "en_cours", f"Téléchargement de Pécule {info['disponible']} : {int(f * 100)} %", **info))
            self._regler("en_cours", "Sauvegarde avant la mise à jour…", **info)
            launch_installer(chemin)
            self._regler("termine", f"Installation de Pécule {info['disponible']} : l'application redémarre toute "
                                    "seule…", **info)
            _sortir_bientot()
        except (ErreurMiseAJour, sauvegardes.SauvegardeImpossible) as exc:
            self._regler("erreur", str(exc), canal=canal)
        except Exception as exc:  # toute erreur doit apparaître dans les Réglages
            LOG.exception("Mise à jour impossible")
            self._regler("erreur", f"Erreur inattendue : {exc}")


TRAVAIL = Travail()
