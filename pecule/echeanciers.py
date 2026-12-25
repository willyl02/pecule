"""L'échéancier d'une facture (le solde, puis les mensualités, à leurs dates) posé sur une charge
(docs/reference/echeancier.md § 6). Les mois qu'il couvre remplacent la périodicité de la charge ; avant sa première
échéance, la charge garde son ancien montant."""
from __future__ import annotations

import calendar
import re
import sqlite3
from collections import Counter
from datetime import date

from . import actions, recurrent
from .db import sans_accents, transaction
from .echeancier import du, echeances_fixees, periodicites, plus_mois, rythme

ECHEANCES_MAX = 24


def _valider(echeances: list[dict], aujourdhui: date) -> list[tuple[date, int, int]]:
    lues = []
    for e in echeances or []:
        try:
            jour = date.fromisoformat(str(e.get("date"))[:10])
        except ValueError:
            raise ValueError("Échéancier : une date est illisible.") from None
        montant = e.get("montant")
        if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
            raise ValueError("Échéancier : chaque montant doit être positif.")
        lues.append((jour, montant, int(bool(e.get("solde")))))
    if not lues or len(lues) > ECHEANCES_MAX:
        raise ValueError(f"Un échéancier a de 1 à {ECHEANCES_MAX} échéances.")
    if len({(j, s) for j, _, s in lues}) < len(lues):
        raise ValueError("Échéancier : deux échéances tombent le même jour.")
    lues.sort()
    if lues[-1][0] < aujourdhui:
        raise ValueError("Cet échéancier est terminé : il ne change plus tes charges.")
    if lues[-1][0] > plus_mois(aujourdhui, 36):
        raise ValueError("Échéancier : une date est trop lointaine.")
    return lues


def _mois(debut: date, fin: date) -> list[date]:
    """Les premiers du mois, de celui de `debut` à celui de `fin`, compris."""
    n = (fin.year - debut.year) * 12 + fin.month - debut.month
    return [plus_mois(debut.replace(day=1), k) for k in range(n + 1)]


def charges_possibles(conn: sqlite3.Connection, compteur: str, categorie: str | None,
                      sous_categorie: str | None) -> list[dict]:
    """Les charges en service ; `propose` : celles du compteur (sa sous-catégorie, à défaut son nom dans le libellé)."""
    charges = [dict(r) for r in conn.execute(
        "SELECT id, libelle, categorie, sous_categorie, montant, periodicite, jour FROM charges WHERE suspendue_le IS NULL"
        " ORDER BY ordre, id")]
    for c in charges:
        c["propose"] = bool(categorie) and (c["categorie"], c["sous_categorie"]) == (categorie, sous_categorie)
    if not any(c["propose"] for c in charges):
        mot = re.compile(rf"\b{re.escape(sans_accents(compteur))}\b")
        for c in charges:
            c["propose"] = mot.search(sans_accents(c["libelle"])) is not None
    return charges


def appliquer(conn: sqlite3.Connection, personne_id: int | None, *, charge_id: int | None, echeances: list[dict],
              pauses: list[int] = (), libelle: str = "", categorie: str = "", sous_categorie: str = "",
              aujourdhui: date | None = None) -> int:
    """Pose l'échéancier sur la charge (créée si `charge_id` est None) et met en pause celles qu'elle remplace.
    Les mois sans échéance, jusqu'à la fin de l'année de la dernière, ne comptent rien."""
    aujourdhui = aujourdhui or date.today()
    lues = _valider(echeances, aujourdhui)
    debut, fin = lues[0][0].replace(day=1), date(lues[-1][0].year, 12, 1)
    mensualites = [(j, m) for j, m, solde in lues if not solde] or [(j, m) for j, m, _ in lues]
    montant = Counter(m for _, m in mensualites).most_common(1)[0][0]
    jour = Counter(j.day for j, _ in mensualites).most_common(1)[0][0]
    with transaction(conn):
        connues = periodicites(conn)
        neuve = charge_id is None
        if neuve:
            charge_id = recurrent.enregistrer(conn, personne_id, "charges", id=None, champs={
                "libelle": libelle, "categorie": categorie, "sous_categorie": sous_categorie, "montant": montant,
                "jour": jour, "periodicite": "Mensuel" if "Mensuel" in connues else ""})
        avant = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        if avant is None:
            raise ValueError("Cette charge n'existe plus.")
        ancien, deja = rythme(connues.get(avant["periodicite"]), avant["premier_mois"]), \
            echeances_fixees(conn).get(charge_id, {})
        lignes = [(j.isoformat(), m, solde) for j, m, solde in lues]
        # d'ici la première échéance : l'ancien montant, là où l'ancien rythme le faisait tomber
        for m in _mois(aujourdhui, debut)[:-1] if debut > aujourdhui else []:
            if f"{m:%Y-%m}" in deja:
                continue
            tombe = not neuve and avant["montant"] and du(ancien, m.month)
            dernier = calendar.monthrange(m.year, m.month)[1]
            lignes.append((m.replace(day=min(avant["jour"] or 31, dernier)).isoformat() if tombe else m.isoformat(),
                           avant["montant"] if tombe else 0, 0))
        occupes = {j.replace(day=1) for j, _, _ in lues}
        lignes += [(m.isoformat(), 0, 0) for m in _mois(debut, fin) if m not in occupes]
        conn.execute("DELETE FROM charges_echeances WHERE charge_id = ? AND jour >= ?", (charge_id, debut.isoformat()))
        conn.executemany("INSERT INTO charges_echeances (charge_id, jour, montant, solde) VALUES (?, ?, ?, ?)",
                         [(charge_id, *l) for l in lignes])
        # une mensualité posée sur une charge trimestrielle ou annuelle : elle devient mensuelle pour la suite
        mensuelle = len(mensualites) > 1 and ancien.pas != 1 and "Mensuel" in connues
        conn.execute(f"UPDATE charges SET montant = ?, jour = ?, periodicite = ?, premier_mois = ?, modifie_par = ?,"
                     f" modifie_le = {recurrent.MAINTENANT} WHERE id = ?",
                     (montant, jour, "Mensuel" if mensuelle else avant["periodicite"],
                      None if mensuelle else avant["premier_mois"], personne_id, charge_id))
        for autre in pauses:
            if autre != charge_id:
                recurrent.suspendre(conn, personne_id, autre, True, aujourdhui=aujourdhui)
        actions.noter(conn, personne_id, "échéancier posé sur une charge", avant["libelle"])
    return charge_id
