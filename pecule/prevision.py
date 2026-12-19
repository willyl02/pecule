"""Prévision annuelle (docs/reference/prevision.md) : remplace la feuille Prévision annuelle,
RecalerColonnePrevision et RestaurerFormulesPrevision.

Chaque mois a un mode choisi (Auto, Réel, Simulation) et un mode appliqué. En Réel, les postes lisent le journal
(vision budget) ; en Simulation, ils prennent le réglage du poste, ou une valeur saisie par-dessus pour ce mois, et
les charges suivent l'échéancier. Changer le mode d'un mois efface ses saisies.
"""
from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import date

from . import actions
from .argent import diviser
from .db import transaction
from .echeancier import du_au_mois, mois_prevus, montant_revenu, periodicites
from .tableau_de_bord import compte_suivi, solde_au

MODES = ("Auto", "Réel", "Simulation")
EN_REEL = "Ce mois est en réel : passe-le en simulation pour saisir par-dessus."


@dataclass
class Poste:
    poste: str
    categorie: str
    libelle: str
    groupe: str


def postes(conn: sqlite3.Connection) -> list[Poste]:
    cochees = conn.execute("SELECT nom, type FROM categories WHERE budget_variable = 1 ORDER BY ordre, id").fetchall()
    return ([Poste("revenu", r["nom"], r["nom"], "Revenus") for r in cochees if r["type"] == "Revenu"]
            + [Poste("autres_revenus", "", "Autres revenus", "Revenus"),
               Poste("charges", "", "Charges cochées Prévision", "Charges")]
            + [Poste("budget", r["nom"], r["nom"], "Budgets variables") for r in cochees if r["type"] != "Revenu"]
            + [Poste("debits_differes", "", "Débits différés en attente", "Trésorerie")])


def _poste_connu(conn: sqlite3.Connection, poste: str, categorie: str) -> None:
    if not any((p.poste, p.categorie) == (poste, categorie or "") for p in postes(conn)):
        raise ValueError(f"Poste inconnu : « {categorie or poste} ».")


def _valeur(valeur) -> int | None:
    if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
        raise ValueError("Le montant est un nombre de centimes.")
    return valeur


def _statut(annee: int, mois: int, aujourd_hui: date) -> str:
    courant = (aujourd_hui.year, aujourd_hui.month)
    return "Réalisé" if (annee, mois) < courant else ("En cours" if (annee, mois) == courant else "À venir")


def _modes(conn: sqlite3.Connection, annee: int) -> dict[int, str]:
    return dict(conn.execute("SELECT mois, mode FROM prevision_modes WHERE annee = ?", (annee,)).fetchall())


def _applique(mode: str, statut: str) -> str:
    if mode == "Auto":
        return "Réel" if statut == "Réalisé" else "Simulation"
    return mode


def _fin(annee: int, mois: int) -> date:
    return date(annee, mois, calendar.monthrange(annee, mois)[1])


def _suivant(annee: int, mois: int) -> tuple[int, int]:
    return (annee + 1, 1) if mois == 12 else (annee, mois + 1)


def _echeancier(conn: sqlite3.Connection, annee: int, mois: int) -> int:
    return sum(e.montant for e in du_au_mois(conn, annee, mois, quoi="charges", pour="prevision"))


def _categories_irregulieres(conn: sqlite3.Connection) -> set[str]:
    """Les catégories où se range au moins un revenu irrégulier : leur poste suit les revenus, mois par mois."""
    return {r[0] for r in conn.execute("SELECT DISTINCT coalesce(categorie, '') FROM revenus WHERE variable = 1")}


def calculer(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> dict:
    liste = postes(conn)
    irregulieres = _categories_irregulieres(conn)
    categories_postes = {q.categorie for q in liste if q.poste == "revenu"}
    revenus_fiches = conn.execute("SELECT id, categorie, montant, periodicite, variable FROM revenus").fetchall()
    connues, prevus = periodicites(conn), mois_prevus(conn, annee)

    def revenus_du_mois(m: int, categories: set[str], *, variables_seuls: bool = False) -> int:
        return sum(montant_revenu(r, m, prevus.get(r["id"]), connues) for r in revenus_fiches
                   if (r["categorie"] or "") in categories and (r["variable"] or not variables_seuls))
    compte = compte_suivi(conn)
    choisis = _modes(conn, annee)
    mois = []
    for m in range(1, 13):
        statut = _statut(annee, m, aujourd_hui)
        mode = choisis.get(m, "Auto")
        mois.append({"mois": m, "statut": statut, "mode": mode, "mode_applique": _applique(mode, statut)})
    reel = [x["mode_applique"] == "Réel" for x in mois]

    # Journal, vision budget : (mois, type, catégorie) → montant.
    journal: dict[tuple[int, str, str], int] = {}
    for m, genre, categorie, total in conn.execute(
            "SELECT CAST(substr(date, 6, 2) AS INTEGER), type, coalesce(categorie, ''), sum(montant) FROM operations"
            " WHERE budget = 1 AND date >= ? AND date < ? GROUP BY 1, 2, 3", (f"{annee}-01-01", f"{annee + 1}-01-01")):
        journal[(m, genre, categorie)] = total

    def du_journal(m: int, genre: str, categorie: str | None = None) -> int:
        return sum(v for (mm, g, c), v in journal.items() if mm == m and g == genre and categorie in (None, c))

    def debits_reels(m: int) -> int:
        fin = _fin(annee, m).isoformat()
        return conn.execute(
            "SELECT coalesce(sum(CASE type WHEN 'Dépense' THEN montant ELSE -montant END), 0) FROM operations"
            " WHERE compte IS NOT ? AND date <= ? AND date_reglement > ?", (compte, fin, fin)).fetchone()[0]

    reglages = {(p, c): v for p, c, v in conn.execute(
        "SELECT poste, categorie, valeur FROM prevision_reglages WHERE annee = ?", (annee,))}
    saisies = {(p, c, m): v for p, c, m, v in conn.execute(
        "SELECT poste, categorie, mois, valeur FROM prevision_saisies WHERE annee = ?", (annee,))}

    lignes = []
    for p in liste:
        valeurs, marques = [], []
        for i, m in enumerate(range(1, 13)):
            saisie = saisies.get((p.poste, p.categorie, m))
            if reel[i]:
                if p.poste in ("revenu", "budget"):
                    v = du_journal(m, "Revenu" if p.poste == "revenu" else "Dépense", p.categorie)
                elif p.poste == "autres_revenus":
                    v = du_journal(m, "Revenu") - sum(du_journal(m, "Revenu", q.categorie)
                                                      for q in liste if q.poste == "revenu")
                elif p.poste == "charges":
                    v = du_journal(m, "Dépense") - sum(du_journal(m, "Dépense", q.categorie)
                                                       for q in liste if q.poste == "budget")
                else:
                    v = debits_reels(m)
                saisie = None
            elif saisie is not None:
                v = saisie
            elif p.poste == "charges":
                v = _echeancier(conn, annee, m)
            elif p.poste == "revenu" and p.categorie in irregulieres:
                v = revenus_du_mois(m, {p.categorie})
            elif p.poste == "autres_revenus":
                v = reglages.get((p.poste, p.categorie), 0) + revenus_du_mois(
                    m, irregulieres - categories_postes, variables_seuls=True)
            else:
                v = reglages.get((p.poste, p.categorie), 0)
            valeurs.append(v)
            marques.append(saisie is not None)
        mois_reels = [v for v, r in zip(valeurs, reel) if r]
        suit = p.poste == "revenu" and p.categorie in irregulieres
        lignes.append({"poste": p.poste, "categorie": p.categorie, "libelle": p.libelle, "groupe": p.groupe,
                       "valeurs": valeurs, "saisies": marques, "total": sum(valeurs), "suit_revenus": suit,
                       "reglage": None if p.poste == "charges" or suit else reglages.get((p.poste, p.categorie)),
                       "moyenne": diviser(sum(mois_reels), len(mois_reels)) if mois_reels else None})

    def somme(*quels: str) -> list[int]:
        return [sum(x["valeurs"][i] for x in lignes if x["poste"] in quels) for i in range(12)]

    revenus, budgets, charges = somme("revenu", "autres_revenus"), somme("budget"), somme("charges")
    debits = somme("debits_differes")
    sorties = [c + b for c, b in zip(charges, budgets)]
    solde = [r - s for r, s in zip(revenus, sorties)]

    def solde_compte(jour: date) -> int:
        return solde_au(conn, compte, jour) if compte else 0

    cumule = []
    for i, x in enumerate(mois):
        m = x["mois"]
        if x["statut"] == "Réalisé":
            cumule.append(solde_compte(date(*_suivant(annee, m), 1)))
        elif x["statut"] == "En cours":
            cumule.append(solde_compte(date(annee, m, 1)) + solde[i])
        else:
            cumule.append((cumule[-1] if cumule else solde_compte(date(annee, 1, 1))) + solde[i])
    marge = [cumule[i] - debits[i] - _echeancier(conn, *_suivant(annee, i + 1)) for i in range(12)]
    ligne = conn.execute("SELECT decouvert FROM comptes WHERE nom = ?", (compte,)).fetchone() if compte else None
    decouvert = ligne[0] if ligne else 0

    for i, x in enumerate(mois):
        x["controle_ok"] = (revenus[i] == du_journal(i + 1, "Revenu")
                            and sorties[i] == du_journal(i + 1, "Dépense")) if reel[i] else None

    courante = annee == aujourd_hui.year
    depart = solde_compte(date(annee, aujourd_hui.month if courante else 1, 1))
    bas = min(range(12), key=lambda i: marge[i])
    return {"annee": annee, "compte": compte, "mois": mois, "lignes": lignes,
            "totaux": {"revenus": revenus, "budgets": budgets, "sorties": sorties, "solde": solde,
                       "solde_cumule": cumule, "marge": marge, "decouvert": [-decouvert] * 12},
            "synthese": {"depart": depart, "fin_annee": cumule[11], "marge_min": marge[bas],
                         "marge_min_mois": bas + 1, "decouvert": decouvert,
                         "reste_avant_decouvert": marge[bas] + decouvert},
            "et_si": _et_si(conn, annee, mois, cumule, marge, decouvert)}


# --- « Et si… » (lot 10) ---------------------------------------------------------------------------------------------

def lister_et_si(conn: sqlite3.Connection, annee: int) -> list[dict]:
    return [{**dict(r), "actif": bool(r["actif"])} for r in conn.execute(
        "SELECT id, libelle, montant, du, au, actif FROM prevision_et_si WHERE annee = ? ORDER BY ordre, id", (annee,))]


def _et_si(conn: sqlite3.Connection, annee: int, mois: list[dict], cumule: list[int], marge: list[int],
           decouvert: int) -> dict:
    """Les hypothèses de l'année et la prévision qu'elles donnent. Une hypothèse ne touche que les mois pas encore
    terminés : le passé est au journal. `effet` est ce qu'elle change sur l'année (0 : rien, tous ses mois sont
    passés). Sans hypothèse cochée, `prevision` est None."""
    ouverts = [m["statut"] != "Réalisé" for m in mois]
    hypotheses, delta = [], [0] * 12
    for h in lister_et_si(conn, annee):
        effet = 0
        for i in range(h["du"] - 1, h["au"]):
            if ouverts[i]:
                effet += h["montant"]
                if h["actif"]:
                    delta[i] += h["montant"]
        hypotheses.append({**h, "effet": effet})
    if not any(h["actif"] and h["effet"] for h in hypotheses):
        return {"hypotheses": hypotheses, "prevision": None}
    cumul, ecarts = 0, []
    for d in delta:
        cumul += d
        ecarts.append(cumul)
    solde = [c + e for c, e in zip(cumule, ecarts)]
    marges = [m + e for m, e in zip(marge, ecarts)]
    bas = min(range(12), key=lambda i: marges[i])
    return {"hypotheses": hypotheses,
            "prevision": {"delta": delta, "solde_cumule": solde, "marge": marges,
                          "synthese": {"fin_annee": solde[11], "ecart_fin": ecarts[11], "marge_min": marges[bas],
                                       "marge_min_mois": bas + 1, "reste_avant_decouvert": marges[bas] + decouvert}}}


def enregistrer_et_si(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, annee: int, libelle: str,
                      montant: int, du: int, au: int | None = None, actif: bool = True) -> int:
    """Crée (id None) ou modifie une hypothèse : `montant` par mois en centimes (positif, une rentrée ; négatif, une
    sortie), du mois `du` au mois `au` (None ou le même mois : une seule fois)."""
    libelle = " ".join((libelle or "").split())
    if not libelle:
        raise ValueError("Décris l'hypothèse (« Prime », « Fin du crédit auto »…).")
    if len(libelle) > 80:
        raise ValueError("Une hypothèse se décrit en 80 caractères.")
    if isinstance(montant, bool) or not isinstance(montant, int) or montant == 0:
        raise ValueError("Le montant d'une hypothèse est un nombre de centimes, pas nul.")
    au = du if au is None else au
    if not all(isinstance(m, int) and not isinstance(m, bool) and 1 <= m <= 12 for m in (du, au)):
        raise ValueError("Le mois va de 1 à 12.")
    if au < du:
        raise ValueError("Le dernier mois vient après le premier.")
    with transaction(conn):
        valeurs = (libelle, montant, du, au, int(bool(actif)))
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM prevision_et_si WHERE annee = ?",
                                 (annee,)).fetchone()[0]
            id = conn.execute("INSERT INTO prevision_et_si (libelle, montant, du, au, actif, annee, ordre, cree_par)"
                              " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*valeurs, annee, ordre, personne_id)).lastrowid
        elif not conn.execute("UPDATE prevision_et_si SET libelle = ?, montant = ?, du = ?, au = ?, actif = ?,"
                              " modifie_par = ?, modifie_le = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
                              " WHERE id = ? AND annee = ?", (*valeurs, personne_id, id, annee)).rowcount:
            raise ValueError("Cette hypothèse n'existe plus.")
        actions.noter(conn, personne_id, "prévision : et si", f"{annee} {libelle}")
    return id


def supprimer_et_si(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT annee, libelle FROM prevision_et_si WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        conn.execute("DELETE FROM prevision_et_si WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "prévision : et si supprimé", f"{ligne['annee']} {ligne['libelle']}")


def regler_mode(conn: sqlite3.Connection, personne_id: int | None, annee: int, mois: int, mode: str) -> int:
    """Choisit le mode d'un mois ; s'il change, les saisies par-dessus du mois sont effacées (rend leur nombre)."""
    if mode not in MODES:
        raise ValueError(f"Mode inconnu : « {mode} » (Auto, Réel ou Simulation).")
    if not 1 <= mois <= 12:
        raise ValueError("Le mois va de 1 à 12.")
    with transaction(conn):
        if _modes(conn, annee).get(mois, "Auto") == mode:
            return 0
        effacees = conn.execute("DELETE FROM prevision_saisies WHERE annee = ? AND mois = ?", (annee, mois)).rowcount
        if mode == "Auto":
            conn.execute("DELETE FROM prevision_modes WHERE annee = ? AND mois = ?", (annee, mois))
        else:
            conn.execute("INSERT INTO prevision_modes (annee, mois, mode) VALUES (?, ?, ?)"
                         " ON CONFLICT(annee, mois) DO UPDATE SET mode = excluded.mode", (annee, mois, mode))
        actions.noter(conn, personne_id, "prévision : mode changé", f"{mois:02d}/{annee} → {mode}"
                      + (f" ({effacees} saisie(s) effacée(s))" if effacees else ""))
    return effacees


def regler_poste(conn: sqlite3.Connection, personne_id: int | None, annee: int, poste: str, categorie: str,
                 valeur: int | None) -> None:
    """Réglage de simulation d'un poste (None l'efface). Les charges suivent l'échéancier."""
    if poste == "charges":
        raise ValueError("Les charges se simulent par l'échéancier : règle-les dans la page Charges.")
    categorie = categorie or ""
    _poste_connu(conn, poste, categorie)
    if poste == "revenu" and categorie in _categories_irregulieres(conn):
        raise ValueError(f"« {categorie} » suit les revenus irréguliers : règle leurs montants du mois dans la page"
                         " Revenus.")
    valeur = _valeur(valeur)
    with transaction(conn):
        if valeur is None:
            conn.execute("DELETE FROM prevision_reglages WHERE annee = ? AND poste = ? AND categorie = ?",
                         (annee, poste, categorie))
        else:
            conn.execute("INSERT INTO prevision_reglages (annee, poste, categorie, valeur) VALUES (?, ?, ?, ?)"
                         " ON CONFLICT(annee, poste, categorie) DO UPDATE SET valeur = excluded.valeur",
                         (annee, poste, categorie, valeur))
        actions.noter(conn, personne_id, "prévision : réglage", f"{annee} {categorie or poste}")


def saisir(conn: sqlite3.Connection, personne_id: int | None, annee: int, poste: str, categorie: str, mois: int,
           valeur: int | None, *, aujourd_hui: date | None = None) -> None:
    """Valeur saisie par-dessus un mois en simulation (None l'efface)."""
    if not 1 <= mois <= 12:
        raise ValueError("Le mois va de 1 à 12.")
    categorie = categorie or ""
    _poste_connu(conn, poste, categorie)
    valeur = _valeur(valeur)
    mode = _modes(conn, annee).get(mois, "Auto")
    if _applique(mode, _statut(annee, mois, aujourd_hui or date.today())) == "Réel":
        raise ValueError(EN_REEL)
    with transaction(conn):
        if valeur is None:
            conn.execute("DELETE FROM prevision_saisies WHERE annee = ? AND poste = ? AND categorie = ? AND mois = ?",
                         (annee, poste, categorie, mois))
        else:
            conn.execute("INSERT INTO prevision_saisies (annee, poste, categorie, mois, valeur) VALUES (?, ?, ?, ?, ?)"
                         " ON CONFLICT(annee, poste, categorie, mois) DO UPDATE SET valeur = excluded.valeur",
                         (annee, poste, categorie, mois, valeur))
        actions.noter(conn, personne_id, "prévision : saisie", f"{mois:02d}/{annee} {categorie or poste}")
