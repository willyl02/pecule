"""Pécule sur ton téléphone : sur le PC, Tailscale relaie l'interface vers les appareils du foyer.

Pécule n'écoute que le PC lui-même (127.0.0.1). « tailscale serve » ouvre une adresse HTTPS privée
(https://mon-pc.tail1234.ts.net), joignable seulement par les appareils du réseau Tailscale (et ceux avec qui le PC
est partagé), et la relaie vers Pécule : la liaison est chiffrée, et Tailscale dit qui se connecte (en-tête
Tailscale-User-Login). Il reste à accepter ce nom (l'en-tête Host) : l'API le garde dans meta « nom_tailscale »,
que securite.py lit. Si Tailscale exige des droits d'administrateur, Windows le demande. (Repris de Foulée.)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import config

TELECHARGEMENT = "https://tailscale.com/download"
CONSOLE_DNS = "https://login.tailscale.com/admin/dns"
CONSOLE_MACHINES = "https://login.tailscale.com/admin/machines"
DELAI = 20
REFUS = ("access denied", "accès refusé", "acces refuse", "permission denied", "must be root", "operator", "sudo")


class ErreurTelephone(ValueError):
    """Refus expliqué en français (Tailscale absent, pas connecté, HTTPS pas activé…)."""


def programme() -> str | None:
    """Le programme « tailscale » : PECULE_TAILSCALE (tests), le PATH, puis le dossier d'installation Windows."""
    impose = os.environ.get("PECULE_TAILSCALE")
    if impose:
        return impose if Path(impose).exists() else None
    trouve = shutil.which("tailscale")
    if trouve:
        return trouve
    if sys.platform == "win32":  # pragma: no cover - Windows
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), r"C:\Program Files"):
            chemin = Path(base or "") / "Tailscale" / "tailscale.exe"
            if base and chemin.exists():
                return str(chemin)
    return None


def _sans_fenetre() -> dict:
    # Sous Windows, pas de fenêtre noire qui clignote à chaque appel
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}


def lancer(*args: str, delai: int = DELAI) -> tuple[int, str]:
    exe = programme()
    if not exe:
        raise ErreurTelephone("Tailscale n'est pas installé sur ce PC.")
    try:
        fait = subprocess.run([exe, *args], capture_output=True, text=True, timeout=delai, **_sans_fenetre())
    except subprocess.TimeoutExpired as exc:
        raise ErreurTelephone("Tailscale ne répond pas : vérifie qu'il est lancé (son icône près de l'horloge).") from exc
    except OSError as exc:
        raise ErreurTelephone(f"Impossible de lancer Tailscale : {exc}") from exc
    return fait.returncode, (fait.stdout or "") + (fait.stderr or "")


def _json(*args: str) -> dict:
    _, sortie = lancer(*args)
    try:
        return json.loads(sortie[sortie.index("{"):]) if "{" in sortie else {}
    except ValueError:
        return {}


def port() -> int:
    return config.port()


def _relaie(serve: dict, nom: str, voulu: int) -> bool:
    """La configuration de « tailscale serve » relaie-t-elle https://<nom>/ vers Pécule ?"""
    for hote, site in (serve.get("Web") or {}).items():
        if hote.split(":", 1)[0].rstrip(".") != nom:
            continue
        for relais in (site.get("Handlers") or {}).values():
            cible = str(relais.get("Proxy") or "").rstrip("/")
            if cible.endswith(f":{voulu}") and any(h in cible for h in ("127.0.0.1", "localhost")):
                return True
    return False


def status() -> dict:
    """Où on en est : Tailscale installé, connecté, HTTPS activé, relais en place."""
    info = {"installe": False, "connecte": False, "https": False, "actif": False, "nom": None, "adresse": None,
            "telechargement": TELECHARGEMENT, "console_dns": CONSOLE_DNS, "console_machines": CONSOLE_MACHINES,
            "port": port()}
    if not programme():
        return info
    info["installe"] = True
    etat = _json("status", "--json")
    info["connecte"] = etat.get("BackendState") == "Running"
    nom = str((etat.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if not info["connecte"] or not nom:
        return info
    info["nom"] = nom
    info["adresse"] = f"https://{nom}/"
    info["https"] = nom in [str(d).rstrip(".") for d in etat.get("CertDomains") or []]
    info["actif"] = _relaie(_json("serve", "status", "--json"), nom, port())
    return info


def _refuse(sortie: str) -> bool:
    bas = sortie.lower()
    return any(mot in bas for mot in REFUS)


def _serve(*args: str) -> None:
    """« tailscale serve … » ; si Tailscale exige l'administrateur, Windows le demande (UAC)."""
    code, sortie = lancer("serve", *args)
    if code != 0 and "--yes" in args and "flag provided but not defined" in sortie:
        args = tuple(a for a in args if a != "--yes")  # Tailscale trop ancien pour --yes
        code, sortie = lancer("serve", *args)
    if code == 0:
        return
    if _refuse(sortie) and sys.platform == "win32":  # pragma: no cover - Windows
        _en_administrateur("serve", *args)
        return
    raise ErreurTelephone(f"Tailscale a refusé : {sortie.strip()[:300] or f'code {code}'}")


def _en_administrateur(*args: str) -> None:  # pragma: no cover - Windows
    exe = programme()
    liste = ",".join("'" + a.replace("'", "''") + "'" for a in args)
    script = (f"$p = Start-Process -FilePath '{exe}' -ArgumentList {liste} -Verb RunAs -WindowStyle Hidden "
              f"-Wait -PassThru; exit $p.ExitCode")
    try:
        fait = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=180, **_sans_fenetre())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ErreurTelephone("Windows n'a pas pu demander l'autorisation d'administrateur.") from exc
    if fait.returncode != 0:
        raise ErreurTelephone("Autorisation refusée : sans elle, Tailscale ne peut pas relayer Pécule. Réessaie et "
                              "réponds « Oui ».")


def enable() -> dict:
    """Ouvre le relais (s'il n'est pas déjà en place) ; rend le statut, avec le nom à accepter."""
    info = status()
    if not info["installe"]:
        raise ErreurTelephone("Installe d'abord Tailscale sur ce PC (tailscale.com/download), puis connecte-toi.")
    if not info["connecte"]:
        raise ErreurTelephone("Tailscale n'est pas connecté : ouvre-le (son icône près de l'horloge) et connecte-toi.")
    if not info["https"]:
        raise ErreurTelephone("Active d'abord les certificats HTTPS de ton réseau Tailscale : console Tailscale → DNS → "
                              "« Enable HTTPS ».")
    if not info["actif"]:
        _serve("--bg", "--yes", str(info["port"]))
        info = status()
        if not info["actif"]:
            raise ErreurTelephone("Tailscale n'a pas pris le relais : réessaie dans un instant.")
    return info


def disable() -> dict:
    info = status()
    if info["actif"]:
        _serve("--https=443", "off")
    return status()
