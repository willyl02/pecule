"""L'échéancier : quand tombe une charge ou un revenu récurrent, et les échéances des paiements échelonnés
(docs/reference/echeancier.md). Il alimente la projection du mois et la prévision annuelle.

Une charge ou un revenu raisonne en mois de l'année (modulo 12) ; un échelonné a ses vraies dates et s'arrête à sa
dernière échéance.
"""
from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import date

from .argent import diviser


CREDITS = "Crédits"         # la catégorie affichée d'un crédit sans charge


@dataclass(frozen=True)
class Rythme:
    occurrences: int
    premier_mois: int
    pas: int


@dataclass(frozen=True)
class Echeance:
    origine: str          # charge, revenu, echelonne, credit (sans charge qui le paie)
    id: int
    libelle: str
    categorie: str
    sous_categorie: str
    montant: int
    jour: int | None


def rythme(periodicite: dict | None, premier_mois: int | None = None) -> Rythme:
    """Occurrences par an, premier mois et pas d'une périodicité (None = inconnue : ne tombe jamais). Le premier
    mois donné (celui de la charge) l'emporte sur celui de la périodicité ; à défaut, janvier."""
    occ = int(periodicite["occurrences"]) if periodicite and periodicite.get("occurrences") else 0
    premier = premier_mois or (periodicite or {}).get("premier_mois") or 1
    if occ <= 0:
        pas = 0
    elif periodicite.get("mois_consecutifs"):
        pas = 1
    elif 12 % occ == 0:
        pas = 12 // occ
    else:
        pas = 1
    return Rythme(occurrences=max(occ, 0), premier_mois=int(premier), pas=pas)


def du(r: Rythme, mois: int) -> bool:
    """Vrai si l'échéance tombe au mois `mois` (1 à 12)."""
    k = (mois - r.premier_mois) % 12
    return r.pas > 0 and k % r.pas == 0 and k // r.pas < r.occurrences


def plus_mois(d: date, n: int) -> date:
    """Le même jour `n` mois plus tard ; ramené au dernier jour d'un mois plus court."""
    total = d.year * 12 + d.month - 1 + n
    annee, mois = divmod(total, 12)
    mois += 1
    return date(annee, mois, min(d.day, calendar.monthrange(annee, mois)[1]))


def libelle_echelonne(e: dict) -> str:
    return f"Échelonné : {e['marchand']} ({e['echeances']} fois)"


def echeances_echelonne(e: dict) -> list[tuple[date, int]]:
    """Les échéances d'un paiement échelonné : (date, montant), anniversaires mensuels de la 1re. La 1re porte les
    centimes de l'arrondi : la somme fait toujours le total."""
    premiere = date.fromisoformat(str(e["premiere_echeance"])[:10])
    total, n = int(e["montant_total"]), int(e["echeances"])
    montant = diviser(total, n)
    return [(plus_mois(premiere, k), montant if k else total - montant * (n - 1)) for k in range(n)]


def mois_prevus(conn: sqlite3.Connection, annee: int) -> dict[int, dict[int, int]]:
    """Les montants prévus des revenus irréguliers pour l'année : revenu → {mois: montant}. Un revenu pas encore réglé
    pour cette année reprend les montants de la dernière année réglée avant elle."""
    prevus: dict[int, dict[int, int]] = {}
    for rid, mois, montant in conn.execute(
            "SELECT revenu_id, mois, montant FROM revenus_mois m WHERE annee ="
            " (SELECT max(annee) FROM revenus_mois WHERE revenu_id = m.revenu_id AND annee <= ?)", (annee,)):
        prevus.setdefault(rid, {})[mois] = montant
    return prevus


def primes_prevues(conn: sqlite3.Connection, annee: int) -> dict[int, dict[int, int]]:
    """Les primes saisies (« dont prime ») des revenus irréguliers, prises dans la même année que leurs montants :
    revenu → {mois: prime}. Un mois absent : rien n'a été dit."""
    primes: dict[int, dict[int, int]] = {}
    for rid, mois, prime in conn.execute(
            "SELECT m.revenu_id, m.mois, m.prime FROM revenus_mois m JOIN revenus r ON r.id = m.revenu_id"
            " WHERE r.variable = 1 AND m.prime IS NOT NULL AND m.annee ="
            " (SELECT max(annee) FROM revenus_mois WHERE revenu_id = m.revenu_id AND annee <= ?)", (annee,)):
        primes.setdefault(rid, {})[mois] = prime
    return primes


def annees_des_montants(conn: sqlite3.Connection, annee: int) -> dict[int, int]:
    """Revenu → l'année d'où viennent ses montants prévus pour `annee` (elle-même, ou une année d'avant)."""
    return dict(conn.execute("SELECT revenu_id, max(annee) FROM revenus_mois WHERE annee <= ? GROUP BY revenu_id",
                             (annee,)).fetchall())


def montant_revenu(revenu, mois: int, prevus: dict[int, int] | None, connues: dict[str, dict]) -> int:
    """Ce qu'un revenu rapporte au mois `mois` : pour un revenu irrégulier, le montant prévu de ce mois s'il y en a un
    (0 : rien ce mois-là) ; sinon son montant habituel, si sa périodicité le fait tomber ce mois-là."""
    if revenu["variable"] and prevus and mois in prevus:
        return prevus[mois]
    if du(rythme(connues.get(revenu["periodicite"])), mois):
        return revenu["montant"] or 0
    return 0


def periodicites(conn: sqlite3.Connection) -> dict[str, dict]:
    return {r["nom"]: dict(r) for r in conn.execute("SELECT nom, occurrences, premier_mois, mois_consecutifs"
                                                     " FROM periodicites")}


def echeances_fixees(conn: sqlite3.Connection) -> dict[int, dict[str, list[dict]]]:
    """Les échéanciers posés sur les charges : charge → {mois AAAA-MM: ses échéances}. Un mois présent mais vide : rien
    ne tombe ce mois-là."""
    fixees: dict[int, dict[str, list[dict]]] = {}
    for r in conn.execute("SELECT charge_id, jour, montant, solde FROM charges_echeances ORDER BY charge_id, jour, solde"):
        du_mois = fixees.setdefault(r["charge_id"], {}).setdefault(r["jour"][:7], [])
        if r["montant"]:
            du_mois.append({"date": r["jour"], "montant": r["montant"], "solde": bool(r["solde"])})
    return fixees


def _fins_de_credit(conn: sqlite3.Connection) -> dict[int, str]:
    """Charge cochée « retirer à la fin du crédit » → le dernier mois (AAAA-MM) où elle tombe : celui de la dernière
    échéance du crédit, le mois courant s'il est déjà soldé. Sans charge cochée, rien à calculer."""
    if not conn.execute("SELECT 1 FROM charges WHERE fin_avec_credit = 1 AND suspendue_le IS NULL LIMIT 1").fetchone():
        return {}
    from . import credits         # credits lit l'échéancier : importé ici pour ne pas boucler
    aujourdhui = date.today()
    cochees = {r[0] for r in conn.execute("SELECT id FROM charges WHERE fin_avec_credit = 1")}
    fins = {}
    for charge, l in credits.charges_liees(conn, aujourdhui).items():
        if charge in cochees and (l["termine"] or l["derniere"]):
            fins[charge] = f"{aujourdhui:%Y-%m}" if l["termine"] else l["derniere"][:7]
    return fins


def du_au_mois(conn: sqlite3.Connection, annee: int, mois: int, *, quoi: str, pour: str) -> list[Echeance]:
    """Ce qui tombe au mois (`annee`, `mois`) : charges ou revenus dont la case `pour` (projection, prevision)
    n'est pas décochée et dont le montant n'est pas nul (hors charges en pause) ; pour les charges, aussi les échéances d'échelonnés ; pour un
    revenu irrégulier, le montant prévu du mois. Un crédit qu'aucune charge ne paie compte par sa mensualité."""
    if quoi not in ("charges", "revenus") or pour not in ("projection", "prevision"):
        raise ValueError("Échéancier : quoi = charges ou revenus, pour = projection ou prevision.")
    if quoi == "revenus" and pour == "prevision":
        raise ValueError("Les revenus n'entrent pas dans la prévision par l'échéancier.")
    connues = periodicites(conn)
    if quoi == "revenus":
        prevus = mois_prevus(conn, annee)
        resultat = []
        for r in conn.execute("SELECT id, libelle, categorie, sous_categorie, montant, periodicite, jour, variable"
                              " FROM revenus WHERE projection <> 0 ORDER BY ordre, id"):
            montant = montant_revenu(r, mois, prevus.get(r["id"]), connues)
            if montant > 0:
                resultat.append(Echeance("revenu", r["id"], r["libelle"], r["categorie"], r["sous_categorie"],
                                         montant, r["jour"]))
        return resultat
    premier = "premier_mois" if quoi == "charges" else "NULL AS premier_mois"
    origine = "charge" if quoi == "charges" else "revenu"
    resultat = []
    fins = _fins_de_credit(conn) if quoi == "charges" else {}
    fixees = echeances_fixees(conn) if quoi == "charges" else {}
    for r in conn.execute(f"SELECT id, libelle, categorie, sous_categorie, montant, periodicite, jour, {premier}"
                          f" FROM {quoi} WHERE {pour} <> 0 AND coalesce(montant, 0) > 0"
                          f"{' AND suspendue_le IS NULL' if quoi == 'charges' else ''} ORDER BY ordre, id"):
        if r["id"] in fins and f"{annee:04d}-{mois:02d}" > fins[r["id"]]:
            continue                 # après la dernière échéance du crédit qu'elle paie
        if (du_mois := fixees.get(r["id"], {}).get(f"{annee:04d}-{mois:02d}")) is not None:
            resultat += [Echeance(origine, r["id"], r["libelle"], r["categorie"], r["sous_categorie"], e["montant"],
                                  int(e["date"][8:10])) for e in du_mois]
            continue                 # l'échéancier de sa facture remplace la périodicité
        if du(rythme(connues.get(r["periodicite"]), r["premier_mois"]), mois):
            resultat.append(Echeance(origine, r["id"], r["libelle"], r["categorie"], r["sous_categorie"],
                                     r["montant"], r["jour"]))
    if quoi == "charges":
        for e in conn.execute("SELECT * FROM echelonnes ORDER BY premiere_echeance, id"):
            for jour, montant in echeances_echelonne(dict(e)):
                if (jour.year, jour.month) == (annee, mois):
                    resultat.append(Echeance("echelonne", e["id"], libelle_echelonne(dict(e)), e["categorie"],
                                             e["sous_categorie"], montant, jour.day))
        if conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone():
            from . import credits    # credits lit l'échéancier : import tardif
            cle = f"{annee:04d}-{mois:02d}"
            for c in credits.sans_charge(conn, date.today()):
                if c["du"] <= cle <= c["au"]:
                    resultat.append(Echeance("credit", c["id"], f"Crédit : {c['nom']}", CREDITS, "", c["mensualite"],
                                             c["jour"]))
    return resultat
