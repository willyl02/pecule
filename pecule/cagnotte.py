"""La cagnotte des dépenses prévues : ce qu'il faut garder pour payer ce qu'on prévoit soi-même (révision de la voiture,
vacances, travaux…), chaque année ou une seule fois. Les charges, même annuelles, n'en font pas partie : elles partent du
compte courant.

Deux façons de la remplir :
- **chaque mois** : `plan`, le plus petit versement à partir d'aujourd'hui qui ne laisse aucune dépense à découvert, avec
  ce qui est déjà de côté ; il baisse par étapes, après la dépense qui serre le plus. Un versement choisi à la main
  (`versement`) le remplace, et `trou` dit s'il ne suffit pas ;
- **sur les primes** : les primes saisies dans la grille des revenus (« dont prime ») ; pour un mois où rien n'est dit,
  un mois qui rapporte 20 % de plus que le mois médian (taux_charges.PIC) en est une, estimée. Chaque prime
  garde de quoi payer ce qui tombe après elle, jusqu'à la prime suivante comprise ; ce qui tombe avant la première
  prime doit déjà être de côté.

Ce qui est déjà de côté est un montant donné à la main, le solde d'un livret, ou une part de ce solde ; il couvre les
dépenses dans l'ordre où elles arrivent (`couvert`). `manque` : ce qu'il reste à mettre pour celles d'ici un an.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import actions, epargne
from .a_venir import a_venir_du, mois_plus
from .db import transaction
from .echeancier import primes_prevues
from .tableau_de_bord import compte_suivi
from .taux_charges import PIC, _mediane, revenus_par_mois

CLE_LIVRET, CLE_MONTANT, CLE_VERSEMENT = "cagnotte_livret", "cagnotte_montant", "cagnotte_versement"
CLE_MODE = "cagnotte_mode"
MODES = ("mois", "primes")      # la façon de la remplir que montre la carte
CHAQUE_ANNEE, UNE_FOIS = "Chaque année", "Une seule fois"
HORIZON = 12                    # les mois affichés, ou plus si une dépense est prévue plus loin
LOIN = 60                       # au-delà de cinq ans, rien n'est compté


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
        actions.noter(conn, personne_id, "cagnotte des dépenses prévues")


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


def _depense_valide(libelle: str, montant: int, mois: int, annee: int | None) -> str:
    libelle = " ".join(libelle.split())
    if not libelle:
        raise ValueError("Donne un nom à la dépense.")
    if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
        raise ValueError("Le montant de la dépense est positif.")
    if mois not in range(1, 13) or (annee is not None and not 1900 <= annee <= 2999):
        raise ValueError("Mois ou année invalide.")
    return libelle


def ajouter_depense(conn: sqlite3.Connection, personne_id: int | None, *, libelle: str, montant: int, mois: int,
                    annee: int | None = None) -> int:
    """Une dépense prévue, à payer au mois `mois` de chaque année, ou de `annee` seulement."""
    libelle = _depense_valide(libelle, montant, mois, annee)
    with transaction(conn):
        id = conn.execute("INSERT INTO cagnotte_depenses (libelle, montant, mois, annee) VALUES (?, ?, ?, ?)",
                          (libelle, montant, mois, annee)).lastrowid
        actions.noter(conn, personne_id, "cagnotte : dépense prévue", libelle)
    return id


def modifier_depense(conn: sqlite3.Connection, personne_id: int | None, id: int, *, libelle: str, montant: int,
                     mois: int, annee: int | None = None) -> None:
    libelle = _depense_valide(libelle, montant, mois, annee)
    with transaction(conn):
        # changer de date efface « payée » : c'est une nouvelle échéance
        if not conn.execute("UPDATE cagnotte_depenses SET payee = CASE WHEN mois = ? AND annee IS ? THEN payee END,"
                            " libelle = ?, montant = ?, mois = ?, annee = ? WHERE id = ?",
                            (mois, annee, libelle, montant, mois, annee, id)).rowcount:
            raise ValueError("Cette dépense n'existe plus.")
        actions.noter(conn, personne_id, "cagnotte : dépense modifiée", libelle)


def payer_depense(conn: sqlite3.Connection, personne_id: int | None, id: int, aujourdhui: date) -> None:
    """La prochaine échéance de la dépense est payée : une dépense annuelle passe à l'année suivante, l'autre sort de la
    liste. Quand la cagnotte est un montant tapé à la main, il baisse d'autant ; un livret, lui, suit son solde."""
    with transaction(conn):
        d = next((x for x in _depenses(conn, aujourdhui)[1] if x["id"] == id), None)
        if d is None:
            raise ValueError("Cette dépense n'existe plus.")
        conn.execute("UPDATE cagnotte_depenses SET payee = ? WHERE id = ?", (d["prochaine"], id))
        if not _meta(conn, CLE_LIVRET):
            _ecrire(conn, CLE_MONTANT, max(_meta(conn, CLE_MONTANT) - d["montant"], 0))
        actions.noter(conn, personne_id, "cagnotte : dépense payée", d["libelle"])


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


def _depenses(conn: sqlite3.Connection, aujourdhui: date) -> tuple[list[dict], list[dict]]:
    """(les échéances à venir, une par mois où une dépense tombe, sur `LOIN` mois ; les dépenses pas encore payées). Une
    dépense unique dont le mois est passé sans être marquée payée est `en_retard` : listée, mais plus comptée."""
    mois = [mois_plus(aujourdhui.year, aujourdhui.month, k) for k in range(LOIN)]
    echeances, depenses = [], []
    for x in conn.execute("SELECT id, libelle, montant, mois, annee, payee FROM cagnotte_depenses ORDER BY id").fetchall():
        if x["annee"] and x["payee"]:
            continue
        quand = [f"{a:04d}-{m:02d}" for a, m in mois if m == x["mois"] and x["annee"] in (None, a)]
        quand = [cle for cle in quand if cle > (x["payee"] or "")]
        unique = f"{x['annee']:04d}-{x['mois']:02d}" if x["annee"] else None
        prochaine = unique or (quand[0] if quand else None)
        depenses.append({"id": x["id"], "libelle": x["libelle"], "montant": x["montant"], "mois": x["mois"],
                         "annee": x["annee"], "prochaine": prochaine, "couvert": 0,
                         "en_retard": bool(unique) and unique < "%04d-%02d" % mois[0]})
        echeances += [{"mois": cle, "libelle": x["libelle"], "montant": x["montant"], "depense_id": x["id"]}
                      for cle in quand]
    echeances.sort(key=lambda e: (e["mois"], -e["montant"], e["depense_id"]))
    depenses.sort(key=lambda d: (d["prochaine"] or "9999", -d["montant"], d["id"]))
    return echeances, depenses


def a_payer(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    """Les dépenses prévues, mois par mois : {mois, libelle, montant, depense_id}."""
    return _depenses(conn, aujourdhui)[0]


def en_retard(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    """Celles dont le mois est passé sans qu'elles soient marquées payées."""
    return [d for d in _depenses(conn, aujourdhui)[1] if d["en_retard"]]


def _plan(sorties: list[int], pot: int) -> list[tuple[int, int]]:
    """Les versements à partir de ce mois : (montant, nombre de mois). À chaque étape, le plus petit rythme qui ne laisse
    aucun mois à découvert, jusqu'au dernier mois qui le demande ; quand plus rien ne manque, 0 jusqu'au bout."""
    etapes, debut, reste = [], 0, pot
    while debut < len(sorties):
        cumul, rythme, fin = -reste, 0, len(sorties) - 1
        for k in range(debut, len(sorties)):
            cumul += sorties[k]
            besoin = -(-cumul // ((k - debut + 1) * 100)) * 100     # à l'euro au-dessus
            if besoin > 0 and besoin >= rythme:
                rythme, fin = besoin, k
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
    toutes, depenses = _depenses(conn, aujourdhui)
    tous = ["%04d-%02d" % mois_plus(aujourdhui.year, aujourdhui.month, k) for k in range(LOIN)]
    derniere = max((d["prochaine"] for d in depenses if d["annee"] and d["prochaine"] in tous), default=tous[0])
    mois = tous[:max(HORIZON, tous.index(derniere) + 1)]
    echeances = [e for e in toutes if e["mois"] <= mois[-1]]
    pot, livret_id, livrets = _pot(conn, aujourdhui)
    dispo, servies = pot, set()
    for e in toutes:                                    # ce qui est de côté va d'abord à ce qui arrive d'abord
        if e["depense_id"] not in servies:
            servies.add(e["depense_id"])
            next(d for d in depenses if d["id"] == e["depense_id"])["couvert"] = min(dispo, e["montant"])
        dispo = max(dispo - e["montant"], 0)
    par_cle = dict.fromkeys(tous, 0)
    for e in toutes:
        par_cle[e["mois"]] += e["montant"]
    plan, versement = _plan(list(par_cle.values()), pot), _meta(conn, CLE_VERSEMENT)
    versements = [versement] * len(mois) if versement else [m for m, n in plan for _ in range(n)]
    dedans, par_mois = pot, []
    for k, cle in enumerate(mois):
        dedans += versements[k] - par_cle[cle]
        par_mois.append({"mois": cle, "verse": versements[k], "sorties": par_cle[cle], "pot": dedans})
    vides = [m for m in par_mois if m["pot"] < 0]
    trou = {"mois": vides[0]["mois"], "montant": -min(m["pot"] for m in vides)} if vides else None
    etapes, debut = [], 0
    for montant, n in plan:
        if debut >= len(mois) + (montant == 0):         # « puis plus rien » se dit même juste après le dernier mois
            break
        fin = debut + n - 1
        etapes.append({"montant": montant, "du": tous[debut], "jusqu_a": tous[fin] if fin < len(mois) else None})
        debut += n
    un_an = sum(e["montant"] for e in echeances if e["mois"] in tous[:HORIZON])

    # Deux ans et un mois : la dernière prime de l'année à venir couvre jusqu'à la même prime un an plus tard.
    proches = [e for e in toutes if e["mois"] <= tous[2 * HORIZON]]

    def entre(apres: str, jusqu_a: str) -> list[dict]:
        return [e for e in proches if apres < e["mois"] <= jusqu_a]

    primes, avant_prime = [], None
    prevues = _primes(conn, aujourdhui, 2 * HORIZON + 1)
    if any(p[0] in tous[:HORIZON] for p in prevues):
        siennes = entre("", prevues[0][0])
        besoin = sum(e["montant"] for e in siennes)
        avant_prime = {"montant": besoin, "manque": max(besoin - pot, 0), "echeances": siennes}
        reste = max(pot - besoin, 0)
        for i, (cle, revenus, surplus, saisie) in enumerate(prevues):
            if cle not in tous[:HORIZON]:
                break
            fin = prevues[i + 1][0] if i + 1 < len(prevues) else max([cle, *(e["mois"] for e in proches)])
            siennes = entre(cle, fin)
            besoin = sum(e["montant"] for e in siennes)
            garder = max(besoin - reste, 0)
            reste = max(reste - besoin, 0)
            primes.append({"mois": cle, "revenus": revenus, "surplus": surplus, "saisie": saisie, "jusqu_a": fin,
                           "besoin": besoin, "a_garder": garder, "suffit": garder <= surplus,
                           "libre": max(surplus - garder, 0), "echeances": siennes})
    return {"echeances": echeances, "depenses": depenses, "total": sum(e["montant"] for e in echeances), "pot": pot,
            "manque": max(un_an - pot, 0), "par_mois": par_mois, "plan": etapes, "versement": versement, "trou": trou,
            "mode": _mode(conn), "primes": primes, "avant_prime": avant_prime, "livret_id": livret_id,
            "montant": _meta(conn, CLE_MONTANT), "livrets": livrets}
