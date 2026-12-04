"""Récurrences détectées (docs/reference/recurrent.md § 4) : remplace DetecterRecurrences et MajChargesRecurrentes.

On regarde les dépenses des douze mois qui finissent à la dernière date du journal. Un libellé qui revient au moins
trois fois à intervalle régulier (ou dont des lignes sont marquées récurrentes) devient un groupe. Le plan reconnaît
d'abord la charge par son libellé bancaire, puis par son nom ou son commentaire ; il ne touche jamais aux charges qui
partagent un libellé bancaire. Rien n'est écrit sans accord.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date

from . import actions, recurrent
from .argent import diviser
from .db import transaction
from .doublons import normaliser
from .echeancier import periodicites, plus_mois, rythme

# Écart médian entre deux lignes (en jours) → périodicité, et la périodicité standard à créer si elle manque.
ECARTS = [(25, 35, "Mensuel"), (50, 70, "Bimestriel"), (80, 100, "Trimestriel"), (160, 200, "Semestriel"),
          (340, 380, "Annuel")]
STANDARD = {"Mensuel": (12, True), "Bimestriel": (6, False), "Trimestriel": (4, False), "Semestriel": (2, False),
            "Annuel": (1, False)}


@dataclass
class Groupe:
    libelle: str
    nombre: int
    montant: int
    jour: int
    categorie: str
    sous_categorie: str
    periodicite: str
    premier_mois: int
    operations: list[int]
    hors_budget: bool = False   # toutes ses lignes hors budget (règlement de carte, virement) : déjà comptées


def _mediane(valeurs: list[float]) -> float:
    v = sorted(valeurs)
    milieu = len(v) // 2
    return v[milieu] if len(v) % 2 else (v[milieu - 1] + v[milieu]) / 2


def _periodicite(jours: list[date]) -> str | None:
    if len(jours) < 2:
        return None
    ecart = _mediane([(b - a).days for a, b in zip(jours, jours[1:])])
    return next((nom for bas, haut, nom in ECARTS if bas <= ecart <= haut), None)


def detecter(conn: sqlite3.Connection) -> list[Groupe]:
    derniere = conn.execute("SELECT max(date) FROM operations").fetchone()[0]
    if not derniere:
        return []
    debut = plus_mois(date.fromisoformat(derniere), -12).isoformat()
    groupes: dict[str, list] = {}
    for r in conn.execute("SELECT id, date, libelle, montant, categorie, sous_categorie, recurrente, budget FROM operations"
                          " WHERE type = 'Dépense' AND date >= ? ORDER BY date, id", (debut,)):
        cle = (r["libelle"] or "").strip().upper()
        if cle:
            groupes.setdefault(cle, []).append(r)
    resultat = []
    for libelle, lignes in groupes.items():
        jours = [date.fromisoformat(r["date"]) for r in lignes]
        periodicite = _periodicite(jours) if len(lignes) >= 3 else None
        if periodicite is None and any(r["recurrente"] for r in lignes):
            periodicite = _periodicite(jours) or "Mensuel"
        if periodicite is None:
            continue
        montants = [r["montant"] for r in lignes]
        milieu = len(montants) // 2
        tries = sorted(montants)
        montant = tries[milieu] if len(tries) % 2 else diviser(tries[milieu - 1] + tries[milieu], 2)
        frequences = Counter(j.day for j in jours)
        jour = min(frequences, key=lambda d: (-frequences[d], d))
        recente = lignes[-1]
        resultat.append(Groupe(libelle, len(lignes), montant, jour, recente["categorie"], recente["sous_categorie"],
                               periodicite, jours[-1].month, [r["id"] for r in lignes],
                               not any(r["budget"] for r in lignes)))
    return sorted(resultat, key=lambda g: g.libelle)


def _nouvelle_charge(g: Groupe) -> dict:
    return {"libelle": g.libelle.title(), "categorie": g.categorie, "sous_categorie": g.sous_categorie,
            "montant": g.montant, "periodicite": g.periodicite, "jour": g.jour, "projection": True, "prevision": True,
            "libelle_bancaire": g.libelle, "premier_mois": None if STANDARD.get(g.periodicite, (0, False))[1]
            else g.premier_mois, "commentaire": f"Créée depuis le journal le {date.today():%d/%m/%Y}"}


def _ecart_en_mois(connues: dict[str, dict], nom: str) -> int | None:
    """Le pas (en mois) d'une périodicité connue ou standard ; None si on ne le sait pas."""
    p = connues.get(nom)
    if p is None and nom in STANDARD:
        p = {"occurrences": STANDARD[nom][0], "mois_consecutifs": STANDARD[nom][1]}
    return (rythme(p).pas or None) if p else None


def plan(conn: sqlite3.Connection) -> dict:
    """Ce que l'assistant propose : à mettre à jour, déjà à jour, à créer, laissés de côté (et pourquoi).

    Le journal ne mesure que l'écart entre deux lignes : une charge dont la périodicité a déjà cet écart la garde
    (« Mensuel (10 mois) » ne devient pas « Mensuel »)."""
    charges = [dict(r) for r in conn.execute("SELECT * FROM charges ORDER BY ordre, id")]
    connues = periodicites(conn)
    marchands = [(normaliser(r["marchand"]), r["marchand"]) for r in conn.execute("SELECT marchand FROM echelonnes")]
    resultat = {"a_mettre_a_jour": [], "a_jour": [], "a_creer": [], "laisses": []}
    for g in detecter(conn):
        groupe = asdict(g)
        plie = normaliser(g.libelle)
        echelonne = next((nom for m, nom in marchands if m and m in plie), None)
        if echelonne:
            resultat["laisses"].append({"groupe": groupe, "raison": f"c'est le paiement échelonné « {echelonne} »"})
            continue
        par_banque = [c for c in charges if c["libelle_bancaire"].strip()
                      and c["libelle_bancaire"].strip().upper() in g.libelle]
        if len(par_banque) > 1:
            noms = ", ".join(f"« {c['libelle']} »" for c in par_banque)
            resultat["laisses"].append({"groupe": groupe,
                                        "raison": f"plusieurs charges partagent ce libellé bancaire : {noms}"})
            continue
        charge = par_banque[0] if par_banque else next(
            (c for c in charges if c["libelle"].strip().upper() == g.libelle
             or g.libelle in (c["commentaire"] or "").upper()), None)
        if charge is None:
            resultat["a_creer"].append({"groupe": groupe, "charge": _nouvelle_charge(g)})
            continue
        changements = {champ: [charge[champ], getattr(g, champ)] for champ in ("montant", "periodicite", "jour")
                       if charge[champ] != getattr(g, champ)}
        if "periodicite" in changements and _ecart_en_mois(connues, charge["periodicite"]) is not None \
                and _ecart_en_mois(connues, charge["periodicite"]) == _ecart_en_mois(connues, g.periodicite):
            del changements["periodicite"]
        cle = "a_mettre_a_jour" if changements else "a_jour"
        resultat[cle].append({"groupe": groupe, "charge_id": charge["id"], "charge_libelle": charge["libelle"],
                              "changements": changements})
    return resultat


def _periodicite_standard(conn: sqlite3.Connection, personne_id: int | None, nom: str) -> None:
    if nom in STANDARD and not conn.execute("SELECT 1 FROM periodicites WHERE nom = ?", (nom,)).fetchone():
        from .referentiels import enregistrer_periodicite
        occurrences, consecutifs = STANDARD[nom]
        enregistrer_periodicite(conn, personne_id, id=None, nom=nom, occurrences=occurrences, premier_mois=None,
                                mois_consecutifs=consecutifs)


def appliquer(conn: sqlite3.Connection, personne_id: int | None, libelles: list[str]) -> dict:
    """Écrit le plan, seulement pour les libellés choisis ; leurs lignes passent « récurrentes »."""
    choisis = {(x or "").strip().upper() for x in libelles}
    p = plan(conn)
    mis_a_jour = crees = 0
    with transaction(conn):
        for item in p["a_mettre_a_jour"]:
            g = item["groupe"]
            if g["libelle"] in choisis:
                _periodicite_standard(conn, personne_id, g["periodicite"])
                recurrent.enregistrer(conn, personne_id, "charges", id=item["charge_id"],
                                      champs={c: apres for c, (_, apres) in item["changements"].items()})
                mis_a_jour += 1
        for item in p["a_creer"]:
            if item["groupe"]["libelle"] in choisis:
                _periodicite_standard(conn, personne_id, item["charge"]["periodicite"])
                recurrent.enregistrer(conn, personne_id, "charges", id=None, champs=item["charge"])
                crees += 1
        ids = [i for cle in ("a_mettre_a_jour", "a_creer", "a_jour") for item in p[cle]
               if item["groupe"]["libelle"] in choisis for i in item["groupe"]["operations"]]
        conn.executemany("UPDATE operations SET recurrente = 1 WHERE id = ?", [(i,) for i in ids])
        if mis_a_jour or crees:
            actions.noter(conn, personne_id, "récurrences reportées",
                          f"{mis_a_jour} charge(s) mise(s) à jour, {crees} créée(s)")
    return {"mis_a_jour": mis_a_jour, "crees": crees}
