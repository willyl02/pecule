"""La cagnotte des charges annuelles : ce qu'il faut garder pour que les charges qui ne tombent pas tous les mois
(assurance, taxe, abonnement annuel…) ne surprennent plus.

Deux façons de la remplir :
- **chaque mois** : le même versement toute l'année (le coût annuel divisé par douze, à l'euro au-dessus). `a_avoir` est ce
  que la cagnotte doit déjà contenir pour que ce rythme suffise dès la prochaine échéance ; `manque`, ce qui lui manque ;
- **sur les primes** : les primes saisies dans la grille des revenus (« dont prime ») ; pour un mois où rien n'est dit,
  un mois qui rapporte 20 % de plus que le mois médian (taux_charges.PIC) en est une, estimée. Chaque prime
  garde de quoi payer ce qui tombe après elle, jusqu'à la prime suivante comprise ; ce qui tombe avant la première
  prime doit déjà être de côté.

`plan` : ce qu'il faut verser à partir d'aujourd'hui sans jamais tomber à zéro, avec ce qui est vraiment de côté : un
rythme de rattrapage jusqu'au mois qui serre le plus, puis le rythme de croisière. Un versement choisi à la main
(`versement`) le remplace, et `trou` dit s'il ne suffit pas.

Ce qui est déjà de côté est un montant donné à la main, le solde d'un livret, ou une part de ce solde. Une charge qui
alimente un livret, rangée en Épargne ou retirée de la cagnotte n'est pas une échéance à couvrir ; les dépenses prévues
ajoutées à la main (cadeaux, vacances…) en sont.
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

CLE_LIVRET, CLE_MONTANT, CLE_VERSEMENT = "cagnotte_livret", "cagnotte_montant", "cagnotte_versement"
CLE_MODE = "cagnotte_mode"
MODES = ("mois", "primes")      # la façon de la remplir que montre la carte
CHAQUE_ANNEE, UNE_FOIS = "Chaque année", "Une seule fois"
HORIZON = 12


def _meta(conn: sqlite3.Connection, cle: str) -> int:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return int(ligne[0]) if ligne and str(ligne[0] or "").isdigit() else 0


def regler(conn: sqlite3.Connection, personne_id: int | None, *, livret_id: int | None = None, montant: int = 0,
           versement: int | None = None) -> None:
    """Où est la cagnotte : un livret (`montant` : la part de son solde qui est à elle, 0 : tout), ou un montant donné à la
    main (centimes). `versement` : ce qu'on y met chaque mois (0 : ce que Pécule calcule ; None : inchangé)."""
    if any(isinstance(m, bool) or not isinstance(m, int) or m < 0 for m in (montant, versement or 0)):
        raise ValueError("Un montant de la cagnotte est positif ou nul.")
    with transaction(conn):
        if livret_id is not None and not conn.execute("SELECT 1 FROM livrets WHERE id = ?", (livret_id,)).fetchone():
            raise ValueError("Ce livret n'existe plus.")
        _ecrire(conn, CLE_LIVRET, livret_id or "")
        _ecrire(conn, CLE_MONTANT, montant)
        if versement is not None:
            _ecrire(conn, CLE_VERSEMENT, versement)
        actions.noter(conn, personne_id, "cagnotte des charges annuelles")


def _ecrire(conn: sqlite3.Connection, cle: str, valeur) -> None:
    conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                 (cle, str(valeur)))


def choisir_mode(conn: sqlite3.Connection, mode: str) -> None:
    if mode not in MODES:
        raise ValueError("La cagnotte se remplit chaque mois ou sur les primes.")
    with transaction(conn):
        _ecrire(conn, CLE_MODE, mode)


def _mode(conn: sqlite3.Connection) -> str:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (CLE_MODE,)).fetchone()
    return ligne[0] if ligne and ligne[0] in MODES else MODES[0]


def inclure(conn: sqlite3.Connection, personne_id: int | None, charge_id: int, incluse: bool) -> None:
    """Met une charge dans la cagnotte ou l'en sort ; le reste de Pécule n'en tient pas compte."""
    with transaction(conn):
        charge = conn.execute("SELECT libelle FROM charges WHERE id = ?", (charge_id,)).fetchone()
        if charge is None:
            raise ValueError("Cette charge n'existe plus.")
        conn.execute("UPDATE charges SET hors_cagnotte = ? WHERE id = ?", (int(not incluse), charge_id))
        actions.noter(conn, personne_id, "cagnotte : charge comptée" if incluse else "cagnotte : charge retirée",
                      charge["libelle"])


def ajouter_depense(conn: sqlite3.Connection, personne_id: int | None, *, libelle: str, montant: int, mois: int,
                    annee: int | None = None) -> int:
    """Une dépense prévue, à payer au mois `mois` de chaque année, ou de `annee` seulement."""
    libelle = " ".join(libelle.split())
    if not libelle:
        raise ValueError("Donne un nom à la dépense.")
    if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
        raise ValueError("Le montant de la dépense est positif.")
    if mois not in range(1, 13) or (annee is not None and not 1900 <= annee <= 2999):
        raise ValueError("Mois ou année invalide.")
    with transaction(conn):
        id = conn.execute("INSERT INTO cagnotte_depenses (libelle, montant, mois, annee) VALUES (?, ?, ?, ?)",
                          (libelle, montant, mois, annee)).lastrowid
        actions.noter(conn, personne_id, "cagnotte : dépense prévue", libelle)
    return id


def supprimer_depense(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT libelle FROM cagnotte_depenses WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute("DELETE FROM cagnotte_depenses WHERE id = ?", (id,))
            actions.noter(conn, personne_id, "cagnotte : dépense retirée", ligne["libelle"])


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
    part = _meta(conn, CLE_MONTANT)
    return max(min(solde, part) if part else solde, 0), choisi["id"], proposes


def _echeances(conn: sqlite3.Connection, aujourdhui: date, nombre: int) -> tuple[list[dict], int, list[dict]]:
    """Les échéances des charges qui ne tombent pas tous les mois et des dépenses prévues, sur `nombre` mois à partir de
    celui-ci, sans celles que le journal a déjà vues ; leur coût sur une année ; et la liste de tout ce que la cagnotte
    peut payer, charges retirées comprises."""
    etat, connues, fins = a_venir_du(conn, compte_suivi(conn)), periodicites(conn), _fins_de_credit(conn)
    debut = date(aujourdhui.year, aujourdhui.month, 1)
    trouvees, annuel, factures = [], 0, []
    for c in conn.execute(
            "SELECT id, libelle, categorie, sous_categorie, montant, periodicite, premier_mois, jour, hors_cagnotte"
            " FROM charges"
            " WHERE suspendue_le IS NULL AND coalesce(montant, 0) > 0 AND livret_id IS NULL AND categorie NOT IN"
            " (SELECT nom FROM categories WHERE nature = 'Épargne') ORDER BY ordre, id").fetchall():
        r = rythme(connues.get(c["periodicite"]), c["premier_mois"])
        if r.pas <= 1:
            continue
        par_an = c["montant"] * sum(du(r, m) for m in range(1, 13))
        factures.append({"genre": "charge", "id": c["id"], "libelle": c["libelle"], "montant": c["montant"],
                         "annuel": par_an, "periodicite": c["periodicite"], "incluse": not c["hors_cagnotte"]})
        if c["hors_cagnotte"]:
            continue
        annuel += par_an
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
    for x in conn.execute("SELECT id, libelle, montant, mois, annee FROM cagnotte_depenses ORDER BY id").fetchall():
        quand = [(a, m) for a, m in (mois_plus(debut.year, debut.month, k) for k in range(nombre))
                 if m == x["mois"] and x["annee"] in (None, a)]
        periodicite = UNE_FOIS if x["annee"] else CHAQUE_ANNEE
        factures.append({"genre": "depense", "id": x["id"], "libelle": x["libelle"], "montant": x["montant"],
                         "annuel": x["montant"], "periodicite": periodicite, "incluse": True})
        if quand and quand[0] < mois_plus(debut.year, debut.month, HORIZON):
            annuel += x["montant"]
        trouvees += [{"mois": f"{a:04d}-{m:02d}", "date": jour_du_mois(a, m, 31).isoformat(), "libelle": x["libelle"],
                      "categorie": "", "montant": x["montant"], "periodicite": periodicite, "charge_id": None,
                      "depense_id": x["id"]} for a, m in quand]
    trouvees.sort(key=lambda e: (e["date"], -e["montant"], e["charge_id"] or 0))
    for f in factures:
        cle = "charge_id" if f["genre"] == "charge" else "depense_id"
        f["prochaine"] = next((e["mois"] for e in trouvees if e.get(cle) == f["id"]), None)
    return trouvees, annuel, factures


def _plan(sorties: list[int], pot: int, croisiere: int) -> list[tuple[int, int]]:
    """Les versements à partir de ce mois : (montant, nombre de mois). À chaque étape, le plus petit rythme qui ne laisse
    aucun mois à découvert, jusqu'au mois qui serre le plus ; dès que le rythme de croisière suffit, on y reste."""
    etapes, debut, reste = [], 0, pot
    while debut < len(sorties):
        cumul, rythme, fin = -reste, 0, debut
        for k in range(debut, len(sorties)):
            cumul += sorties[k]
            besoin = -(-cumul // ((k - debut + 1) * 100)) * 100     # à l'euro au-dessus
            if besoin > rythme:
                rythme, fin = besoin, k
        if rythme <= croisiere:
            rythme, fin = croisiere, len(sorties) - 1
        n = fin - debut + 1
        etapes.append((rythme, n))
        reste += rythme * n - sum(sorties[debut:fin + 1])
        debut = fin + 1
    return etapes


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
    toutes, annuel, factures = _echeances(conn, aujourdhui, 2 * HORIZON + 1)
    mois = ["%04d-%02d" % mois_plus(aujourdhui.year, aujourdhui.month, k) for k in range(HORIZON)]
    echeances = [e for e in toutes if e["mois"] <= mois[-1]]
    pot, livret_id, livrets = _pot(conn, aujourdhui)
    mensuel = -(-annuel // (12 * 100)) * 100
    sorties = [sum(e["montant"] for e in echeances if e["mois"] == cle) for cle in mois]
    plan, versement = _plan(sorties, pot, mensuel), _meta(conn, CLE_VERSEMENT)
    versements = [versement] * HORIZON if versement else [m for m, n in plan for _ in range(n)]
    a_avoir, cumul, dedans, par_mois = 0, 0, pot, []
    for k, cle in enumerate(mois):
        cumul += sorties[k]
        a_avoir = max(a_avoir, cumul - mensuel * (k + 1))
        dedans += versements[k] - sorties[k]
        par_mois.append({"mois": cle, "verse": versements[k], "sorties": sorties[k], "pot": dedans})
    vides = [m for m in par_mois if m["pot"] < 0]
    trou = {"mois": vides[0]["mois"], "montant": -min(m["pot"] for m in vides)} if vides else None
    etapes = [{"montant": m, "jusqu_a": mois[sum(n for _, n in plan[:i + 1]) - 1]} for i, (m, _) in enumerate(plan)]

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
            primes.append({"mois": cle, "revenus": revenus, "surplus": surplus, "saisie": saisie, "jusqu_a": fin,
                           "besoin": besoin, "a_garder": garder, "suffit": garder <= surplus, "libre": max(surplus - garder, 0),
                           "echeances": siennes})
    return {"echeances": echeances, "annuel": annuel, "mensuel": mensuel, "a_avoir": a_avoir, "pot": pot,
            "manque": max(a_avoir - pot, 0), "par_mois": par_mois, "plan": etapes,
            "versement": versement, "trou": trou, "factures": factures, "mode": _mode(conn), "primes": primes, "avant_prime": avant_prime,
            "livret_id": livret_id, "montant": _meta(conn, CLE_MONTANT), "livrets": livrets}
