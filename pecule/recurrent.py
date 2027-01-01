"""Charges et revenus récurrents : la liste, la saisie, le coût annuel et la synthèse par catégorie
(docs/reference/recurrent.md § 1 et 2). Les paiements échelonnés comptent dans la synthèse pour leurs échéances de
l'année (ils n'occupent plus de ligne de charge).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from . import actions, credits, doublons, surveillance
from .argent import diviser
from .db import en_lecture_seule, sans_accents, transaction
from .doublons import normaliser
from .echeancier import (annees_des_montants, du, echeances_echelonne, echeances_fixees, libelle_echelonne,
                         mois_prevus, montant_revenu, periodicites, primes_prevues, rythme)

QUOI = ("charges", "revenus")
MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
CHAMPS = {
    "charges": ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire", "projection",
                "prevision", "libelle_bancaire", "premier_mois", "livret_id", "fin_avec_credit"),
    "revenus": ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire",
                "projection", "variable", "libelle_bancaire"),
}
# Ce qu'une ligne lue contient en plus de ses champs : renvoyé tel quel par l'interface, ignoré à l'écriture.
LECTURE_SEULE = {"id", "doublon_verifie", "ordre", "cree_par", "cree_le", "modifie_par", "modifie_le", "cree_par_nom",
                 "modifie_par_nom", "occurrences", "cout_annuel", "cout_mensuel", "alertes", "mois_prevus", "primes_prevues",
                 "mois_repris_de", "credit", "suspendue_le", "reprise", "suspendue_motif", "echeancier"}
_NOM = {"charges": ("charge", "La charge"), "revenus": ("revenu", "Le revenu")}


def _quoi(quoi: str) -> str:
    if quoi not in QUOI:
        raise ValueError(f"Récurrent : quoi = charges ou revenus, pas « {quoi} ».")
    return quoi


def cout_annuel(montant: int | None, occurrences: int | None) -> int | None:
    """Montant par échéance × occurrences par an ; vide si l'un manque."""
    if montant is None or not occurrences:
        return None
    return montant * occurrences


def _echeancier(ligne: dict, fixees: dict[str, list[dict]] | None, periodicite: dict | None) -> dict | None:
    """L'échéancier en cours (ou à venir) d'une charge : ses échéances et ce que coûte son année, celle de la dernière.
    None s'il n'y en a pas, ou si son année est passée."""
    if not fixees or int(max(fixees)[:4]) < date.today().year:
        return None
    annee, r = int(max(fixees)[:4]), rythme(periodicite, ligne["premier_mois"])
    mois = {m: fixees.get(f"{annee}-{m:02d}") for m in range(1, 13)}
    total = sum(sum(e["montant"] for e in du_mois) if du_mois is not None
                else (ligne["montant"] or 0) * du(r, m) for m, du_mois in mois.items())
    return {"annee": annee, "total": total, "echeances": [e for du_mois in mois.values() for e in du_mois or []]}


def lister(conn: sqlite3.Connection, quoi: str, *, annee: int | None = None) -> list[dict]:
    """Les charges ou les revenus, avec leur coût annuel. Celui d'un revenu irrégulier se compte mois par mois sur
    l'année `annee` (par défaut, l'année en cours) : le montant prévu du mois, ou à défaut le montant habituel."""
    connues = periodicites(conn)
    alertes = doublons.alertes(conn) if quoi == "charges" else {}
    liens = credits.charges_liees(conn, date.today()) if quoi == "charges" else {}
    if quoi == "charges" and retirer_credits_termines(conn, liens):
        liens = credits.charges_liees(conn, date.today())
    annee = annee or date.today().year
    prevus = mois_prevus(conn, annee) if quoi == "revenus" else {}
    primes = primes_prevues(conn, annee) if quoi == "revenus" else {}
    origines = annees_des_montants(conn, annee) if quoi == "revenus" else {}
    reprises = _reprises(conn) if quoi == "charges" else {}
    fixees = echeances_fixees(conn) if quoi == "charges" else {}
    lignes = []
    for r in conn.execute(f"SELECT t.*, pc.nom AS cree_par_nom, pm.nom AS modifie_par_nom FROM {_quoi(quoi)} t"
                          " LEFT JOIN personnes pc ON pc.id = t.cree_par LEFT JOIN personnes pm ON pm.id = t.modifie_par"
                          " ORDER BY t.ordre, t.id"):
        ligne = dict(r)
        periodicite = connues.get(ligne["periodicite"])
        ligne["occurrences"] = periodicite["occurrences"] if periodicite else None
        ligne["cout_annuel"] = cout_annuel(ligne["montant"], ligne["occurrences"])
        if quoi == "revenus":
            du_revenu = prevus.get(ligne["id"], {})
            ligne["mois_prevus"] = [du_revenu.get(m) for m in range(1, 13)]
            ligne["primes_prevues"] = [primes.get(ligne["id"], {}).get(m) for m in range(1, 13)]
            origine = origines.get(ligne["id"])
            ligne["mois_repris_de"] = origine if origine != annee else None
            if ligne["variable"] and du_revenu:
                ligne["cout_annuel"] = sum(montant_revenu(ligne, m, du_revenu, connues) for m in range(1, 13))
        if quoi == "charges":
            ligne["echeancier"] = _echeancier(ligne, fixees.get(ligne["id"]), periodicite)
            if ligne["echeancier"]:
                ligne["cout_annuel"] = ligne["echeancier"]["total"]
        ligne["cout_mensuel"] = None if ligne["cout_annuel"] is None else diviser(ligne["cout_annuel"], 12)
        if quoi == "charges":
            ligne["alertes"] = alertes.get(ligne["id"], [])
            ligne["credit"] = liens.get(ligne["id"])
            ligne["reprise"] = reprises.get(ligne["id"])
        for case in ("projection", "prevision", "doublon_verifie", "variable", "fin_avec_credit"):
            if case in ligne:
                ligne[case] = bool(ligne[case])
        lignes.append(ligne)
    return lignes


def _reprises(conn: sqlite3.Connection) -> dict[int, dict]:
    """Charge en pause → son dernier prélèvement trouvé au journal après la date de la pause (l'abonnement a repris :
    il est temps de la réactiver). Rien à chercher sans charge en pause."""
    pauses = dict(conn.execute("SELECT id, suspendue_le FROM charges WHERE suspendue_le IS NOT NULL").fetchall())
    if not pauses:
        return {}
    resultat = {}
    for charge_id, prelevements in surveillance.rattacher(conn).items():
        apres = [p for p in prelevements if charge_id in pauses and p["date"] > pauses[charge_id]]
        if apres:
            resultat[charge_id] = {"date": apres[-1]["date"], "montant": apres[-1]["montant"]}
    return resultat


def suspendre(conn: sqlite3.Connection, personne_id: int | None, id: int, pause: bool, *,
              aujourdhui: date | None = None) -> None:
    """Met une charge en pause (elle sort des calculs, garde ses réglages) ou la réactive. Réactivée à la main, une
    charge retirée à la fin de son crédit ne l'est plus d'elle-même (sinon elle repartirait aussitôt en pause)."""
    with transaction(conn):
        ligne = conn.execute("SELECT libelle FROM charges WHERE id = ?", (id,)).fetchone()
        if ligne is None:
            raise ValueError("La charge n'existe plus.")
        jour = (aujourdhui or date.today()).isoformat() if pause else None
        conn.execute(f"UPDATE charges SET suspendue_le = ?, suspendue_motif = '',"
                     f" fin_avec_credit = CASE WHEN ? THEN fin_avec_credit ELSE 0 END,"
                     f" modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?", (jour, pause, personne_id, id))
        actions.noter(conn, personne_id, "charge mise en pause" if pause else "charge réactivée", ligne["libelle"])


def retirer_credits_termines(conn: sqlite3.Connection, liens: dict[int, dict], *,
                             aujourdhui: date | None = None) -> int:
    """Les charges cochées « retirer à la fin du crédit » dont le crédit est soldé passent en pause (motif
    « credit ») : elles sortent des calculs et restent là, réactivables. Celles parties ainsi reviennent si leur crédit
    n'est plus soldé (remboursement anticipé supprimé ou corrigé), à condition que sa mensualité soit bien la leur (un
    autre crédit du même organisme ne les réveille pas). Rend le nombre de charges changées."""
    termines = [i for i, l in liens.items() if l.get("termine")]
    parties = conn.execute("SELECT id, libelle, montant FROM charges WHERE suspendue_le IS NOT NULL"
                           " AND suspendue_motif = 'credit'").fetchall()
    reviennent = [r for r in parties if (l := liens.get(r["id"])) and not l["termine"] and r["montant"]
                  and abs(l["mensualite"] - r["montant"]) * 10 <= r["montant"]]
    if not (termines or reviennent) or en_lecture_seule(conn):
        return 0
    jour = (aujourdhui or date.today()).isoformat()
    n = 0
    with transaction(conn):
        for r in conn.execute(f"SELECT id, libelle FROM charges WHERE fin_avec_credit = 1 AND suspendue_le IS NULL"
                              f" AND id IN ({', '.join('?' * len(termines))})", termines).fetchall():
            conn.execute("UPDATE charges SET suspendue_le = ?, suspendue_motif = 'credit' WHERE id = ?", (jour, r["id"]))
            actions.noter(conn, None, "charge retirée : crédit terminé", r["libelle"])
            n += 1
        for r in reviennent:
            conn.execute("UPDATE charges SET suspendue_le = NULL, suspendue_motif = '' WHERE id = ?", (r["id"],))
            actions.noter(conn, None, "charge revenue : crédit pas encore soldé", r["libelle"])
            n += 1
    return n


def _entier(valeur, nom: str, bas: int, haut: int | None) -> int | None:
    if valeur is None or valeur == "":
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < bas or (haut is not None and valeur > haut):
        borne = f"de {bas} à {haut}" if haut is not None else f"positif"
        raise ValueError(f"Le {nom} va {borne}." if haut is not None else f"Le {nom} doit être {borne}.")
    return valeur


def _valider(conn: sqlite3.Connection, champ: str, valeur) -> object:
    if champ == "libelle":
        texte = " ".join(str(valeur or "").split())
        if not texte:
            raise ValueError("Donne un libellé.")
        return texte
    if champ == "montant":
        return _entier(valeur, "montant (en centimes)", 0, None)
    if champ == "jour":
        return _entier(valeur, "jour de prélèvement", 1, 31)
    if champ == "premier_mois":
        return _entier(valeur, "1er mois", 1, 12)
    if champ in ("projection", "prevision", "variable", "fin_avec_credit"):
        if not isinstance(valeur, bool) and valeur not in (0, 1):
            raise ValueError(f"« {champ.capitalize()} » vaut oui ou non.")
        return int(valeur)
    if champ == "periodicite":
        nom = str(valeur or "").strip()
        if nom and not conn.execute("SELECT 1 FROM periodicites WHERE nom = ?", (nom,)).fetchone():
            raise ValueError(f"Périodicité inconnue : « {nom} ». Ajoute-la dans Réglages → Périodicités.")
        return nom
    if champ == "livret_id":
        if valeur is None or valeur == "":
            return None
        if isinstance(valeur, bool) or not isinstance(valeur, int) or not conn.execute(
                "SELECT 1 FROM livrets WHERE id = ?", (valeur,)).fetchone():
            raise ValueError("Ce livret n'existe plus.")
        return valeur
    if champ == "commentaire":
        return str(valeur or "").strip()
    return " ".join(str(valeur or "").split())


def enregistrer(conn: sqlite3.Connection, personne_id: int | None, quoi: str, *, id: int | None, champs: dict) -> int:
    """Crée (id None) ou modifie une charge ou un revenu ; une modification ne touche que les champs donnés."""
    permis = CHAMPS[_quoi(quoi)]
    inconnus = [c for c in champs if c not in permis and c not in LECTURE_SEULE]
    if inconnus:
        raise ValueError(f"Champ inconnu : {', '.join(inconnus)}.")
    valeurs = {c: _valider(conn, c, v) for c, v in champs.items() if c in permis}
    nom, article = _NOM[quoi]
    with transaction(conn):
        if id is None:
            if "libelle" not in valeurs:
                raise ValueError("Donne un libellé.")
            ordre = conn.execute(f"SELECT coalesce(max(ordre), 0) + 1 FROM {quoi}").fetchone()[0]
            colonnes = [*valeurs, "ordre", "cree_par"]
            id = conn.execute(f"INSERT INTO {quoi} ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                              (*valeurs.values(), ordre, personne_id)).lastrowid
            actions.noter(conn, personne_id, f"{nom} créé{'e' if quoi == 'charges' else ''}", valeurs["libelle"])
            return id
        if not valeurs:
            return id
        affectations = ", ".join(f"{c} = ?" for c in valeurs)
        if quoi == "charges":
            _abandonner_l_echeancier(conn, id, valeurs)
        if conn.execute(f"UPDATE {quoi} SET {affectations}, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                        (*valeurs.values(), personne_id, id)).rowcount == 0:
            raise ValueError(f"{article} n'existe plus.")
        libelle = conn.execute(f"SELECT libelle FROM {quoi} WHERE id = ?", (id,)).fetchone()[0]
        actions.noter(conn, personne_id, f"{nom} modifié{'e' if quoi == 'charges' else ''}", libelle)
    return id


def _abandonner_l_echeancier(conn: sqlite3.Connection, id: int, valeurs: dict) -> None:
    """Un montant ou un rythme changé à la main l'emporte sur l'échéancier lu dans une facture."""
    avant = conn.execute("SELECT montant, jour, periodicite, premier_mois FROM charges WHERE id = ?", (id,)).fetchone()
    if avant and any(c in valeurs and valeurs[c] != avant[c] for c in avant.keys()):
        conn.execute("DELETE FROM charges_echeances WHERE charge_id = ?", (id,))


def supprimer(conn: sqlite3.Connection, personne_id: int | None, quoi: str, id: int) -> None:
    nom, _ = _NOM[_quoi(quoi)]
    with transaction(conn):
        ligne = conn.execute(f"SELECT libelle FROM {quoi} WHERE id = ?", (id,)).fetchone()
        if ligne:
            conn.execute(f"DELETE FROM {quoi} WHERE id = ?", (id,))
            actions.noter(conn, personne_id, f"{nom} supprimé{'e' if quoi == 'charges' else ''}", ligne["libelle"])


def synthese(conn: sqlite3.Connection, annee: int) -> dict:
    """Le socle des charges de l'année : coût annuel des charges, plus les échéances d'échelonnés qui tombent dans
    l'année ; par catégorie (décroissant) et les douze plus lourdes. Les charges en pause n'y comptent pas."""
    postes = [{"libelle": c["libelle"], "categorie": c["categorie"], "annuel": c["cout_annuel"] or 0,
               "origine": "charge"} for c in lister(conn, "charges") if not c["suspendue_le"]]
    for e in conn.execute("SELECT * FROM echelonnes ORDER BY premiere_echeance, id"):
        annuel = sum(m for jour, m in echeances_echelonne(dict(e)) if jour.year == annee)
        if annuel:
            postes.append({"libelle": libelle_echelonne(dict(e)), "categorie": e["categorie"], "annuel": annuel,
                           "origine": "echelonne"})
    total = sum(p["annuel"] for p in postes)
    par_categorie: dict[str, int] = {}
    for p in postes:
        par_categorie[p["categorie"]] = par_categorie.get(p["categorie"], 0) + p["annuel"]
    return {"total_annuel": total, "total_mensuel": diviser(total, 12),
            "par_categorie": [{"categorie": c, "annuel": a} for c, a in
                              sorted(par_categorie.items(), key=lambda x: (-x[1], x[0])) if a],
            "plus_lourdes": sorted((p for p in postes if p["annuel"]), key=lambda p: -p["annuel"])[:12]}


def charges_fixes_annuelles(conn: sqlite3.Connection, annee: int) -> int:
    return synthese(conn, annee)["total_annuel"]


def total_revenus_annuel(conn: sqlite3.Connection) -> int:
    return sum(r["cout_annuel"] or 0 for r in lister(conn, "revenus"))


# ------------------------------------------------------------------ revenus irréguliers

def _revenu(conn: sqlite3.Connection, id: int) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM revenus WHERE id = ?", (id,)).fetchone()
    if r is None:
        raise ValueError("Le revenu n'existe plus.")
    return r


def mois_du_revenu(conn: sqlite3.Connection, id: int, annee: int) -> dict:
    """Les montants prévus d'un revenu pour l'année (None : le mois reprend le montant habituel), et l'année d'où ils
    viennent si celle-ci n'a pas encore les siens (repris_de)."""
    r = _revenu(conn, id)
    du_revenu = mois_prevus(conn, annee).get(id, {})
    primes = primes_prevues(conn, annee).get(id, {})
    origine = annees_des_montants(conn, annee).get(id)
    return {"id": id, "annee": annee, "repris_de": origine if origine != annee else None,
            "variable": bool(r["variable"]), "habituel": r["montant"],
            "montants": [du_revenu.get(m) for m in range(1, 13)], "primes": [primes.get(m) for m in range(1, 13)]}


def enregistrer_mois(conn: sqlite3.Connection, personne_id: int | None, id: int, annee: int,
                     montants: list, primes: list | None = None) -> None:
    """Remplace les douze montants prévus de l'année (centimes ; None efface le mois, 0 : rien ce mois-là). Tout
    effacer alors qu'une année d'avant a les siens garde le montant habituel en janvier : sans aucun montant, l'année
    reprendrait ceux d'avant.
    `primes` : la part de chaque montant qui est une prime (None : pas dit). Une prime sans montant du mois s'ajoute au
    montant habituel."""
    primes = [None] * 12 if primes is None else primes
    if any(not isinstance(x, list) or len(x) != 12 for x in (montants, primes)):
        raise ValueError("Il faut douze montants, de janvier à décembre.")
    for m in [*montants, *primes]:
        if m is not None and (isinstance(m, bool) or not isinstance(m, int) or m < 0):
            raise ValueError("Un montant du mois est un nombre de centimes positif (ou vide).")
    if isinstance(annee, bool) or not isinstance(annee, int) or not 1900 <= annee <= 2999:
        raise ValueError("Année invalide.")
    with transaction(conn):
        revenu = _revenu(conn, id)
        libelle = revenu["libelle"]
        montants = [(revenu["montant"] or 0) + p if m is None and p else m for m, p in zip(montants, primes)]
        for i, (m, p) in enumerate(zip(montants, primes), start=1):
            if m is not None and p is not None and p > m:
                raise ValueError(f"La prime du mois {i} dépasse le total du mois : le montant du mois est le salaire"
                                 " et la prime réunis.")
        if all(m is None for m in montants) and conn.execute(
                "SELECT 1 FROM revenus_mois WHERE revenu_id = ? AND annee < ?", (id, annee)).fetchone():
            montants = [revenu["montant"] or 0, *montants[1:]]
        conn.execute("DELETE FROM revenus_mois WHERE revenu_id = ? AND annee = ?", (id, annee))
        conn.executemany("INSERT INTO revenus_mois (revenu_id, annee, mois, montant, prime) VALUES (?, ?, ?, ?, ?)",
                         [(id, annee, m, v, p) for m, (v, p) in enumerate(zip(montants, primes), start=1)
                          if v is not None])
        actions.noter(conn, personne_id, "revenu : montants du mois", f"{libelle} ({annee})")


def reel_du_revenu(conn: sqlite3.Connection, id: int, annee: int, aujourd_hui: date, *,
                   libelle_bancaire: str | None = None) -> dict:
    """Ce que le journal a réellement reçu pour ce revenu, mois par mois, sur les mois finis de l'année (None : mois
    pas encore fini). Les opérations retenues : celles dont le libellé contient le libellé bancaire du revenu ; sans
    libellé bancaire, celles de sa catégorie (et sous-catégorie), si aucun autre revenu ne la partage. Un libellé
    bancaire donné (celui qu'on tape dans le formulaire, pas encore enregistré) remplace celui du revenu."""
    r = _revenu(conn, id)
    finis = 12 if annee < aujourd_hui.year else (aujourd_hui.month - 1 if annee == aujourd_hui.year else 0)
    cle = (r["libelle_bancaire"] if libelle_bancaire is None else libelle_bancaire or "").strip()
    devine = None
    if not cle and r["categorie"]:
        voisins = conn.execute("SELECT id, montant FROM revenus WHERE categorie = ? AND sous_categorie = ?",
                               (r["categorie"], r["sous_categorie"])).fetchall()
        if len(voisins) > 1:
            devine = cle = _deviner_libelle(conn, r, voisins, annee)
            if not cle:
                raise ValueError(f"Un autre revenu est classé lui aussi en « {r['categorie']} » : indique le libellé"
                                 " bancaire de celui-ci (un mot du virement, le nom de l'employeur par exemple) pour"
                                 " les distinguer.")
    if cle:
        condition, valeurs = "sans_accents(libelle) LIKE ?", [f"%{sans_accents(cle)}%"]
        critere = f"libellé contenant « {cle} »"
    elif r["categorie"]:
        condition, valeurs = "categorie = ?", [r["categorie"]]
        critere = f"catégorie « {r['categorie']}"
        if r["sous_categorie"]:
            condition += " AND sous_categorie = ?"
            valeurs.append(r["sous_categorie"])
            critere += f" › {r['sous_categorie']}"
        critere += " »"
    else:
        raise ValueError("Indique le libellé bancaire du revenu (un mot du virement) ou sa catégorie pour le retrouver"
                         " dans le journal.")
    par_mois = {m: (n, total) for m, n, total in conn.execute(
        f"SELECT CAST(substr(date, 6, 2) AS INTEGER), count(*), sum(montant) FROM operations WHERE type = 'Revenu'"
        f" AND date >= ? AND date < ? AND {condition} GROUP BY 1",
        (f"{annee}-01-01", f"{annee + 1}-01-01", *valeurs))}
    montants = [par_mois.get(m, (0, 0))[1] if m <= finis else None for m in range(1, 13)]
    return {"id": id, "annee": annee, "montants": montants, "critere": critere, "devine": devine,
            "operations": sum(n for m, (n, _) in par_mois.items() if m <= finis)}


_MOIS_LIBELLES = {"JANVIER", "FEVRIER", "MARS", "AVRIL", "JUIN", "JUILLET", "AOUT", "SEPTEMBRE", "OCTOBRE",
                  "NOVEMBRE", "DECEMBRE", "JANV", "FEVR", "SEPT", "NOVE", "DECE"}


def _deviner_libelle(conn: sqlite3.Connection, r: sqlite3.Row, voisins: list, annee: int) -> str | None:
    """Plusieurs revenus partagent la catégorie de `r` (deux salaires) : le mot des virements propre à celui-ci.
    Chaque virement de la catégorie va au revenu dont le montant habituel est le plus proche ; un mot retenu revient
    au moins deux fois et ses virements vont, aux trois quarts au moins, à `r`. Le plus fréquent l'emporte."""
    if not r["montant"] or any(not v["montant"] for v in voisins):
        return None
    ops = conn.execute("SELECT libelle, montant FROM operations WHERE type = 'Revenu' AND categorie = ?"
                       " AND sous_categorie = ? AND date >= ? AND date < ?",
                       (r["categorie"], r["sous_categorie"], f"{annee - 1}-01-01", f"{annee + 1}-01-01")).fetchall()

    def proche(montant: int) -> int:
        return min(voisins, key=lambda v: (abs(v["montant"] - montant), v["id"]))["id"]

    par_mot: dict[str, list[int]] = {}
    for o in ops:
        mots = {m for m in normaliser(o["libelle"]).split()
                if len(m) >= 4 and not any(c.isdigit() for c in m) and m not in _MOIS_LIBELLES}
        for m in mots:
            par_mot.setdefault(m, []).append(proche(o["montant"]))
    retenus = [(len(ids), m) for m, ids in par_mot.items()
               if len(ids) >= 2 and sum(i == r["id"] for i in ids) * 4 >= len(ids) * 3]
    return min(retenus, key=lambda x: (-x[0], x[1]))[1] if retenus else None
