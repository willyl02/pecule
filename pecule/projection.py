"""Projection du mois (docs/reference/tableau-de-bord.md § 4) : jour par jour, le solde du compte suivi
jusqu'à la fin du mois calendaire, réel jusqu'au dernier relevé de ce compte (la frontière), projeté au-delà avec ce
qui reste à venir (docs/reference/a-venir.md) : charges, revenus, débits différés des cartes et reste des budgets.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date
from itertools import dropwhile, islice

from . import banque_journal
from .a_venir import a_venir_du, mois_plus as _mois_plus
from .argent import diviser, en_centimes
from .tableau_de_bord import solde_au

_ORDRE_GENRE = {"revenu": 0, "charge": 1, "debit_differe": 2}
# Le solde à garder en fin de mois (hypothèse en euros) : le reste à vivre est ce qui reste au-dessus.
HYPOTHESE_PLANCHER = "solde_plancher"
BUDGETS = "Budgets"      # le reste des budgets du mois, à part des charges
LIBELLE_PLANCHER = "Solde à garder en fin de mois (€)"


def plancher(conn: sqlite3.Connection) -> int:
    """Le solde à garder en centimes ; absent, vide ou négatif : 0."""
    ligne = conn.execute("SELECT valeur FROM hypotheses WHERE cle = ?", (HYPOTHESE_PLANCHER,)).fetchone()
    valeur = en_centimes(ligne["valeur"]) if ligne and ligne["valeur"] is not None else None
    return max(valeur or 0, 0)


def reste_a_vivre(pr: dict, plancher: int) -> dict:
    """Ce qu'on peut encore dépenser d'ici la fin du mois : le solde projeté au dernier jour, avant le reste des
    budgets (c'est cet argent-là qu'on dépense), moins le solde à garder ; et par jour sur les jours non encore
    relevés (du lendemain de la frontière à la fin du mois)."""
    debut = date.fromisoformat(pr["debut"])
    fin = date(debut.year, debut.month, calendar.monthrange(debut.year, debut.month)[1])
    frontiere = date.fromisoformat(pr["frontiere"]) if pr["frontiere"] else None
    if frontiere is None or frontiere < debut:
        jours = fin.day
    else:
        jours = max((fin - frontiere).days, 0)
    montant = pr["fin_de_mois"] + pr.get("budgets_a_venir", 0) - plancher
    return {"montant": montant, "plancher": plancher, "fin_de_mois": pr["fin_de_mois"], "jours": jours,
            "par_jour": diviser(montant, jours) if montant > 0 and jours > 0 else None, "au": pr["frontiere"],
            "jusqu_au": fin.isoformat()}


def premier_mois(conn: sqlite3.Connection) -> tuple[int, int] | None:
    """Le mois de la plus ancienne opération du journal (None sans journal)."""
    debut = conn.execute("SELECT min(date) FROM operations").fetchone()[0]
    return (int(debut[:4]), int(debut[5:7])) if debut else None


def budgets_du_mois(conn: sqlite3.Connection, annee: int, mois: int) -> dict[str, int]:
    """Les dépenses courantes prévues du mois, par catégorie : les budgets de la Prévision (la saisie du mois, sinon le
    réglage de l'année ; une année pas encore réglée reprend ceux de la dernière année réglée)."""
    from .prevision import postes, reglages_de_l_annee   # prevision lit la projection : import tardif
    reglages = reglages_de_l_annee(conn, annee)
    saisies = dict(conn.execute("SELECT categorie, valeur FROM prevision_saisies WHERE annee = ? AND poste = 'budget'"
                                " AND mois = ?", (annee, mois)).fetchall())
    return {p.categorie: saisies.get(p.categorie, reglages.get(("budget", p.categorie), (0, 0))[0]) or 0
            for p in postes(conn) if p.poste == "budget"}


def reste_des_budgets(conn: sqlite3.Connection, annee: int, mois: int) -> int:
    """Ce qu'il reste à dépenser des budgets du mois : pour chaque catégorie, le budget moins ce que le journal y a déjà
    (un budget dépassé compte pour zéro). Un mois à venir, c'est tout le budget."""
    prevus = budgets_du_mois(conn, annee, mois)
    if not any(prevus.values()):
        return 0
    faites = dict(conn.execute(
        "SELECT coalesce(categorie, ''), sum(montant) FROM operations WHERE budget = 1 AND type = 'Dépense'"
        " AND substr(date, 1, 7) = ? GROUP BY 1", (f"{annee:04d}-{mois:02d}",)).fetchall())
    return sum(max(v - faites.get(c, 0), 0) for c, v in prevus.items())


def _depart(conn: sqlite3.Connection, compte: str, aujourd_hui: date) -> tuple[int, int]:
    """Le premier mois à projeter : le mois en cours, ou celui où le relevé s'arrête s'il est plus ancien (un an au
    plus) : les jours qui manquent entre les deux se projettent aussi."""
    courant = (aujourd_hui.year, aujourd_hui.month)
    borne = a_venir_du(conn, compte).borne
    depart = min((borne.year, borne.month), courant) if borne else courant
    return depart if depart >= _mois_plus(*courant, -12) else courant


def projections(conn: sqlite3.Connection, compte: str, aujourd_hui: date):
    """Les mois à partir de `_depart`, sans fin, chacun partant du solde projeté en fin du mois précédent :
    ((annee, mois), projection)."""
    a, m = _depart(conn, compte, aujourd_hui)
    solde = solde_au(conn, compte, date(a, m, 1))
    while True:
        pr = _projeter(conn, compte, a, m, solde, reste_des_budgets(conn, a, m))
        yield (a, m), pr
        solde = pr["fin_de_mois"]
        a, m = _mois_plus(a, m, 1)


def projeter(conn: sqlite3.Connection, compte: str | None, aujourd_hui: date,
             mois: tuple[int, int] | None = None) -> dict | None:
    """Le mois en cours, ou un autre : passé, il est réel ; à venir (jusqu'à douze mois), il part du solde projeté
    en fin du mois précédent. Les budgets de la Prévision y comptent pour ce qu'il en reste, répartis jour par jour."""
    if not compte:
        return None
    courant = (aujourd_hui.year, aujourd_hui.month)
    cible = mois or courant
    limite = _mois_plus(*courant, 12)
    if cible > limite:
        raise ValueError("La projection va jusqu'à douze mois après le mois en cours.")
    if cible < _depart(conn, compte, aujourd_hui):
        resultat = _projeter(conn, compte, *cible, solde_au(conn, compte, date(*cible, 1)), 0)
    else:
        resultat = next(pr for quand, pr in projections(conn, compte, aujourd_hui) if quand == cible)
    premier = premier_mois(conn)
    resultat["statut"] = "réalisé" if cible < courant else ("en cours" if cible == courant else "prévu")
    resultat["precedent"] = "%04d-%02d" % _mois_plus(*cible, -1) if premier and cible > premier else None
    resultat["suivant"] = "%04d-%02d" % _mois_plus(*cible, 1) if cible < limite else None
    resultat["an_dernier"] = _an_dernier(conn, compte, *cible, resultat["frontiere"], premier)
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
    courant = (aujourd_hui.year, aujourd_hui.month)
    for (a, m), pr in islice(dropwhile(lambda x: x[0] < courant, projections(conn, compte, aujourd_hui)), 13):
        frontiere = pr["frontiere"]
        sous = [j for j in pr["jours"] if j["solde"] < 0 and (frontiere is None or j["date"] > frontiere)]
        if sous:
            bas = min(sous, key=lambda j: j["solde"])
            return {"mois": f"{a:04d}-{m:02d}", "date": sous[0]["date"], "point_bas": bas["solde"],
                    "point_bas_le": bas["date"], "decouvert": pr["decouvert"],
                    "depasse": bas["solde"] < -pr["decouvert"]}
    return None


def _projeter(conn: sqlite3.Connection, compte: str, annee: int, mois: int, solde_debut: int, budgets: int) -> dict:
    etat = a_venir_du(conn, compte)
    frontiere = etat.frontiere[:10] if etat.frontiere else None
    dernier = calendar.monthrange(annee, mois)[1]
    debut, fin = date(annee, mois, 1), date(annee, mois, dernier)

    def projete(jour: date) -> bool:
        return frontiere is None or jour.isoformat() > frontiere

    # Ce qui reste à venir ; un jour absent du mois (29, 30, 31) ou inconnu tombe le dernier jour.
    prevus: dict[int, dict[str, int]] = {n: {"revenu": 0, "charge": 0} for n in range(1, dernier + 1)}
    a_venir, sans_jour = [], []
    for quoi, genre in (("charges", "charge"), ("revenus", "revenu")):
        for x in etat.du_mois(annee, mois, quoi):
            if not x.echeance.jour:
                sans_jour.append(x.echeance.libelle)
            prevus[x.date.day][genre] += x.echeance.montant
            a_venir.append({"date": x.date.isoformat(), "libelle": x.echeance.libelle, "montant": x.echeance.montant,
                            "genre": genre, "origine": x.echeance.origine, "sans_jour": not x.echeance.jour})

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
                            "genre": "debit_differe", "origine": "carte", "sans_jour": False})

    # Déjà transmis par la banque, mais daté d'après sa lecture : pas encore dans le solde, et la charge en face n'est plus attendue.
    # Le débit groupé d'une carte n'y est pas quand ses achats sont déjà comptés ci-dessus.
    for o in conn.execute("SELECT date, libelle, type, montant, date_reglement FROM operations WHERE compte = ? AND banque IS NOT NULL"
                          " AND date >= ? AND date <= ? ORDER BY date, id", (compte, debut.isoformat(), fin.isoformat())):
        jour = date.fromisoformat(o["date"][:10])
        if not projete(jour) or (o["date_reglement"] and any(abs(n - jour.day) <= banque_journal.AUTOUR for n in differes)):
            continue
        genre = "revenu" if o["type"] == "Revenu" else "charge"
        prevus[jour.day][genre] += o["montant"]
        a_venir.append({"date": jour.isoformat(), "libelle": o["libelle"], "montant": o["montant"], "genre": genre,
                        "origine": "banque", "sans_jour": False})

    enregistres = dict(conn.execute(
        "SELECT CAST(substr(date, 9, 2) AS INTEGER), sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END)"
        " FROM operations WHERE compte = ? AND date >= ? AND date <= ? GROUP BY 1",
        (compte, debut.isoformat(), fin.isoformat())).fetchall())

    # Les budgets se répartissent sur les jours pas encore relevés ; un mois tout relevé n'en a plus.
    restants = [n for n in range(1, dernier + 1) if projete(date(annee, mois, n))]
    par_jour = {n: budgets * (i + 1) // len(restants) - budgets * i // len(restants) for i, n in enumerate(restants)}

    jours, solde = [], solde_debut
    for n in range(1, dernier + 1):
        jour = date(annee, mois, n)
        reel = not projete(jour)
        ligne = {"jour": n, "date": jour.isoformat(), "enregistre": enregistres.get(n, 0) if reel else 0,
                 "revenus_prevus": prevus[n]["revenu"], "charges_prevues": prevus[n]["charge"],
                 "debits_differes": differes.get(n, 0),
                 "budgets_prevus": par_jour.get(n, 0)}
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


def _mois_ouverts(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> tuple:
    """L'état du compte suivi et les mois de l'année pas entièrement relevés, jusqu'au mois en cours (au-delà, c'est la
    Prévision) ; aucun sans journal."""
    from .tableau_de_bord import compte_suivi
    etat = a_venir_du(conn, compte_suivi(conn))
    if etat.borne is None:
        return etat, []
    return etat, [m for m in range(1, 13) if (annee, m) <= (aujourd_hui.year, aujourd_hui.month)
                  and date(annee, m, calendar.monthrange(annee, m)[1]) > etat.borne]


def revenus_a_venir(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> list[dict]:
    """Pour chaque mois de l'année (douze entrées) : les revenus récurrents cochés Projection encore attendus, jusqu'au
    mois en cours. Un revenu irrégulier compte pour son montant prévu du mois ; un revenu déjà au journal (reconnu à
    son libellé bancaire) n'est plus attendu. Rend [{montant, lignes: [{libelle, montant, date, categorie}]}]."""
    resultat = [{"montant": 0, "lignes": []} for _ in range(12)]
    etat, ouverts = _mois_ouverts(conn, annee, aujourd_hui)
    for m in ouverts:
        attendus = etat.du_mois(annee, m, "revenus")
        lignes = [{"libelle": x.echeance.libelle, "montant": x.echeance.montant, "date": x.date.isoformat(),
                   "categorie": x.echeance.categorie or ""} for x in attendus]
        resultat[m - 1] = {"montant": sum(l["montant"] for l in lignes),
                           "lignes": sorted(lignes, key=lambda l: (l["date"], l["libelle"]))}
    return resultat


def depenses_a_venir(conn: sqlite3.Connection, annee: int, aujourd_hui: date) -> list[dict]:
    """Le pendant des dépenses, sur les mêmes mois : les charges encore attendues (celles sans jour au dernier jour du
    mois), par catégorie, et ce qu'il reste des budgets. Rend [{montant, par_categorie}]."""
    resultat = [{"montant": 0, "par_categorie": {}} for _ in range(12)]
    etat, ouverts = _mois_ouverts(conn, annee, aujourd_hui)
    for m in ouverts:
        par: dict[str, int] = {}
        for x in etat.du_mois(annee, m, "charges"):
            par[x.echeance.categorie or ""] = par.get(x.echeance.categorie or "", 0) + x.echeance.montant
        reste = reste_des_budgets(conn, annee, m)
        if reste:
            par[BUDGETS] = reste
        resultat[m - 1] = {"montant": sum(par.values()), "par_categorie": par}
    return resultat
