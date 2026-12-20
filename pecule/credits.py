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
"""
from __future__ import annotations

import calendar
import json
import re
import sqlite3
from datetime import date, timedelta

from . import actions
from .db import transaction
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


def echeancier(c, aujourdhui: date) -> dict:
    """L'échéancier d'un crédit seul, depuis son restant dû : les échéances (date, paiement, capital, intérêts,
    restant après), le restant estimé aujourd'hui et ce qu'il reste à payer à partir d'aujourd'hui."""
    depart = date.fromisoformat(c["restant_au"]) if c["restant_au"] else aujourdhui
    r, sans_taux = _taux_mensuel(c)
    restant = c["restant_du"]
    lignes, bloque = [], False
    premiere = _premiere_echeance(c, depart) if c["mensualite"] > 0 else None
    k = 0
    while premiere is not None and restant > 0 and k < MAX_ECHEANCES:
        d = plus_mois(premiere, k)
        interets = round(restant * r)
        if c["mensualite"] <= interets:
            bloque = True
            break
        capital = min(c["mensualite"] - interets, restant)
        restant -= capital
        lignes.append({"date": d.isoformat(), "paiement": capital + interets, "capital": capital,
                       "interets": interets, "restant": restant})
        k += 1
    passees = [l for l in lignes if l["date"] <= aujourdhui.isoformat()]
    a_venir = lignes[len(passees):]
    estime = passees[-1]["restant"] if passees else c["restant_du"]
    return {"lignes": a_venir, "restant_estime": estime, "sans_taux": sans_taux and c["mensualite"] > 0,
            "bloque": bloque, "mois_restants": len(a_venir),
            "fin_estimee": a_venir[-1]["date"][:7] if a_venir and not bloque else None,
            "interets_restants": sum(l["interets"] for l in a_venir),
            "cout_restant": sum(l["paiement"] for l in a_venir)}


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
            du_mois = [l for e in echeanciers for l in e["lignes"] if l["date"][:7] == m]
            if not du_mois:
                continue
            lignes.append({"date": min(l["date"] for l in du_mois), "paiement": sum(l["paiement"] for l in du_mois),
                           "capital": sum(l["capital"] for l in du_mois),
                           "interets": sum(l["interets"] for l in du_mois),
                           "restant": sum(_restant_au_mois(e, m) for e in echeanciers)})
    return {"lignes": lignes, "restant_estime": sum(e["restant_estime"] for e in echeanciers),
            "sans_taux": any(e["sans_taux"] for e in echeanciers), "bloque": any(e["bloque"] for e in echeanciers),
            "mois_restants": len(lignes), "fin_estimee": max(fins) if fins else None,
            "interets_restants": sum(e["interets_restants"] for e in echeanciers),
            "cout_restant": sum(e["cout_restant"] for e in echeanciers)}


def _projection(e: dict, aujourdhui: date) -> list[dict]:
    """Les points du graphique : le restant estimé ce mois-ci, puis après chaque échéance à venir."""
    points = [{"mois": f"{aujourdhui:%Y-%m}", "restant": e["restant_estime"], "capital": 0, "interets": 0}]
    for l in e["lignes"]:
        if l["date"][:7] == points[-1]["mois"]:
            points[-1] = {"mois": l["date"][:7], "restant": l["restant"], "capital": l["capital"],
                          "interets": l["interets"]}
        else:
            points.append({"mois": l["date"][:7], "restant": l["restant"], "capital": l["capital"],
                           "interets": l["interets"]})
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
               rivaux: list[tuple[int, set[int]]], id: int) -> list[dict]:
    """Les prélèvements du journal qui portent le mot, sur 400 jours. Si d'autres crédits ont le même mot (`rivaux` :
    leur id et leurs montants attendus), un prélèvement ne va qu'au crédit dont le montant attendu est le plus proche
    (à égalité, au premier créé)."""
    if not mot:
        return []
    depuis = (aujourdhui - timedelta(days=400)).isoformat()
    lignes = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, montant, compte FROM operations WHERE type = 'Dépense' AND date >= ?"
        " AND instr(upper(libelle), ?) > 0 ORDER BY date DESC, id DESC", (depuis, mot))]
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
    if restant == 0 and mensualite == 0:
        statut = "soldé" if c["famille"] not in A_PLAFOND else None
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
                f"SELECT date, libelle, montant FROM operations WHERE type = 'Dépense' AND date >= ?"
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
        "sans_taux": e["sans_taux"], "bloque": e["bloque"],
        "rembourse": max(c["capital_emprunte"] - estime, 0) if c["capital_emprunte"] else None,
        "progression": round(1 - estime / c["capital_emprunte"], 4) if c["capital_emprunte"] else None,
        "disponible": max(c["plafond"] - estime, 0) if c["plafond"] is not None else None,
        "projection": _projection(e, aujourdhui),
    }
    d["journal"] = journal
    return d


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


def _les_paiements(conn: sqlite3.Connection, aujourdhui: date):
    """Les crédits, leurs achats en plusieurs fois, et les prélèvements que chacun retrouve dans le journal."""
    lignes = conn.execute("SELECT * FROM credits ORDER BY ordre, id").fetchall()
    enfants: dict[int, list] = {}
    for c in lignes:
        if c["parent_id"] is not None:
            enfants.setdefault(c["parent_id"], []).append(c)
    cumule = {c["id"]: bool(enfants.get(c["id"])) and c["mensualite"] == 0 for c in lignes if c["parent_id"] is None}
    raccords = _raccords(lignes, enfants, cumule)
    paiements: dict[int, list[dict]] = {}
    for id, (mot, attendus) in raccords.items():
        rivaux = [(i, a) for i, (m, a) in raccords.items() if i != id and (m in mot or mot in m)]
        paiements[id] = _paiements(conn, mot, aujourdhui, attendus, rivaux, id)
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
            siens = {r[0] for r in conn.execute("SELECT id FROM operations WHERE type = 'Dépense' AND date >= ?"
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
    par_id = {c["id"]: c for c in lignes}
    sortie = {}
    for charge, id in _liens(conn, lignes, raccords, paiements, aujourdhui).items():
        c = par_id[id]
        fiche = par_id[c["parent_id"]] if c["parent_id"] is not None else c
        e = (_cumul([echeancier(u, aujourdhui) for u in enfants[c["id"]]], aujourdhui) if cumule.get(c["id"])
             else echeancier(c, aujourdhui))
        mensualite = c["mensualite"] or cumule.get(c["id"])
        prevues = bool(e["lignes"]) and not e["bloque"]
        sortie[charge] = {"id": c["id"], "nom": c["nom"], "credit_id": fiche["id"], "rubrique": fiche["rubrique"],
                          "echeances": e["mois_restants"] if prevues else None,
                          "derniere": e["lignes"][-1]["date"] if prevues else None,
                          # soldé : rien à rembourser ; un crédit renouvelable vide reste ouvert, pas un de ses achats
                          "termine": bool(mensualite) and e["restant_estime"] == 0
                          and (c["famille"] not in A_PLAFOND or c["parent_id"] is not None)}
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
    lignes, enfants, cumule, raccords, paiements = _les_paiements(conn, aujourdhui)
    charges = _charges_par_credit(conn, lignes, raccords, paiements, aujourdhui)

    sorties, effectifs = [], []
    for c in lignes:
        if c["parent_id"] is not None:
            continue
        fils = enfants.get(c["id"], [])
        utilisations, ech_enfants = [], []
        for u in fils:
            eu = echeancier(u, aujourdhui)
            ech_enfants.append(eu)
            utilisations.append(_sortie(u, eu, _journal(conn, u, aujourdhui, eu["restant_estime"],
                                                         paiements.get(u["id"], []), raccorde=u["id"] in raccords,
                                                         mensualite=u["mensualite"]), aujourdhui))
            utilisations[-1]["charges"] = charges.get(u["id"], [])
        par_utilisations = cumule[c["id"]]
        e = _cumul(ech_enfants, aujourdhui) if par_utilisations else echeancier(c, aujourdhui)
        mensualite = sum(u["mensualite"] for u in fils) if par_utilisations else c["mensualite"]
        if c["id"] in raccords or not par_utilisations:
            siens, raccorde = paiements.get(c["id"], []), c["id"] in raccords
        else:                        # les prélèvements de ses achats en plusieurs fois
            siens = sorted((p for u in fils for p in paiements.get(u["id"], [])),
                           key=lambda p: (p["date"], p["id"]), reverse=True)
            raccorde = any(u["id"] in raccords for u in fils)
        d = _sortie(c, e, _journal(conn, c, aujourdhui, e["restant_estime"], siens, raccorde=raccorde,
                                   mensualite=mensualite), aujourdhui)
        d["calcul"]["mensualite_effective"] = mensualite
        d["calcul"]["par_utilisations"] = par_utilisations
        d["utilisations"] = utilisations
        d["charges"] = charges.get(c["id"], [])
        sorties.append(d)
        effectifs.append((d, e, mensualite))

    courant = f"{aujourdhui:%Y-%m}"
    fins = [e["fin_estimee"] for _, e, _ in effectifs if e["fin_estimee"]]
    mois = _mois_entre(courant, max(fins)) if fins else [courant]
    actifs = [(d, e) for d, e, _ in effectifs if e["restant_estime"] > 0]
    projection = {"mois": mois, "series": [{"id": d["id"], "nom": d["nom"], "famille": d["famille"],
                                            "rubrique": d["rubrique"],
                                            "valeurs": [_restant_au_mois(e, m) for m in mois]} for d, e in actifs]}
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
    return {"credits": sorties, "rubriques": rubriques, "repartition": repartition, "totaux": _totaux(effectifs),
            "projection": projection,
            "parents": [{"id": d["id"], "nom": d["nom"], "rubrique": d["rubrique"]} for d in sorties
                        if d["famille"] in A_PLAFOND],
            "comptes": [r[0] for r in conn.execute("SELECT nom FROM comptes ORDER BY ordre, id")]}
