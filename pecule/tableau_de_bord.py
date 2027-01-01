"""Tableau de bord : indicateurs de l'année et douze mois en vision budget, solde du compte suivi en vision
trésorerie, rapprochement bancaire (docs/reference/tableau-de-bord.md § 1 à 3).

Vision budget : opérations « dans le budget », tous comptes, un achat carte à sa date d'achat. Vision trésorerie :
toutes les opérations du compte suivi, budget ou non (les règlements groupés des cartes y sont).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import actions, banque_journal, epargne, recurrent
from .argent import diviser
from .db import transaction
from .referentiels import compte_courant

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"


def compte_suivi(conn: sqlite3.Connection) -> str | None:
    """Le compte rapproché s'il existe encore, sinon le compte courant (s'il n'y en a qu'un)."""
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = 'compte_rapproche'").fetchone()
    if ligne and conn.execute("SELECT 1 FROM comptes WHERE nom = ?", (ligne[0],)).fetchone():
        return ligne[0]
    return compte_courant(conn)


def depart_des_releves(conn: sqlite3.Connection, compte: str) -> int:
    ligne = conn.execute("SELECT solde_depart FROM rapprochements WHERE compte = ?", (compte,)).fetchone()
    return ligne[0] if ligne else 0


def solde_au(conn: sqlite3.Connection, compte: str, jour: date) -> int:
    """Solde du compte au matin de `jour` : solde de départ + mouvements datés avant ce jour. Si la banque est lue, le solde de
    départ est celui qui amène au sien."""
    mouvements = conn.execute("SELECT coalesce(sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END), 0)"
                              " FROM operations WHERE compte = ? AND date < ?", (compte, jour.isoformat())).fetchone()[0]
    lu = banque_journal.depart(conn, compte)
    return (depart_des_releves(conn, compte) if lu is None else lu) + mouvements


def soldes_du_jour(conn: sqlite3.Connection, compte: str | None, annee: int) -> list[dict]:
    """Le solde réel du compte en fin de chaque journée de l'année, du 1er janvier à la dernière date du journal
    (au plus le 31 décembre) : [{date, solde}], vide sans compte ni journal."""
    from .journal import derniere_date   # journal lit les référentiels : import tardif, comme ailleurs
    frontiere = derniere_date(conn)
    if not compte or not frontiere:
        return []
    fin = min(date.fromisoformat(frontiere[:10]), date(annee, 12, 31))
    debut = date(annee, 1, 1)
    if fin < debut:
        return []
    mouvements = dict(conn.execute(
        "SELECT date, sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END) FROM operations"
        " WHERE compte = ? AND date >= ? AND date <= ? GROUP BY date", (compte, debut.isoformat(), fin.isoformat())))
    solde, jours = solde_au(conn, compte, debut), []
    for n in range((fin - debut).days + 1):
        jour = (debut + timedelta(days=n)).isoformat()
        solde += mouvements.get(jour, 0)
        jours.append({"date": jour, "solde": solde})
    return jours


def _budget(conn: sqlite3.Connection, annee: int) -> dict[int, dict[str, int]]:
    """Mois → revenus et dépenses de l'année, vision budget."""
    par_mois = {m: {"Revenu": 0, "Dépense": 0} for m in range(1, 13)}
    for mois, genre, total in conn.execute(
            "SELECT CAST(substr(date, 6, 2) AS INTEGER), type, sum(montant) FROM operations"
            " WHERE budget = 1 AND date >= ? AND date < ? GROUP BY 1, 2", (f"{annee}-01-01", f"{annee + 1}-01-01")):
        par_mois[mois][genre] = total
    return par_mois


def categories_d_epargne(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT nom FROM categories WHERE nature = 'Épargne'")}


def taux_epargne(revenus: int, depenses: int, verse: int = 0, retire: int = 0) -> float | None:
    """La part des revenus qui n'a pas été consommée. Ce qu'on a versé sur un livret (`verse`, compté dans les
    dépenses du budget) est mis de côté, pas dépensé ; ce qu'on en a retiré (`retire`, compté dans les revenus) n'est
    pas un revenu. None sans revenu."""
    gagne = revenus - retire
    return (gagne - (depenses - verse)) / gagne if gagne > 0 else None


def _epargne_du_budget(conn: sqlite3.Connection, annee: int) -> dict[int, tuple[int, int]]:
    """Mois → (versé, retiré) : les mouvements d'épargne qui sont dans le budget."""
    par_mois = {m: (0, 0) for m in range(1, 13)}
    for mois, verse, retire in conn.execute(
            "SELECT CAST(substr(o.date, 6, 2) AS INTEGER),"
            " coalesce(sum(CASE o.type WHEN 'Dépense' THEN o.montant END), 0),"
            " coalesce(sum(CASE o.type WHEN 'Revenu' THEN o.montant END), 0) FROM operations o"
            " JOIN categories c ON c.nom = o.categorie WHERE c.nature = 'Épargne' AND o.budget = 1 AND o.date >= ?"
            " AND o.date < ? GROUP BY 1", (f"{annee}-01-01", f"{annee + 1}-01-01")):
        par_mois[mois] = (verse, retire)
    return par_mois


def _reste_a_vivre(conn: sqlite3.Connection, annee: int, revenus: int, fixes: int, aujourd_hui: date
                   ) -> tuple[int | None, bool]:
    """Le reste à vivre moyen d'un mois : (revenus − charges fixes) sur douze mois, et s'il est estimé. Une année finie
    prend ses revenus au journal ; une année en cours ou à venir y ajoute les revenus récurrents encore attendus
    jusqu'en décembre, sinon janvier paierait douze mois de charges avec un mois de revenus."""
    from .echeancier import du_au_mois
    from .projection import revenus_a_venir   # la projection lit ce module : import tardif
    if annee < aujourd_hui.year:
        return diviser(revenus - fixes, 12), False
    premier = aujourd_hui.month + 1 if annee == aujourd_hui.year else 1
    attendus = sum(x["montant"] for x in revenus_a_venir(conn, annee, aujourd_hui)) + sum(
        e.montant for m in range(premier, 13) for e in du_au_mois(conn, annee, m, quoi="revenus", pour="projection"))
    if attendus:
        return diviser(revenus + attendus - fixes, 12), True
    if annee == aujourd_hui.year and aujourd_hui.month < 12:   # aucun revenu récurrent : au rythme des mois connus
        return (diviser(revenus, aujourd_hui.month) - diviser(fixes, 12), True) if revenus else (None, True)
    return diviser(revenus - fixes, 12), False


def indicateurs(conn: sqlite3.Connection, annee: int, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    fixes = recurrent.charges_fixes_annuelles(conn, annee)
    estimee = epargne.calculer(conn, annee)["estime_aujourd_hui"] if epargne.lister_livrets(conn) else None
    total = douze_mois(conn, annee, None, aujourd_hui)["total"]
    revenus, depenses = total["revenus"], total["depenses"]
    reste, estime = _reste_a_vivre(conn, annee, revenus, fixes, aujourd_hui)
    return {"revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
            "taux_epargne": total["taux"], "taux_epargne_prevu": total["taux_prevu"], "charges_fixes": fixes,
            "part_charges_fixes": fixes / depenses if depenses else None,
            "reste_a_vivre": reste, "reste_a_vivre_estime": estime,
            "verse_epargne": epargne.mouvements_epargne(conn, annee), "epargne_estimee": estimee}


def douze_mois(conn: sqlite3.Connection, annee: int, compte: str | None, aujourd_hui: date | None = None) -> dict:
    """Revenus, dépenses et solde de chaque mois (vision budget), le solde du compte suivi en fin de mois et, à part,
    ce qui est encore attendu (revenus_a_venir, depenses_a_venir : charges et reste des budgets), le solde et le taux
    d'épargne qu'aurait alors le mois (solde_prevu, taux_prevu : None pour un mois entièrement relevé) et le solde
    projeté du compte en fin du mois en cours."""
    from .projection import depenses_a_venir, projeter, revenus_a_venir   # projection lit ce module : import tardif
    aujourd_hui = aujourd_hui or date.today()
    par_mois, epargnes, d_epargne = _budget(conn, annee), _epargne_du_budget(conn, annee), categories_d_epargne(conn)
    attendus, a_payer = revenus_a_venir(conn, annee, aujourd_hui), depenses_a_venir(conn, annee, aujourd_hui)
    projete = None
    if compte and annee == aujourd_hui.year:
        projete = projeter(conn, compte, aujourd_hui)["fin_de_mois"]
    mois, cumul = [], [0, 0, 0, 0]
    for m in range(1, 13):
        revenus, depenses = par_mois[m]["Revenu"], par_mois[m]["Dépense"]
        verse, retire = epargnes[m]
        rav, dav = attendus[m - 1]["montant"], a_payer[m - 1]["montant"]
        prevu = (revenus + rav, depenses + dav,
                 verse + sum(v for c, v in a_payer[m - 1]["par_categorie"].items() if c in d_epargne),
                 retire + sum(x["montant"] for x in attendus[m - 1]["lignes"] if x["categorie"] in d_epargne))
        cumul = [a + b for a, b in zip(cumul, prevu)]
        ouvert = rav > 0 or dav > 0
        suivant = date(annee + 1, 1, 1) if m == 12 else date(annee, m + 1, 1)
        mois.append({"mois": m, "revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
                     "taux": taux_epargne(revenus, depenses, verse, retire),
                     "solde_compte": solde_au(conn, compte, suivant) if compte else None,
                     "revenus_a_venir": rav, "a_venir": attendus[m - 1]["lignes"], "depenses_a_venir": dav,
                     "solde_prevu": prevu[0] - prevu[1] if ouvert else None,
                     "taux_prevu": taux_epargne(*prevu) if ouvert else None,
                     "solde_compte_projete": projete if m == aujourd_hui.month else None})
    revenus, depenses = sum(x["revenus"] for x in mois), sum(x["depenses"] for x in mois)
    verse, retire = (sum(e[i] for e in epargnes.values()) for i in (0, 1))
    ouvert = any(x["solde_prevu"] is not None for x in mois)
    return {"mois": mois, "total": {"revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
                                    "taux": taux_epargne(revenus, depenses, verse, retire),
                                    "revenus_a_venir": sum(x["revenus_a_venir"] for x in mois),
                                    "depenses_a_venir": sum(x["depenses_a_venir"] for x in mois),
                                    "solde_prevu": cumul[0] - cumul[1] if ouvert else None,
                                    "taux_prevu": taux_epargne(*cumul) if ouvert else None}}


def fenetre(conn: sqlite3.Connection, annee: int, mois: int, compte: str | None,
            aujourd_hui: date | None = None) -> dict:
    """Les douze mois qui finissent au mois choisi, pour les tuiles qui glissent de mois en mois : réels jusqu'au mois
    en cours (comme douze_mois), projetés au-delà (revenus récurrents, charges et budgets de la Prévision, comme la
    projection du mois), au plus douze mois après le mois en cours."""
    from .journal import derniere_date
    from .projection import _mois_plus, premier_mois, projections   # import tardif
    aujourd_hui = aujourd_hui or date.today()
    courant = (aujourd_hui.year, aujourd_hui.month)
    limite = _mois_plus(*courant, 12)
    if (annee, mois) > limite:
        raise ValueError("Les tuiles vont jusqu'à douze mois après le mois en cours.")
    annees: dict[int, dict] = {}
    a_projeter = projections(conn, compte, aujourd_hui) if compte and (annee, mois) > courant else None
    resultat = []
    for i in range(-11, 1):
        a, m = _mois_plus(annee, mois, i)
        base = {"annee": a, "mois": m, "cle": f"{a:04d}-{m:02d}"}
        if (a, m) <= courant:
            if a not in annees:
                annees[a] = douze_mois(conn, a, compte, aujourd_hui)
            resultat.append({**annees[a]["mois"][m - 1], **base, "prevu": False})
            continue
        if not compte:
            resultat.append({**base, "revenus": 0, "depenses": 0, "solde": 0, "taux": None, "solde_compte": None,
                             "revenus_a_venir": 0, "a_venir": [], "depenses_a_venir": 0, "solde_prevu": None,
                             "taux_prevu": None, "solde_compte_projete": None, "prevu": True})
            continue
        pr = next(p for quand, p in a_projeter if quand == (a, m))   # les mois se suivent, le générateur aussi
        revenus = pr["revenus_a_venir"]
        depenses = pr["charges_a_venir"] + pr["budgets_a_venir"] + pr["debits_a_venir"]
        resultat.append({**base, "revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
                         "taux": taux_epargne(revenus, depenses), "solde_compte": pr["fin_de_mois"],
                         "revenus_a_venir": 0, "a_venir": [], "depenses_a_venir": 0, "solde_prevu": None,
                             "taux_prevu": None, "solde_compte_projete": None, "prevu": True})
    premier = premier_mois(conn)
    frontiere = derniere_date(conn)
    budgets: dict[int, dict] = {}
    for x in resultat:   # le même mois un an plus tôt (réel), pour une courbe grise
        a = x["annee"] - 1
        connu = premier and frontiere and premier <= (a, x["mois"]) <= (int(frontiere[:4]), int(frontiere[5:7]))
        if not connu:
            x["solde_an_dernier"] = x["solde_compte_an_dernier"] = None
            continue
        if a not in budgets:
            budgets[a] = _budget(conn, a)
        b = budgets[a][x["mois"]]
        x["solde_an_dernier"] = b["Revenu"] - b["Dépense"]
        suivant = date(a + 1, 1, 1) if x["mois"] == 12 else date(a, x["mois"] + 1, 1)
        x["solde_compte_an_dernier"] = solde_au(conn, compte, suivant) if compte else None
    return {"mois": resultat, "precedent": bool(premier and (annee, mois) > premier),
            "suivant": (annee, mois) < limite}


def rapprochement(conn: sqlite3.Connection, compte: str | None) -> dict:
    """Sur tout le journal : les lignes pointées reconstituent-elles le solde du relevé ?"""
    if not compte:
        return {"compte": None, "solde_depart": 0, "revenus_pointes": 0, "depenses_pointees": 0, "solde_theorique": 0,
                "solde_releve": None, "ecart": None, "non_pointees": 0, "banque": None}
    ligne = conn.execute("SELECT solde_depart, solde_releve FROM rapprochements WHERE compte = ?", (compte,)).fetchone()
    depart, releve = (ligne["solde_depart"], ligne["solde_releve"]) if ligne else (0, None)
    pointes = dict(conn.execute("SELECT type, sum(montant) FROM operations WHERE compte = ? AND pointee = 1"
                                " GROUP BY type", (compte,)).fetchall())
    revenus, depenses = pointes.get("Revenu") or 0, pointes.get("Dépense") or 0
    theorique = depart + revenus - depenses
    non_pointees = conn.execute("SELECT count(*) FROM operations WHERE compte = ? AND pointee = 0",
                                (compte,)).fetchone()[0]
    return {"compte": compte, "solde_depart": depart, "revenus_pointes": revenus, "depenses_pointees": depenses,
            "solde_theorique": theorique, "solde_releve": releve,
            "ecart": None if releve is None else theorique - releve, "non_pointees": non_pointees,
            "banque": banque_journal.verification(conn, compte)}


def enregistrer_rapprochement(conn: sqlite3.Connection, personne_id: int | None, compte: str, solde_depart: int,
                              solde_releve: int | None) -> None:
    for nom, valeur in (("solde de départ", solde_depart), ("solde du relevé", solde_releve)):
        if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
            raise ValueError(f"Le {nom} est un nombre de centimes.")
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM comptes WHERE nom = ?", (compte,)).fetchone():
            raise ValueError(f"Compte inconnu : « {compte} ».")
        conn.execute("INSERT INTO rapprochements (compte, solde_depart, solde_releve, modifie_par, modifie_le)"
                     f" VALUES (?, ?, ?, ?, {MAINTENANT}) ON CONFLICT(compte) DO UPDATE SET"
                     " solde_depart = excluded.solde_depart, solde_releve = excluded.solde_releve,"
                     " modifie_par = excluded.modifie_par, modifie_le = excluded.modifie_le",
                     (compte, solde_depart or 0, solde_releve, personne_id))
        conn.execute("INSERT INTO meta (cle, valeur) VALUES ('compte_rapproche', ?)"
                     " ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur", (compte,))
        actions.noter(conn, personne_id, "rapprochement enregistré", compte)
