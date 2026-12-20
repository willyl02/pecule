"""Connexion SQLite, migrations numérotées, transactions."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from urllib.request import pathname2url

DOSSIER_MIGRATIONS = Path(__file__).parent / "migrations"
_NUMERO = re.compile(r"^(\d+)_.+\.sql$")
_points = count(1)


def sans_accents(texte: str | None) -> str:
    """Minuscules, sans accents : pour chercher sans tenir compte ni de la casse ni des accents."""
    decompose = unicodedata.normalize("NFD", texte or "")
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def connecter(chemin: Path) -> sqlite3.Connection:
    """Connexion en mode autocommit (les transactions sont explicites, voir transaction()),
    journal WAL, clés étrangères actives, lignes accessibles par nom de colonne, fonction SQL sans_accents()."""
    conn = sqlite3.connect(chemin, isolation_level=None, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.create_function("sans_accents", 1, sans_accents, deterministic=True)
    return conn


def en_lecture_seule(conn: sqlite3.Connection) -> bool:
    """Vrai pour une connexion de `connecter_lecture` : les calculs qui rangent au passage (rapprochements, retraits
    automatiques) n'y écrivent pas."""
    return bool(conn.execute("PRAGMA query_only").fetchone()[0])


def connecter_lecture(chemin: Path) -> sqlite3.Connection:
    """Connexion en lecture seule, pour le connecteur Claude : la base doit exister (rien n'est créé), toute
    écriture est refusée. Une écriture en cours dans l'application ne bloque pas la lecture (journal WAL)."""
    chemin = Path(chemin)
    if not chemin.is_file():
        raise FileNotFoundError(chemin)
    # URI : chemin encodé (espaces, accents, lettre de lecteur sous Windows)
    conn = sqlite3.connect(f"file:{pathname2url(str(chemin.resolve()))}?mode=ro", uri=True, timeout=15,
                           check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    conn.create_function("sans_accents", 1, sans_accents, deterministic=True)
    return conn


def _migrations() -> list[tuple[int, Path]]:
    trouvees = []
    for f in DOSSIER_MIGRATIONS.iterdir():
        m = _NUMERO.match(f.name)
        if m:
            trouvees.append((int(m.group(1)), f))
    return sorted(trouvees)


def migrer(conn: sqlite3.Connection) -> int:
    """Applique, chacune dans sa transaction, les migrations plus récentes que PRAGMA user_version.
    Renvoie la version atteinte."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for numero, fichier in _migrations():
        if numero <= version:
            continue
        script = fichier.read_text(encoding="utf-8")
        try:
            conn.executescript(f"BEGIN IMMEDIATE;\n{script}\n;PRAGMA user_version = {numero};\nCOMMIT;")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        version = numero
    return version


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE / COMMIT, ROLLBACK si une exception sort du bloc.
    Imbriquée dans une transaction ouverte, elle devient un point de sauvegarde : une erreur
    n'annule que son propre contenu."""
    if conn.in_transaction:
        nom = f"p{next(_points)}"
        conn.execute(f"SAVEPOINT {nom}")
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO {nom}")
            conn.execute(f"RELEASE {nom}")
            raise
        conn.execute(f"RELEASE {nom}")
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
