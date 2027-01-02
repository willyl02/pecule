"""Le patrimoine (spec lot 6 § 6.4) : comptes courants, livrets, biens et dettes, un point par fin de mois du premier
mois du journal au dernier relevé. Seuls les biens et les dettes se saisissent (valeurs datées, en ligne droite entre
deux dates) ; comptes et livrets se recalculent à partir du journal et de la page Épargne, et le restant dû des crédits
à partir de la page Crédits. `projeter` prolonge le tout sur quelques années, en trois scénarios.
"""
from __future__ import annotations

import calendar
import json
import sqlite3
from datetime import date
from decimal import Decimal
from itertools import pairwise

from . import actions, banque_journal, credits, epargne
from .argent import arrondir
from .db import transaction
from .echeancier import plus_mois
from .journal import derniere_date
from .tableau_de_bord import solde_au

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
GENRES = ("bien", "dette")
ACTIONS = ("élément du patrimoine", "élément du patrimoine supprimé", "valeur du patrimoine",
           "valeur du patrimoine supprimée")
HORIZONS = (1, 3, 5, 10, 20)                # en années
DEFAUTS = {"annees": 5, "mensuel": None, "ecart": 10000, "biens": 0.0, "liberees": False}
PASSE_MONTRE = 24                           # mois du passé sur le graphique de la projection


# --- saisie ----------------------------------------------------------------------------------------------------------

def enregistrer_element(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, nom: str,
                        genre: str) -> int:
    """Crée (id None) ou modifie un bien ou une dette ; le nom est unique (sans tenir compte des majuscules)."""
    nom = " ".join((nom or "").split())
    if not nom:
        raise ValueError("Donne un nom au bien ou à la dette.")
    if genre not in GENRES:
        raise ValueError("Un élément du patrimoine est un bien ou une dette.")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM patrimoine_elements WHERE lower(nom) = lower(?) AND id IS NOT ?",
                        (nom, id)).fetchone():
            raise ValueError(f"« {nom} » existe déjà dans le patrimoine.")
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM patrimoine_elements").fetchone()[0]
            # les crédits sont déjà comptés : une dette qu'on ajoute ensuite en est une autre
            autre = 0 if genre == "dette" and conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone() else None
            id = conn.execute("INSERT INTO patrimoine_elements (nom, genre, ordre, dans_credits, cree_par)"
                              " VALUES (?, ?, ?, ?, ?)", (nom, genre, ordre, autre, personne_id)).lastrowid
        elif not conn.execute(f"UPDATE patrimoine_elements SET nom = ?, genre = ?, modifie_par = ?,"
                              f" modifie_le = {MAINTENANT} WHERE id = ?", (nom, genre, personne_id, id)).rowcount:
            raise ValueError("Cet élément n'existe plus.")
        actions.noter(conn, personne_id, ACTIONS[0], f"{nom} ({genre})")
    return id


def dire_si_credit(conn: sqlite3.Connection, personne_id: int | None, id: int, dans_credits: bool) -> None:
    """Cette dette saisie à la main est-elle un crédit de la page Crédits ? Si oui, elle n'est plus comptée ici."""
    with transaction(conn):
        ligne = conn.execute("SELECT nom, genre FROM patrimoine_elements WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            raise ValueError("Cet élément n'existe plus.")
        if ligne["genre"] != "dette":
            raise ValueError("Seule une dette peut être un crédit.")
        conn.execute(f"UPDATE patrimoine_elements SET dans_credits = ?, modifie_par = ?, modifie_le = {MAINTENANT}"
                     " WHERE id = ?", (int(dans_credits), personne_id, id))
        actions.noter(conn, personne_id, ACTIONS[0], f"{ligne['nom']} ({'crédit' if dans_credits else 'autre dette'})")


def supprimer_element(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """L'élément et ses valeurs."""
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM patrimoine_elements WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        conn.execute("DELETE FROM patrimoine_elements WHERE id = ?", (id,))
        actions.noter(conn, personne_id, ACTIONS[1], ligne["nom"])


def _jour(texte) -> date:
    try:
        if not isinstance(texte, str) or len(texte) != 10:
            raise ValueError
        return date.fromisoformat(texte)
    except ValueError:
        raise ValueError("Date invalide (AAAA-MM-JJ).") from None


def _element(conn: sqlite3.Connection, element_id: int) -> sqlite3.Row:
    ligne = conn.execute("SELECT nom FROM patrimoine_elements WHERE id = ?", (element_id,)).fetchone()
    if ligne is None:
        raise ValueError("Cet élément n'existe plus.")
    return ligne


def enregistrer_valeur(conn: sqlite3.Connection, personne_id: int | None, element_id: int, *, date: str,
                       valeur: int) -> None:
    """La valeur de l'élément à une date (centimes, une dette en positif) ; remplace celle du même jour."""
    jour = _jour(date)
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
        raise ValueError("La valeur est positive ou nulle (une dette se saisit en positif).")
    with transaction(conn):
        nom = _element(conn, element_id)["nom"]
        conn.execute("INSERT INTO patrimoine_valeurs (element_id, date, valeur) VALUES (?, ?, ?)"
                     " ON CONFLICT (element_id, date) DO UPDATE SET valeur = excluded.valeur",
                     (element_id, jour.isoformat(), valeur))
        conn.execute(f"UPDATE patrimoine_elements SET modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                     (personne_id, element_id))
        actions.noter(conn, personne_id, ACTIONS[2], f"{nom} au {jour:%d/%m/%Y}")


def supprimer_valeur(conn: sqlite3.Connection, personne_id: int | None, element_id: int, date: str) -> None:
    jour = _jour(date)
    with transaction(conn):
        nom = _element(conn, element_id)["nom"]
        if conn.execute("DELETE FROM patrimoine_valeurs WHERE element_id = ? AND date = ?",
                        (element_id, jour.isoformat())).rowcount:
            actions.noter(conn, personne_id, ACTIONS[3], f"{nom} au {jour:%d/%m/%Y}")


# --- calcul ----------------------------------------------------------------------------------------------------------

def valeur_au(points: list[tuple[date, int]], jour: date) -> int | None:
    """La valeur au jour donné : None avant le premier point, la dernière après le dernier, en ligne droite entre
    deux points (au jour près, arrondie au centime)."""
    if not points or jour < points[0][0]:
        return None
    for (d0, v0), (d1, v1) in pairwise(points):
        if d0 <= jour < d1:
            return arrondir(Decimal(v0) + Decimal(v1 - v0) * (jour - d0).days / (d1 - d0).days)
    return points[-1][1]


def elements(conn: sqlite3.Connection) -> list[dict]:
    """Les biens et les dettes saisis, avec leurs valeurs datées."""
    liste = []
    for e in conn.execute("SELECT id, nom, genre, dans_credits FROM patrimoine_elements ORDER BY ordre, id"):
        valeurs = [dict(v) for v in conn.execute("SELECT date, valeur FROM patrimoine_valeurs WHERE element_id = ?"
                                                 " ORDER BY date", (e["id"],))]
        liste.append({"id": e["id"], "nom": e["nom"], "genre": e["genre"], "valeurs": valeurs,
                      "derniere": valeurs[-1] if valeurs else None,
                      "dans_credits": None if e["dans_credits"] is None else bool(e["dans_credits"])})
    return liste


def a_dire(conn: sqlite3.Connection, saisis: list[dict]) -> list[dict] | None:
    """Les dettes saisies à la main dont on ne sait pas si elles sont déjà dans la page Crédits ; None sans crédit."""
    if not conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone():
        return None
    return [{"id": e["id"], "nom": e["nom"]} for e in saisis
            if e["genre"] == "dette" and e["dans_credits"] is None and any(v["valeur"] for v in e["valeurs"])]


def _fin_du_mois(jour: date) -> date:
    return jour.replace(day=calendar.monthrange(jour.year, jour.month)[1])


def calculer(conn: sqlite3.Connection) -> dict:
    """Le patrimoine mois par mois (centimes) ; net = comptes + livrets + biens − dettes. Les dettes : celles saisies à la
    main et le restant dû des crédits (`dont_credits`), sauf tant qu'une dette saisie pourrait être l'un d'eux."""
    saisis = elements(conn)
    questions = a_dire(conn, saisis)
    courants = [r["nom"] for r in conn.execute("SELECT nom FROM comptes WHERE nature = 'courant' ORDER BY ordre, nom")]
    avec_depart = {r["compte"] for r in conn.execute("SELECT compte FROM rapprochements")}
    au = derniere_date(conn)
    premiere = conn.execute("SELECT min(date) FROM operations").fetchone()[0]
    resultat = {"mois": [], "actuel": None, "evolution": None, "elements": saisis,
                "comptes_sans_depart": [c for c in courants if c not in avec_depart and banque_journal.depart(conn, c) is None], "au": au,
                "credits": {"comptes": questions == [], "a_dire": questions or [], "lignes": []}}
    if not au or not premiere:
        return resultat
    fin = date.fromisoformat(au[:10])
    livrets = [(l, epargne.taux_effectif(conn, l)) for l in epargne.livrets_avec_flux(conn)]
    series = [(e["genre"], [(date.fromisoformat(v["date"]), v["valeur"]) for v in e["valeurs"]]) for e in saisis
              if not e["dans_credits"]]
    jours, mois = [], date(int(premiere[:4]), int(premiere[5:7]), 1)
    while mois <= fin:
        jours.append(min(_fin_du_mois(mois), fin))
        mois = plus_mois(mois, 1)
    suivis = credits.restants(conn, jours, fin) if jours and resultat["credits"]["comptes"] else []
    resultat["credits"]["lignes"] = [{"id": c["id"], "nom": c["nom"], "restant": c["valeurs"][-1]} for c in suivis
                                     if c["valeurs"][-1]]
    for i, jour in enumerate(jours):
        lendemain = date.fromordinal(jour.toordinal() + 1)
        comptes = sum(solde_au(conn, c, lendemain) + banque_journal.en_avance(conn, c, jour.isoformat()) for c in courants)
        en_livrets = sum(epargne.solde_livret_au(conn, l, jour, t) for l, t in livrets)
        biens = sum(valeur_au(p, jour) or 0 for g, p in series if g == "bien")
        en_credits = sum(c["valeurs"][i] for c in suivis)
        dettes = sum(valeur_au(p, jour) or 0 for g, p in series if g == "dette") + en_credits
        resultat["mois"].append({"mois": f"{jour:%Y-%m}", "date": jour.isoformat(), "comptes": comptes,
                                 "livrets": en_livrets, "biens": biens, "dettes": dettes, "dont_credits": en_credits,
                                 "net": comptes + en_livrets + biens - dettes})
    points = resultat["mois"]
    resultat["actuel"] = points[-1]
    if len(points) > 1:
        dernier = points[-1]["mois"]
        un_an_avant = f"{int(dernier[:4]) - 1:04d}{dernier[4:]}"
        reference = next((p for p in points if p["mois"] == un_an_avant), points[0])
        resultat["evolution"] = {"depuis": reference["mois"], "ecart": points[-1]["net"] - reference["net"]}
    return resultat


# --- la projection -----------------------------------------------------------------------------------------------------

def _rythme(conn: sqlite3.Connection, premiere: str, fin: date) -> dict | None:
    """Ce que le foyer met de côté par mois : ce dont les comptes et les livrets ont grossi sur les douze derniers mois
    entiers (moins si le journal est plus court, trois au moins), sans les intérêts ni les remboursements anticipés, qui
    ne reviennent pas chaque mois. None si le journal est trop court."""
    apres = plus_mois(fin.replace(day=1), 1) if fin == _fin_du_mois(fin) else fin.replace(day=1)
    debut = max(plus_mois(apres, -12), date(int(premiere[:4]), int(premiere[5:7]), 1))
    n = (apres.year - debut.year) * 12 + apres.month - debut.month
    if n < 3:
        return None
    bornes = (debut.isoformat(), apres.isoformat())
    courants = [r["nom"] for r in conn.execute("SELECT nom FROM comptes WHERE nature = 'courant'")]
    total = sum(solde_au(conn, c, apres) - solde_au(conn, c, debut) for c in courants)
    total += sum(epargne.mouvements_entre(conn, l, *bornes) for l in epargne.livrets_avec_flux(conn))
    total += conn.execute("SELECT coalesce(sum(montant), 0) FROM operations WHERE date >= ? AND date < ? AND id IN"
                          " (SELECT operation_id FROM credits_anticipes WHERE operation_id IS NOT NULL)", bornes).fetchone()[0]
    return {"montant": round(total / n / 1000) * 1000, "mois": n, "du": bornes[0][:7],
            "au": f"{plus_mois(apres, -1):%Y-%m}"}


def reglages(texte: str | None) -> dict:
    """Les réglages de la projection (la préférence « projection_patrimoine »), vérifiés ; ceux d'origine sans elle."""
    try:
        donnee = json.loads(texte) if texte else {}
        r = {k: donnee.get(k, defaut) for k, defaut in DEFAUTS.items()}
        bon = (r["annees"] in HORIZONS and (r["mensuel"] is None or type(r["mensuel"]) is int and abs(r["mensuel"]) <= 10 ** 8)
               and type(r["ecart"]) is int and 0 <= r["ecart"] <= 10 ** 8 and type(r["biens"]) in (int, float)
               and -0.2 <= r["biens"] <= 0.2 and type(r["liberees"]) is bool)
    except (ValueError, TypeError, AttributeError):
        bon = False
    if not bon:
        raise ValueError("Ces réglages de la projection ne vont pas : des montants en euros, et entre -20 % et 20 % par an"
                         " pour les biens.")
    return r


def projeter(conn: sqlite3.Connection, r: dict) -> dict:
    """Le patrimoine des `annees` qui viennent, mois par mois, en trois scénarios : `mensuel` mis de côté chaque mois (le
    rythme observé s'il n'est pas donné), la même chose avec `ecart` en moins et en plus. Les crédits baissent selon leur
    échéancier, les livrets gagnent leurs intérêts, les biens prennent `biens` par an ; `liberees` : les mensualités des
    crédits finis sont mises de côté elles aussi."""
    base = calculer(conn)
    a = base["actuel"]
    sortie = {"reglages": r, "au": base["au"], "depart": a, "rythme": None, "mensuel": r["mensuel"] or 0, "taux_livrets": None,
              "liberable": 0, "passe": [], "points": [], "fin_credits": None, "positif": None}
    if a is None:
        return sortie
    fin = date.fromisoformat(a["date"])
    sortie["rythme"] = _rythme(conn, base["mois"][0]["mois"], fin)
    sortie["passe"] = [{"mois": p["mois"], "net": p["net"]} for p in base["mois"][-min(PASSE_MONTRE, 12 * r["annees"]) - 1:]]
    mensuel = r["mensuel"] if r["mensuel"] is not None else (sortie["rythme"] or {"montant": 0})["montant"]
    jours = [_fin_du_mois(plus_mois(fin.replace(day=1), k)) for k in range(1, 12 * r["annees"] + 1)]
    horizon = f"{jours[-1]:%Y-%m}"

    en_credits, liberations = [0] * len(jours), []
    if base["credits"]["lignes"]:
        suivis = credits.restants(conn, jours, fin)
        en_credits = [sum(c["valeurs"][i] for c in suivis) for i in range(len(jours))]
        liberations = [l for l in credits.calculer(conn, fin)["liberations"] if l["mois"] < horizon]
        sortie["fin_credits"] = next((f"{j:%Y-%m}" for j, v in zip(jours, en_credits, strict=True) if not v), None)
    livrets = [(epargne.solde_livret_au(conn, l, fin, t), t or 0) for l in epargne.livrets_avec_flux(conn)
               for t in [epargne.taux_effectif(conn, l)]]
    taux = sum(s * t for s, t in livrets) / a["livrets"] if a["livrets"] > 0 else 0
    autres_dettes, libere = a["dettes"] - a["dont_credits"], 0
    for k, (jour, du_credits) in enumerate(zip(jours, en_credits, strict=True), start=1):
        if r["liberees"]:
            libere += sum(l["montant"] for l in liberations if l["mois"] < f"{jour:%Y-%m}")
        dettes = autres_dettes + du_credits
        socle = (a["comptes"] + a["livrets"] * (1 + taux) ** (k / 12) + a["biens"] * (1 + r["biens"]) ** (k / 12)
                 + libere - dettes)
        sortie["points"].append({"mois": f"{jour:%Y-%m}", "dettes": dettes,
                                 **{nom: round(socle + (mensuel + x) * k) for nom, x in
                                    (("prudent", -r["ecart"]), ("milieu", 0), ("haut", r["ecart"]))}})
    if a["net"] < 0:
        sortie["positif"] = next((p["mois"] for p in sortie["points"] if p["milieu"] >= 0), None)
    return {**sortie, "mensuel": mensuel, "taux_livrets": round(taux, 4) if livrets else None,
            "liberable": sum(l["montant"] for l in liberations)}
