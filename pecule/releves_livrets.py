"""Les relevés de la banque pour les livrets (les mêmes fichiers que pour le compte courant) : un fichier remplace, sur sa
période, les mouvements du livret ; le relire ne crée donc pas de doublon. `epargne` compte ces mouvements à la place de
ceux du journal sur les jours couverts. Rien n'est écrit au journal : l'argent du foyer n'a pas bougé deux fois.
"""
from __future__ import annotations

import secrets
import sqlite3
import time
from collections import Counter
from datetime import date

from . import actions, epargne, referentiels, sauvegardes
from .db import transaction
from .imports.releves import LigneIllisible, Releve, ReleveInconnu, reconnaitre_tous

DUREE = 30 * 60                                                  # secondes pendant lesquelles des fichiers lus attendent
_LUS: dict[str, tuple[float, list[tuple[str, bytes]]]] = {}      # jeton → (expiration, fichiers)


def _numero(texte: str | None) -> str:
    return "".join((texte or "").split()).lstrip("0")


def nom(livret) -> str:
    return livret["nom"] or livret["titulaire"]


def livret_du_numero(conn: sqlite3.Connection, numero: str) -> dict | None:
    """Le livret dont un relevé a déjà porté ce numéro."""
    voulu = _numero(numero)
    return next((dict(r) for r in conn.execute("SELECT id, nom, titulaire, numero FROM livrets WHERE numero IS NOT NULL")
                 if voulu and r["numero"] == voulu), None)


def _est_interets(libelle: str) -> bool:
    return "INTERET" in libelle.upper().translate(str.maketrans("ÉÊ", "EE"))


def ecrire(conn: sqlite3.Connection, personne_id: int | None, livret_id: int, releve: Releve, aujourdhui: date) -> dict:
    """Le relevé devient les mouvements du livret sur sa période. Rend le nombre de lignes nouvelles et déjà connues."""
    livret = conn.execute("SELECT id, nom, titulaire FROM livrets WHERE id = ?", (livret_id,)).fetchone()
    if livret is None:
        raise ValueError("Ce livret n'existe plus.")
    debut, fin = releve.debut.isoformat(), min(releve.fin, aujourdhui).isoformat()
    with transaction(conn):
        periode = (livret_id, debut, releve.fin.isoformat())
        avant = Counter((r["date"], r["libelle"], r["montant"]) for r in conn.execute(
            "SELECT date, libelle, montant FROM livrets_mouvements WHERE livret_id = ? AND date BETWEEN ? AND ?", periode))
        conn.execute("DELETE FROM livrets_mouvements WHERE livret_id = ? AND date BETWEEN ? AND ?", periode)
        lignes = [(l.date.isoformat(), l.libelle_complet or l.libelle, l.montant) for l in releve.lignes]
        conn.executemany("INSERT INTO livrets_mouvements (livret_id, date, libelle, montant, interets) VALUES (?, ?, ?, ?, ?)",
                         [(livret_id, *l, int(_est_interets(l[1]) and l[2] > 0)) for l in lignes])
        if debut <= fin:
            conn.execute("DELETE FROM livrets_releves WHERE livret_id = ? AND debut >= ? AND fin <= ?", (livret_id, debut, fin))
            conn.execute("INSERT INTO livrets_releves (livret_id, debut, fin, importe_par) VALUES (?, ?, ?, ?)",
                         (livret_id, debut, fin, personne_id))
        if numero := _numero(releve.numero):
            conn.execute("UPDATE livrets SET numero = NULL WHERE numero = ? AND id <> ?", (numero, livret_id))
            conn.execute("UPDATE livrets SET numero = ? WHERE id = ?", (numero, livret_id))
        actions.noter(conn, personne_id, "relevé d'un livret importé", nom(livret))
    connues = (avant & Counter(lignes)).total()
    return {"nouvelles": len(lignes) - connues, "connues": connues}


def _lire(conn: sqlite3.Connection, fichiers: list[tuple[str, bytes]]) -> list[tuple[str, Releve | None, str | None]]:
    """(fichier, relevé, erreur) de chaque relevé : un fichier qui porte plusieurs comptes en donne plusieurs."""
    lus = []
    for nom_fichier, contenu in fichiers:
        try:
            releves = reconnaitre_tous(nom_fichier, contenu)
        except (ReleveInconnu, LigneIllisible) as e:
            lus.append((nom_fichier, None, str(e)))
            continue
        for releve in releves:
            erreur = None
            if releve.genre != "compte":
                erreur = "C'est un relevé de carte ou de PayPal : dépose-le dans la page Importer."
            elif compte := referentiels.compte_au_numero(conn, releve.numero):
                erreur = f"C'est le relevé du compte « {compte} » : dépose-le dans la page Importer."
            lus.append((nom_fichier, None if erreur else releve, erreur))
    return lus


def preparer(conn: sqlite3.Connection, fichiers: list[tuple[str, bytes]]) -> dict:
    """Ce que les fichiers contiennent, et le livret de chacun s'il est déjà connu. Rien n'est écrit."""
    if not fichiers:
        raise ValueError("Choisis au moins un relevé.")
    for cle in [c for c, (expire, _) in _LUS.items() if expire <= time.monotonic()]:
        _LUS.pop(cle)
    sortie = []
    for nom_fichier, releve, erreur in _lire(conn, fichiers):
        if releve is None:
            sortie.append({"nom": nom_fichier, "erreur": erreur})
            continue
        connu = livret_du_numero(conn, releve.numero)
        montants = [l.montant for l in releve.lignes]
        sortie.append({"nom": nom_fichier, "erreur": None, "numero": releve.numero, "debut": releve.debut.isoformat(),
                       "fin": releve.fin.isoformat(), "livret_id": connu["id"] if connu else None,
                       "mouvements": len(montants), "entrees": sum(m for m in montants if m > 0),
                       "sorties": -sum(m for m in montants if m < 0),
                       "lignes": [{"date": l.date.isoformat(), "libelle": l.libelle_complet or l.libelle, "montant": l.montant}
                                  for l in sorted(releve.lignes, key=lambda l: l.date, reverse=True)[:4]]})
    jeton = secrets.token_urlsafe(12)
    _LUS[jeton] = (time.monotonic() + DUREE, list(fichiers))
    return {"id": jeton, "fichiers": sortie}


def executer(conn: sqlite3.Connection, personne_id: int | None, jeton: str, choix: list[dict], aujourdhui: date) -> list[dict]:
    """Importe les fichiers lus : `choix`, un par relevé lu et dans le même ordre, porte `livret_id` (None : laissé de côté)
    et, si la personne l'a donné, le `solde` affiché par la banque avec sa `date`."""
    entree = _LUS.get(jeton)
    if entree is None or entree[0] <= time.monotonic():
        _LUS.pop(jeton, None)
        raise ValueError("Ces relevés ont expiré ou ont déjà servi : choisis-les à nouveau.")
    lus = _lire(conn, entree[1])
    if len(choix) != len(lus):
        raise ValueError("Il faut un choix par relevé.")
    if not any(c.get("livret_id") for c in choix):
        raise ValueError("Choisis le livret d'au moins un relevé.")
    numeros: dict[int, str] = {}
    retenus = []
    for (_, releve, erreur), c in zip(lus, choix, strict=True):
        if not c.get("livret_id"):
            continue
        if releve is None:
            raise ValueError(erreur)
        if numeros.setdefault(c["livret_id"], _numero(releve.numero)) != _numero(releve.numero):
            raise ValueError("Deux relevés de livrets différents vont au même livret : vérifie tes choix.")
        retenus.append((releve, c))
    sauvegardes.sauvegarder(conn, "avant-import")
    sortie = []
    with transaction(conn):
        for releve, c in retenus:
            r = ecrire(conn, personne_id, c["livret_id"], releve, aujourdhui)
            if c.get("solde") is not None:
                epargne.regler_solde_a_date(conn, personne_id, c["livret_id"], date=c.get("date") or aujourdhui.isoformat(),
                                            solde=c["solde"])
            sortie.append({"livret_id": c["livret_id"], **r})
    _LUS.pop(jeton, None)
    return sortie


def oublier(conn: sqlite3.Connection, personne_id: int | None, livret_id: int) -> None:
    """Retire les relevés importés d'un livret (importés sur le mauvais, par exemple) : il revient au journal. Les
    soldes saisis restent."""
    with transaction(conn):
        livret = conn.execute("SELECT nom, titulaire FROM livrets WHERE id = ?", (livret_id,)).fetchone()
        if livret is None:
            raise ValueError("Ce livret n'existe plus.")
        conn.execute("DELETE FROM livrets_mouvements WHERE livret_id = ?", (livret_id,))
        conn.execute("DELETE FROM livrets_releves WHERE livret_id = ?", (livret_id,))
        conn.execute("UPDATE livrets SET numero = NULL WHERE id = ?", (livret_id,))
        actions.noter(conn, personne_id, "relevés d'un livret retirés", nom(livret))
