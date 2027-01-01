"""Les crédits (0.11.0, rubriques en 0.12.0) : immobiliers, prêts personnels, auto, travaux, études, crédits
renouvelables et cartes de crédit, rangés en trois rubriques : l'immobilier, les crédits à la consommation de la
banque, les organismes de crédit et cartes de magasin.

Pour chaque crédit, Pécule part de ce qui reste dû à une date (le chiffre de la banque), de la mensualité et du taux
annuel (le taux nominal, à défaut le TAEG) pour dérouler l'échéancier : chaque mois, les intérêts du mois sur le
capital restant, le reste de la mensualité rembourse le capital, la dernière échéance solde le crédit. Les échéances
déjà passées depuis la date du restant dû donnent le restant estimé aujourd'hui. Sans taux, l'échéancier est sans
intérêts (et le dit).

Une « utilisation » (un achat payé en plusieurs fois sur un crédit renouvelable) est un crédit rattaché à son crédit
renouvelable. Un crédit renouvelable sans mensualité propre prend l'échéancier de ses utilisations ; avec une
mensualité, la sienne couvre tout, ses utilisations sont du détail. Les totaux ne comptent rien deux fois.

Le libellé bancaire (un mot du prélèvement, souvent la référence du prêt) retrouve dans le journal les échéances
payées : les dernières, le total de l'année, et si celle du mois est passée. Sans libellé, ou s'il ne trouve rien,
Pécule propose les prélèvements du même montant. Quand plusieurs crédits ont le même libellé (deux crédits du même
organisme), chaque prélèvement va au crédit dont l'échéance attendue est la plus proche de son montant.

Un remboursement anticipé (0.13.0) réduit le capital à sa date : la durée (mensualité inchangée) ou la mensualité
(même nombre d'échéances qu'avant). Surveillé, il est cherché au journal à chaque import ; l'opération retrouvée n'est
pas comptée comme une échéance.
"""
from __future__ import annotations

import calendar
import json
import math
import re
import sqlite3
from bisect import bisect_right
from datetime import date, timedelta

from . import actions
from .argent import en_euros
from .db import en_lecture_seule, transaction
from .echeancier import plus_mois

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
FAMILLES = ("immobilier", "consommation", "auto", "travaux", "etudes", "renouvelable", "carte", "autre")
A_PLAFOND = ("renouvelable", "carte")          # les crédits qui peuvent porter des achats en plusieurs fois
RUBRIQUES = ("immobilier", "banque", "organisme")
NOM_MAX = 80
MAX_ECHEANCES = 600
MAX_DETAILS = 40
MONTANTS = ("capital_emprunte", "restant_du", "plafond", "mensualite", "prochain_montant")
DATES = ("restant_au", "prochaine_date", "debut", "fin")
TAUX = ("taux", "taeg")
TEXTES = ("preteur", "reference", "titulaires", "compte", "libelle_bancaire")
CHAMPS = ("nom", "famille", "rubrique", "parent_id", *TEXTES, *MONTANTS, *DATES, *TAUX, "jour", "duree_mois", "assurance",
          "details")
_COLONNES = CHAMPS


# ---------------------------------------------------------------------------------------------------- saisie

def _texte(valeur, nom: str, maxi: int = 120) -> str:
    if valeur is None:
        return ""
    if not isinstance(valeur, str):
        raise ValueError(f"« {nom} » est un texte.")
    t = " ".join(valeur.split())
    if len(t) > maxi:
        raise ValueError(f"« {nom} » tient en {maxi} caractères.")
    return t


def _montant(valeur, nom: str):
    if valeur is None:
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
        raise ValueError(f"« {nom} » est un montant positif, en centimes.")
    return valeur


def _date(valeur, nom: str) -> str | None:
    if valeur in (None, ""):
        return None
    try:
        return date.fromisoformat(valeur).isoformat() if isinstance(valeur, str) and len(valeur) == 10 else _non(nom)
    except ValueError:
        return _non(nom)


def _non(nom: str):
    raise ValueError(f"« {nom} » est une date AAAA-MM-JJ.")


def _taux(valeur, nom: str) -> float | None:
    if valeur is None:
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not 0 <= valeur < 1:
        raise ValueError(f"« {nom} » est un taux annuel entre 0 et 1 (1,41 % s'écrit 0.0141).")
    return round(float(valeur), 6)


def _entier(valeur, nom: str, mini: int, maxi: int) -> int | None:
    if valeur is None:
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, int) or not mini <= valeur <= maxi:
        raise ValueError(f"« {nom} » est un nombre entier de {mini} à {maxi}.")
    return valeur


def _details(valeur) -> str:
    """Les autres informations du contrat : une liste de paires [libellé, valeur], en JSON."""
    if valeur in (None, ""):
        return "[]"
    if not isinstance(valeur, list) or len(valeur) > MAX_DETAILS:
        raise ValueError(f"Les détails sont une liste de {MAX_DETAILS} paires « libellé, valeur » au plus.")
    paires = []
    for p in valeur:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError("Chaque détail est une paire « libellé, valeur ».")
        libelle, val = _texte(p[0], "libellé du détail", 80), _texte(str(p[1]) if p[1] is not None else "", "détail", 200)
        if libelle:
            paires.append([libelle, val])
    return json.dumps(paires, ensure_ascii=False)


def rubrique_par_defaut(conn: sqlite3.Connection, famille: str, preteur: str = "") -> str:
    """La rubrique d'un crédit qui n'en dit pas. L'immobilier va à l'immobilier, une carte aux organismes. La banque du
    foyer est le prêteur de ses crédits immobiliers : un crédit de ce prêteur va à la banque. Un crédit renouvelable
    d'un autre prêteur (ou sans prêteur) va aux organismes de crédit ; le reste, à la banque."""
    if famille == "immobilier":
        return "immobilier"
    if famille == "carte":
        return "organisme"
    if preteur and conn.execute("SELECT 1 FROM credits WHERE famille = 'immobilier' AND preteur <> ''"
                                " AND lower(preteur) = lower(?)", (preteur,)).fetchone():
        return "banque"
    return "organisme" if famille == "renouvelable" else "banque"


def _valider(conn: sqlite3.Connection, id: int | None, champs: dict) -> dict:
    inconnus = set(champs) - set(CHAMPS)
    if inconnus:
        raise ValueError(f"Champ inconnu : {', '.join(sorted(inconnus))}.")
    v: dict = {}
    v["nom"] = _texte(champs.get("nom"), "Nom", NOM_MAX)
    if not v["nom"]:
        raise ValueError("Donne un nom au crédit.")
    v["famille"] = champs.get("famille")
    if v["famille"] not in FAMILLES:
        raise ValueError(f"Le type de crédit est l'un de : {', '.join(FAMILLES)}.")
    for c in TEXTES:
        v[c] = _texte(champs.get(c), c)
    v["rubrique"] = champs.get("rubrique") or rubrique_par_defaut(conn, v["famille"], v["preteur"])
    if v["rubrique"] not in RUBRIQUES:
        raise ValueError("La rubrique est immobilier, banque ou organisme.")
    for c in MONTANTS:
        v[c] = _montant(champs.get(c), c)
    v["restant_du"] = v["restant_du"] or 0
    v["mensualite"] = v["mensualite"] or 0
    for c in DATES:
        v[c] = _date(champs.get(c), c)
    for c in TAUX:
        v[c] = _taux(champs.get(c), c)
    v["jour"] = _entier(champs.get("jour"), "jour de prélèvement", 1, 31)
    v["duree_mois"] = _entier(champs.get("duree_mois"), "durée", 1, 600)
    assurance = champs.get("assurance")
    if assurance is not None and not isinstance(assurance, bool):
        raise ValueError("« assurance » est vrai ou faux.")
    v["assurance"] = None if assurance is None else int(assurance)
    v["details"] = _details(champs.get("details"))
    parent = champs.get("parent_id")
    if parent is not None:
        p = conn.execute("SELECT id, famille, rubrique, parent_id FROM credits WHERE id = ?", (parent,)).fetchone()
        if p is None:
            raise ValueError("Le crédit renouvelable de cette utilisation n'existe plus.")
        if p["parent_id"] is not None or p["famille"] not in A_PLAFOND or parent == id:
            raise ValueError("Une utilisation se rattache à un crédit renouvelable ou à une carte de crédit.")
        if id is not None and conn.execute("SELECT 1 FROM credits WHERE parent_id = ?", (id,)).fetchone():
            raise ValueError("Ce crédit a lui-même des utilisations : il ne peut pas en devenir une.")
        v["rubrique"] = p["rubrique"]
    v["parent_id"] = parent
    return v


def enregistrer(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None = None, **champs) -> int:
    """Crée (id None) ou modifie un crédit. Montants en centimes, dates AAAA-MM-JJ, taux annuels en fraction
    (0.0141 pour 1,41 %), `details` une liste de paires [libellé, valeur]."""
    with transaction(conn):
        v = _valider(conn, id, champs)
        if conn.execute("SELECT 1 FROM credits WHERE lower(nom) = lower(?) AND id IS NOT ?", (v["nom"], id)).fetchone():
            raise ValueError(f"Le crédit « {v['nom']} » existe déjà.")
        valeurs = tuple(v[c] for c in _COLONNES)
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM credits").fetchone()[0]
            id = conn.execute(f"INSERT INTO credits ({', '.join(_COLONNES)}, ordre, cree_par)"
                              f" VALUES ({', '.join('?' * len(_COLONNES))}, ?, ?)",
                              (*valeurs, ordre, personne_id)).lastrowid
            actions.noter(conn, personne_id, "crédit", v["nom"])
        else:
            if not conn.execute(f"UPDATE credits SET {', '.join(f'{c} = ?' for c in _COLONNES)}, modifie_par = ?,"
                                f" modifie_le = {MAINTENANT} WHERE id = ?", (*valeurs, personne_id, id)).rowcount:
                raise ValueError("Ce crédit n'existe plus.")
            conn.execute("UPDATE credits SET rubrique = ? WHERE parent_id = ?", (v["rubrique"], id))
            actions.noter(conn, personne_id, "crédit modifié", v["nom"])
    return id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM credits WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            return
        conn.execute("DELETE FROM credits WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "crédit supprimé", ligne["nom"])


def regler_libelle(conn: sqlite3.Connection, personne_id: int | None, id: int, libelle_bancaire: str) -> None:
    """Le mot du prélèvement qui raccorde le crédit au journal (le bouton « Utiliser » d'une suggestion)."""
    mot = _texte(libelle_bancaire, "libellé bancaire")
    with transaction(conn):
        ligne = conn.execute("SELECT nom FROM credits WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            raise ValueError("Ce crédit n'existe plus.")
        conn.execute(f"UPDATE credits SET libelle_bancaire = ?, modifie_par = ?, modifie_le = {MAINTENANT}"
                     " WHERE id = ?", (mot, personne_id, id))
        actions.noter(conn, personne_id, "crédit raccordé au journal", f"{ligne['nom']} : {mot}")


def importer(conn: sqlite3.Connection, personne_id: int | None, donnees) -> dict:
    """Crée ou met à jour les crédits d'un fichier : {"credits": [{…, "utilisations": [{…}]}]}. Un crédit déjà
    là (même référence, sinon même nom) est mis à jour : réimporter le fichier ne crée pas de doublons. Tout ou
    rien : une erreur n'enregistre aucun crédit du fichier."""
    liste = donnees.get("credits") if isinstance(donnees, dict) else donnees
    if not isinstance(liste, list) or not liste:
        raise ValueError("Le fichier ne contient aucun crédit (une liste « credits »).")
    bilan = {"crees": 0, "modifies": 0}

    def un(item: dict, parent_id: int | None, n: str) -> int:
        if not isinstance(item, dict):
            raise ValueError(f"{n} : un crédit est un objet {{…}}.")
        champs = dict(item)
        champs.pop("utilisations", None)
        champs.pop("id", None)
        if parent_id is not None:
            champs["parent_id"] = parent_id
        reference = _texte(champs.get("reference"), "reference")
        existant = None
        if reference:
            existant = conn.execute("SELECT id FROM credits WHERE reference = ? AND parent_id IS ?",
                                    (reference, parent_id)).fetchone()
        if existant is None:
            existant = conn.execute("SELECT id FROM credits WHERE lower(nom) = lower(?)",
                                    (_texte(champs.get("nom"), "nom", NOM_MAX),)).fetchone()
        try:
            id = enregistrer(conn, personne_id, id=existant[0] if existant else None, **champs)
        except ValueError as e:
            raise ValueError(f"{n} ({champs.get('nom') or 'sans nom'}) : {e}") from None
        bilan["modifies" if existant else "crees"] += 1
        return id

    with transaction(conn):
        for i, item in enumerate(liste, start=1):
            id = un(item, None, f"Crédit {i}")
            for j, u in enumerate(item.get("utilisations") or [], start=1):
                un({"famille": item.get("famille"), **u}, id, f"Crédit {i}, utilisation {j}")
    return bilan


# ---------------------------------------------------------------------------------------------------- calcul

def _le_jour(annee: int, mois: int, jour: int) -> date:
    return date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))


def _premiere_echeance(c, depart: date) -> date | None:
    """La première échéance après le restant dû : la prochaine échéance donnée, sinon le jour de prélèvement."""
    if c["prochaine_date"]:
        return date.fromisoformat(c["prochaine_date"])
    if c["jour"]:
        essai = _le_jour(depart.year, depart.month, c["jour"])
        if essai <= depart:
            suivant = plus_mois(date(depart.year, depart.month, 1), 1)
            essai = _le_jour(suivant.year, suivant.month, c["jour"])
        return essai
    return None


def _taux_mensuel(c) -> tuple[float, bool]:
    """Le taux du mois et s'il manque (projection sans intérêts)."""
    annuel = c["taux"] if c["taux"] is not None else c["taeg"]
    return (annuel or 0) / 12, annuel is None


def _annuite(capital: int, r: float, n: int) -> int:
    """La mensualité qui rembourse `capital` en `n` échéances au taux du mois `r` (arrondie au centime au-dessus)."""
    n = max(n, 1)
    if r <= 0:
        return math.ceil(capital / n)
    return math.ceil(capital * r / (1 - (1 + r) ** -n))


def _nombre_echeances(restant: int, r: float, mensualite: int) -> int:
    """Le nombre d'échéances qu'il faut pour rembourser `restant` à ce rythme (borné)."""
    n = 0
    while restant > 0 and n < MAX_ECHEANCES:
        interets = round(restant * r)
        if mensualite <= interets:
            return MAX_ECHEANCES
        restant -= min(mensualite - interets, restant)
        n += 1
    return n


def echeancier(c, aujourdhui: date, anticipes=()) -> dict:
    """L'échéancier d'un crédit seul, depuis son restant dû : les échéances (date, paiement, capital, intérêts,
    restant après ; `anticipe` vrai pour un remboursement anticipé), le restant estimé aujourd'hui et ce qu'il reste à
    payer à partir d'aujourd'hui. Les remboursements anticipés datés après « restant dû au » s'appliquent à leur date,
    avant l'échéance qui la suit : ils raccourcissent le crédit, baissent la mensualité pour garder le même nombre
    d'échéances, ou soldent le crédit (le montant annoncé par l'organisme fait foi), tout de suite ou après un dernier
    prélèvement de la mensualité entière."""
    depart = date.fromisoformat(c["restant_au"]) if c["restant_au"] else aujourdhui
    r, sans_taux = _taux_mensuel(c)
    restant = c["restant_du"]
    mensualite = c["mensualite"]
    lignes, bloque = [], False
    premiere = _premiere_echeance(c, depart) if mensualite > 0 else None
    a_faire = sorted((a for a in anticipes if a["date"] > depart.isoformat()), key=lambda a: (a["date"], a["id"]))
    prevues = None                   # le nombre d'échéances du plan sans anticipé (pour garder la même fin)
    derniere = False                 # soldé après un dernier prélèvement : il n'y a plus d'intérêts à calculer

    def anticiper(a, k: int) -> None:
        nonlocal restant, mensualite, prevues, derniere
        if a["effet"] in SOLDENT and restant > 0:
            derniere = a["effet"] == "solde_apres" and premiere is not None
            apres = mensualite if derniere else 0
            capital = max(restant - apres, 0)
            restant = apres
            lignes.append({"date": a["date"], "paiement": a["montant"], "capital": capital,
                           "interets": max(a["montant"] - capital, 0), "restant": restant, "anticipe": True,
                           "mensualite": mensualite})
            return
        montant = min(a["montant"], restant)
        if montant <= 0:
            return
        restant -= montant
        lignes.append({"date": a["date"], "paiement": montant, "capital": montant, "interets": 0,
                       "restant": restant, "anticipe": True, "mensualite": mensualite})
        if a["effet"] == "mensualite" and restant > 0 and premiere is not None:
            if prevues is None:
                prevues = _nombre_echeances(c["restant_du"], r, c["mensualite"])
            mensualite = _annuite(restant, r, prevues - k)

    k = 0
    while premiere is not None and restant > 0 and k < MAX_ECHEANCES:
        d = plus_mois(premiere, k)
        while a_faire and a_faire[0]["date"] < d.isoformat():
            anticiper(a_faire.pop(0), k)
        if restant <= 0:
            break
        interets = 0 if derniere else round(restant * r)
        if mensualite <= interets:
            bloque = True
            break
        capital = min(mensualite - interets, restant)
        restant -= capital
        lignes.append({"date": d.isoformat(), "paiement": capital + interets, "capital": capital,
                       "interets": interets, "restant": restant, "anticipe": False, "mensualite": mensualite})
        k += 1
    if premiere is None:             # pas d'échéance (crédit renouvelable sans mensualité) : les anticipés seuls
        for a in a_faire:
            anticiper(a, 0)
    jour = aujourdhui.isoformat()
    passees = [l for l in lignes if l["date"] <= jour]
    a_venir = lignes[len(passees):]
    estime = passees[-1]["restant"] if passees else c["restant_du"]
    prochaine = next((l for l in a_venir if not l["anticipe"]), None)
    return {"lignes": a_venir, "restant_estime": estime, "solde_le": passees[-1]["date"] if passees and not estime else None,
            "sans_taux": sans_taux and c["mensualite"] > 0,
            "bloque": bloque, "mois_restants": sum(1 for l in a_venir if not l["anticipe"]),
            "fin_estimee": a_venir[-1]["date"][:7] if a_venir and not bloque else None,
            "interets_restants": sum(l["interets"] for l in a_venir),
            "cout_restant": sum(l["paiement"] for l in a_venir),
            # la mensualité en vigueur (après un anticipé qui l'a baissée) ; sans échéance calculable, celle du contrat
            "mensualite_actuelle": prochaine["mensualite"] if prochaine else (c["mensualite"] if estime > 0 else 0),
            # les échéances du mois déjà passées : la mensualité du mois en cours, pour le graphique des mensualités
            "deja_ce_mois": [l for l in passees if not l["anticipe"] and l["date"][:7] == jour[:7]]}


def _restant_au_mois(e: dict, mois: str) -> int:
    """Le restant d'un échéancier à la fin du mois « AAAA-MM » (après l'échéance du mois)."""
    restant = e["restant_estime"]
    for l in e["lignes"]:
        if l["date"][:7] > mois:
            break
        restant = l["restant"]
    return restant


def _mois_entre(debut: str, fin: str) -> list[str]:
    a, b = int(debut[:4]) * 12 + int(debut[5:7]) - 1, int(fin[:4]) * 12 + int(fin[5:7]) - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(a, b + 1)]


def _cumul(echeanciers: list[dict], aujourdhui: date) -> dict:
    """Un échéancier fait de plusieurs (un crédit renouvelable et ses utilisations) : restant, mensualité,
    intérêts et fin additionnés, projection mois par mois."""
    courant = f"{aujourdhui:%Y-%m}"
    fins = [l["date"][:7] for e in echeanciers for l in e["lignes"]]
    lignes = []
    if fins:
        for m in _mois_entre(courant, max(fins)):
            restant = sum(_restant_au_mois(e, m) for e in echeanciers)
            for anticipe in (True, False):        # dans le mois, les anticipés, puis les échéances
                du_mois = [l for e in echeanciers for l in e["lignes"] if l["date"][:7] == m and l["anticipe"] == anticipe]
                if du_mois:
                    lignes.append({"date": min(l["date"] for l in du_mois),
                                   "paiement": sum(l["paiement"] for l in du_mois),
                                   "capital": sum(l["capital"] for l in du_mois),
                                   "interets": sum(l["interets"] for l in du_mois), "restant": restant,
                                   "anticipe": anticipe, "mensualite": sum(l["mensualite"] for l in du_mois)})
    restant = sum(e["restant_estime"] for e in echeanciers)
    soldes = [e["solde_le"] for e in echeanciers if e["solde_le"]]
    return {"lignes": lignes, "restant_estime": restant, "solde_le": max(soldes) if soldes and not restant else None,
            "sans_taux": any(e["sans_taux"] for e in echeanciers), "bloque": any(e["bloque"] for e in echeanciers),
            "mois_restants": sum(1 for l in lignes if not l["anticipe"]), "fin_estimee": max(fins) if fins else None,
            "interets_restants": sum(e["interets_restants"] for e in echeanciers),
            "cout_restant": sum(e["cout_restant"] for e in echeanciers),
            "mensualite_actuelle": sum(e["mensualite_actuelle"] for e in echeanciers),
            "deja_ce_mois": [l for e in echeanciers for l in e["deja_ce_mois"]]}


def _dernier_prelevement(e: dict) -> dict | None:
    """L'unique échéance qui reste avant que le crédit soit soldé (date, montant), ou None."""
    echeances = [l for l in e["lignes"] if not l["anticipe"]]
    return ({"date": echeances[0]["date"], "montant": echeances[0]["paiement"]}
            if len(echeances) == 1 and not e["bloque"] else None)


def _mensualites_au_mois(d: dict, e: dict, mois: list[str]) -> list[int]:
    """Ce que les échéances (hors anticipés) demandent chaque mois, celles du mois en cours déjà passées comprises.
    Le mois en cours (le premier) coûte sa mensualité à un crédit en cours même quand son échéance tombe avant le
    restant dû donné par la banque, sauf s'il commence ce mois-ci."""
    par_mois: dict[str, int] = {}
    for l in [*e["deja_ce_mois"], *e["lignes"]]:
        if not l["anticipe"]:
            par_mois[l["date"][:7]] = par_mois.get(l["date"][:7], 0) + l["paiement"]
    valeurs = [par_mois.get(m, 0) for m in mois]
    if valeurs and not valeurs[0] and e["restant_estime"] > 0 and not (d.get("debut") or "")[:7] >= mois[0]:
        valeurs[0] = e["mensualite_actuelle"]
    return valeurs


def _projection(e: dict, aujourdhui: date) -> list[dict]:
    """Les points du graphique : le restant estimé ce mois-ci, puis après chaque échéance à venir."""
    points = [{"mois": f"{aujourdhui:%Y-%m}", "restant": e["restant_estime"], "capital": 0, "interets": 0}]
    for l in e["lignes"]:
        if l["date"][:7] != points[-1]["mois"]:
            points.append({"mois": l["date"][:7], "restant": l["restant"], "capital": 0, "interets": 0})
        points[-1]["restant"] = l["restant"]
        if not l["anticipe"]:            # l'échéance du mois ; un anticipé ne fait que baisser le restant
            points[-1]["capital"] += l["capital"]
            points[-1]["interets"] += l["interets"]
    return points


# ---------------------------------------------------------------------------------------------------- journal

def _mot_cle(libelle: str, reference: str) -> str:
    """Le mot à proposer pour raccorder un prélèvement : la référence du prêt si le libellé la porte, sinon ses
    premiers mots sans chiffres."""
    haut = libelle.upper()
    if reference and reference.upper() in haut:
        return reference.upper()
    mots = [m for m in re.findall(r"[^\s]+", haut) if not re.search(r"\d", m) and len(m) > 1]
    return " ".join(mots[:3])


def _fin_du_journal(conn: sqlite3.Connection) -> str | None:
    return conn.execute("SELECT max(date) FROM operations").fetchone()[0]


def _ecart(montant: int, attendus: set[int]) -> float:
    return min((abs(montant - m) for m in attendus), default=float("inf"))


def _paiements(conn: sqlite3.Connection, mot: str, aujourdhui: date, attendus: set[int],
               rivaux: list[tuple[int, set[int]]], id: int, exclus: frozenset[int] = frozenset()) -> list[dict]:
    """Les prélèvements du journal qui portent le mot, sur 400 jours. Si d'autres crédits ont le même mot (`rivaux` :
    leur id et leurs montants attendus), un prélèvement ne va qu'au crédit dont le montant attendu est le plus proche
    (à égalité, au premier créé)."""
    if not mot:
        return []
    depuis = (aujourdhui - timedelta(days=400)).isoformat()
    lignes = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, montant, compte FROM releve WHERE type = 'Dépense' AND date >= ?"
        " AND instr(upper(libelle), ?) > 0 ORDER BY date DESC, id DESC", (depuis, mot)) if r["id"] not in exclus]
    if not rivaux:
        return lignes

    def a_moi(p) -> bool:
        mien = _ecart(p["montant"], attendus)
        for autre_id, autres in rivaux:
            leur = _ecart(p["montant"], autres)
            if leur < mien or (leur == mien and autre_id < id):
                return False
        return True
    return [p for p in lignes if a_moi(p)]


def _journal(conn: sqlite3.Connection, c, aujourdhui: date, restant: int, paiements: list[dict], *,
             raccorde: bool, mensualite: int) -> dict:
    annee = str(aujourdhui.year)
    du_mois = [p for p in paiements if p["date"][:7] == f"{aujourdhui:%Y-%m}"]
    attendu_le = None
    jour = c["jour"] or (int(c["prochaine_date"][8:10]) if c["prochaine_date"] else None)
    if jour:
        attendu_le = _le_jour(aujourdhui.year, aujourdhui.month, jour)
    if restant == 0:                 # une réserve sans mensualité n'est pas soldée : elle ne sert pas
        statut = "soldé" if mensualite or c["famille"] not in A_PLAFOND else None
    elif mensualite == 0:
        statut = None
    elif not raccorde:
        statut = "à raccorder"
    elif du_mois:
        statut = "prélevé"
    elif attendu_le and aujourdhui <= attendu_le + timedelta(days=3):
        statut = "attendu"
    elif attendu_le and (_fin_du_journal(conn) or "") < attendu_le.isoformat():
        statut = "à importer"        # le relevé qui la porterait n'est pas encore importé
    elif attendu_le:
        statut = "pas vu"
    else:
        statut = None
    suggestions = []
    recents = [p for p in paiements if p["date"] >= (aujourdhui - timedelta(days=100)).isoformat()]
    montants = {m for m in (mensualite, c["prochain_montant"]) if m}
    if montants and not recents:
        vus = set()
        for r in conn.execute(
                f"SELECT date, libelle, montant FROM releve WHERE type = 'Dépense' AND date >= ?"
                f" AND montant IN ({', '.join('?' * len(montants))}) ORDER BY date DESC",
                ((aujourdhui - timedelta(days=100)).isoformat(), *sorted(montants))):
            mot_propose = _mot_cle(r["libelle"], c["reference"])
            if mot_propose and mot_propose not in vus:
                vus.add(mot_propose)
                suggestions.append({"date": r["date"], "libelle": r["libelle"], "montant": r["montant"],
                                    "mot": mot_propose})
            if len(suggestions) == 3:
                break
    return {"paiements": paiements[:6], "nombre": len(paiements),
            "total_annee": sum(p["montant"] for p in paiements if p["date"][:4] == annee),
            "echeances_annee": sum(1 for p in paiements if p["date"][:4] == annee),
            "dernier": paiements[0]["date"] if paiements else None,
            "premier": paiements[-1]["date"] if paiements else None,
            "statut": statut, "attendu_le": attendu_le.isoformat() if attendu_le else None,
            "suggestions": suggestions}


# ---------------------------------------------------------------------------------------------------- page

def _sortie(c, e: dict, journal: dict, aujourdhui: date) -> dict:
    d = {k: c[k] for k in ("id", "nom", "famille", "rubrique", "parent_id", *TEXTES, *MONTANTS, *DATES, *TAUX, "jour",
                           "duree_mois")}
    d["assurance"] = None if c["assurance"] is None else bool(c["assurance"])
    d["details"] = json.loads(c["details"] or "[]")
    estime = e["restant_estime"]
    d["calcul"] = {
        "restant_estime": estime, "mois_restants": e["mois_restants"], "fin_estimee": e["fin_estimee"],
        "interets_restants": e["interets_restants"], "cout_restant": e["cout_restant"],
        "sans_taux": e["sans_taux"], "bloque": e["bloque"], "solde_le": e["solde_le"],
        "dernier_prelevement": _dernier_prelevement(e),
        "rembourse": max(c["capital_emprunte"] - estime, 0) if c["capital_emprunte"] else None,
        "progression": round(1 - estime / c["capital_emprunte"], 4) if c["capital_emprunte"] else None,
        "base_remboursement": c["capital_emprunte"], "depuis": None,
        "disponible": max(c["plafond"] - estime, 0) if c["plafond"] is not None else None,
        "projection": _projection(e, aujourdhui),
    }
    if c["plafond"]:
        part = round(d["calcul"]["disponible"] / c["plafond"], 4)
        d["calcul"].update(part_disponible=part, alerte_disponible=part < SEUIL_DISPONIBLE)
    else:
        d["calcul"].update(part_disponible=None, alerte_disponible=False)
    d["calcul"]["interets_payes"] = _interets_payes(c, estime, aujourdhui)
    d["journal"] = journal
    return d


SEUIL_DISPONIBLE = 0.2              # une réserve dont il reste moins de 20 % du plafond est signalée
SEUIL_ENDETTEMENT = 0.35             # le repère du taux d'endettement


def _interets_payes(c, estime: int, aujourdhui: date) -> int | None:
    """Les intérêts déjà payés, estimés : les échéances versées depuis la souscription (une par mois, la première un
    mois après) et les remboursements anticipés, moins le capital remboursé. None sans capital, date ou mensualité."""
    if not (c["capital_emprunte"] and c["debut"] and c["mensualite"]) or c["famille"] in A_PLAFOND:
        return None
    debut = date.fromisoformat(c["debut"])
    versees = 0
    while plus_mois(debut, versees + 1) <= aujourdhui and versees < (c["duree_mois"] or MAX_ECHEANCES):
        versees += 1
    return max(versees * c["mensualite"] - max(c["capital_emprunte"] - estime, 0), 0)


def _revenus_mensuels(conn: sqlite3.Connection, aujourdhui: date) -> tuple[int, str]:
    """Les revenus d'un mois moyen : les revenus récurrents des douze mois qui viennent ; à défaut, les revenus du
    journal sur les douze derniers mois complets."""
    from .echeancier import du_au_mois   # l'échéancier lit les crédits (charges liées) : import tardif
    total = 0
    for k in range(12):
        m = plus_mois(date(aujourdhui.year, aujourdhui.month, 1), k)
        total += sum(e.montant for e in du_au_mois(conn, m.year, m.month, quoi="revenus", pour="projection"))
    if total:
        return round(total / 12), "revenus"
    fin = date(aujourdhui.year, aujourdhui.month, 1)
    debut = plus_mois(fin, -12)
    journal = conn.execute("SELECT coalesce(sum(montant), 0) FROM operations WHERE type = 'Revenu' AND date >= ?"
                           " AND date < ?", (debut.isoformat(), fin.isoformat())).fetchone()[0]
    return round(journal / 12), "journal"


def endettement(conn: sqlite3.Connection, mensualites: int, aujourdhui: date) -> dict:
    revenus, source = _revenus_mensuels(conn, aujourdhui)
    return {"mensualites": mensualites, "revenus": revenus, "source": source, "seuil": SEUIL_ENDETTEMENT,
            "taux": round(mensualites / revenus, 4) if revenus else None}


def _liberations(effectifs: list[tuple[dict, dict, int]]) -> list[dict]:
    """Les fins de crédit à venir et la mensualité qu'elles libèrent, mois par mois, avec le cumul. Un crédit
    renouvelable payé par ses achats en plusieurs fois libère chaque achat à sa propre fin."""
    par_mois: dict[str, list[dict]] = {}
    for d, e, actuelle in effectifs:
        morceaux = ([(u, u["calcul"]["fin_estimee"], u["calcul"].get("mensualite_effective") or u["mensualite"])
                     for u in d["utilisations"] if u["calcul"]["restant_estime"] > 0]
                    if d["calcul"]["par_utilisations"] else
                    [(d, e["fin_estimee"], actuelle)] if e["restant_estime"] > 0 else [])
        for x, fin, mensualite in morceaux:
            if fin and mensualite:
                par_mois.setdefault(fin, []).append({"id": x["id"], "nom": x["nom"], "mensualite": mensualite})
    cumul, sortie = 0, []
    for mois in sorted(par_mois):
        montant = sum(x["mensualite"] for x in par_mois[mois])
        cumul += montant
        sortie.append({"mois": mois, "credits": par_mois[mois], "montant": montant, "cumul": cumul})
    return sortie


def _totaux(effectifs: list[tuple[dict, dict, int]]) -> dict:
    fins = [e["fin_estimee"] for _, e, _ in effectifs if e["fin_estimee"]]
    return {"restant": sum(e["restant_estime"] for _, e, _ in effectifs),
            "mensualites": sum(m for _, e, m in effectifs if e["restant_estime"] > 0),
            "interets_restants": sum(e["interets_restants"] for _, e, _ in effectifs),
            "capital_emprunte": sum(d["capital_emprunte"] or 0 for d, _, _ in effectifs),
            "fin": max(fins) if fins else None, "nombre": len(effectifs),
            "en_cours": sum(1 for _, e, _ in effectifs if e["restant_estime"] > 0),
            "plafonds": sum(d["plafond"] or 0 for d, _, _ in effectifs),
            "disponible": sum(d["calcul"]["disponible"] or 0 for d, _, _ in effectifs)}


def _raccords(lignes, enfants: dict, cumule: dict) -> dict[int, tuple[str, set[int]]]:
    """Les crédits qui se retrouvent eux-mêmes dans le journal : leur mot et les montants qu'on attend d'eux. Un crédit
    renouvelable payé par ses achats en plusieurs fois se retrouve par eux (sauf s'ils n'ont pas de libellé)."""
    raccords = {}
    for c in lignes:
        mot = (c["libelle_bancaire"] or "").strip().upper()
        if not mot:
            continue
        fils = enfants.get(c["id"], [])
        if cumule.get(c["id"]):
            if any((u["libelle_bancaire"] or "").strip() for u in fils):
                continue
            attendus = {u["mensualite"] for u in fils if u["mensualite"]} | {sum(u["mensualite"] for u in fils)}
        else:
            attendus = {c["mensualite"]}
        raccords[c["id"]] = (mot, {m for m in (*attendus, c["prochain_montant"]) if m})
    return raccords


def _familles(conn: sqlite3.Connection) -> tuple[list, dict[int, list], dict[int, bool]]:
    """Les crédits, les achats en plusieurs fois de chacun, et ceux qui ne se paient que par ces achats."""
    lignes = conn.execute("SELECT * FROM credits ORDER BY ordre, id").fetchall()
    enfants: dict[int, list] = {}
    for c in lignes:
        if c["parent_id"] is not None:
            enfants.setdefault(c["parent_id"], []).append(c)
    cumule = {c["id"]: bool(enfants.get(c["id"])) and c["mensualite"] == 0 for c in lignes if c["parent_id"] is None}
    return lignes, enfants, cumule


def _les_paiements(conn: sqlite3.Connection, aujourdhui: date):
    """Les crédits, leurs achats en plusieurs fois, et les prélèvements que chacun retrouve dans le journal."""
    lignes, enfants, cumule = _familles(conn)
    raccords = _raccords(lignes, enfants, cumule)
    # les opérations des remboursements anticipés retrouvés ne sont pas des échéances
    exclus = frozenset(r[0] for r in conn.execute("SELECT operation_id FROM credits_anticipes"
                                                  " WHERE operation_id IS NOT NULL"))
    paiements: dict[int, list[dict]] = {}
    for id, (mot, attendus) in raccords.items():
        rivaux = [(i, a) for i, (m, a) in raccords.items() if i != id and (m in mot or mot in m)]
        paiements[id] = _paiements(conn, mot, aujourdhui, attendus, rivaux, id, exclus)
    return lignes, enfants, cumule, raccords, paiements


def _liens(conn: sqlite3.Connection, lignes, raccords: dict, paiements: dict, aujourdhui: date) -> dict[int, int]:
    """Charge → crédit qu'elle paie. Les candidats : d'abord les crédits qui retrouvent dans le journal des prélèvements
    de la charge ; sinon ceux dont le libellé bancaire contient celui de la charge (ou l'inverse), ou dont la référence
    est dans le libellé de la charge. Parmi eux, la mensualité la plus proche du montant de la charge (deux crédits du
    même organisme), puis le plus de prélèvements en commun."""
    par_id = {c["id"]: c for c in lignes}
    attendus = {id: a for id, (_, a) in raccords.items()}
    depuis = (aujourdhui - timedelta(days=400)).isoformat()
    liens = {}
    for ch in conn.execute("SELECT id, libelle, libelle_bancaire, montant FROM charges"):
        mot = (ch["libelle_bancaire"] or "").strip().upper()
        ecart = lambda id: _ecart(ch["montant"] or 0, attendus.get(id) or {par_id[id]["mensualite"]})
        candidats: dict[int, int] = {}
        if mot:
            siens = {r[0] for r in conn.execute("SELECT id FROM releve WHERE type = 'Dépense' AND date >= ?"
                                                 " AND instr(upper(libelle), ?) > 0", (depuis, mot))}
            for id, ps in paiements.items():
                commun = len(siens & {p["id"] for p in ps})
                if commun:
                    candidats[id] = commun
        if not candidats:
            texte = f"{ch['libelle_bancaire']} {ch['libelle']}".upper()
            for c in lignes:
                leur = (c["libelle_bancaire"] or "").strip().upper()
                ref = (c["reference"] or "").strip().upper()
                if (mot and leur and (leur in mot or mot in leur)) or (len(ref) >= 4 and ref in texte):
                    candidats[c["id"]] = 1
        if candidats:
            liens[ch["id"]] = min(candidats, key=lambda id: (ecart(id), -candidats[id], id))
    return liens


# La dernière réponse de `charges_liees`, pour la connexion qui l'a demandée et tant qu'elle n'a rien écrit : la
# prévision la redemande pour chacun de ses douze mois. La connexion est gardée (et non son id, qu'une autre
# connexion pourrait reprendre une fois celle-ci fermée).
_DERNIERES: list = [None, None, None]


def charges_liees(conn: sqlite3.Connection, aujourdhui: date) -> dict[int, dict]:
    """Pour la page Charges : charge → le crédit qu'elle paie (id, nom, rubrique ; `credit_id` est celui de la fiche à
    ouvrir : le crédit renouvelable pour un achat en plusieurs fois), ses échéances restantes, la date de la dernière
    (None : pas d'échéance prévue, crédit renouvelable sans mensualité) et s'il est terminé (soldé)."""
    cle = (conn.total_changes, aujourdhui)
    if _DERNIERES[0] is conn and _DERNIERES[1] == cle:
        return _DERNIERES[2]
    sortie = _charges_liees(conn, aujourdhui)
    _DERNIERES[:] = [conn, cle, sortie]
    return sortie


def _charges_liees(conn: sqlite3.Connection, aujourdhui: date) -> dict[int, dict]:
    if not conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone():
        return {}
    lignes, enfants, cumule, raccords, paiements = _les_paiements(conn, aujourdhui)
    anticipes = _anticipes_repartis(conn, enfants, cumule)
    par_id = {c["id"]: c for c in lignes}
    sortie = {}
    for charge, id in _liens(conn, lignes, raccords, paiements, aujourdhui).items():
        c = par_id[id]
        fiche = par_id[c["parent_id"]] if c["parent_id"] is not None else c
        e = (_cumul([echeancier(u, aujourdhui, anticipes.get(u["id"], [])) for u in enfants[c["id"]]], aujourdhui)
             if cumule.get(c["id"]) else echeancier(c, aujourdhui, anticipes.get(c["id"], [])))
        mensualite = c["mensualite"] or cumule.get(c["id"])
        prevues = bool(e["lignes"]) and not e["bloque"]
        sortie[charge] = {"id": c["id"], "nom": c["nom"], "mensualite": e["mensualite_actuelle"], "credit_id": fiche["id"], "rubrique": fiche["rubrique"],
                          "echeances": e["mois_restants"] if prevues else None,
                          "derniere": e["lignes"][-1]["date"] if prevues else None,
                          # soldé : plus rien à rembourser. Une réserve remboursée reste ouverte (le crédit ne part
                          # pas), mais sa charge peut partir ; « J'utilise ma réserve » la fait revenir.
                          "termine": bool(mensualite) and e["restant_estime"] == 0}
    return sortie


_DERNIERS_SANS: tuple | None = None        # même principe que _DERNIERES, pour `sans_charge`


def sans_charge(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    """Les crédits en cours qu'aucune charge ne paie : {id, nom, mensualite, jour (None : inconnu), du, au (premier et
    dernier mois, AAAA-MM), paiements (jour et compte des prélèvements vus au journal, du plus récent au plus ancien)}.
    Le taux de charges, la projection et la prévision les comptent par leur mensualité."""
    global _DERNIERS_SANS
    cle, garde = (conn.total_changes, aujourdhui), _DERNIERS_SANS
    if garde and garde[0] is conn and garde[1] == cle:
        return garde[2]
    sortie = _sans_charge(conn, aujourdhui)
    _DERNIERS_SANS = (conn, cle, sortie)
    return sortie


def _sans_charge(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    lignes, enfants, cumule, raccords, paiements = _les_paiements(conn, aujourdhui)
    payes = set(_liens(conn, lignes, raccords, paiements, aujourdhui).values())
    anticipes = _anticipes_repartis(conn, enfants, cumule)
    sortie = []
    for c in lignes:
        fils = enfants.get(c["id"], [])
        if c["parent_id"] is not None or c["id"] in payes or any(u["id"] in payes for u in fils):
            continue
        e = (_cumul([echeancier(u, aujourdhui, anticipes.get(u["id"], [])) for u in fils], aujourdhui)
             if cumule[c["id"]] else echeancier(c, aujourdhui, anticipes.get(c["id"], [])))
        if e["restant_estime"] <= 0 or not e["mensualite_actuelle"]:
            continue
        jours = [x["jour"] or (int(x["prochaine_date"][8:10]) if x["prochaine_date"] else None) for x in (c, *fils)]
        siens = sorted((p for x in (c, *fils) for p in paiements.get(x["id"], [])), key=lambda p: (p["date"], p["id"]),
                       reverse=True)
        sortie.append({"id": c["id"], "nom": c["nom"], "mensualite": e["mensualite_actuelle"],
                       "jour": next((j for j in jours if j), None), "du": (c["debut"] or "")[:7],
                       "au": e["fin_estimee"] or "9999-12",
                       "paiements": [{"date": p["date"], "compte": p["compte"]} for p in siens]})
    return sortie


def _charges_par_credit(conn, lignes, raccords, paiements, aujourdhui: date) -> dict[int, list[dict]]:
    noms = {r[0]: r[1] for r in conn.execute("SELECT id, libelle FROM charges")}
    sortie: dict[int, list[dict]] = {}
    for charge, id in _liens(conn, lignes, raccords, paiements, aujourdhui).items():
        sortie.setdefault(id, []).append({"id": charge, "libelle": noms[charge]})
    return sortie


def calculer(conn: sqlite3.Connection, aujourdhui: date) -> dict:
    """Les crédits, chacun avec son calcul et son raccord au journal ; les totaux de tous et de chaque rubrique, la
    répartition par type et la projection de tous les crédits ensemble, mois par mois."""
    rapprocher_anticipes(conn)
    lignes, enfants, cumule, raccords, paiements = _les_paiements(conn, aujourdhui)
    charges = _charges_par_credit(conn, lignes, raccords, paiements, aujourdhui)
    notes = les_anticipes(conn)                                  # tels que saisis, pour les montrer
    anticipes = _anticipes_repartis(conn, enfants, cumule)       # tels que comptés
    tirages = les_tirages(conn)
    fin_journal = _fin_du_journal(conn)

    sorties, effectifs = [], []
    for c in lignes:
        if c["parent_id"] is not None:
            continue
        fils = enfants.get(c["id"], [])
        utilisations, ech_enfants = [], []
        for u in fils:
            eu = echeancier(u, aujourdhui, anticipes.get(u["id"], []))
            ech_enfants.append(eu)
            utilisations.append(_sortie(u, eu, _journal(conn, u, aujourdhui, eu["restant_estime"],
                                                         paiements.get(u["id"], []), raccorde=u["id"] in raccords,
                                                         mensualite=u["mensualite"]), aujourdhui))
            utilisations[-1]["charges"] = charges.get(u["id"], [])
            utilisations[-1]["anticipes"] = _anticipes_sortie(
                conn, notes.get(u["id"], []), fin_journal, _solde_a_confirmer([u], notes.get(u["id"]), anticipes, aujourdhui))
        par_utilisations = cumule[c["id"]]
        e = (_cumul(ech_enfants, aujourdhui) if par_utilisations
             else echeancier(c, aujourdhui, anticipes.get(c["id"], [])))
        mensualite = sum(u["mensualite"] for u in fils) if par_utilisations else c["mensualite"]
        if c["id"] in raccords or not par_utilisations:
            siens, raccorde = paiements.get(c["id"], []), c["id"] in raccords
        else:                        # les prélèvements de ses achats en plusieurs fois
            siens = sorted((p for u in fils for p in paiements.get(u["id"], [])),
                           key=lambda p: (p["date"], p["id"]), reverse=True)
            raccorde = any(u["id"] in raccords for u in fils)
        d = _sortie(c, e, _journal(conn, c, aujourdhui, e["restant_estime"], siens, raccorde=raccorde,
                                   mensualite=mensualite), aujourdhui)
        actuelle = e["mensualite_actuelle"] if e["restant_estime"] > 0 else mensualite
        d["calcul"]["mensualite_effective"] = actuelle
        d["calcul"]["par_utilisations"] = par_utilisations
        d["utilisations"] = utilisations
        d["charges"] = charges.get(c["id"], [])
        d["anticipes"] = _anticipes_sortie(
            conn, notes.get(c["id"], []), fin_journal,
            _solde_a_confirmer(fils if par_utilisations else [c], notes.get(c["id"]), anticipes, aujourdhui))
        siens_tirages = tirages.get(c["id"], [])
        d["tirages"] = [{**t, "dernier": t is siens_tirages[-1] and t["date"] == c["restant_au"]} for t in siens_tirages]
        if c["famille"] in A_PLAFOND:
            base, depuis = _base_reserve(c, fils, siens_tirages, par_utilisations)
            estime = e["restant_estime"]
            d["calcul"].update(base_remboursement=base, depuis=depuis,
                               rembourse=max(base - estime, 0) if base else None,
                               progression=round(max(0.0, 1 - estime / base), 4) if base else None)
        sorties.append(d)
        effectifs.append((d, e, actuelle))

    courant = f"{aujourdhui:%Y-%m}"
    fins = [e["fin_estimee"] for _, e, _ in effectifs if e["fin_estimee"]]
    mois = _mois_entre(courant, max(fins)) if fins else [courant]
    actifs = [(d, e) for d, e, _ in effectifs if e["restant_estime"] > 0]
    projection = {"mois": mois, "series": [{"id": d["id"], "nom": d["nom"], "famille": d["famille"],
                                            "rubrique": d["rubrique"],
                                            "valeurs": [_restant_au_mois(e, m) for m in mois],
                                            "mensualites": _mensualites_au_mois(d, e, mois)} for d, e in actifs]}
    rubriques = []
    for r in RUBRIQUES:
        siens = [x for x in effectifs if x[0]["rubrique"] == r]
        rubriques.append({"rubrique": r, "preteurs": sorted({d["preteur"] for d, _, _ in siens if d["preteur"]}),
                          "totaux": _totaux(siens)})
    repartition = []
    for f in FAMILLES:
        siens = [x for x in effectifs if x[0]["famille"] == f and x[1]["restant_estime"] > 0]
        if siens:
            repartition.append({"famille": f, "nombre": len(siens),
                                "restant": sum(e["restant_estime"] for _, e, _ in siens),
                                "mensualites": sum(m for _, _, m in siens)})
    totaux = _totaux(effectifs)
    return {"credits": sorties, "rubriques": rubriques, "repartition": repartition, "totaux": totaux,
            "projection": projection, "liberations": _liberations(effectifs),
            "endettement": endettement(conn, totaux["mensualites"], aujourdhui),
            "parents": [{"id": d["id"], "nom": d["nom"], "rubrique": d["rubrique"]} for d in sorties
                        if d["famille"] in A_PLAFOND],
            "comptes": [r[0] for r in conn.execute("SELECT nom FROM comptes ORDER BY ordre, id")]}


SUIVI_SOLDE = 183                    # jours : un crédit soldé reste montré six mois


def a_suivre(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    """Pour la page Charges, les crédits qu'on n'y verrait pas ou qui s'arrêtent : soldé depuis moins de six mois, plus
    qu'un prélèvement (« dernier »), ou en cours sans charge qui le paie. Chacun avec ses charges, en pause ou non."""
    en_pause = {r[0]: bool(r[1]) for r in conn.execute("SELECT id, suspendue_le IS NOT NULL FROM charges")}
    limite = (aujourdhui - timedelta(days=SUIVI_SOLDE)).isoformat()
    sortie = []
    for d in calculer(conn, aujourdhui)["credits"]:
        k = d["calcul"]
        charges = [{**ch, "en_pause": en_pause[ch["id"]]} for x in (d, *d["utilisations"]) for ch in x["charges"]]
        if k["restant_estime"] > 0:
            etat = "dernier" if k["dernier_prelevement"] else "en cours"
            if not k["mensualite_effective"] or (etat == "en cours" and charges):
                continue
        elif k["solde_le"] and k["solde_le"] >= limite:
            etat = "soldé"
        else:
            continue
        sortie.append({"id": d["id"], "nom": d["nom"], "rubrique": d["rubrique"], "etat": etat,
                       "mensualite": k["mensualite_effective"], "dernier": k["dernier_prelevement"],
                       "solde_le": k["solde_le"], "charges": charges})
    return sortie


# ---------------------------------------------------------------------------------------------------- anticipés

EFFETS = ("duree", "mensualite")
SOLDENT = ("solde", "solde_apres")   # le crédit s'arrête : tout de suite, ou après un dernier prélèvement déjà prévu
CONFIRMER = 45                       # jours : après, le dernier prélèvement est passé, la question ne se pose plus
ANTICIPE_AVANT = 10                  # jours : l'opération peut précéder un peu la date saisie
ANTICIPE_APRES = 60                  # jours : au-delà, « pas retrouvé »
INDEMNITES = 0.07                    # l'opération peut dépasser le montant (indemnités de remboursement anticipé)


def les_anticipes(conn: sqlite3.Connection) -> dict[int, list[dict]]:
    """Crédit → ses remboursements anticipés (date, montant, effet, surveiller, operation_id), dans l'ordre des dates."""
    sortie: dict[int, list[dict]] = {}
    for r in conn.execute("SELECT * FROM credits_anticipes ORDER BY date, id"):
        sortie.setdefault(r["credit_id"], []).append(dict(r))
    return sortie


def _anticipes_repartis(conn: sqlite3.Connection, enfants: dict, cumule: dict) -> dict[int, list[dict]]:
    """Comme `les_anticipes`, mais ceux notés sur une réserve payée par ses achats en plusieurs fois vont à ces achats :
    au premier jusqu'à ce qu'il soit remboursé, puis au suivant. Un achat dont le restant dû est plus récent que
    l'anticipé l'a déjà compté."""
    sortie = les_anticipes(conn)
    for reserve, par_achats in cumule.items():
        if not par_achats:
            continue
        for a in sortie.pop(reserve, []):
            veille = date.fromisoformat(a["date"]) - timedelta(days=1)
            dus = [(u, echeancier(u, veille, sortie.get(u["id"], []))["restant_estime"]) for u in enfants[reserve]
                   if not u["restant_au"] or u["restant_au"] < a["date"]]
            dus = [(u, du_alors) for u, du_alors in dus if du_alors > 0]
            reste = a["montant"]
            for n, (u, du_alors) in enumerate(dus, start=1):
                part = reste if n == len(dus) else min(reste, du_alors)
                reste -= part
                if part or a["effet"] in SOLDENT:
                    sortie.setdefault(u["id"], []).append({**a, "montant": part})
    return sortie


# --------------------------------------------------------------- le restant dû à une date, passée ou à venir (patrimoine)

def _frise_du_restant(c: dict, notes: list[dict], repere: date, premier: date) -> list[tuple[str, int]]:
    """[(jour, restant dû à partir de ce jour)] d'un crédit seul, dans l'ordre des dates ; rien avant la première. Après
    le chiffre donné par la banque : l'échéancier. Avant : les échéances remontées une à une, jusqu'au début du crédit, à
    son capital emprunté ou à `premier`. `repere` date un restant dû qui ne l'est pas."""
    depart = date.fromisoformat(c["restant_au"]) if c["restant_au"] else repere
    fin = date.fromisoformat(c["fin"]) if c["fin"] else None
    if c["restant_du"] == 0 and fin and fin < depart:        # soldé à sa fin prévue, même si on l'a noté plus tard
        depart = fin
    c = {**c, "restant_au": depart.isoformat()}
    suite = [(max(l["date"], c["restant_au"]), l["restant"]) for l in echeancier(c, date.min, notes)["lignes"]]

    debut = date.fromisoformat(c["debut"]) if c["debut"] else plus_mois(fin, -c["duree_mois"]) if fin and c["duree_mois"] else None
    arret = min(max(premier, debut) if debut else premier, depart)
    passe = [(a["date"], a["montant"]) for a in notes if arret.isoformat() < a["date"] <= c["restant_au"]]
    premiere = _premiere_echeance(c, depart) if c["mensualite"] > 0 else None
    k = 1
    while premiere is not None and (jour := plus_mois(premiere, -k)) > arret:
        if jour <= depart:
            passe.append((jour.isoformat(), None))           # une échéance ; un montant : un remboursement anticipé
        k += 1
    r, _ = _taux_mensuel(c)
    plafond = c["capital_emprunte"] or (c["plafond"] if c["famille"] in A_PLAFOND else None)
    points, restant, naissance = [], c["restant_du"], arret.isoformat()
    for jour, anticipe in sorted(passe, key=lambda e: e[0], reverse=True):
        points.append((jour, restant))
        restant = round((restant + c["mensualite"]) / (1 + r)) if anticipe is None else restant + anticipe
        if plafond and restant >= plafond:
            restant = plafond
            if c["capital_emprunte"] and not debut:          # c'était la première échéance : le crédit commence là
                naissance = max(plus_mois(date.fromisoformat(jour), -1), arret).isoformat()
                break
    return [(naissance, restant), *reversed(points), (c["restant_au"], c["restant_du"]), *suite]


def _a_la_date(points: list[tuple[str, int]], jour: str) -> int:
    i = bisect_right(points, jour, key=lambda p: p[0])
    return points[i - 1][1] if i else 0


def _restant_aux(c: dict, notes: list[dict], tirages: list[tuple[str, dict]], jours: list[str], repere: date) -> list[int]:
    """Le restant dû d'un crédit seul à chacun des `jours` (dans l'ordre). Une réserve utilisée plusieurs fois a eu
    plusieurs échéanciers : `tirages` porte la date de chaque utilisation et l'état de la réserve juste avant."""
    etats = [({**c, **avant}, jour) for jour, avant in tirages] + [(c, None)]
    valeurs, du = [], jours[0]
    for etat, jusqua in etats:
        siens = [j for j in jours if j >= du and (jusqua is None or j < jusqua)]
        if siens:
            points = _frise_du_restant(etat, notes, date.fromisoformat(jusqua) if jusqua else repere, date.fromisoformat(du))
            valeurs += [_a_la_date(points, j) for j in siens]
        du = max(du, jusqua or du)
    return valeurs


def restants(conn: sqlite3.Connection, jours: list[date], repere: date) -> list[dict]:
    """Ce qui reste dû sur chaque crédit à chacun des `jours` (dans l'ordre, passés ou à venir) : {id, nom, famille,
    rubrique, valeurs}. Une réserve payée par ses achats en plusieurs fois vaut la somme de ses achats, comme sur la page
    Crédits. `repere` : la date d'un restant dû saisi sans la sienne."""
    lignes, enfants, cumule = _familles(conn)
    anticipes = _anticipes_repartis(conn, enfants, cumule)
    tirages: dict[int, list[tuple[str, dict]]] = {}
    for t in conn.execute("SELECT credit_id, date, avant FROM credits_tirages ORDER BY date, id"):
        tirages.setdefault(t["credit_id"], []).append((t["date"], json.loads(t["avant"])))
    textes = [j.isoformat() for j in jours]
    sortie = []
    for c in lignes:
        if c["parent_id"] is not None:
            continue
        membres = enfants[c["id"]] if cumule[c["id"]] else [c]
        series = [_restant_aux(dict(m), anticipes.get(m["id"], []), tirages.get(m["id"], []), textes, repere) for m in membres]
        sortie.append({"id": c["id"], "nom": c["nom"], "famille": c["famille"], "rubrique": c["rubrique"],
                       "valeurs": [sum(v) for v in zip(*series, strict=True)]})
    return sortie


def _solde_a_confirmer(membres: list, notes: list[dict] | None, anticipes: dict, aujourdhui: date) -> int | None:
    """Le dernier anticipé noté, s'il ne laisse pas plus d'une mensualité : il solde sans doute le crédit, et seule la
    personne sait si un dernier prélèvement passe encore. None sinon, ou si c'est déjà dit."""
    a = notes[-1] if notes else None
    if a is None or a["effet"] in SOLDENT:
        return None
    jour = date.fromisoformat(a["date"])
    mensualite = sum(m["mensualite"] for m in membres)
    if not mensualite or aujourdhui > jour + timedelta(days=CONFIRMER) or any((m["restant_au"] or "") >= a["date"] for m in membres):
        return None
    restant = sum(echeancier(m, jour, anticipes.get(m["id"], []))["restant_estime"] for m in membres)
    return a["id"] if restant <= mensualite else None


def _anticipe_valide(champs: dict) -> tuple:
    jour = _date(champs.get("date"), "date du remboursement")
    if not jour:
        raise ValueError("Donne la date du remboursement anticipé.")
    montant = champs.get("montant")
    if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
        raise ValueError("Le montant du remboursement anticipé est un nombre de centimes positif.")
    effet = champs.get("effet") or "duree"
    _effet_valide(effet)
    return jour, montant, effet, int(bool(champs.get("surveiller", True)))


def ajouter_anticipe(conn: sqlite3.Connection, personne_id: int | None, credit_id: int, **champs) -> int:
    """Un remboursement anticipé sur le crédit : date, montant (centimes), effet (duree, mensualite), surveiller."""
    jour, montant, effet, surveiller = _anticipe_valide(champs)
    with transaction(conn):
        nom = conn.execute("SELECT nom FROM credits WHERE id = ?", (credit_id,)).fetchone()
        if nom is None:
            raise ValueError("Ce crédit n'existe plus.")
        id = conn.execute("INSERT INTO credits_anticipes (credit_id, date, montant, effet, surveiller, cree_par)"
                          " VALUES (?, ?, ?, ?, ?, ?)", (credit_id, jour, montant, effet, surveiller, personne_id)).lastrowid
        actions.noter(conn, personne_id, "remboursement anticipé", f"{nom[0]} : {montant / 100:.2f} € le {jour}")
    return id


def _effet_valide(effet) -> None:
    if effet not in (*EFFETS, *SOLDENT):
        raise ValueError("L'effet d'un remboursement anticipé : réduire la durée, réduire la mensualité ou solder le crédit.")


def regler_effet_anticipe(conn: sqlite3.Connection, personne_id: int | None, id: int, effet: str) -> None:
    """Change ce que fait un remboursement anticipé déjà noté (par exemple : il solde le crédit)."""
    _effet_valide(effet)
    with transaction(conn):
        r = conn.execute("SELECT a.date, c.nom FROM credits_anticipes a JOIN credits c ON c.id = a.credit_id"
                         " WHERE a.id = ?", (id,)).fetchone()
        if r is None:
            raise ValueError("Ce remboursement anticipé n'existe plus.")
        conn.execute("UPDATE credits_anticipes SET effet = ? WHERE id = ?", (effet, id))
        actions.noter(conn, personne_id, "remboursement anticipé modifié", f"{r['nom']} ({r['date']})")


def supprimer_anticipe(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    with transaction(conn):
        r = conn.execute("SELECT a.date, c.nom FROM credits_anticipes a JOIN credits c ON c.id = a.credit_id"
                         " WHERE a.id = ?", (id,)).fetchone()
        if r is None:
            return
        conn.execute("DELETE FROM credits_anticipes WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "remboursement anticipé supprimé", f"{r['nom']} ({r['date']})")


def rapprocher_anticipes(conn: sqlite3.Connection) -> list[dict]:
    """Cherche au journal l'opération de chaque remboursement anticipé surveillé pas encore retrouvé : une dépense
    d'un montant égal (ou un peu plus, pour les indemnités), de quelques jours avant à deux mois après sa date ; le
    libellé du crédit départage, puis l'écart de montant, puis l'écart de dates. Rend ceux retrouvés cette fois-ci.
    En lecture seule (connecteur Claude), rien n'est cherché : l'application le fera."""
    if en_lecture_seule(conn):
        return []
    attente = conn.execute(
        "SELECT a.*, c.nom, coalesce(nullif(c.libelle_bancaire, ''), p.libelle_bancaire, '') AS mot"
        " FROM credits_anticipes a JOIN credits c ON c.id = a.credit_id LEFT JOIN credits p ON p.id = c.parent_id"
        " WHERE a.surveiller = 1 AND a.operation_id IS NULL ORDER BY a.date, a.id").fetchall()
    if not attente:
        return []
    pris = {r[0] for r in conn.execute("SELECT operation_id FROM credits_anticipes WHERE operation_id IS NOT NULL")}
    trouves = []
    for a in attente:
        jour = date.fromisoformat(a["date"])
        mot = (a["mot"] or "").strip().upper()
        candidats = [r for r in conn.execute(
            "SELECT id, date, libelle, montant FROM releve WHERE type = 'Dépense' AND date >= ? AND date <= ?"
            " AND montant >= ? AND montant <= ?",
            ((jour - timedelta(days=ANTICIPE_AVANT)).isoformat(), (jour + timedelta(days=ANTICIPE_APRES)).isoformat(),
             a["montant"], math.floor(a["montant"] * (1 + INDEMNITES)))) if r["id"] not in pris]
        if not candidats:
            continue
        o = min(candidats, key=lambda r: (not (mot and mot in r["libelle"].upper()), r["montant"] - a["montant"],
                                           abs((date.fromisoformat(r["date"][:10]) - jour).days), r["id"]))
        pris.add(o["id"])
        with transaction(conn):
            conn.execute("UPDATE credits_anticipes SET operation_id = ? WHERE id = ?", (o["id"], a["id"]))
            actions.noter(conn, None, "remboursement anticipé retrouvé", f"{a['nom']} : {o['libelle']}")
        trouves.append({"anticipe_id": a["id"], "credit": a["nom"], "date": o["date"], "libelle": o["libelle"],
                        "montant": o["montant"], "attendu": a["montant"]})
    return trouves


def _anticipes_sortie(conn: sqlite3.Connection, liste: list[dict], fin_journal: str | None,
                      a_confirmer: int | None = None) -> list[dict]:
    """Pour la page : chaque anticipé avec son opération retrouvée, s'il faut demander s'il solde le crédit
    (`a_confirmer`) et son statut (retrouvé ; attendu, tant que le
    journal ne va pas deux mois au-delà de sa date ; pas retrouvé ; None s'il n'est pas surveillé)."""
    sortie = []
    for a in liste:
        operation = None
        if a["operation_id"] is not None:
            o = conn.execute("SELECT id, date, libelle, montant FROM releve WHERE id = ?",
                             (a["operation_id"],)).fetchone()
            operation = dict(o) if o else None
        if operation:
            statut = "retrouvé"
        elif not a["surveiller"]:
            statut = None
        else:
            limite = (date.fromisoformat(a["date"]) + timedelta(days=ANTICIPE_APRES)).isoformat()
            statut = "pas retrouvé" if fin_journal and fin_journal > limite else "attendu"
        sortie.append({"id": a["id"], "date": a["date"], "montant": a["montant"], "effet": a["effet"],
                       "surveiller": bool(a["surveiller"]), "operation": operation, "statut": statut,
                       "a_confirmer": a["id"] == a_confirmer})
    return sortie


# ---------------------------------------------------------------------------------------------------- réserves

def simuler_anticipe(conn: sqlite3.Connection, credit_id: int, *, aujourdhui: date | None = None, **champs) -> dict:
    """« Et si je remboursais `montant` en avance le `date` ? » Rien n'est enregistré : l'échéancier d'aujourd'hui
    (avant) face aux deux choix, durée raccourcie ou mensualité baissée, avec les intérêts économisés."""
    aujourdhui = aujourdhui or date.today()
    c = conn.execute("SELECT * FROM credits WHERE id = ?", (credit_id,)).fetchone()
    if c is None:
        raise ValueError("Crédit inconnu.")
    montant = _montant(champs.get("montant"), "Le montant")
    if not montant:
        raise ValueError("Le montant du remboursement anticipé doit être positif.")
    jour = _date(champs.get("date"), "La date") or aujourdhui.isoformat()
    if jour < aujourdhui.isoformat():
        raise ValueError("La date d'une simulation ne peut pas être dans le passé.")
    if not c["mensualite"]:
        raise ValueError("Ce crédit n'a pas de mensualité : simule sur un de ses achats en plusieurs fois.")
    _, enfants, cumule = _familles(conn)
    existants = _anticipes_repartis(conn, enfants, cumule).get(credit_id, [])
    avant = echeancier(c, aujourdhui, existants)

    def resume(e: dict) -> dict:
        prochaine = next((l for l in e["lignes"] if not l["anticipe"] and l["date"] > jour), None)
        return {"fin": e["fin_estimee"], "mois_restants": e["mois_restants"], "interets": e["interets_restants"],
                "cout": e["cout_restant"], "mensualite": prochaine["mensualite"] if prochaine else 0}

    alors = next((l["restant"] for l in reversed(avant["lignes"]) if l["date"] <= jour), avant["restant_estime"])
    sortie = {"montant": montant, "date": jour, "avant": resume(avant), "sans_taux": avant["sans_taux"],
              "restant_alors": alors, "bloque": avant["bloque"]}
    for effet in EFFETS:
        hypothese = {"id": 0, "date": jour, "montant": montant, "effet": effet}
        r = resume(echeancier(c, aujourdhui, [*existants, hypothese]))
        r.update(economie_interets=sortie["avant"]["interets"] - r["interets"],
                 mois_gagnes=sortie["avant"]["mois_restants"] - r["mois_restants"],
                 baisse=sortie["avant"]["mensualite"] - r["mensualite"] if r["mensualite"] else 0)
        sortie[effet] = r
    return sortie


def les_tirages(conn: sqlite3.Connection) -> dict[int, list[dict]]:
    """Les utilisations de chaque réserve, de la plus ancienne à la plus récente."""
    sortie: dict[int, list[dict]] = {}
    for r in conn.execute("SELECT id, credit_id, date, montant, mensualite, duree_mois, total FROM credits_tirages"
                          " ORDER BY date, id"):
        sortie.setdefault(r["credit_id"], []).append({k: r[k] for k in ("id", "date", "montant", "mensualite",
                                                                          "duree_mois", "total")})
    return sortie


def _base_reserve(c, fils: list, tirages: list[dict], par_utilisations: bool) -> tuple[int | None, str | None]:
    """D'où part la barre « remboursé » d'une réserve, et depuis quand : tous ses achats en plusieurs fois ; sinon le
    restant dû juste après la dernière utilisation, le capital emprunté donné, ou le restant dû de la banque."""
    if par_utilisations:
        return sum(u["capital_emprunte"] or u["restant_du"] for u in fils) or None, None
    if tirages:
        return tirages[-1]["total"], tirages[-1]["date"]
    if c["capital_emprunte"]:
        return c["capital_emprunte"], None
    if c["restant_du"]:
        return c["restant_du"], c["restant_au"]
    return None, None


def _date_fr(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def utiliser_reserve(conn: sqlite3.Connection, personne_id: int | None, credit_id: int, *,
                     aujourdhui: date | None = None, charges: bool = True, **champs) -> dict:
    """« J'utilise ma réserve » : `date` (AAAA-MM-JJ, pas dans le futur), `montant` (centimes), la `mensualite`
    choisie ou une `duree_mois` (la mensualité qui rembourse en autant d'échéances), un `nom` pour un achat.
    Une réserve avec sa propre mensualité ajoute le montant à son restant dû de ce jour et prend la nouvelle mensualité
    (mode « solde », annulable) ; une réserve sans mensualité propre reçoit un achat en plusieurs fois (mode « achat »).
    `charges` : la charge mensuelle qui paie la réserve prend la nouvelle mensualité, et revient si elle était partie
    à la fin du crédit. Rend le mode, la mensualité, l'achat créé et les charges mises à jour."""
    aujourdhui = aujourdhui or date.today()
    c = conn.execute("SELECT * FROM credits WHERE id = ?", (credit_id,)).fetchone()
    if c is None:
        raise ValueError("Ce crédit n'existe plus.")
    if c["famille"] not in A_PLAFOND or c["parent_id"] is not None:
        raise ValueError("Seule une réserve (crédit renouvelable ou carte de crédit) s'utilise ainsi.")
    inconnus = set(champs) - {"date", "montant", "mensualite", "duree_mois", "nom"}
    if inconnus:
        raise ValueError(f"Champ inconnu : {', '.join(sorted(inconnus))}.")
    jour = champs.get("date")
    try:
        le_jour = date.fromisoformat(jour)
    except (TypeError, ValueError):
        raise ValueError("La date de l'utilisation est à donner (AAAA-MM-JJ).") from None
    if le_jour > aujourdhui:
        raise ValueError("La date de l'utilisation ne peut pas être dans le futur : note-la le jour venu.")
    if c["restant_au"] and jour < c["restant_au"]:
        raise ValueError(f"La date de l'utilisation est avant le restant dû donné par la banque (le "
                         f"{_date_fr(c['restant_au'])}) : mets plutôt le restant dû à jour dans la fiche.")
    montant = champs.get("montant")
    if not isinstance(montant, int) or isinstance(montant, bool) or montant <= 0:
        raise ValueError("Le montant utilisé est un nombre de centimes positif.")
    mensualite, duree = champs.get("mensualite"), champs.get("duree_mois")
    if mensualite is not None and (not isinstance(mensualite, int) or mensualite <= 0):
        raise ValueError("La mensualité choisie est un nombre de centimes positif.")
    if duree is not None and (not isinstance(duree, int) or not 1 <= duree <= 600):
        raise ValueError("La durée de remboursement se compte en mois, de 1 à 600.")
    if mensualite is None and duree is None:
        raise ValueError("Donne la mensualité ou une durée de remboursement.")
    fiche = next(d for d in calculer(conn, aujourdhui)["credits"] if d["id"] == credit_id)
    disponible = fiche["calcul"]["disponible"]
    if disponible is not None and montant > disponible:
        raise ValueError(f"Ça dépasse le disponible de la réserve ({en_euros(disponible)}).")
    r, _ = _taux_mensuel(c)
    mode = "solde" if c["mensualite"] > 0 else "achat"
    total = (echeancier(c, le_jour, les_anticipes(conn).get(credit_id, []))["restant_estime"] + montant
             if mode == "solde" else montant)
    m = mensualite or _annuite(total, r, duree)
    if m <= round(total * r):
        raise ValueError(f"Cette mensualité ne couvre pas les intérêts du mois ({en_euros(round(total * r))}) : "
                         "choisis-en une plus grande, ou une durée.")
    jour_prelevement = c["jour"] or (int(c["prochaine_date"][8:10]) if c["prochaine_date"] else le_jour.day)
    prochaine = _premiere_echeance({"prochaine_date": None, "jour": jour_prelevement}, le_jour)
    utilisation_id = None
    with transaction(conn):
        if mode == "solde":
            avant = {k: c[k] for k in ("restant_du", "restant_au", "mensualite", "prochaine_date", "prochain_montant")}
            conn.execute(f"UPDATE credits SET restant_du = ?, restant_au = ?, mensualite = ?, prochaine_date = ?,"
                         f" prochain_montant = NULL, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                         (total, jour, m, prochaine.isoformat(), personne_id, credit_id))
            conn.execute("INSERT INTO credits_tirages (credit_id, date, montant, mensualite, duree_mois, total, avant,"
                         " cree_par) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (credit_id, jour, montant, m, duree, total, json.dumps(avant), personne_id))
        else:
            nom = (champs.get("nom") or "").strip() or f"Utilisation du {_date_fr(jour)}"
            base, n = nom, 2
            while conn.execute("SELECT 1 FROM credits WHERE lower(nom) = lower(?)", (nom,)).fetchone():
                nom, n = f"{base} ({n})", n + 1
            utilisation_id = enregistrer(conn, personne_id, nom=nom, famille=c["famille"], parent_id=credit_id,
                                         restant_du=montant, restant_au=jour, mensualite=m, taux=c["taux"],
                                         taeg=c["taeg"], jour=jour_prelevement, capital_emprunte=montant, debut=jour,
                                         duree_mois=duree, compte=c["compte"])
        actions.noter(conn, personne_id, "réserve utilisée", f"{c['nom']} : {en_euros(montant)} le {jour}")
        maj = _charges_de_la_reserve(conn, personne_id, credit_id, aujourdhui) if charges else []
    return {"mode": mode, "mensualite": m, "utilisation_id": utilisation_id, "charges": maj}


def _charges_de_la_reserve(conn: sqlite3.Connection, personne_id: int | None, credit_id: int,
                           aujourdhui: date) -> list[str]:
    """Les charges qui paient la réserve elle-même : une charge mensuelle prend sa nouvelle mensualité, et une charge
    partie à la fin du crédit revient. Rend les libellés des charges changées."""
    fiche = next(d for d in calculer(conn, aujourdhui)["credits"] if d["id"] == credit_id)
    mensualite = fiche["calcul"]["mensualite_effective"]
    changees = []
    for charge, lien in charges_liees(conn, aujourdhui).items():
        if lien["id"] != credit_id:
            continue
        ch = conn.execute("SELECT c.libelle, c.montant, c.suspendue_motif, p.occurrences FROM charges c"
                          " LEFT JOIN periodicites p ON p.nom = c.periodicite WHERE c.id = ?", (charge,)).fetchone()
        revient = ch["suspendue_motif"] == "credit"
        montant = mensualite if ch["occurrences"] == 12 and mensualite else ch["montant"]
        if not revient and montant == ch["montant"]:
            continue
        conn.execute(f"UPDATE charges SET montant = ?, suspendue_le = CASE WHEN ? THEN NULL ELSE suspendue_le END,"
                     f" suspendue_motif = CASE WHEN ? THEN '' ELSE suspendue_motif END, modifie_par = ?,"
                     f" modifie_le = {MAINTENANT} WHERE id = ?", (montant, revient, revient, personne_id, charge))
        actions.noter(conn, personne_id, "charge mise à jour : réserve utilisée", ch["libelle"])
        changees.append(ch["libelle"])
    return changees


def supprimer_tirage(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """Annule la dernière utilisation d'une réserve : le crédit reprend ce qu'il était juste avant. Seulement la
    dernière, et tant que le crédit n'a pas été recalé depuis (restant dû mis à jour)."""
    with transaction(conn):
        t = conn.execute("SELECT t.*, c.nom, c.restant_au FROM credits_tirages t JOIN credits c ON c.id = t.credit_id"
                         " WHERE t.id = ?", (id,)).fetchone()
        if t is None:
            return
        dernier = conn.execute("SELECT id FROM credits_tirages WHERE credit_id = ? ORDER BY date DESC, id DESC LIMIT 1",
                               (t["credit_id"],)).fetchone()[0]
        if dernier != id or t["restant_au"] != t["date"]:
            raise ValueError("Seule la dernière utilisation s'annule, tant que le restant dû n'a pas été mis à jour "
                             "depuis : sinon, corrige le crédit dans sa fiche.")
        avant = json.loads(t["avant"])
        conn.execute(f"UPDATE credits SET {', '.join(f'{k} = ?' for k in avant)}, modifie_par = ?,"
                     f" modifie_le = {MAINTENANT} WHERE id = ?", (*avant.values(), personne_id, t["credit_id"]))
        conn.execute("DELETE FROM credits_tirages WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "utilisation de réserve annulée", f"{t['nom']} ({t['date']})")
