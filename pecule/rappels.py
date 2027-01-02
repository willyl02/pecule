"""Les rappels du foyer, les garanties des achats, et les dates que Rubaro connaît déjà : dernières mensualités des
crédits, paiements en plusieurs fois, dépenses prévues, charges qui ne tombent pas tous les mois. Le tout se lit sur un
an et s'exporte vers l'agenda du téléphone ou du PC (fichier .ics).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import actions, cagnotte, credits, echeancier
from .a_venir import jour_du_mois, mois_plus
from .argent import en_euros
from .db import transaction
from .echeancier import plus_mois

RYTHMES = {0: "Une seule fois", 1: "Tous les mois", 2: "Tous les 2 mois", 3: "Tous les 3 mois", 6: "Tous les 6 mois",
           12: "Tous les ans", 24: "Tous les 2 ans"}
AVANT = {0: "Le jour même", 1: "La veille", 3: "3 jours avant", 7: "Une semaine avant", 14: "Deux semaines avant",
         30: "Un mois avant", 60: "Deux mois avant"}
HORIZON = 12                 # mois : ce qui est montré et exporté
FIN_DE_GARANTIE = 30         # jours : on prévient avant la fin
GENRES = {"rappel": "Mes rappels", "garantie": "Fins de garantie", "credit": "Fins de crédits",
          "plusieurs-fois": "Paiements en plusieurs fois", "depense": "Dépenses prévues",
          "charge": "Charges qui ne tombent pas tous les mois"}


# ---------------------------------------------------------------------------------------------------- saisie

def _texte(valeur, maxi: int, vide: str = "") -> str:
    texte = " ".join(str(valeur or "").split())
    if not texte and vide:
        raise ValueError(vide)
    if len(texte) > maxi:
        raise ValueError(f"{maxi} caractères au plus.")
    return texte


def _jour(valeur, quoi: str) -> str:
    try:
        if not isinstance(valeur, str) or len(valeur) != 10:
            raise ValueError
        jour = date.fromisoformat(valeur)
    except ValueError:
        raise ValueError(f"Donne {quoi}.") from None
    if not 1990 <= jour.year <= 2100:
        raise ValueError(f"Vérifie {quoi}.")
    return valeur


def _montant(valeur) -> int | None:
    if valeur in (None, 0):
        return None
    if type(valeur) is not int or valeur < 0:
        raise ValueError("Le montant doit être positif.")
    return valeur


def enregistrer(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, titre: str, depart: str,
                rythme: int = 0, avant: int = 7, montant: int | None = None, note: str = "",
                pour_id: int | None = None) -> int:
    """Crée (id None) ou modifie un rappel. Changer sa date ou son rythme le remet à faire."""
    valeurs = {"titre": _texte(titre, 80, "Dis ce qu'il faut faire."), "depart": _jour(depart, "une date"),
               "rythme": rythme, "avant": avant, "montant": _montant(montant), "note": _texte(note, 300),
               "pour_id": pour_id}
    if rythme not in RYTHMES or avant not in AVANT:
        raise ValueError("Choisis un rythme et un délai de la liste.")
    with transaction(conn):
        if pour_id is not None and not conn.execute("SELECT 1 FROM personnes WHERE id = ?", (pour_id,)).fetchone():
            raise ValueError("Cette personne n'existe plus.")
        if id is None:
            id = conn.execute("INSERT INTO rappels (titre, depart, rythme, avant, montant, note, pour_id, cree_par)"
                              " VALUES (:titre, :depart, :rythme, :avant, :montant, :note, :pour_id, :par)",
                              {**valeurs, "par": personne_id}).lastrowid
            actions.noter(conn, personne_id, "rappel créé", valeurs["titre"])
        else:
            n = conn.execute("UPDATE rappels SET titre = :titre, avant = :avant, montant = :montant, note = :note,"
                             " pour_id = :pour_id, fait = CASE WHEN depart = :depart AND rythme = :rythme THEN fait END,"
                             " depart = :depart, rythme = :rythme WHERE id = :id", {**valeurs, "id": id}).rowcount
            if not n:
                raise ValueError("Ce rappel n'existe plus.")
            actions.noter(conn, personne_id, "rappel modifié", valeurs["titre"])
    return id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    _supprimer(conn, personne_id, "rappels", "titre", id, "rappel supprimé")


def _supprimer(conn, personne_id, table: str, nom: str, id: int, quoi: str) -> None:
    with transaction(conn):
        ligne = conn.execute(f"SELECT {nom} FROM {table} WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute(f"DELETE FROM {table} WHERE id = ?", (id,))
            actions.noter(conn, personne_id, quoi, ligne[0])


def _fois(r, k: int) -> date:
    """La date de rang `k` (0 : la première)."""
    return plus_mois(date.fromisoformat(r["depart"]), k * r["rythme"])


def _rang(r, jour: str) -> int:
    """Le rang de la première date après `jour` (1 au plus pour un rappel unique)."""
    k = 0
    while _fois(r, k).isoformat() <= jour:
        k += 1
        if not r["rythme"]:
            break
    return k


def _a_faire(r, aujourdhui: date) -> int | None:
    """Le rang de la date à faire : la première après la dernière faite. Si plusieurs sont passées sans être cochées,
    seule la plus récente compte. None : un rappel unique déjà fait."""
    k = _rang(r, r["fait"]) if r["fait"] else 0
    if not r["rythme"]:
        return None if k else 0
    return max(k, _rang(r, aujourdhui.isoformat()) - 1)


def faire(conn: sqlite3.Connection, personne_id: int | None, id: int, aujourdhui: date, fait: bool = True) -> None:
    """« Fait » : passe à la fois suivante (ou termine le rappel). `fait` faux : revient à la fois d'avant."""
    with transaction(conn):
        r = conn.execute("SELECT * FROM rappels WHERE id = ?", (id,)).fetchone()
        if r is None:
            raise ValueError("Ce rappel n'existe plus.")
        k = _a_faire(r, aujourdhui) if fait else (_rang(r, r["fait"]) if r["fait"] else 0) - 2
        if fait and k is None:
            return
        conn.execute("UPDATE rappels SET fait = ? WHERE id = ?", (_fois(r, k).isoformat() if k >= 0 else None, id))
        actions.noter(conn, personne_id, "rappel fait" if fait else "rappel à refaire", r["titre"])


def enregistrer_garantie(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, objet: str, achat: str,
                         mois: int, montant: int | None = None, vendeur: str = "", note: str = "",
                         operation_id: int | None = None) -> int:
    valeurs = {"objet": _texte(objet, 80, "Dis ce qui est garanti."), "achat": _jour(achat, "la date d'achat"),
               "mois": mois, "montant": _montant(montant), "vendeur": _texte(vendeur, 80), "note": _texte(note, 300),
               "operation_id": operation_id}
    if type(mois) is not int or not 1 <= mois <= 360:
        raise ValueError("La garantie dure de 1 mois à 30 ans.")
    with transaction(conn):
        if operation_id is not None and not conn.execute("SELECT 1 FROM operations WHERE id = ?",
                                                         (operation_id,)).fetchone():
            raise ValueError("Cette opération n'existe plus.")
        if id is None:
            id = conn.execute("INSERT INTO garanties (objet, achat, mois, montant, vendeur, note, operation_id, cree_par)"
                              " VALUES (:objet, :achat, :mois, :montant, :vendeur, :note, :operation_id, :par)",
                              {**valeurs, "par": personne_id}).lastrowid
        elif not conn.execute("UPDATE garanties SET objet = :objet, achat = :achat, mois = :mois, montant = :montant,"
                              " vendeur = :vendeur, note = :note, operation_id = :operation_id WHERE id = :id",
                              {**valeurs, "id": id}).rowcount:
            raise ValueError("Cette garantie n'existe plus.")
        actions.noter(conn, personne_id, "garantie", valeurs["objet"])
    return id


def supprimer_garantie(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    _supprimer(conn, personne_id, "garanties", "objet", id, "garantie supprimée")


def garantie_de(conn: sqlite3.Connection, operation_id: int) -> dict:
    """La garantie de cet achat si elle existe, sinon de quoi la saisir : deux ans, comme la garantie légale."""
    ligne = conn.execute("SELECT * FROM garanties WHERE operation_id = ?", (operation_id,)).fetchone()
    if ligne:
        return dict(ligne)
    op = conn.execute("SELECT date, libelle, montant FROM operations WHERE id = ?", (operation_id,)).fetchone()
    if op is None:
        raise ValueError("Cette opération n'existe plus.")
    return {"id": None, "objet": "", "achat": op["date"][:10], "mois": 24, "montant": op["montant"],
            "vendeur": op["libelle"][:80], "note": "", "operation_id": operation_id}


# ------------------------------------------------------------------------------------------- lecture

def garanties(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    """Celles qui courent, la plus proche de sa fin d'abord, puis celles qui sont finies."""
    sortie = []
    for g in conn.execute("SELECT * FROM garanties").fetchall():
        achat, fin = date.fromisoformat(g["achat"]), plus_mois(date.fromisoformat(g["achat"]), g["mois"])
        reste = (fin - aujourdhui).days
        sortie.append({**dict(g), "fin": fin.isoformat(), "jours": reste, "finie": reste < 0,
                       "bientot": 0 <= reste <= FIN_DE_GARANTIE,
                       "part": min(max((aujourdhui - achat).days / max((fin - achat).days, 1), 0), 1)})
    return sorted(sortie, key=lambda g: (g["finie"], g["fin"] if not g["finie"] else "", -g["jours"], g["id"]))


def _evenement(genre: str, quoi: str, titre: str, jour: str, *, montant=None, detail="", lien="", **autres) -> dict:
    """`jour` : AAAA-MM-JJ, ou AAAA-MM quand seul le mois est connu."""
    return {"cle": f"{genre}:{quoi}:{jour}", "genre": genre, "titre": titre, "date": jour, "montant": montant,
            "detail": detail, "lien": lien, "id": None, "retard": False, "bientot": False, **autres}


def _des_rappels(conn, aujourdhui: date, jusqu_a: str) -> list[dict]:
    sortie = []
    for r in conn.execute("SELECT r.*, p.nom AS pour FROM rappels r LEFT JOIN personnes p ON p.id = r.pour_id").fetchall():
        premier = k = _a_faire(r, aujourdhui)
        while k is not None and (jour := _fois(r, k)).isoformat() <= jusqu_a:
            a_faire = k == premier                      # seule la prochaine fois se coche et prévient
            sortie.append(_evenement("rappel", str(r["id"]), r["titre"], jour.isoformat(), montant=r["montant"],
                                     detail=r["note"], id=r["id"], pour=r["pour"], a_faire=a_faire,
                                     repete=RYTHMES[r["rythme"]] if r["rythme"] else "",
                                     retard=a_faire and jour < aujourdhui,
                                     bientot=a_faire and jour <= aujourdhui + timedelta(days=r["avant"])))
            k += 1
            if not r["rythme"]:
                break
    return sortie


def _connues(conn, aujourdhui: date, mois: list[tuple[int, int]], toutes_les_charges: bool) -> list[dict]:
    """Ce que Rubaro sait déjà, sans saisie."""
    sortie, cles = [], {f"{a:04d}-{m:02d}" for a, m in mois}
    if conn.execute("SELECT 1 FROM credits LIMIT 1").fetchone():
        for liberation in credits.calculer(conn, aujourdhui)["liberations"]:
            if liberation["mois"] in cles:
                sortie += [_evenement("credit", str(c["id"]), f"Dernière mensualité : {c['nom']}", liberation["mois"],
                                      montant=c["mensualite"], detail="une mensualité de moins ensuite",
                                      lien="#/credits") for c in liberation["credits"]]
    for e in cagnotte.a_payer(conn, aujourdhui):
        if e["mois"] in cles:
            sortie.append(_evenement("depense", str(e["depense_id"]), e["libelle"], e["mois"], montant=e["montant"],
                                     lien="#/charges"))
    connues, charges = echeancier.periodicites(conn), {}
    for c in conn.execute("SELECT id, periodicite, premier_mois FROM charges"):
        charges[c["id"]] = echeancier.rythme(connues.get(c["periodicite"]), c["premier_mois"])
    fixees = echeancier.echeances_fixees(conn)
    for a, m in mois:
        for e in echeancier.du_au_mois(conn, a, m, quoi="charges", pour="projection"):
            jour = jour_du_mois(a, m, e.jour).isoformat() if e.jour else f"{a:04d}-{m:02d}"
            if jour < aujourdhui.isoformat()[:len(jour)]:
                continue
            if e.origine == "echelonne":
                sortie.append(_evenement("plusieurs-fois", str(e.id), e.libelle.removeprefix("Échelonné : "), jour,
                                         montant=e.montant, lien="#/echelonnes"))
            elif e.origine == "charge" and (toutes_les_charges or charges[e.id].pas > 1 and e.id not in fixees):
                sortie.append(_evenement("charge", str(e.id), e.libelle, jour, montant=e.montant, detail=e.categorie,
                                         lien="#/charges"))
    return sortie


def dates(conn: sqlite3.Connection, aujourdhui: date, *, toutes_les_charges: bool = False) -> list[dict]:
    """Les dates à venir, jusqu'à un an devant ; les rappels en retard d'abord. Une date connue au mois près (AAAA-MM)
    passe après les jours précis de ce mois."""
    mois = [mois_plus(aujourdhui.year, aujourdhui.month, k) for k in range(HORIZON + 1)]
    jusqu_a = plus_mois(aujourdhui, HORIZON).isoformat()
    sortie = _des_rappels(conn, aujourdhui, jusqu_a) + _connues(conn, aujourdhui, mois, toutes_les_charges)
    for g in garanties(conn, aujourdhui):
        if not g["finie"]:
            sortie.append(_evenement("garantie", str(g["id"]), f"Fin de garantie : {g['objet']}", g["fin"],
                                     detail=g["vendeur"], bientot=g["bientot"]))
    return sorted((e for e in sortie if e["date"][:7] <= jusqu_a[:7]),
                  key=lambda e: (e["date"].ljust(10, "~"), e["titre"], e["cle"]))


def calculer(conn: sqlite3.Connection, aujourdhui: date) -> dict:
    faits = [{"id": r["id"], "titre": r["titre"], "date": r["depart"]} for r in conn.execute(
        "SELECT * FROM rappels WHERE rythme = 0 AND fait IS NOT NULL ORDER BY depart DESC, id DESC LIMIT 20")]
    return {"dates": dates(conn, aujourdhui), "garanties": garanties(conn, aujourdhui), "faits": faits,
            "rappels": [dict(r) for r in conn.execute("SELECT * FROM rappels ORDER BY id")],
            "personnes": [dict(r) for r in conn.execute("SELECT id, nom FROM personnes ORDER BY id")],
            "rythmes": list(RYTHMES.items()), "avant": list(AVANT.items()), "genres": GENRES}


# ------------------------------------------------------------------------------------------- agenda

def _echapper(texte: str) -> str:
    return texte.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _plier(ligne: str) -> str:
    """Une ligne d'un .ics tient sur 75 octets : la suite commence par une espace."""
    morceaux, courant = [], ""
    for c in ligne:
        if len((courant + c).encode()) > (75 if not morceaux else 74):
            morceaux.append(courant)
            courant = ""
        courant += c
    return "\r\n ".join([*morceaux, courant])


def agenda(conn: sqlite3.Connection, aujourdhui: date, *, genres: set[str], montants: bool = False,
           toutes_les_charges: bool = False) -> str:
    """Les dates à venir des `genres` voulus, en fichier d'agenda (RFC 5545) : des journées entières. Un même rendez-vous
    garde son identifiant d'un export à l'autre : l'importer à nouveau le met à jour au lieu de le doubler. Les montants
    n'y sont que sur demande : un agenda est souvent partagé."""
    avant = {r["id"]: r["avant"] for r in conn.execute("SELECT id, avant FROM rappels")}
    horodatage = f"{aujourdhui:%Y%m%d}T000000Z"
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Pecule//Rappels//FR", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", "X-WR-CALNAME:Rubaro"]
    for e in dates(conn, aujourdhui, toutes_les_charges=toutes_les_charges):
        if e["genre"] not in genres:
            continue
        jour = date.fromisoformat(e["date"] if len(e["date"]) == 10 else f"{e['date']}-01")
        description = [e["detail"], "Dans le mois, jour non connu." if len(e["date"]) == 7 else ""]
        titre = e["titre"] + (f" ({en_euros(e['montant'])})" if montants and e["montant"] else "")
        lignes += ["BEGIN:VEVENT", f"UID:{e['cle'].replace(':', '-')}@pecule", f"DTSTAMP:{horodatage}",
                   f"DTSTART;VALUE=DATE:{jour:%Y%m%d}", f"DTEND;VALUE=DATE:{jour + timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{_echapper(titre)}", "TRANSP:TRANSPARENT"]
        texte = "\n".join(t for t in description if t)
        if texte:
            lignes.append(f"DESCRIPTION:{_echapper(texte)}")
        if e["genre"] == "rappel":
            lignes += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_echapper(titre)}",
                       f"TRIGGER:-P{avant[e['id']]}D" if avant[e["id"]] else "TRIGGER:PT9H", "END:VALARM"]
        lignes.append("END:VEVENT")
    lignes.append("END:VCALENDAR")
    return "\r\n".join(_plier(l) for l in lignes) + "\r\n"
