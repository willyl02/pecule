"""Les crédits (0.11.0) : immobiliers, prêts personnels, crédits renouvelables et cartes de crédit.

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
Pécule propose les prélèvements du même montant.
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
FAMILLES = ("immobilier", "consommation", "renouvelable", "carte")
NOM_MAX = 80
MAX_ECHEANCES = 600
MAX_DETAILS = 40
MONTANTS = ("capital_emprunte", "restant_du", "plafond", "mensualite", "prochain_montant")
DATES = ("restant_au", "prochaine_date", "debut", "fin")
TAUX = ("taux", "taeg")
TEXTES = ("preteur", "reference", "titulaires", "compte", "libelle_bancaire")
CHAMPS = ("nom", "famille", "parent_id", *TEXTES, *MONTANTS, *DATES, *TAUX, "jour", "duree_mois", "assurance",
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
        raise ValueError("Le type de crédit est immobilier, consommation, renouvelable ou carte.")
    for c in TEXTES:
        v[c] = _texte(champs.get(c), c)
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
        p = conn.execute("SELECT id, famille, parent_id FROM credits WHERE id = ?", (parent,)).fetchone()
        if p is None:
            raise ValueError("Le crédit renouvelable de cette utilisation n'existe plus.")
        if p["parent_id"] is not None or p["famille"] not in ("renouvelable", "carte") or parent == id:
            raise ValueError("Une utilisation se rattache à un crédit renouvelable ou à une carte de crédit.")
        if id is not None and conn.execute("SELECT 1 FROM credits WHERE parent_id = ?", (id,)).fetchone():
            raise ValueError("Ce crédit a lui-même des utilisations : il ne peut pas en devenir une.")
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


def _journal(conn: sqlite3.Connection, c, aujourdhui: date, restant: int) -> dict:
    mot = (c["libelle_bancaire"] or "").strip().upper()
    depuis = (aujourdhui - timedelta(days=400)).isoformat()
    paiements = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, montant, compte FROM operations WHERE type = 'Dépense' AND date >= ?"
        " AND instr(upper(libelle), ?) > 0 ORDER BY date DESC, id DESC", (depuis, mot))] if mot else []
    annee = str(aujourdhui.year)
    du_mois = [p for p in paiements if p["date"][:7] == f"{aujourdhui:%Y-%m}"]
    attendu_le = None
    jour = c["jour"] or (int(c["prochaine_date"][8:10]) if c["prochaine_date"] else None)
    if jour:
        attendu_le = _le_jour(aujourdhui.year, aujourdhui.month, jour)
    if restant == 0 and c["mensualite"] == 0:
        statut = "soldé" if c["famille"] in ("immobilier", "consommation") else None
    elif c["mensualite"] == 0:
        statut = None
    elif not mot:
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
    montants = {m for m in (c["mensualite"], c["prochain_montant"]) if m}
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
    d = {k: c[k] for k in ("id", "nom", "famille", "parent_id", *TEXTES, *MONTANTS, *DATES, *TAUX, "jour",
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


def calculer(conn: sqlite3.Connection, aujourdhui: date) -> dict:
    """Les crédits par famille, chacun avec son calcul et son raccord au journal ; les totaux et la projection
    de tous les crédits ensemble, mois par mois."""
    lignes = conn.execute("SELECT * FROM credits ORDER BY ordre, id").fetchall()
    enfants: dict[int, list] = {}
    for c in lignes:
        if c["parent_id"] is not None:
            enfants.setdefault(c["parent_id"], []).append(c)
    sorties, effectifs = [], []
    for c in lignes:
        if c["parent_id"] is not None:
            continue
        propres = echeancier(c, aujourdhui)
        utilisations = []
        ech_enfants = []
        for u in enfants.get(c["id"], []):
            eu = echeancier(u, aujourdhui)
            ech_enfants.append(eu)
            utilisations.append(_sortie(u, eu, _journal(conn, u, aujourdhui, eu["restant_estime"]), aujourdhui))
        cumule = ech_enfants and c["mensualite"] == 0
        e = _cumul(ech_enfants, aujourdhui) if cumule else propres
        mensualite = sum(u["mensualite"] for u in enfants.get(c["id"], [])) if cumule else c["mensualite"]
        d = _sortie(c, e, _journal(conn, c, aujourdhui, e["restant_estime"]), aujourdhui)
        d["calcul"]["mensualite_effective"] = mensualite
        d["calcul"]["par_utilisations"] = bool(cumule)
        d["utilisations"] = utilisations
        sorties.append(d)
        effectifs.append((d, e, mensualite))
    courant = f"{aujourdhui:%Y-%m}"
    fins = [e["fin_estimee"] for _, e, _ in effectifs if e["fin_estimee"]]
    mois = _mois_entre(courant, max(fins)) if fins else [courant]
    actifs = [(d, e) for d, e, _ in effectifs if e["restant_estime"] > 0]
    projection = {"mois": mois, "series": [{"id": d["id"], "nom": d["nom"], "famille": d["famille"],
                                            "valeurs": [_restant_au_mois(e, m) for m in mois]} for d, e in actifs]}
    totaux = {"restant": sum(e["restant_estime"] for _, e, _ in effectifs),
              "mensualites": sum(m for d, e, m in effectifs if e["restant_estime"] > 0),
              "interets_restants": sum(e["interets_restants"] for _, e, _ in effectifs),
              "capital_emprunte": sum(d["capital_emprunte"] or 0 for d, _, _ in effectifs),
              "fin": max(fins) if fins else None, "nombre": len(effectifs), "en_cours": len(actifs),
              "plafonds": sum(d["plafond"] or 0 for d, _, _ in effectifs),
              "disponible": sum(d["calcul"]["disponible"] or 0 for d, _, _ in effectifs)}
    return {"familles": [{"famille": f, "credits": [d for d in sorties if d["famille"] == f]} for f in FAMILLES],
            "totaux": totaux, "projection": projection,
            "parents": [{"id": d["id"], "nom": d["nom"]} for d in sorties if d["famille"] in ("renouvelable", "carte")],
            "comptes": [r[0] for r in conn.execute("SELECT nom FROM comptes ORDER BY ordre, id")]}
