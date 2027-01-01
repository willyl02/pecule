"""Ce qui reste à venir (docs/reference/a-venir.md) : quelles échéances de l'échéancier ne sont pas encore passées, et
à quelle date les attendre.

L'échéancier dit quand une charge ou un revenu est prévu ; le journal dit ce qui est passé. Une échéance retrouvée au
journal autour de sa date (en avance ou en retard) est passée. Une échéance pas retrouvée alors qu'on la retrouve
d'habitude (ou qu'on n'a encore jamais rien vu sous le libellé bancaire donné) est en retard : elle reste attendue au
lendemain du relevé, dix jours au plus. Une charge que rien ne relie au journal garde l'ancienne règle : attendue tant
que son jour est après le relevé. Chaque compte a la date de son propre relevé : celui d'une carte ne dit rien du
compte courant.
"""
from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from .db import sans_accents
from .echeancier import Echeance, du_au_mois, echeances_fixees, periodicites, rythme
from .journal import derniere_date, derniere_date_du_compte
from .surveillance import rattacher, repartir

RETARD = 10            # jours : au-delà, une échéance pas vue n'est plus attendue (la page À vérifier la signale)
FENETRE = 14           # jours autour de la date prévue où chercher une échéance mensuelle
FENETRE_LONGUE = 20    # la même pour une échéance qui ne tombe pas tous les mois
UN_JOUR = timedelta(days=1)


@dataclass(frozen=True)
class Attendue:
    echeance: Echeance
    date: date


@dataclass(frozen=True)
class _Suivi:
    lignes: tuple[tuple[date, str], ...]   # (jour, compte) des opérations de cette charge ou de ce revenu
    pas: int                               # mois entre deux échéances
    nouveau: bool = False                  # un libellé bancaire est donné, mais le journal n'a encore rien à ce nom


def jour_du_mois(annee: int, mois: int, jour: int) -> date:
    """Un jour absent du mois (29, 30, 31) tombe le dernier jour."""
    return date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))


def mois_plus(annee: int, mois: int, n: int) -> tuple[int, int]:
    total = annee * 12 + mois - 1 + n
    return total // 12, total % 12 + 1


def _jour(texte: str | None) -> date | None:
    return date.fromisoformat(texte[:10]) if texte else None


def _plausible(montant: int, prevu: int) -> bool:
    """Un achat au même libellé mais d'un tout autre montant n'est pas le prélèvement attendu."""
    return prevu <= 2 * montant and montant <= 2 * prevu


class AVenir:
    """L'état du journal face à l'échéancier, pour un compte suivi. Se demande par `a_venir_du`."""

    def __init__(self, conn: sqlite3.Connection, compte: str | None) -> None:
        self.conn, self.compte = conn, compte
        self.frontiere = derniere_date_du_compte(conn, compte) if compte else derniere_date(conn)
        self.borne = _jour(self.frontiere)
        self._bornes: dict[str, date | None] = {}
        self._suivis: dict[tuple[str, int], _Suivi] | None = None
        self._paye_via: dict[int, str] = {}

    # ------------------------------------------------------------------ ce que le journal a vu
    def _borne_du(self, compte: str) -> date | None:
        if compte not in self._bornes:
            self._bornes[compte] = _jour(derniere_date_du_compte(self.conn, compte))
        return self._bornes[compte]

    def _lire(self) -> dict[tuple[str, int], _Suivi]:
        conn = self.conn
        connues = periodicites(conn)
        suivis: dict[tuple[str, int], _Suivi] = {}
        rattachees, fixees = rattacher(conn), echeances_fixees(conn)
        for c in conn.execute("SELECT id, montant, periodicite, premier_mois, libelle_bancaire FROM charges").fetchall():
            id, lignes = c["id"], rattachees.get(c["id"], [])
            siennes = fixees.get(id, {})
            montants = {c["montant"], *(e["montant"] for du_mois in siennes.values() for e in du_mois)}
            suivis["charge", id] = _Suivi(
                tuple((_jour(l["date"]), l["compte"]) for l in lignes
                      if not c["montant"] or any(_plausible(l["montant"], m) for m in montants)),
                1 if siennes else rythme(connues.get(c["periodicite"]), c["premier_mois"]).pas,
                nouveau=not lignes and bool((c["libelle_bancaire"] or "").strip()))
        self._lire_revenus(connues, suivis)
        self._lire_echelonnes(suivis)
        return suivis

    def _lire_revenus(self, connues: dict, suivis: dict) -> None:
        """Un revenu se reconnaît à son libellé bancaire (sans tenir compte des accents ni des majuscules)."""
        par_cle: dict[str, list] = {}
        for r in self.conn.execute("SELECT id, montant, periodicite, libelle_bancaire FROM revenus ORDER BY ordre, id"):
            cle = sans_accents((r["libelle_bancaire"] or "").strip())
            suivis["revenu", r["id"]] = _Suivi((), rythme(connues.get(r["periodicite"])).pas)
            if cle:
                par_cle.setdefault(cle, []).append(r)
        for cle, groupe in par_cle.items():
            for r in groupe:
                suivis["revenu", r["id"]] = _Suivi((), suivis["revenu", r["id"]].pas, nouveau=True)
            lignes = [dict(l) for l in self.conn.execute(
                "SELECT id, date, montant, compte FROM releve WHERE type = 'Revenu'"
                " AND instr(sans_accents(libelle), ?) > 0 ORDER BY date, id", (cle,))]
            for id, siennes in repartir(lignes, groupe).items():
                suivis["revenu", id] = _Suivi(tuple((_jour(l["date"]), l["compte"]) for l in siennes),
                                              suivis["revenu", id].pas)

    def _lire_echelonnes(self, suivis: dict) -> None:
        """Une échéance d'échelonné se reconnaît au nom du marchand et à son montant (à 10 % près)."""
        for e in self.conn.execute("SELECT id, marchand, montant_total, echeances, paye_via FROM echelonnes"):
            self._paye_via[e["id"]] = e["paye_via"] or ""
            mot = sans_accents(e["marchand"].strip())
            montant = e["montant_total"] / e["echeances"]
            lignes = self.conn.execute(
                "SELECT date, compte FROM releve WHERE type = 'Dépense' AND instr(sans_accents(libelle), ?) > 0"
                " AND montant BETWEEN ? AND ? ORDER BY date, id", (mot, montant * 0.9, montant * 1.1)).fetchall()
            suivis["echelonne", e["id"]] = _Suivi(tuple((_jour(l["date"]), l["compte"]) for l in lignes), 1)

    def _suivi(self, e: Echeance) -> _Suivi:
        if self._suivis is None:
            self._suivis = self._lire()
        if e.origine == "credit" and ("credit", e.id) not in self._suivis:
            from . import credits   # credits lit l'échéancier : import tardif
            for c in credits.sans_charge(self.conn, date.today()):
                self._suivis["credit", c["id"]] = _Suivi(tuple((_jour(p["date"]), p["compte"])
                                                               for p in reversed(c["paiements"])), 1)
        return self._suivis.get((e.origine, e.id)) or _Suivi((), 1)

    # ------------------------------------------------------------------ une échéance
    @staticmethod
    def passee(suivi: _Suivi, prevue: date) -> bool:
        """Une opération tombe-t-elle à cette échéance ? Celle qui en est proche ; à défaut, celle du même mois, sauf
        si c'est plutôt celle du mois d'avant (en retard) ou d'après (en avance)."""
        fenetre = FENETRE if suivi.pas <= 1 else FENETRE_LONGUE
        voisines = [jour_du_mois(*mois_plus(prevue.year, prevue.month, n), prevue.day) for n in (-1, 1)] \
            if suivi.pas <= 1 else []
        jours = [jour for jour, _ in suivi.lignes]

        def du_voisin(jour: date, voisine: date) -> bool:
            """Proche de l'échéance voisine, qui n'a rien d'autre. Sans opération plus ancienne, rien ne dit que
            l'échéance d'avant était en retard."""
            if abs((jour - voisine).days) > fenetre or (voisine < prevue and min(jours) == jour):
                return False
            return not any(j != jour and (abs((j - voisine).days) <= fenetre
                                          or (j.year, j.month) == (voisine.year, voisine.month)) for j in jours)

        return any(abs((jour - prevue).days) <= fenetre
                   or ((jour.year, jour.month) == (prevue.year, prevue.month)
                       and not any(du_voisin(jour, v) for v in voisines)) for jour in jours)

    def _habituel(self, suivi: _Suivi, prevue: date) -> str | None:
        """Le compte où l'échéance d'avant est passée ; None si le journal ne l'a pas vue (une charge nouvelle, un
        libellé qui a changé) : rien ne dit alors qu'une échéance absente est en retard."""
        depuis = prevue - timedelta(days=max(suivi.pas, 1) * 31 + FENETRE_LONGUE)
        vues = [compte for jour, compte in suivi.lignes if depuis <= jour < prevue]
        return vues[-1] if vues else None

    def attendue_le(self, e: Echeance, prevue: date) -> date | None:
        """La date où attendre l'échéance prévue ce jour-là ; None si elle est passée (ou n'est plus attendue)."""
        if self.borne is None:
            return prevue
        suivi = self._suivi(e)
        if self.passee(suivi, prevue):
            return None
        habituel = self._habituel(suivi, prevue)
        compte = habituel or (self._paye_via.get(e.id) if e.origine == "echelonne" else None)
        borne = self.borne
        if compte and compte != self.compte and self.conn.execute("SELECT 1 FROM comptes WHERE nom = ?",
                                                                  (compte,)).fetchone():
            borne = self._borne_du(compte) or self.borne
        lendemain = self.borne + UN_JOUR
        if prevue > borne:
            return max(prevue, lendemain)
        if not (habituel or suivi.nouveau) or (borne - prevue).days > RETARD:
            return None
        return max(borne + UN_JOUR, lendemain)

    # ------------------------------------------------------------------ un mois
    def du_mois(self, annee: int, mois: int, quoi: str, *, pour: str = "projection") -> list[Attendue]:
        """Ce qui reste attendu ce mois-là (les retards du mois d'avant compris), dans l'ordre de l'échéancier. Une
        échéance sans jour compte au dernier jour du mois."""
        attendues = []
        for a, m in (mois_plus(annee, mois, -1), (annee, mois)):
            for e in du_au_mois(self.conn, a, m, quoi=quoi, pour=pour):
                quand = self.attendue_le(e, jour_du_mois(a, m, e.jour or 31))
                if quand and (quand.year, quand.month) == (annee, mois):
                    attendues.append(Attendue(e, quand))
        return attendues


# Le dernier état lu, pour la connexion qui l'a demandé et tant qu'elle n'a rien écrit : le tableau de bord le redemande
# pour chacune de ses tuiles (même principe que credits.charges_liees).
_DERNIER: tuple | None = None


def a_venir_du(conn: sqlite3.Connection, compte: str | None) -> AVenir:
    global _DERNIER
    cle, garde = (conn.total_changes, compte), _DERNIER
    if garde and garde[0] is conn and garde[1] == cle:
        return garde[2]
    etat = AVenir(conn, compte)
    _DERNIER = (conn, cle, etat)
    return etat
