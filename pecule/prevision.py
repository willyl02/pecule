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
from .a_venir import a_venir_du
from .echeancier import annees_des_montants, du_au_mois, mois_prevus, montant_revenu, periodicites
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


def reglages_de_l_annee(conn: sqlite3.Connection, annee: int) -> dict[tuple[str, str], tuple[int, int]]:
    """(poste, catégorie) → (valeur, année du réglage) : celui de l'année, à défaut celui de la dernière année réglée
    avant elle. Au 1er janvier, la prévision garde donc les budgets de l'an dernier."""
    return {(r["poste"], r["categorie"]): (r["valeur"], r["annee"]) for r in conn.execute(
        "SELECT poste, categorie, valeur, annee FROM prevision_reglages r WHERE annee = (SELECT max(annee)"
        " FROM prevision_reglages WHERE poste = r.poste AND categorie = r.categorie AND annee <= ?)", (annee,))}


def _a_reprendre(conn: sqlite3.Connection, annee: int) -> tuple[list[tuple], list[tuple]]:
    """Ce que l'année emprunte encore aux années d'avant : les réglages (poste, catégorie, valeur, année d'origine) et
    les revenus irréguliers (id, année d'origine de leurs montants du mois)."""
    connus = {(p.poste, p.categorie) for p in postes(conn)}
    reglages = [(*cle, valeur, d) for cle, (valeur, d) in sorted(reglages_de_l_annee(conn, annee).items())
                if d < annee and cle in connus]
    irreguliers = {r[0] for r in conn.execute("SELECT id FROM revenus WHERE variable = 1")}
    revenus = [(id, d) for id, d in sorted(annees_des_montants(conn, annee).items()) if d < annee and id in irreguliers]
    return reglages, revenus


def a_preparer(conn: sqlite3.Connection, annee: int) -> dict | None:
    """{depuis, budgets, revenus} : combien de réglages et de revenus irréguliers viennent d'une année d'avant ; None
    si l'année a tous les siens."""
    reglages, revenus = _a_reprendre(conn, annee)
    if not reglages and not revenus:
        return None
    return {"depuis": max([r[3] for r in reglages] + [r[1] for r in revenus]), "budgets": len(reglages),
            "revenus": len(revenus)}


def preparer(conn: sqlite3.Connection, personne_id: int | None, annee: int) -> dict:
    """Donne à l'année ses propres réglages : copie ceux qu'elle emprunte (budgets et montants du mois des revenus
    irréguliers). Ce qu'elle a déjà ne change pas. Rend {budgets, revenus} : combien de copiés."""
    if isinstance(annee, bool) or not isinstance(annee, int) or not 1900 <= annee <= 2999:
        raise ValueError("Année invalide.")
    with transaction(conn):
        reglages, revenus = _a_reprendre(conn, annee)
        conn.executemany("INSERT INTO prevision_reglages (annee, poste, categorie, valeur) VALUES (?, ?, ?, ?)",
                         [(annee, poste, categorie, valeur) for poste, categorie, valeur, _ in reglages])
        for id, origine in revenus:
            conn.execute("INSERT INTO revenus_mois (revenu_id, annee, mois, montant, prime)"
                         " SELECT revenu_id, ?, mois, montant, prime FROM revenus_mois WHERE revenu_id = ? AND annee = ?",
                         (annee, id, origine))
        if reglages or revenus:
            actions.noter(conn, personne_id, "prévision : année préparée",
                          f"{annee} : {len(reglages)} réglage(s), {len(revenus)} revenu(s) irrégulier(s)")
    return {"budgets": len(reglages), "revenus": len(revenus)}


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

    regles = reglages_de_l_annee(conn, annee)
    reglages = {cle: valeur for cle, (valeur, _) in regles.items()}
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
                       "repris_de": None if p.poste == "charges" or suit or (p.poste, p.categorie) not in regles
                       or regles[(p.poste, p.categorie)][1] == annee else regles[(p.poste, p.categorie)][1],
                       "moyenne": diviser(sum(mois_reels), len(mois_reels)) if mois_reels else None})

    def somme(*quels: str) -> list[int]:
        return [sum(x["valeurs"][i] for x in lignes if x["poste"] in quels) for i in range(12)]

    revenus, budgets, charges = somme("revenu", "autres_revenus"), somme("budget"), somme("charges")
    debits = somme("debits_differes")
    sorties = [c + b for c, b in zip(charges, budgets)]
    solde = [r - s for r, s in zip(revenus, sorties)]

    def solde_compte(jour: date) -> int:
        return solde_au(conn, compte, jour) if compte else 0

    def solde_au_1er_janvier() -> int:
        """Une année à venir part du solde prévu à la fin de l'année d'avant (cinq ans devant au plus)."""
        if aujourd_hui.year < annee <= aujourd_hui.year + 5:
            return calculer(conn, annee - 1, aujourd_hui)["totaux"]["solde_cumule"][11]
        return solde_compte(date(annee, 1, 1))

    depart_annee = solde_au_1er_janvier()
    cumule = []
    for i, x in enumerate(mois):
        m = x["mois"]
        if x["statut"] == "Réalisé":
            cumule.append(solde_compte(date(*_suivant(annee, m), 1)))
        elif x["statut"] == "En cours":
            fin = None if reel[i] else _fin_du_mois_en_cours(conn, compte, aujourd_hui, lignes, journal)
            cumule.append(solde_compte(date(annee, m, 1)) + solde[i] if fin is None else fin)
        else:
            cumule.append((cumule[-1] if cumule else depart_annee) + solde[i])
    marge = [cumule[i] - debits[i] - _echeancier(conn, *_suivant(annee, i + 1)) for i in range(12)]
    ligne = conn.execute("SELECT decouvert FROM comptes WHERE nom = ?", (compte,)).fetchone() if compte else None
    decouvert = ligne[0] if ligne else 0

    for i, x in enumerate(mois):
        x["controle_ok"] = (revenus[i] == du_journal(i + 1, "Revenu")
                            and sorties[i] == du_journal(i + 1, "Dépense")) if reel[i] else None

    courante = annee == aujourd_hui.year
    depart = solde_compte(date(annee, aujourd_hui.month, 1)) if courante else depart_annee
    bas = min(range(12), key=lambda i: marge[i])
    return {"annee": annee, "compte": compte, "mois": mois, "lignes": lignes,
            "totaux": {"revenus": revenus, "budgets": budgets, "sorties": sorties, "solde": solde,
                       "solde_cumule": cumule, "marge": marge, "decouvert": [-decouvert] * 12},
            "synthese": {"depart": depart, "fin_annee": cumule[11], "marge_min": marge[bas],
                         "marge_min_mois": bas + 1, "decouvert": decouvert,
                         "reste_avant_decouvert": marge[bas] + decouvert},
            "a_preparer": a_preparer(conn, annee), "et_si": _et_si(conn, annee, mois, cumule, marge, decouvert)}


def _fin_du_mois_en_cours(conn: sqlite3.Connection, compte: str | None, aujourd_hui: date, lignes: list[dict],
                          journal: dict[tuple[int, str, str], int]) -> int | None:
    """Le solde en fin du mois en cours simulé : ce que le compte a déjà, plus ce qu'il reste à recevoir et à payer,
    comme la Projection du mois. `journal` : (mois, type, catégorie) → montant, vision budget. Une saisie
    par-dessus remplace ce qui est attendu : il en reste ce qui n'est pas encore au journal. None sans compte suivi."""
    from .projection import projeter      # la projection lit les réglages d'ici : import tardif
    if not compte:
        return None
    pr = projeter(conn, compte, aujourd_hui)
    etat = a_venir_du(conn, compte)
    annee, mois, i = aujourd_hui.year, aujourd_hui.month, aujourd_hui.month - 1
    fini = etat.borne is not None and etat.borne >= _fin(annee, mois)
    solde = pr["solde_debut"] + pr["enregistre"] - pr["debits_a_venir"] - pr["budgets_a_venir"]
    if fini:
        return solde

    def saisie(l: dict) -> int | None:
        return l["valeurs"][i] if l["saisies"][i] else None

    def deja(genre: str, sauf: set[str]) -> int:
        return sum(v for (m, g, c), v in journal.items() if m == mois and g == genre and c not in sauf)

    attendus: dict[str, int] = {}
    for x in etat.du_mois(annee, mois, "revenus"):
        categorie = x.echeance.categorie or ""
        attendus[categorie] = attendus.get(categorie, 0) + x.echeance.montant
    suivies = {r[0] or "" for r in conn.execute("SELECT categorie FROM revenus WHERE projection <> 0")}
    propres = {l["categorie"] for l in lignes if l["poste"] == "revenu"}
    for l in lignes:
        if l["poste"] == "revenu":
            recu = journal.get((mois, "Revenu", l["categorie"]), 0)
            attendu, suivi = attendus.get(l["categorie"], 0), l["categorie"] in suivies
        elif l["poste"] == "autres_revenus":
            recu = deja("Revenu", propres)
            attendu, suivi = sum(v for c, v in attendus.items() if c not in propres), bool(suivies - propres)
        else:
            continue
        # sans revenu récurrent dans cette catégorie, c'est le réglage qui dit ce qu'on attend
        prevu = saisie(l) if saisie(l) is not None else None if suivi else l["valeurs"][i]
        solde += attendu if prevu is None else max(prevu - recu, 0)
    charges = next(l for l in lignes if l["poste"] == "charges")
    if saisie(charges) is not None:
        faites = deja("Dépense", {l["categorie"] for l in lignes if l["poste"] == "budget"})
        solde -= max(saisie(charges) - faites, 0)
    else:
        solde -= sum(x.echeance.montant for x in etat.du_mois(annee, mois, "charges", pour="prevision"))
    return solde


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
    """Réglage de simulation d'un poste (None l'efface ; si une année d'avant en a un, il vaut alors 0, sinon il
    reviendrait). Les charges suivent l'échéancier."""
    if poste == "charges":
        raise ValueError("Les charges se simulent par l'échéancier : règle-les dans la page Charges.")
    categorie = categorie or ""
    _poste_connu(conn, poste, categorie)
    if poste == "revenu" and categorie in _categories_irregulieres(conn):
        raise ValueError(f"« {categorie} » suit les revenus irréguliers : règle leurs montants du mois dans la page"
                         " Revenus.")
    valeur = _valeur(valeur)
    if valeur is None and conn.execute("SELECT 1 FROM prevision_reglages WHERE annee < ? AND poste = ? AND categorie = ?",
                                       (annee, poste, categorie)).fetchone():
        valeur = 0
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
