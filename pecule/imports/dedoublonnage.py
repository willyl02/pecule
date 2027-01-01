"""Lignes d'un relevé déjà présentes au journal (docs/reference/import.md § 3).

1. Référence bancaire : une référence déjà vue sur le même compte, à n'importe quelle date (ou plus tôt dans ce
   même import), désigne un doublon.
2. Décompte, pour les lignes datées au plus tard de la fin du dernier import : le journal fournit, entre le début
   du fichier et cette fin, le nombre de lignes de chaque clé (date, libellé, montant signé) ; chaque ligne lue
   reconnue consomme une unité. Quatre cafés identiques au journal, cinq dans le fichier : un seul est ajouté.

Les lignes provisoires de la banque ne sont pas des doublons : le relevé les complète juste après (`banque_journal`).
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date as Date

from .releves import LigneBanque


def _reference(texte: str | None) -> str:
    return "".join((texte or "").split()).upper()


def _cle(jour: str, libelle: str, montant_signe: int) -> tuple[str, str, int]:
    return jour, (libelle or "").strip().upper(), montant_signe


class Deduplicateur:
    def __init__(self, conn: sqlite3.Connection, compte: str, debut: Date, fin_precedente: Date | None):
        self.fin_precedente = fin_precedente
        self.references = {_reference(r[0]) for r in conn.execute(
            "SELECT reference FROM releve WHERE compte = ? AND reference <> '' AND banque IS NULL", (compte,))} - {""}
        self.decompte: Counter = Counter()
        if fin_precedente is not None and fin_precedente >= debut:
            for jour, libelle, type_, montant in conn.execute(
                    "SELECT date, libelle, type, montant FROM releve WHERE compte = ? AND banque IS NULL AND date BETWEEN ? AND ?",
                    (compte, debut.isoformat(), fin_precedente.isoformat())):
                self.decompte[_cle(jour, libelle, -montant if type_ == "Dépense" else montant)] += 1

    def connue(self, ligne: LigneBanque) -> str | None:
        """« reference », « denombrement » ou None (ligne nouvelle)."""
        if _reference(ligne.reference) in self.references:
            return "reference"
        if self.fin_precedente is not None and ligne.date <= self.fin_precedente:
            cle = _cle(ligne.date.isoformat(), ligne.libelle, ligne.montant)
            if self.decompte[cle] > 0:
                self.decompte[cle] -= 1
                return "denombrement"
        return None

    def ajouter(self, ligne: LigneBanque) -> None:
        """La ligne vient d'être écrite : sa référence compte pour la suite de l'import."""
        ref = _reference(ligne.reference)
        if ref:
            self.references.add(ref)


class DeduplicateurSouple:
    """Pour les fichiers des autres banques. Le libellé change d'un format à l'autre et la référence d'un téléchargement à
    l'autre : une ligne est déjà connue si le compte a, ce jour-là, une opération de ce montant qui n'a pas encore servi.
    La référence, quand elle est au journal à la même date et au même montant, départage deux achats identiques."""

    def __init__(self, conn: sqlite3.Connection, compte: str, lignes: list[LigneBanque]):
        self.par_reference: Counter = Counter()
        self.decompte: Counter = Counter()
        if not lignes:
            return
        du_fichier = {(_reference(l.reference), l.date.isoformat(), l.montant) for l in lignes if _reference(l.reference)}
        for jour, type_, montant, reference in conn.execute(
                "SELECT date, type, montant, reference FROM releve WHERE compte = ? AND banque IS NULL AND date BETWEEN ? AND ?",
                (compte, min(l.date for l in lignes).isoformat(), max(l.date for l in lignes).isoformat())):
            cle = (_reference(reference), jour, -montant if type_ == "Dépense" else montant)
            if cle in du_fichier:
                self.par_reference[cle] += 1
            else:
                self.decompte[cle[1:]] += 1

    def connue(self, ligne: LigneBanque) -> str | None:
        """« reference », « denombrement » ou None (ligne nouvelle)."""
        cle = (_reference(ligne.reference), ligne.date.isoformat(), ligne.montant)
        if self.par_reference[cle] > 0:
            self.par_reference[cle] -= 1
            return "reference"
        if self.decompte[cle[1:]] > 0:
            self.decompte[cle[1:]] -= 1
            return "denombrement"
        return None

    def ajouter(self, ligne: LigneBanque) -> None:
        """Rien à retenir : deux lignes identiques d'un même fichier sont deux opérations."""
