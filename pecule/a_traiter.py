"""« À traiter » : ce qui attend un geste, recalculé à chaque fois et rangé du plus pressé au moins pressé. Chaque ligne
mène à l'écran où la régler. « Plus tard » la cache une semaine, « Ignorer » pour de bon ; les deux ne valent que pour la
personne qui l'a demandé, et une situation nouvelle (un autre montant, un autre mois) revient.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from urllib.parse import quote

from . import (
    a_classer,
    banque,
    cagnotte,
    credits,
    journal,
    patrimoine,
    personnes,
    projection,
    rappel_import,
    rappels,
    recurrences,
    surveillance,
    tableau_de_bord,
)
from .a_venir import mois_plus
from .argent import en_euros
from .db import transaction

PREFERENCE = "a_traiter_plus_tard"
PLUS_TARD = 7                # jours
JAMAIS = "9999-12-31"
DECOUVERT_PROCHE = 45        # jours : au-delà, la prévision a le temps de changer
VALEUR_ANCIENNE = 12         # mois : la valeur d'un bien saisie il y a plus longtemps est à revoir


def _ligne(cle: str, icone: str, titre: str, detail: str, lien: str, action: str, *, presse: bool = False,
           rappel_id: int | None = None) -> dict:
    return {"cle": cle, "icone": icone, "titre": titre, "detail": detail, "lien": lien, "action": action,
            "presse": presse, "rappel_id": rappel_id}


def _jour(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _noms(noms: list[str], maxi: int = 3) -> str:
    return ", ".join(noms[:maxi]) + (f" et {len(noms) - maxi} autre{'s' if len(noms) - maxi > 1 else ''}"
                                     if len(noms) > maxi else "")


def _abonnements(conn: sqlite3.Connection) -> list[dict]:
    """Les prélèvements réguliers et toujours du même montant (à 10 % près) que les charges n'ont pas."""
    trouves = []
    for g in (x["groupe"] for x in recurrences.plan(conn)["a_creer"]):
        montants = [r[0] for r in conn.execute("SELECT montant FROM releve WHERE id IN (SELECT value FROM json_each(?))",
                                               (json.dumps(g["operations"]),))]
        if not g["hors_budget"] and len(montants) >= 3 and 10 * (max(montants) - min(montants)) <= g["montant"]:
            trouves.append(g)
    return trouves


def _tout(conn: sqlite3.Connection, aujourdhui: date, personne_id: int | None) -> list[dict]:
    lignes = []
    alerte = projection.alerte_decouvert(conn, tableau_de_bord.compte_suivi(conn), aujourdhui)
    if alerte and alerte["date"] <= (aujourdhui + timedelta(days=DECOUVERT_PROCHE)).isoformat():
        passe = alerte["date"] <= aujourdhui.isoformat()   # le dernier relevé date de quelques jours
        lignes.append(_ligne(f"decouvert:{alerte['mois']}", "warning", "Le compte serait déjà à découvert" if passe
                             else f"Découvert prévu le {_jour(alerte['date'])}",
                             f"Le compte descendrait à {en_euros(alerte['point_bas'])} le {_jour(alerte['point_bas_le'])}"
                             + (", au-delà du découvert autorisé." if alerte["depasse"] else "."),
                             "#/prevision", "Voir la prévision", presse=alerte["depasse"]))
    for d in rappels.dates(conn, aujourdhui):
        if d["genre"] == "rappel" and (d["retard"] or d["bientot"]):
            quand = "aujourd'hui" if d["date"] == aujourdhui.isoformat() else f"le {_jour(d['date'])}"
            lignes.append(_ligne(d["cle"], "bell", d["titre"],
                                 ("Prévu " if d["retard"] else "À faire ") + quand
                                 + (f", pour {d['pour']}" if d["pour"] else "") + ".",
                                 "#/rappels", "Ouvrir", presse=d["retard"], rappel_id=d["id"]))
        elif d["genre"] == "garantie" and d["bientot"]:
            lignes.append(_ligne(d["cle"], "shield", d["titre"],
                                 f"Elle finit le {_jour(d['date'])} : un défaut à signaler, c'est maintenant.",
                                 "#/rappels", "Voir la garantie"))
    for b in banque.connexions(conn, aujourdhui):
        if b["etat"] != "ouverte":
            finie = b["etat"] == "finie"
            lignes.append(_ligne(f"banque:{b['id']}:{b['valide_jusqu_au']}:{b['etat']}", "bank",
                                 "L'accès à ta banque est fini" if finie else "L'accès à ta banque finit bientôt",
                                 f"{b['banque']} : " + ("Pécule ne lit plus ni le solde ni les achats." if finie else
                                                        f"jusqu'au {_jour(b['valide_jusqu_au'])}."),
                                 "#/reglages?section=banque", "Renouveler", presse=finie))
    retards = rappel_import.etat(conn, aujourdhui, personne_id)["en_retard"]
    if retards:
        lignes.append(_ligne(f"import:{retards[0]['au']}", "upload",
                             f"{len(retards)} relevés à importer" if len(retards) > 1 else "Un relevé à importer",
                             f"{_noms([r['compte'] for r in retards])} : arrêté au {_jour(retards[0]['au'])}.",
                             "#/importer", "Importer"))
    if n := a_classer.nombre(conn):
        lignes.append(_ligne(f"classer:{n}", "tag", f"{n} opération{'s' if n > 1 else ''} à classer",
                             "Sans catégorie, elles manquent dans tes totaux.", "#/classer", "Classer"))
    if not journal.derniere_date(conn):
        return lignes                                   # le reste se lit dans le journal
    rattaches = surveillance.rattacher(conn)
    attendues = [a for a in surveillance.attendues(conn, rattaches) if a["motif"] == "Rien trouvé ce mois-ci"]
    if attendues:
        lignes.append(_ligne("attendues:" + ",".join(f"{a['charge_id']}-{a['dernier'][:7]}" for a in attendues), "clock",
                             f"{len(attendues)} charges attendues ne sont pas passées" if len(attendues) > 1
                             else "Une charge attendue n'est pas passée", _noms([a["libelle"] for a in attendues]) + ".",
                             "#/surveillance", "Vérifier"))
    for e in surveillance.ecarts(conn, rattaches):
        if not e["paliers"]:     # un seul nouveau montant : la charge est à mettre à jour
            lignes.append(_ligne(f"ecart:{e['charge_id']}:{e['dernier_montant']}", "repeat",
                                 f"{e['libelle']} a {'augmenté' if e['ecart'] > 0 else 'baissé'}",
                                 f"{en_euros(e['dernier_montant'])} prélevés le {_jour(e['dernier'])}, pour"
                                 f" {en_euros(e['montant'])} notés.", f"#/charges?texte={quote(e['libelle'])}", "Mettre à jour"))
    for g in _abonnements(conn):
        lignes.append(_ligne(f"abonnement:{g['libelle']}"[:300], "repeat", f"Un abonnement ? {g['libelle'].title()}",
                             f"{en_euros(g['montant'])}, {g['periodicite'].lower()}, {g['nombre']} fois déjà : pas encore"
                             " dans tes charges.", "#/charges?recurrences=1", "Regarder"))
    for d in cagnotte.en_retard(conn, aujourdhui):
        lignes.append(_ligne(f"depense:{d['id']}:{d['prochaine']}", "calendar", f"{d['libelle']} : c'est payé ?",
                             f"Cette dépense de {en_euros(d['montant'])} était prévue en {d['prochaine'][5:]}/{d['prochaine'][:4]}.",
                             "#/charges", "Répondre"))
    for c in credits.a_suivre(conn, aujourdhui):
        actives = [x["libelle"] for x in c["charges"] if not x["en_pause"]]
        if c["etat"] == "soldé" and actives:
            lignes.append(_ligne(f"solde:{c['id']}", "bank", f"{c['nom']} est soldé",
                                 f"Sa charge compte encore : {_noms(actives)}.", "#/charges", "La mettre en pause"))
    limite = "%04d-%02d" % mois_plus(aujourdhui.year, aujourdhui.month, -VALEUR_ANCIENNE)
    saisis = patrimoine.elements(conn)
    for d in patrimoine.a_dire(conn, saisis) or []:
        lignes.append(_ligne(f"dette:{d['id']}", "bank", f"{d['nom']} : est-ce un de tes crédits ?",
                             "Les crédits peuvent entrer tout seuls dans le patrimoine, sans compter cette dette deux fois.",
                             "#/patrimoine", "Répondre"))
    for e in saisis:
        if e["derniere"] and not e["dans_credits"] and e["derniere"]["date"][:7] < limite:
            lignes.append(_ligne(f"valeur:{e['id']}:{e['derniere']['date']}", "home", f"{e['nom']} : sa valeur a plus d'un an",
                                 f"{en_euros(e['derniere']['valeur'])} au {_jour(e['derniere']['date'])}.",
                                 "#/patrimoine", "La mettre à jour"))
    return sorted(lignes, key=lambda l: not l["presse"])   # tri stable : le plus pressé d'abord


def _reportes(conn: sqlite3.Connection, personne_id: int | None) -> dict[str, str]:
    try:
        reportes = json.loads(personnes.preference(conn, personne_id, PREFERENCE) or "{}") if personne_id else {}
    except ValueError:
        reportes = {}
    return reportes if isinstance(reportes, dict) else {}


def lister(conn: sqlite3.Connection, aujourdhui: date, personne_id: int | None = None) -> dict:
    """`lignes` : ce qui attend ; `caches` : combien sont remises à plus tard ou ignorées."""
    toutes, reportes = _tout(conn, aujourdhui, personne_id), _reportes(conn, personne_id)
    visibles = [l for l in toutes if aujourdhui.isoformat() >= reportes.get(l["cle"], "")]
    return {"lignes": visibles, "total": len(visibles), "caches": len(toutes) - len(visibles)}


def reporter(conn: sqlite3.Connection, personne_id: int, cle: str, aujourdhui: date, *, pour_de_bon: bool = False) -> None:
    """« Plus tard » (une semaine) ou « Ignorer »."""
    if not cle or len(cle) > 300:
        raise ValueError("Cette ligne n'existe plus.")
    with transaction(conn):
        gardes = {c: d for c, d in _reportes(conn, personne_id).items() if d > aujourdhui.isoformat()}
        gardes[cle] = JAMAIS if pour_de_bon else (aujourdhui + timedelta(days=PLUS_TARD)).isoformat()
        personnes.definir_preference(conn, personne_id, PREFERENCE, json.dumps(gardes, ensure_ascii=False))


def tout_remontrer(conn: sqlite3.Connection, personne_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (personne_id, PREFERENCE))
