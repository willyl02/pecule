"""Projection du mois (docs/reference/tableau-de-bord.md § 4) : jour par jour, le solde du compte suivi
jusqu'à la fin du mois calendaire, réel jusqu'à la dernière date du journal (la frontière), projeté au-delà avec
l'échéancier des charges et des revenus et les débits différés des cartes.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from .argent import diviser, en_centimes
from .db import sans_accents
from .echeancier import du_au_mois
from .journal import derniere_date
from .tableau_de_bord import solde_au

_ORDRE_GENRE = {"revenu": 0, "charge": 1, "debit_differe": 2}
# Le solde à garder en fin de mois (hypothèse en euros) : le reste à vivre est ce qui reste au-dessus.
HYPOTHESE_PLANCHER = "solde_plancher"
LIBELLE_PLANCHER = "Solde à garder en fin de mois (€)"


def plancher(conn: sqlite3.Connection) -> int:
    """Le solde à garder en centimes ; absent, vide ou négatif : 0."""
    ligne = conn.execute("SELECT valeur FROM hypotheses WHERE cle = ?", (HYPOTHESE_PLANCHER,)).fetchone()
    valeur = en_centimes(ligne["valeur"]) if ligne and ligne["valeur"] is not None else None
    return max(valeur or 0, 0)


def reste_a_vivre(pr: dict, plancher: int) -> dict:
    """Ce qu'on peut encore dépenser d'ici la fin du mois : le solde projeté au dernier jour moins le solde à garder,
    et par jour sur les jours non encore relevés (du lendemain de la frontière à la fin du mois)."""
    debut = date.fromisoformat(pr["debut"])
    fin = date(debut.year, debut.month, calendar.monthrange(debut.year, debut.month)[1])
    frontiere = date.fromisoformat(pr["frontiere"]) if pr["frontiere"] else None
    if frontiere is None or frontiere < debut:
        jours = fin.day
    else:
        jours = max((fin - frontiere).days, 0)
    montant = pr["fin_de_mois"] - plancher
    return {"montant": montant, "plancher": plancher, "fin_de_mois": pr["fin_de_mois"], "jours": jours,
            "par_jour": diviser(montant, jours) if montant > 0 and jours > 0 else None, "au": pr["frontiere"],
            "jusqu_au": fin.isoformat()}


def _mois_plus(annee: int, mois: int, n: int) -> tuple[int, int]:
    total = annee * 12 + mois - 1 + n
    return total // 12, total % 12 + 1


def premier_mois(conn: sqlite3.Connection) -> tuple[int, int] | None:
    """Le mois de la plus ancienne opération du journal (None sans journal)."""
    debut = conn.execute("SELECT min(date) FROM operations").fetchone()[0]
    return (int(debut[:4]), int(debut[5:7])) if debut else None


def budgets_prevus(conn: sqlite3.Connection, annee: int, mois: int) -> int:
    """Les dépenses courantes prévues d'un mois à venir : les budgets de la Prévision (la saisie du mois, sinon le
    réglage de l'année ; une année pas encore réglée reprend ceux de la dernière année réglée)."""
    from .prevision import postes   # prevision lit le tableau de bord : import tardif
    total = 0
    for p in postes(conn):
        if p.poste != "budget":
            continue
        saisie = conn.execute("SELECT valeur FROM prevision_saisies WHERE annee = ? AND poste = 'budget'"
                              " AND categorie = ? AND mois = ?", (annee, p.categorie, mois)).fetchone()
        if saisie is None:
            saisie = conn.execute("SELECT valeur FROM prevision_reglages WHERE poste = 'budget' AND categorie = ?"
                                  " AND annee <= ? ORDER BY annee DESC LIMIT 1", (p.categorie, annee)).fetchone()
        total += (saisie[0] or 0) if saisie else 0
    return total


def projeter(conn: sqlite3.Connection, compte: str | None, aujourd_hui: date,
             mois: tuple[int, int] | None = None) -> dict | None:
    """Le mois en cours, ou un autre : passé, il est réel ; à venir (jusqu'à douze mois), il part du solde projeté
    en fin du mois précédent et compte, en plus de l'échéancier, les budgets de la Prévision répartis jour par jour."""
    if not compte:
        return None
    courant = (aujourd_hui.year, aujourd_hui.month)
    cible = mois or courant
    limite = _mois_plus(*courant, 12)
    if cible > limite:
        raise ValueError("La projection va jusqu'à douze mois après le mois en cours.")
    frontiere = derniere_date(conn)
    if cible <= courant:
        resultat = _projeter(conn, compte, *cible, frontiere, solde_au(conn, compte, date(*cible, 1)), 0)
    else:
        resultat = _projeter(conn, compte, *courant, frontiere, solde_au(conn, compte, date(*courant, 1)), 0)
        a, m = courant
        while (a, m) < cible:
            a, m = _mois_plus(a, m, 1)
            resultat = _projeter(conn, compte, a, m, frontiere, resultat["fin_de_mois"], budgets_prevus(conn, a, m))
    premier = premier_mois(conn)
    resultat["statut"] = "réalisé" if cible < courant else ("en cours" if cible == courant else "prévu")
    resultat["precedent"] = "%04d-%02d" % _mois_plus(*cible, -1) if premier and cible > premier else None
    resultat["suivant"] = "%04d-%02d" % _mois_plus(*cible, 1) if cible < limite else None
    resultat["an_dernier"] = _an_dernier(conn, compte, *cible, frontiere, premier)
    return resultat


def _an_dernier(conn: sqlite3.Connection, compte: str, annee: int, mois: int, frontiere: str | None,
                premier: tuple[int, int] | None) -> dict | None:
    """Le solde réel en fin de chaque jour du même mois un an plus tôt (jusqu'à la dernière date du journal), pour
    comparer : {mois, soldes}. None si le journal ne remonte pas jusque-là."""
    a = annee - 1
    if not premier or not frontiere or (a, mois) < premier:
        return None
    debut = date(a, mois, 1)
    fin = min(date(a, mois, calendar.monthrange(a, mois)[1]), date.fromisoformat(frontiere[:10]))
    if fin < debut:
        return None
    mouvements = dict(conn.execute(
        "SELECT CAST(substr(date, 9, 2) AS INTEGER), sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END)"
        " FROM operations WHERE compte = ? AND date >= ? AND date <= ? GROUP BY 1",
        (compte, debut.isoformat(), fin.isoformat())).fetchall())
    solde, soldes = solde_au(conn, compte, debut), []
    for n in range(1, fin.day + 1):
        solde += mouvements.get(n, 0)
        soldes.append(solde)
    return {"mois": f"{a:04d}-{mois:02d}", "soldes": soldes}


def alerte_decouvert(conn: sqlite3.Connection, compte: str | None, aujourd_hui: date) -> dict | None:
    """Le premier mois, du mois en cours à douze mois devant, où le solde projeté passerait sous zéro (les jours déjà
    au journal ne comptent pas) : {mois, date (le premier jour sous zéro), point_bas, point_bas_le, decouvert,
    depasse (au-delà du découvert autorisé)}. None si rien de tel n'est prévu."""
    if not compte:
        return None
    frontiere = derniere_date(conn)
    a, m = aujourd_hui.year, aujourd_hui.month
    pr = _projeter(conn, compte, a, m, frontiere, solde_au(conn, compte, date(a, m, 1)), 0)
    for i in range(13):
        if i:
            a, m = _mois_plus(a, m, 1)
            pr = _projeter(conn, compte, a, m, frontiere, pr["fin_de_mois"], budgets_prevus(conn, a, m))
        sous = [j for j in pr["jours"] if j["solde"] < 0 and (frontiere is None or j["date"] > frontiere)]
        if sous:
            bas = min(sous, key=lambda j: j["solde"])
            return {"mois": f"{a:04d}-{m:02d}", "date": sous[0]["date"], "point_bas": bas["solde"],
                    "point_bas_le": bas["date"], "decouvert": pr["decouvert"],
                    "depasse": bas["solde"] < -pr["decouvert"]}
    return None


def _projeter(conn: sqlite3.Connection, compte: str, annee: int, mois: int, frontiere: str | None, solde_debut: int,
              budgets: int) -> dict:
    dernier = calendar.monthrange(annee, mois)[1]
    debut, fin = date(annee, mois, 1), date(annee, mois, dernier)

    def projete(jour: date) -> bool:
        return frontiere is None or jour.isoformat() > frontiere

    # Échéancier du mois : un jour absent du mois (29, 30, 31) tombe le dernier jour.
    prevus: dict[int, dict[str, int]] = {n: {"revenu": 0, "charge": 0} for n in range(1, dernier + 1)}
    a_venir, sans_jour = [], []
    for quoi, genre in (("charges", "charge"), ("revenus", "revenu")):
        for e in du_au_mois(conn, annee, mois, quoi=quoi, pour="projection"):
            if not e.jour:
                sans_jour.append(e.libelle)
                continue
            jour = date(annee, mois, min(e.jour, dernier))
            if projete(jour):
                prevus[jour.day][genre] += e.montant
                a_venir.append({"date": jour.isoformat(), "libelle": e.libelle, "montant": e.montant, "genre": genre})

    # Débits différés : achats des autres comptes réglés ce mois-ci, après la frontière.
    differes: dict[int, int] = {}
    for reglement, autre, montant in conn.execute(
            "SELECT date_reglement, compte, sum(CASE type WHEN 'Dépense' THEN montant ELSE -montant END)"
            " FROM operations WHERE compte <> ? AND date_reglement >= ? AND date_reglement <= ?"
            " GROUP BY 1, 2 ORDER BY 1, 2", (compte, debut.isoformat(), fin.isoformat())):
        jour = date.fromisoformat(reglement[:10])
        if projete(jour) and montant:
            differes[jour.day] = differes.get(jour.day, 0) + montant
            a_venir.append({"date": jour.isoformat(), "libelle": f"Débit différé : {autre}", "montant": montant,
                            "genre": "debit_differe"})

    enregistres = dict(conn.execute(
        "SELECT CAST(substr(date, 9, 2) AS INTEGER), sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END)"
        " FROM operations WHERE compte = ? AND date >= ? AND date <= ? GROUP BY 1",
        (compte, debut.isoformat(), fin.isoformat())).fetchall())

    jours, solde = [], solde_debut
    for n in range(1, dernier + 1):
        jour = date(annee, mois, n)
        reel = not projete(jour)
        ligne = {"jour": n, "date": jour.isoformat(), "enregistre": enregistres.get(n, 0) if reel else 0,
                 "revenus_prevus": prevus[n]["revenu"], "charges_prevues": prevus[n]["charge"],
                 "debits_differes": differes.get(n, 0),
                 "budgets_prevus": budgets * n // dernier - budgets * (n - 1) // dernier}
        solde += (ligne["enregistre"] + ligne["revenus_prevus"] - ligne["charges_prevues"] - ligne["debits_differes"]
                  - ligne["budgets_prevus"])
        jours.append({**ligne, "solde": solde})

    def somme(cle: str) -> int:
        return sum(j[cle] for j in jours)

    bas = min(jours, key=lambda j: j["solde"])    # min garde le premier jour atteint
    decouvert = conn.execute("SELECT decouvert FROM comptes WHERE nom = ?", (compte,)).fetchone()
    a_venir.sort(key=lambda a: (a["date"], _ORDRE_GENRE[a["genre"]], a["libelle"]))
    resultat = {"compte": compte, "debut": debut.isoformat(), "solde_debut": solde_debut, "frontiere": frontiere,
            "jours": jours, "enregistre": somme("enregistre"), "revenus_a_venir": somme("revenus_prevus"),
            "charges_a_venir": somme("charges_prevues"), "debits_a_venir": somme("debits_differes"),
            "budgets_a_venir": somme("budgets_prevus"),
            "fin_de_mois": solde, "point_bas": bas["solde"], "point_bas_le": bas["date"],
            "decouvert": decouvert[0] if decouvert else 0, "a_venir": a_venir, "sans_jour": sans_jour}
    resultat["reste_a_vivre"] = reste_a_vivre(resultat, plancher(conn))
    return resultat


def revenus_a_venir(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> list[dict]:
    """Pour chaque mois de l'année (douze entrées) : les revenus récurrents cochés Projection encore attendus, ceux
    dont la date tombe après la dernière date du journal, jusqu'au mois en cours (au-delà, c'est la Prévision). Un
    revenu irrégulier compte pour son montant prévu du mois. Un revenu qui a un libellé bancaire et dont un virement
    est déjà au journal ce mois-là n'est plus attendu. Rend [{montant, lignes: [{libelle, montant, date}]}]."""
    resultat = [{"montant": 0, "lignes": []} for _ in range(12)]
    frontiere = derniere_date(conn)
    if frontiere is None:
        return resultat
    borne = date.fromisoformat(frontiere[:10])
    cles = {r[0]: (r[1] or "").strip() for r in conn.execute("SELECT id, libelle_bancaire FROM revenus")}
    for m in range(1, 13):
        if (annee, m) > (aujourd_hui.year, aujourd_hui.month):
            break
        dernier = calendar.monthrange(annee, m)[1]
        debut, fin = date(annee, m, 1), date(annee, m, dernier)
        if fin <= borne:
            continue
        for e in du_au_mois(conn, annee, m, quoi="revenus", pour="projection"):
            jour = date(annee, m, min(e.jour or dernier, dernier))
            if jour <= borne:
                continue
            cle = cles.get(e.id)
            if cle and conn.execute("SELECT 1 FROM operations WHERE type = 'Revenu' AND date >= ? AND date <= ?"
                                    " AND sans_accents(libelle) LIKE ?",
                                    (debut.isoformat(), fin.isoformat(), f"%{sans_accents(cle)}%")).fetchone():
                continue
            resultat[m - 1]["lignes"].append({"libelle": e.libelle, "montant": e.montant, "date": jour.isoformat()})
            resultat[m - 1]["montant"] += e.montant
        resultat[m - 1]["lignes"].sort(key=lambda x: (x["date"], x["libelle"]))
    return resultat
