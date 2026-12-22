"""La cagnotte des charges annuelles : ce qu'il faut garder pour que les charges qui ne tombent pas tous les mois
(assurance, taxe, abonnement annuel…) ne surprennent plus.

Deux façons de la remplir :
- **chaque mois** : le même versement toute l'année (le coût annuel divisé par douze, à l'euro au-dessus). `a_avoir` est ce
  que la cagnotte doit déjà contenir pour que ce rythme suffise dès la prochaine échéance ; `manque`, ce qui lui manque ;
- **sur les primes** : les primes saisies dans la grille des revenus (« dont prime ») ; pour un mois où rien n'est dit,
  un mois qui rapporte 20 % de plus que le mois médian (taux_charges.PIC) en est une, estimée. Chaque prime
  garde de quoi payer ce qui tombe après elle, jusqu'à la prime suivante comprise ; ce qui tombe avant la première
  prime doit déjà être de côté.

Ce qui est déjà de côté est un montant donné à la main, ou le solde d'un livret réservé à ça. Une charge qui alimente un
livret, ou rangée en Épargne, n'est pas une échéance à couvrir.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import actions, epargne
from .a_venir import a_venir_du, jour_du_mois, mois_plus
from .db import transaction
from .echeancier import Echeance, _fins_de_credit, du, periodicites, primes_prevues, rythme
from .tableau_de_bord import compte_suivi
from .taux_charges import PIC, _mediane, revenus_par_mois

CLE_LIVRET, CLE_MONTANT = "cagnotte_livret", "cagnotte_montant"
HORIZON = 12


def _meta(conn: sqlite3.Connection, cle: str) -> int:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return int(ligne[0]) if ligne and str(ligne[0] or "").isdigit() else 0


def regler(conn: sqlite3.Connection, personne_id: int | None, *, livret_id: int | None = None, montant: int = 0) -> None:
    """Où est la cagnotte : un livret (son solde entier), ou un montant donné à la main (centimes)."""
    if isinstance(montant, bool) or not isinstance(montant, int) or montant < 0:
        raise ValueError("Ce qui est déjà de côté est un montant positif ou nul.")
    with transaction(conn):
        if livret_id is not None and not conn.execute("SELECT 1 FROM livrets WHERE id = ?", (livret_id,)).fetchone():
            raise ValueError("Ce livret n'existe plus.")
        for cle, valeur in ((CLE_LIVRET, livret_id or ""), (CLE_MONTANT, 0 if livret_id else montant)):
            conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE"
                         " SET valeur = excluded.valeur", (cle, str(valeur)))
        actions.noter(conn, personne_id, "cagnotte des charges annuelles")


def nom_livret(livret: dict) -> str:
    return livret["nom"] or f"{livret['titulaire']} – {livret['type'] or livret['sous_categorie']}"


def _pot(conn: sqlite3.Connection, aujourdhui: date) -> tuple[int, int | None, list[dict]]:
    """(ce qui est de côté, le livret choisi, les livrets proposés)."""
    livrets = epargne.livrets_avec_flux(conn)
    proposes = [{"id": l["id"], "nom": nom_livret(l)} for l in livrets]
    choisi = next((l for l in livrets if l["id"] == _meta(conn, CLE_LIVRET)), None)
    if choisi is None:
        return _meta(conn, CLE_MONTANT), None, proposes
    solde = epargne.solde_livret_au(conn, choisi, aujourdhui, epargne.taux_effectif(conn, choisi))
    return max(solde, 0), choisi["id"], proposes


def _echeances(conn: sqlite3.Connection, aujourdhui: date, nombre: int) -> tuple[list[dict], int]:
    """Les échéances des charges qui ne tombent pas tous les mois, sur `nombre` mois à partir de celui-ci, sans celles
    que le journal a déjà vues ; et leur coût sur une année."""
    etat, connues, fins = a_venir_du(conn, compte_suivi(conn)), periodicites(conn), _fins_de_credit(conn)
    debut = date(aujourdhui.year, aujourdhui.month, 1)
    trouvees, annuel = [], 0
    for c in conn.execute(
            "SELECT id, libelle, categorie, sous_categorie, montant, periodicite, premier_mois, jour FROM charges"
            " WHERE suspendue_le IS NULL AND coalesce(montant, 0) > 0 AND livret_id IS NULL AND categorie NOT IN"
            " (SELECT nom FROM categories WHERE nature = 'Épargne') ORDER BY ordre, id").fetchall():
        r = rythme(connues.get(c["periodicite"]), c["premier_mois"])
        if r.pas <= 1:
            continue
        annuel += c["montant"] * sum(du(r, m) for m in range(1, 13))
        for k in range(-1, nombre):
            a, m = mois_plus(debut.year, debut.month, k)
            if not du(r, m) or (c["id"] in fins and f"{a:04d}-{m:02d}" > fins[c["id"]]):
                continue
            e = Echeance("charge", c["id"], c["libelle"], c["categorie"], c["sous_categorie"], c["montant"], c["jour"])
            quand = etat.attendue_le(e, jour_du_mois(a, m, c["jour"] or 31))
            if quand and quand >= debut:
                trouvees.append({"mois": f"{quand:%Y-%m}", "date": quand.isoformat(), "libelle": c["libelle"],
                                 "categorie": c["categorie"], "montant": c["montant"],
                                 "periodicite": c["periodicite"], "charge_id": c["id"]})
    return sorted(trouvees, key=lambda e: (e["date"], -e["montant"], e["charge_id"])), annuel


def _primes(conn: sqlite3.Connection, aujourdhui: date, nombre: int) -> list[tuple[str, int, int, bool]]:
    """Les mois de prime sur `nombre` mois à partir de celui-ci : (mois, revenus, prime, saisie ?). La prime est celle
    qui a été saisie, tous revenus réunis, sinon ce qui dépasse le mois médian. Le mois en cours ne compte que si un
    revenu y est encore attendu."""
    par_annee: dict[int, list[int]] = {}
    saisies: dict[int, dict[int, int]] = {}
    trouves = []
    for k in range(nombre):
        a, m = mois_plus(aujourdhui.year, aujourdhui.month, k)
        revenus = par_annee.setdefault(a, revenus_par_mois(conn, a) if a not in par_annee else [])
        if a not in saisies:
            saisies[a] = {}
            for du_revenu in primes_prevues(conn, a).values():
                for n, p in du_revenu.items():
                    saisies[a][n] = saisies[a].get(n, 0) + p
        prime = saisies[a].get(m)
        if prime is None:
            mediane = _mediane(revenus)
            prime = revenus[m - 1] - mediane if mediane and revenus[m - 1] > mediane * PIC else 0
        if not prime:
            continue
        if k == 0 and not a_venir_du(conn, compte_suivi(conn)).du_mois(a, m, "revenus"):
            continue
        trouves.append((f"{a:04d}-{m:02d}", revenus[m - 1], prime, m in saisies[a]))
    return trouves


def calculer(conn: sqlite3.Connection, aujourdhui: date) -> dict:
    # Deux ans et un mois : la dernière prime de l'année à venir couvre jusqu'à la même prime un an plus tard.
    toutes, annuel = _echeances(conn, aujourdhui, 2 * HORIZON + 1)
    mois = ["%04d-%02d" % mois_plus(aujourdhui.year, aujourdhui.month, k) for k in range(HORIZON)]
    echeances = [e for e in toutes if e["mois"] <= mois[-1]]
    pot, livret_id, livrets = _pot(conn, aujourdhui)
    mensuel = -(-annuel // (12 * 100)) * 100
    a_avoir, cumul, par_mois = 0, 0, []
    for k, cle in enumerate(mois):
        sorties = sum(e["montant"] for e in echeances if e["mois"] == cle)
        cumul += sorties
        verse = mensuel * (k + 1)
        a_avoir = max(a_avoir, cumul - verse)
        par_mois.append({"mois": cle, "sorties": sorties, "pot": pot + verse - cumul})

    def entre(apres: str, jusqu_a: str) -> list[dict]:
        return [e for e in toutes if apres < e["mois"] <= jusqu_a]

    primes, avant_prime = [], None
    prevues = _primes(conn, aujourdhui, 2 * HORIZON + 1)
    if any(p[0] in mois for p in prevues):
        siennes = entre("", prevues[0][0])
        besoin = sum(e["montant"] for e in siennes)
        avant_prime = {"montant": besoin, "manque": max(besoin - pot, 0), "echeances": siennes}
        reste = max(pot - besoin, 0)
        for i, (cle, revenus, surplus, saisie) in enumerate(prevues):
            if cle not in mois:
                break
            fin = prevues[i + 1][0] if i + 1 < len(prevues) else max([cle, *(e["mois"] for e in toutes)])
            siennes = entre(cle, fin)
            besoin = sum(e["montant"] for e in siennes)
            garder = max(besoin - reste, 0)
            reste = max(reste - besoin, 0)
            primes.append({"mois": cle, "revenus": revenus, "surplus": surplus, "saisie": saisie, "jusqu_a": fin, "besoin": besoin,
                           "a_garder": garder, "suffit": garder <= surplus, "libre": max(surplus - garder, 0),
                           "echeances": siennes})
    return {"echeances": echeances, "annuel": annuel, "mensuel": mensuel, "a_avoir": a_avoir, "pot": pot,
            "manque": max(a_avoir - pot, 0), "par_mois": par_mois, "primes": primes, "avant_prime": avant_prime,
            "livret_id": livret_id, "montant": _meta(conn, CLE_MONTANT), "livrets": livrets}
