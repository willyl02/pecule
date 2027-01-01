"""Le service qui parle à la banque (Enable Banking, gratuit pour ses propres comptes, lecture seule) : la clé du foyer et
les appels. La clé est rangée dans un fichier du dossier de données, chiffrée par la session Windows, jamais dans la base
(elle ne part donc pas dans les sauvegardes) ; ni elle ni une réponse de la banque ne sont écrites dans un journal technique.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import jwt
import requests

from . import config

ORIGINE = "https://api.enablebanking.com"
FICHIER = "banque-cle.json"
DELAI = 60
_IDENTIFIANT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


class ErreurBanque(ValueError):
    """Une erreur à montrer telle quelle. `genre` : « cle », « limite », « fin » (autorisation finie) ou « autre »."""

    def __init__(self, texte: str, genre: str = "autre"):
        super().__init__(texte)
        self.genre = genre


# --------------------------------------------------------------- la clé, au repos
def _dpapi(octets: bytes, proteger: bool) -> bytes:  # pragma: no cover - Windows
    """Chiffre ou déchiffre avec la clé de la session Windows : le fichier copié ailleurs ne sert à rien."""
    import ctypes
    from ctypes import wintypes

    class Bloc(ctypes.Structure):
        _fields_ = [("taille", wintypes.DWORD), ("donnees", ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    fonction = crypt32.CryptProtectData if proteger else crypt32.CryptUnprotectData
    fonction.argtypes = [ctypes.POINTER(Bloc), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                         wintypes.DWORD, ctypes.POINTER(Bloc)]
    fonction.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    tampon = ctypes.create_string_buffer(octets, len(octets))
    entree, sortie = Bloc(len(octets), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), Bloc()
    if not fonction(ctypes.byref(entree), None, None, None, None, 1, ctypes.byref(sortie)):   # 1 : sans fenêtre
        raise OSError(ctypes.get_last_error(), "protection des données Windows")
    try:
        return ctypes.string_at(sortie.donnees, sortie.taille)
    finally:
        kernel32.LocalFree(ctypes.cast(sortie.donnees, ctypes.c_void_p))


def _ranger(octets: bytes) -> dict:
    windows = sys.platform == "win32"
    return {"protection": "windows" if windows else "fichier",
            "cle": base64.b64encode(_dpapi(octets, True) if windows else octets).decode("ascii")}


def _sortir(range_: dict) -> bytes:
    octets = base64.b64decode(range_["cle"])
    return _dpapi(octets, False) if range_.get("protection") == "windows" else octets


def _fichier() -> Path:
    return config.dossier_donnees() / FICHIER


def _lire() -> dict | None:
    try:
        contenu = json.loads(_fichier().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return contenu if isinstance(contenu, dict) and contenu.get("cle") and contenu.get("application") else None


def _ecrire(contenu: dict) -> None:
    fichier = _fichier()
    provisoire = fichier.with_suffix(".tmp")
    with os.fdopen(os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(contenu, f)
    os.replace(provisoire, fichier)


# ------------------------------------------------------------------- les appels
class Api:
    """Un appel signé par la clé (jeton d'une heure)."""

    def __init__(self, application: str, cle: bytes):
        self._application, self._cle = application, cle
        self._jeton, self._expire = "", 0

    def _entetes(self) -> dict:
        maintenant = int(time.time())
        if maintenant > self._expire - 60:
            self._expire = maintenant + 3600
            self._jeton = jwt.encode({"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": maintenant,
                                      "exp": self._expire}, self._cle, algorithm="RS256",
                                     headers={"kid": self._application})
        return {"Authorization": f"Bearer {self._jeton}"}

    def appel(self, methode: str, chemin: str, **options) -> dict:
        try:
            r = requests.request(methode, ORIGINE + chemin, headers=self._entetes(), timeout=DELAI, **options)
        except requests.RequestException:
            raise ErreurBanque("Enable Banking ne répond pas : vérifie ta connexion à internet, puis réessaie.") from None
        if r.ok:
            try:
                return r.json() if r.content else {}
            except ValueError:
                raise ErreurBanque("Enable Banking a répondu quelque chose d'illisible : réessaie plus tard.") from None
        raise _erreur(r, chemin)


def _erreur(r, chemin: str) -> ErreurBanque:
    try:
        corps = r.json()
    except ValueError:
        corps = {}
    code = str(corps.get("error") or corps.get("code") or "") if isinstance(corps, dict) else ""
    code = code.upper() if re.fullmatch(r"\w{1,60}", code) else ""
    if r.status_code == 429 or "RATE_LIMIT" in code:
        return ErreurBanque("La banque ne permet que quelques lectures par jour, et elles sont faites : Pécule réessaiera"
                            " plus tard.", "limite")
    de_session = chemin.startswith(("/accounts/", "/sessions/"))
    if "SESSION" in code or "CONSENT" in code or (de_session and r.status_code in (401, 403, 404)):
        return ErreurBanque("L'autorisation donnée à la banque est finie : renouvelle-la.", "fin")
    if r.status_code in (401, 403):
        return ErreurBanque("Enable Banking refuse cette clé : vérifie que l'application existe toujours, ou donne une nouvelle"
                            " clé.", "cle")
    return ErreurBanque(f"Enable Banking a répondu une erreur ({r.status_code}{' ' + code if code else ''}) : réessaie plus"
                        " tard.")


fabrique = Api             # remplacée dans les tests : aucune banque n'est appelée


def api() -> Api:
    range_ = _lire()
    if range_ is None:
        raise ErreurBanque("Donne d'abord à Pécule la clé d'Enable Banking.", "cle")
    try:
        cle = _sortir(range_)
    except (OSError, ValueError):
        raise ErreurBanque("La clé ne s'ouvre pas sur cette session Windows : donne-la de nouveau.", "cle") from None
    return fabrique(range_["application"], cle)


# --------------------------------------------------------------- donner la clé
def _application(client: Api) -> dict:
    d = client.appel("GET", "/application")
    return {"nom": str(d.get("name") or ""), "active": bool(d.get("active", True)),
            "retours": [str(u) for u in d.get("redirect_urls") or []]}


def etat() -> dict:
    """Ce que l'écran a le droit de savoir : jamais la clé."""
    range_ = _lire() or {}
    return {"configuree": bool(range_), "nom": range_.get("nom", ""), "active": bool(range_.get("active")),
            "retours": range_.get("retours", [])}


def verifier() -> dict:
    """Redemande l'état de l'application (comptes reliés ou non, adresses de retour) et le retient."""
    d = _application(api())
    _ecrire({**_lire(), **d})
    return etat()


def enregistrer_cle(nom_fichier: str, contenu: str) -> dict:
    """La clé .pem telle que téléchargée : le nom du fichier est l'identifiant de l'application."""
    trouve = _IDENTIFIANT.search(nom_fichier or "")
    if not trouve:
        raise ValueError("Le nom du fichier doit rester celui du téléchargement (une suite de lettres et de chiffres, puis"
                         " .pem) : c'est lui qui dit de quelle application il s'agit.")
    cle = (contenu or "").strip().encode("utf-8") + b"\n"
    try:
        jwt.encode({}, cle, algorithm="RS256")
    except Exception:          # selon ce qui cloche, la bibliothèque lève des erreurs très différentes
        raise ValueError("Ce fichier n'est pas une clé privée : prends le fichier .pem téléchargé à la création de"
                         " l'application.") from None
    application = trouve.group(0).lower()
    d = _application(fabrique(application, cle))        # refusée : rien n'est gardé
    _ecrire({"application": application, **_ranger(cle), **d})
    return etat()


def oublier_cle() -> None:
    _fichier().unlink(missing_ok=True)
