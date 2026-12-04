"""Sauvegardes de la base et restauration.

Une sauvegarde est une copie cohérente de la base (API de sauvegarde de SQLite, sûre pendant que Pécule tourne),
en un seul fichier `pecule-AAAAMMJJ-HHMMSS-<motif>.db` du dossier des sauvegardes. On en fait une avant chaque
import, reprise, restauration et mise à jour, et une par jour d'utilisation ; les plus anciennes sont effacées
au-delà du nombre à conserver (20 par défaut).

Restaurer : Pécule vérifie que le fichier est bien une de ses bases, sauvegarde l'état actuel, recopie la
sauvegarde dans la base ouverte puis la met à niveau (migrations). Pendant la recopie, les autres requêtes
attendent (VERROU).
"""
from __future__ import annotations

import errno
import os
import re
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from . import actions, db
from .db import sans_accents, transaction

CONSERVEES = 20
MAX_CONSERVEES = 365
VERROU = threading.Lock()
"""Tenu pendant une restauration : le garde des requêtes attend qu'il soit libre avant d'ouvrir la base."""

# pecule-20260304-091500-manuelle.db ; une 2e dans la même seconde : pecule-20260304-091500_2-manuelle.db
_NOM = re.compile(r"^pecule-(\d{8})-(\d{6})(?:_(\d+))?-([a-z0-9-]+)\.db$")


class SauvegardeImpossible(Exception):
    """Le dossier des sauvegardes est introuvable, en lecture seule, ou le disque est plein."""


# =================================================================== réglages
def _meta(conn: sqlite3.Connection, cle: str) -> str | None:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return ligne[0] if ligne and ligne[0] else None


def _ecrire_meta(conn: sqlite3.Connection, cle: str, valeur: str) -> None:
    conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
                 (cle, valeur))


def dossier(conn: sqlite3.Connection) -> Path:
    choisi = _meta(conn, "dossier_sauvegardes")
    return Path(choisi) if choisi else Path.home() / "Documents" / "Pécule" / "Sauvegardes"


def conservees(conn: sqlite3.Connection) -> int:
    try:
        n = int(_meta(conn, "sauvegardes_conservees") or CONSERVEES)
    except ValueError:
        return CONSERVEES
    return n if 1 <= n <= MAX_CONSERVEES else CONSERVEES


def regler(conn: sqlite3.Connection, personne_id: int | None, *, dossier: str | None = None,
           conservees: int | None = None) -> None:
    """Change le dossier (chemin complet, où Pécule peut écrire) et / ou le nombre de sauvegardes conservées."""
    if conservees is not None and (isinstance(conservees, bool) or not isinstance(conservees, int)
                                   or not 1 <= conservees <= MAX_CONSERVEES):
        raise ValueError(f"On conserve de 1 à {MAX_CONSERVEES} sauvegardes.")
    if dossier is not None:
        chemin = Path(dossier.strip())
        if not dossier.strip() or not chemin.is_absolute():
            raise ValueError("Donne le chemin complet du dossier des sauvegardes (par exemple D:\\Sauvegardes).")
        _verifier_ecriture(chemin)
    with transaction(conn):
        changes = []
        if dossier is not None:
            _ecrire_meta(conn, "dossier_sauvegardes", str(chemin))
            changes.append(f"dossier {chemin}")
        if conservees is not None:
            _ecrire_meta(conn, "sauvegardes_conservees", str(conservees))
            changes.append(f"{conservees} conservées")
        if changes:
            actions.noter(conn, personne_id, "réglage des sauvegardes", ", ".join(changes))


# ================================================================ écriture
def _impossible(chemin: Path, e: OSError) -> SauvegardeImpossible:
    if isinstance(e, PermissionError):
        texte = f"Pécule n'a pas le droit d'écrire dans le dossier des sauvegardes « {chemin} » (lecture seule ?)."
    elif e.errno == errno.ENOSPC:
        texte = f"Le disque du dossier des sauvegardes « {chemin} » est plein."
    elif isinstance(e, (FileNotFoundError, NotADirectoryError, FileExistsError)):
        texte = f"Le dossier des sauvegardes « {chemin} » est introuvable ou ne peut pas être créé."
    else:
        texte = f"Impossible d'écrire dans le dossier des sauvegardes « {chemin} » : {e.strerror or e}."
    return SauvegardeImpossible(texte)


def _reserver(fichier: Path) -> None:
    """Crée le fichier, vide ; il ne doit pas déjà exister."""
    os.close(os.open(fichier, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))


def _verifier_ecriture(chemin: Path) -> None:
    essai = chemin / f".pecule-essai-{os.getpid()}-{threading.get_ident()}"
    try:
        chemin.mkdir(parents=True, exist_ok=True)
        _reserver(essai)
        essai.unlink()
    except OSError as e:
        raise _impossible(chemin, e) from None


def _motif(texte: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", sans_accents(texte)).strip("-") or "manuelle"


def _cle(nom: str) -> tuple[str, str, int] | None:
    m = _NOM.match(nom)
    return (m.group(1), m.group(2), int(m.group(3) or 1)) if m else None


def _purger(ici: Path, garder: int) -> None:
    fichiers = sorted((p for p in ici.glob("pecule-*.db") if _cle(p.name)), key=lambda p: _cle(p.name), reverse=True)
    for vieux in fichiers[garder:]:
        try:
            vieux.unlink()
        except OSError:
            pass  # un fichier ouvert ailleurs : on le retentera à la prochaine sauvegarde


def sauvegarder(conn: sqlite3.Connection, motif: str) -> Path:
    """Copie la base dans le dossier des sauvegardes, puis efface les plus anciennes. Rend le fichier créé."""
    ici = dossier(conn)
    motif = _motif(motif)
    maintenant = datetime.now()
    horodatage = maintenant.strftime("%Y%m%d-%H%M%S")
    try:
        ici.mkdir(parents=True, exist_ok=True)
        n = 1
        while True:
            fichier = ici / f"pecule-{horodatage}{'' if n == 1 else f'_{n}'}-{motif}.db"
            provisoire = ici / f".{fichier.name}.en-cours"
            try:
                _reserver(provisoire)
            except FileExistsError:
                n += 1
                continue
            # Une autre sauvegarde dans la même seconde (quel qu'en soit le motif) : numéro suivant, pour que
            # l'ordre des noms reste celui des sauvegardes
            if any(_cle(p.name) == (maintenant.strftime("%Y%m%d"), maintenant.strftime("%H%M%S"), n)
                   for p in ici.glob(f"pecule-{horodatage}*.db")):
                provisoire.unlink()
                n += 1
                continue
            break
    except OSError as e:
        raise _impossible(ici, e) from None
    try:
        copie = sqlite3.connect(provisoire, isolation_level=None)  # chaque écriture validée aussitôt
        try:
            conn.backup(copie)
            copie.execute("PRAGMA journal_mode = DELETE")  # un seul fichier, lisible sans son -wal
            copie.execute("INSERT INTO meta (cle, valeur) VALUES ('sauvegarde_le', ?)"
                          " ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
                          (maintenant.isoformat(timespec="seconds"),))
        finally:
            copie.close()
        provisoire.replace(fichier)
    except (OSError, sqlite3.Error) as e:
        provisoire.unlink(missing_ok=True)
        if isinstance(e, sqlite3.Error):
            plein = "full" in str(e).lower()
            e = OSError(errno.ENOSPC if plein else errno.EIO, str(e))
        raise _impossible(ici, e) from None
    _purger(ici, conservees(conn))
    return fichier


def sauvegarde_du_jour(conn: sqlite3.Connection) -> Path | None:
    """Une sauvegarde « quotidienne » si aucune n'a encore été faite aujourd'hui (quel qu'en soit le motif)."""
    aujourdhui = datetime.now().strftime("%Y%m%d")
    ici = dossier(conn)
    if ici.is_dir() and any((_cle(p.name) or ("",))[0] == aujourdhui for p in ici.glob("pecule-*.db")):
        return None
    return sauvegarder(conn, "quotidienne")


# ================================================================== lecture
def lister(conn: sqlite3.Connection) -> list[dict]:
    """Les sauvegardes du dossier, les plus récentes d'abord : nom, date (ISO), motif, taille (octets)."""
    ici = dossier(conn)
    if not ici.is_dir():
        return []
    trouvees = []
    for p in ici.glob("pecule-*.db"):
        m = _NOM.match(p.name)
        if not m:
            continue
        try:
            taille = p.stat().st_size
        except OSError:
            continue
        quand = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").isoformat()
        trouvees.append({"nom": p.name, "date": quand, "motif": m.group(4), "taille": taille, "_cle": _cle(p.name)})
    trouvees.sort(key=lambda x: x.pop("_cle"), reverse=True)
    return trouvees


def chemin_de(conn: sqlite3.Connection, nom: str) -> Path:
    """Le fichier d'une sauvegarde du dossier, par son nom (et seulement un nom de la liste)."""
    if nom not in {x["nom"] for x in lister(conn)}:
        raise ValueError("Cette sauvegarde n'existe pas (ou plus) dans le dossier des sauvegardes.")
    return dossier(conn) / nom


def _version_courante() -> int:
    return max((int(p.name.split("_", 1)[0]) for p in db.DOSSIER_MIGRATIONS.glob("[0-9]*_*.sql")), default=0)


def _lire_copie(fichier: Path, dossier_temp: str) -> Path:
    """Recopie le fichier (sans y toucher) dans un dossier temporaire, et vérifie que c'est une base de Pécule."""
    pas_pecule = ValueError(f"« {Path(fichier).name} » n'est pas une sauvegarde de Pécule.")
    copie = Path(dossier_temp) / "sauvegarde.db"
    try:
        shutil.copyfile(fichier, copie)
    except OSError:
        raise ValueError(f"Impossible de lire « {Path(fichier).name} ».") from None
    try:
        lu = sqlite3.connect(copie)
        try:
            tables = {r[0] for r in lu.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            version = lu.execute("PRAGMA user_version").fetchone()[0]
        finally:
            lu.close()
    except sqlite3.DatabaseError:
        raise pas_pecule from None
    if version < 1 or not {"operations", "meta", "personnes"} <= tables:
        raise pas_pecule
    if version > _version_courante():
        raise ValueError(f"« {Path(fichier).name} » vient d'une version plus récente de Pécule : "
                         "mets d'abord Pécule à jour.")
    return copie


def _decrire_copie(copie: Path) -> dict:
    lu = sqlite3.connect(copie)
    try:
        n, derniere = lu.execute("SELECT count(*), max(date) FROM operations").fetchone()
        quand = lu.execute("SELECT valeur FROM meta WHERE cle = 'sauvegarde_le'").fetchone()
        version = lu.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError:
        raise ValueError("Cette sauvegarde est abîmée : elle ne se lit pas jusqu'au bout.") from None
    finally:
        lu.close()
    return {"date": quand[0] if quand else None, "operations": n, "derniere_date": derniere, "version": version}


def decrire(fichier: Path) -> dict:
    """Ce que contient une sauvegarde : date de la copie, nombre d'opérations, dernière date, version du schéma.
    Le fichier n'est pas modifié. ValueError si ce n'est pas une base de Pécule."""
    with tempfile.TemporaryDirectory(prefix="pecule-") as temp:
        return _decrire_copie(_lire_copie(Path(fichier), temp))


# =============================================================== restauration
def restaurer(conn: sqlite3.Connection, personne_id: int | None, fichier: Path) -> dict:
    """Sauvegarde l'état actuel, puis remplace le contenu de la base par celui de `fichier` et le met à niveau.
    Rend {sauvegarde: la copie de l'état d'avant, operations, derniere_date}."""
    with tempfile.TemporaryDirectory(prefix="pecule-") as temp:
        copie = _lire_copie(Path(fichier), temp)
        contenu = _decrire_copie(copie)
        avant = sauvegarder(conn, "avant-restauration")
        with VERROU:
            source = sqlite3.connect(copie)
            try:
                source.backup(conn)
            finally:
                source.close()
            db.migrer(conn)
            with transaction(conn):
                conn.execute("DELETE FROM meta WHERE cle = 'sauvegarde_le'")
                connue = personne_id is not None and conn.execute(
                    "SELECT 1 FROM personnes WHERE id = ?", (personne_id,)).fetchone()
                actions.noter(conn, personne_id if connue else None, "restauration",
                              f"{Path(fichier).name} ({contenu['operations']} opérations) ; état d'avant : {avant.name}")
    return {"sauvegarde": avant, "operations": contenu["operations"], "derniere_date": contenu["derniere_date"]}
