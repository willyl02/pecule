"""La surveillance : quatre contrôles recalculés à chaque ouverture (docs/reference/surveillance.md).

« Aujourd'hui » est la date où le journal est à jour (`journal.derniere_date`), pas la date du jour : un relevé
importé en retard ne fait pas croire à des prélèvements manquants. Les libellés sont comparés en majuscules par
Python (accents compris), pas par SQLite.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from . import echeancier, journal
from .imports.paypal import NON_VENTILES

JOURS_NOUVEAUX = 60
JOURS_D_ECART = 10          # un prélèvement avancé ou retardé d'un mois sur l'autre (le 1er passé le 30)


def _cle_charge(c) -> str:
    return (c["libelle_bancaire"].strip() or c["libelle"][:12]).strip().upper()


def repartir(lignes: list[dict], charges: list) -> dict[int, list[dict]]:
    """Les lignes d'une clé partagée entre `charges` (ordre de la table) : chaque ligne à la charge de montant le plus
    proche en relatif ; à égalité exacte, par rang de la ligne dans son mois ; une charge sans montant garde tout."""
    resultat = {c["id"]: [] for c in charges}
    avec_montant = [c for c in charges if c["montant"]]
    rangs: dict[str, int] = {}
    for ligne in lignes:
        mois = ligne["date"][:7]
        rang = rangs.get(mois, 0)
        rangs[mois] = rang + 1
        for c in charges:
            if not c["montant"]:
                resultat[c["id"]].append(ligne)
        if not avec_montant:
            continue
        distances = [Fraction(abs(ligne["montant"] - c["montant"]), c["montant"]) for c in avec_montant]
        proches = [c for c, d in zip(avec_montant, distances) if d == min(distances)]
        resultat[proches[rang % len(proches)]["id"]].append(ligne)
    return resultat


def rattacher(conn: sqlite3.Connection) -> dict[int, list[dict]]:
    """Id de chaque charge → ses prélèvements (dépenses dont le libellé contient sa clé), dans l'ordre date, id."""
    charges = conn.execute("SELECT id, libelle, montant, libelle_bancaire FROM charges ORDER BY ordre, id").fetchall()
    par_cle: dict[str, list] = {}
    for c in charges:
        cle = _cle_charge(c)
        if cle:
            par_cle.setdefault(cle, []).append(c)
    depenses = [{"id": r["id"], "date": r["date"], "montant": r["montant"], "libelle": r["libelle"],
                 "compte": r["compte"], "_maj": r["libelle"].upper()}
                for r in conn.execute("SELECT id, date, montant, libelle, compte FROM releve WHERE type = 'Dépense'"
                                      " ORDER BY date, id")]
    resultat = {c["id"]: [] for c in charges}
    for cle, groupe in par_cle.items():
        lignes = [{k: v for k, v in d.items() if k != "_maj"} for d in depenses if cle in d["_maj"]]
        resultat.update(repartir(lignes, groupe))
    return resultat


def attendues(conn, rattaches) -> list[dict]:
    """Les charges dont le jour est passé sans prélèvement au journal, chacune à la date du relevé du compte qui la
    paie (celui de son dernier prélèvement, à défaut le compte suivi) : une carte plus à jour que le compte courant ne
    fait pas croire que les charges du compte manquent."""
    from .tableau_de_bord import compte_suivi   # le tableau de bord lit la projection, qui lit ce module
    periodicites = echeancier.periodicites(conn)
    suivi, dates = compte_suivi(conn), {}
    comptes = {r[0] for r in conn.execute("SELECT nom FROM comptes")}
    resultat, fixees = [], echeancier.echeances_fixees(conn)
    for c in conn.execute("SELECT id, libelle, categorie, montant, jour, periodicite, premier_mois, projection,"
                          " libelle_bancaire FROM charges WHERE projection = 1 AND jour IS NOT NULL AND suspendue_le IS NULL"
                          " ORDER BY ordre, id"):
        prelevements = rattaches.get(c["id"], [])
        compte = prelevements[-1]["compte"] if prelevements and prelevements[-1]["compte"] in comptes else suivi
        if compte not in dates:
            dates[compte] = date.fromisoformat((journal.derniere_date_du_compte(conn, compte) if compte
                                                else journal.derniere_date(conn))[:10])
        au = dates[compte]
        mois, dernier_jour = au.isoformat()[:7], calendar.monthrange(au.year, au.month)[1]
        montant, jour = c["montant"], c["jour"]
        du_mois = fixees.get(c["id"], {}).get(mois)
        if du_mois is not None:
            if not du_mois:
                continue             # l'échéancier de sa facture : rien ce mois-ci
            montant, jour = du_mois[0]["montant"], int(du_mois[0]["date"][8:10])
        prevue = au.replace(day=min(jour, dernier_jour))
        if prevue > au:
            continue
        if du_mois is None and not echeancier.du(echeancier.rythme(periodicites.get(c["periodicite"]), c["premier_mois"]), au.month):
            continue
        if any(p["date"][:7] == mois or abs((date.fromisoformat(p["date"][:10]) - prevue).days) <= JOURS_D_ECART
               for p in prelevements):
            continue
        if not prelevements:
            motif = "Jamais trouvé au journal" if c["libelle_bancaire"].strip() else "Libellé bancaire à renseigner"
        else:
            motif = "Rien trouvé ce mois-ci"
        resultat.append({"charge_id": c["id"], "libelle": c["libelle"], "categorie": c["categorie"],
                         "montant": montant, "jour": jour,
                         "dernier": prelevements[-1]["date"] if prelevements else None, "motif": motif})
    resultat.sort(key=lambda a: a["jour"])   # tri stable : à jour égal, l'ordre de la table
    return resultat


def prevu_par_l_echeancier(fixees: dict[str, list[dict]] | None, prelevement: dict) -> bool:
    """Vrai si l'échéancier de la charge annonçait ce prélèvement (à 1 € près), ce mois-là ou autour de sa date."""
    jour = date.fromisoformat(prelevement["date"][:10])
    return any(abs(e["montant"] - prelevement["montant"]) <= 100
               and abs((date.fromisoformat(e["date"]) - jour).days) <= JOURS_D_ECART
               for du_mois in (fixees or {}).values() for e in du_mois)


def ecarts(conn, rattaches) -> list[dict]:
    resultat, fixees = [], echeancier.echeances_fixees(conn)
    for c in conn.execute("SELECT id, libelle, montant FROM charges WHERE montant > 0 AND suspendue_le IS NULL"
                          " ORDER BY ordre, id"):
        prelevements = rattaches.get(c["id"], [])
        if len(prelevements) < 3:
            continue
        siennes = fixees.get(c["id"], {})
        if siennes and (prelevements[-1]["date"][:7] < max(siennes) and prelevements[-1]["date"][:7] not in siennes
                        or prevu_par_l_echeancier(siennes, prelevements[-1])):
            continue                 # l'échéancier explique les montants (ou n'a pas encore commencé)
        montants = sorted(p["montant"] for p in prelevements)
        paliers = [montants[0]]
        for m in montants[1:]:
            if 10 * abs(m - paliers[-1]) > paliers[-1]:
                paliers.append(m)
        dernier = prelevements[-1]
        declare = c["montant"]
        if len(paliers) >= 2:
            motif = "Plusieurs montants"
        elif 10 * abs(dernier["montant"] - declare) > declare:
            motif = "Montant en hausse" if dernier["montant"] > declare else "Montant en baisse"
            paliers = []
        else:
            continue
        resultat.append({"charge_id": c["id"], "libelle": c["libelle"], "montant": declare,
                         "dernier_montant": dernier["montant"], "ecart": (dernier["montant"] - declare) / declare,
                         "dernier": dernier["date"], "motif": motif, "paliers": paliers})
    return resultat


def _nouveaux(conn, au: date) -> list[dict]:
    seuil, fin = (au - timedelta(days=JOURS_NOUVEAUX)).isoformat(), au.isoformat()
    anciennes: set[str] = set()
    premieres: dict[str, dict] = {}
    for r in conn.execute("SELECT id, date, libelle, montant, type, compte, categorie FROM releve"
                          " WHERE date <= ? ORDER BY date, id", (fin,)):
        cle = r["libelle"].strip().upper()[:14]
        if not cle:
            continue
        if r["date"] < seuil:
            anciennes.add(cle)
        elif cle not in premieres:
            premieres[cle] = dict(r)
    nouveaux = [l for cle, l in premieres.items() if cle not in anciennes]
    return sorted(nouveaux, key=lambda l: (l["date"], l["id"]), reverse=True)


def _non_ventiles(conn) -> dict:
    groupes: dict[str, list[int]] = {}
    for r in conn.execute("SELECT libelle, montant FROM operations WHERE type = 'Dépense' AND categorie = ?",
                          (NON_VENTILES,)):
        g = groupes.setdefault(r["libelle"].strip().upper()[:30], [0, 0])
        g[0] += 1
        g[1] += r["montant"]
    total = sum(m for _, m in groupes.values())
    lignes, cumul = [], 0
    for cle, (nombre, montant) in sorted(groupes.items(), key=lambda x: (-x[1][1], x[0])):
        cumul += montant
        lignes.append({"cle": cle, "nombre": nombre, "montant": montant,
                       "part": montant / total if total else None, "cumul": cumul / total if total else None})
    return {"lignes": lignes, "total": total}


def calculer(conn: sqlite3.Connection) -> dict:
    """Les quatre blocs, à la date où le journal est à jour (`au`), et les virements notés encore attendus ; journal
    vide : rien à signaler."""
    from . import virements               # les virements lisent l'épargne, qui lit ce module
    virements.rapprocher(conn)
    en_attente = [v for v in virements.lister(conn) if v["statut"] not in ("retrouvé", "à la banque")]
    au = journal.derniere_date(conn)
    if not au:
        return {"au": None, "attendues": [], "ecarts": [], "nouveaux": [], "non_ventiles": {"lignes": [], "total": 0},
                "virements": en_attente}
    jour = date.fromisoformat(au)
    rattaches = rattacher(conn)
    return {"au": au, "attendues": attendues(conn, rattaches), "ecarts": ecarts(conn, rattaches),
            "nouveaux": _nouveaux(conn, jour), "non_ventiles": _non_ventiles(conn), "virements": en_attente}
