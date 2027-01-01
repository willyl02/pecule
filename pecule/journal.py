"""Journal des opérations : liste filtrée et paginée, recherche, édition sur place, pointage, saisie à la main.

Une opération importée garde ce que dit le relevé (date, type, libellé, montant, compte) ; seuls son classement, son
commentaire et ses drapeaux budget / récurrente se modifient. Une opération saisie à la main se modifie entièrement.
Changer un classement marque la ligne « classée à la main » : rejouer les règles ne la touchera plus.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date as Date

from . import actions, banque_journal, classement, referentiels
from .argent import en_centimes, en_euros
from .db import transaction

TYPES = ("Revenu", "Dépense")
TRIS = {
    "date_desc": "o.date DESC, o.id DESC",
    "date_asc": "o.date ASC, o.id ASC",
    "montant_desc": "o.montant DESC, o.date DESC, o.id DESC",
    "montant_asc": "o.montant ASC, o.date DESC, o.id DESC",
}
CHAMPS_LIBRES = ("categorie", "sous_categorie", "commentaire", "budget", "recurrente")
CHAMPS_RELEVE = ("date", "type", "libelle", "montant", "compte")
PARTAGEE = "Cette opération est partagée entre plusieurs catégories"
MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
_SELECT = ("SELECT o.*, pc.nom AS cree_par_nom, pm.nom AS modifie_par_nom,"
           " (SELECT montant_releve FROM operations m WHERE m.id = o.partage) AS total_partage FROM operations o"
           " LEFT JOIN personnes pc ON pc.id = o.cree_par LEFT JOIN personnes pm ON pm.id = o.modifie_par")


@dataclass
class Filtre:
    annee: int | None = None
    mois: int | None = None
    texte: str | None = None
    type: str | None = None
    categorie: str | None = None
    sous_categorie: str | None = None
    compte: str | None = None
    pointee: bool | None = None
    budget: bool | None = None
    a_classer: bool | None = None
    du: str | None = None   # AAAA-MM-JJ, inclus
    au: str | None = None   # AAAA-MM-JJ, inclus


def _conditions(f: Filtre) -> tuple[str, list]:
    conds, args = [], []
    if f.annee:
        conds.append("o.date >= ? AND o.date < ?")
        args += [f"{f.annee:04d}-01-01", f"{f.annee + 1:04d}-01-01"]
    if f.mois:
        if not 1 <= f.mois <= 12:
            raise ValueError("Le mois va de 1 à 12.")
        conds.append("substr(o.date, 6, 2) = ?")
        args.append(f"{f.mois:02d}")
    for borne, signe in ((f.du, ">="), (f.au, "<=")):
        if borne:
            conds.append(f"o.date {signe} ?")
            args.append(_valider("date", borne))
    texte = " ".join((f.texte or "").split())
    if texte:
        plie = "instr(sans_accents({}), sans_accents(?)) > 0"
        ou = [plie.format(f"o.{c}") for c in ("libelle", "commentaire", "categorie", "sous_categorie")]
        args += [texte] * len(ou)
        try:
            montant = en_centimes(texte)
        except ValueError:
            montant = None
        if montant is not None:
            ou.append("o.montant = ? OR o.partage IN (SELECT id FROM operations WHERE montant_releve = ?)")
            args += [abs(montant)] * 2
        conds.append(f"({' OR '.join(ou)})")
    for champ in ("type", "categorie", "sous_categorie", "compte"):
        valeur = getattr(f, champ)
        if valeur is not None and valeur != "":
            conds.append(f"o.{champ} = ?")
            args.append(valeur)
    for champ in ("pointee", "budget"):
        valeur = getattr(f, champ)
        if valeur is not None:
            conds.append(f"o.{champ} = ?")
            args.append(int(valeur))
    if f.a_classer is not None:
        conds.append("non_classee(o.categorie, o.sous_categorie)" if f.a_classer
                     else "NOT non_classee(o.categorie, o.sous_categorie)")
    return (" WHERE " + " AND ".join(conds)) if conds else "", args


def _ligne(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"], "date": r["date"], "type": r["type"], "categorie": r["categorie"],
        "sous_categorie": r["sous_categorie"], "libelle": r["libelle"], "montant": r["montant"], "compte": r["compte"],
        "pointee": bool(r["pointee"]), "recurrente": bool(r["recurrente"]), "commentaire": r["commentaire"],
        "budget": bool(r["budget"]), "date_reglement": r["date_reglement"], "reference": r["reference"],
        "classee_main": bool(r["classee_main"]), "saisie": r["import_id"] is None and r["banque"] is None,
        "banque": r["banque"] is not None,       # lue à la banque, en attendant son relevé
        "cree_par": r["cree_par_nom"], "cree_le": r["cree_le"], "modifie_par": r["modifie_par_nom"],
        "modifie_le": r["modifie_le"],
        # partagée entre plusieurs catégories : l'opération du relevé, et son montant entier
        "partage": r["partage"], "montant_releve": r["total_partage"],
    }


def lister(conn: sqlite3.Connection, filtre: Filtre, *, page: int = 1, par_page: int = 50,
           tri: str = "date_desc") -> dict:
    """Une page de la sélection, avec le nombre de lignes et les sommes de toute la sélection (centimes)."""
    if tri not in TRIS:
        raise ValueError(f"Tri inconnu : « {tri} ».")
    if page < 1 or not 1 <= par_page <= 500:
        raise ValueError("Page ou taille de page hors limites.")
    conn.create_function("non_classee", 2, classement.non_classee, deterministic=True)
    ou, args = _conditions(filtre)
    total, revenus, depenses = conn.execute(
        "SELECT count(*), coalesce(sum(CASE WHEN o.type = 'Revenu' THEN o.montant END), 0),"
        f" coalesce(sum(CASE WHEN o.type = 'Dépense' THEN o.montant END), 0) FROM operations o{ou}", args).fetchone()
    lignes = conn.execute(f"{_SELECT}{ou} ORDER BY {TRIS[tri]} LIMIT ? OFFSET ?",
                          (*args, par_page, (page - 1) * par_page)).fetchall()
    return {"lignes": [_ligne(r) for r in lignes], "total": total, "revenus": revenus, "depenses": depenses,
            "a_pointer": conn.execute(f"SELECT count(*) FROM operations o{ou}{' AND' if ou else ' WHERE'} o.pointee = 0", args).fetchone()[0],
            "pointage": banque_journal.pointage_utile(conn), "page": page, "par_page": par_page}


def lire(conn: sqlite3.Connection, op_id: int) -> dict | None:
    r = conn.execute(f"{_SELECT} WHERE o.id = ?", (op_id,)).fetchone()
    return _ligne(r) if r else None


# ================================================================ validation
def _valider(champ: str, valeur) -> object:
    if champ == "date":
        try:
            if not isinstance(valeur, str) or len(valeur) != 10:
                raise ValueError
            Date.fromisoformat(valeur)
        except ValueError:
            raise ValueError("La date s'écrit AAAA-MM-JJ.") from None
        return valeur
    if champ == "type":
        if valeur not in TYPES:
            raise ValueError("Le type est « Revenu » ou « Dépense ».")
        return valeur
    if champ == "montant":
        if isinstance(valeur, bool) or not isinstance(valeur, int):
            raise ValueError("Le montant est un nombre de centimes.")
        if valeur < 0:
            raise ValueError("Le montant est toujours positif : le type dit si c'est un revenu ou une dépense.")
        return valeur
    if champ in ("budget", "recurrente"):
        if not isinstance(valeur, bool):
            raise ValueError(f"« {champ} » vaut vrai ou faux.")
        return int(valeur)
    texte = " ".join(str(valeur or "").split()) if champ != "commentaire" else str(valeur or "").strip()
    if champ == "libelle" and not texte:
        raise ValueError("Donne un libellé.")
    if champ == "categorie" and not texte:
        raise ValueError("Choisis une catégorie.")
    return texte


def _resume(ligne: dict) -> str:
    signe = -1 if ligne["type"] == "Dépense" else 1
    return f"{ligne['date']} · {ligne['libelle']} · {en_euros(signe * ligne['montant'], signe=True)}"


# ================================================================== écriture
def modifier(conn: sqlite3.Connection, personne_id: int | None, op_id: int, champs: dict) -> dict:
    inconnus = [c for c in champs if c not in CHAMPS_LIBRES + CHAMPS_RELEVE]
    if inconnus:
        raise ValueError(f"Le champ « {inconnus[0]} » ne se modifie pas ici.")
    with transaction(conn):
        avant = lire(conn, op_id)
        if avant is None:
            raise ValueError("Cette opération n'existe plus.")
        if not avant["saisie"] and any(c in CHAMPS_RELEVE for c in champs):
            raise ValueError("Une opération lue à la banque ou importée garde la date, le type, le libellé, le montant et le compte du relevé.")
        if avant["partage"] and any(c in CHAMPS_RELEVE for c in champs):
            raise ValueError(f"{PARTAGEE} : annule d'abord le partage pour changer son montant ou sa date.")
        valeurs = {c: _valider(c, v) for c, v in champs.items()}
        if not valeurs:
            return avant
        if "categorie" in valeurs or "sous_categorie" in valeurs:
            valeurs["classee_main"] = 1
        ensemble = ", ".join(f"{c} = ?" for c in valeurs)
        conn.execute(f"UPDATE operations SET {ensemble}, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                     (*valeurs.values(), personne_id, op_id))
        actions.noter(conn, personne_id, "opération modifiée", f"{_resume(avant)} : {', '.join(champs)}")
        return lire(conn, op_id)


def tout_pointer(conn: sqlite3.Connection, personne_id: int | None, filtre: Filtre) -> int:
    """Pointe les opérations de cette sélection, toutes pages comprises, et elles seules."""
    conn.create_function("non_classee", 2, classement.non_classee, deterministic=True)
    ou, args = _conditions(filtre)
    return pointer(conn, personne_id, [r[0] for r in conn.execute(f"SELECT o.id FROM operations o{ou}", args)], True)


def pointer(conn: sqlite3.Connection, personne_id: int | None, ids: list[int], pointee: bool) -> int:
    """Pointe (ou dépointe) les opérations ; rend le nombre de lignes qui ont changé. Les parts d'une opération
    partagée vont ensemble : la banque n'en connaît qu'une."""
    if not ids:
        return 0
    with transaction(conn):
        n = conn.execute(f"UPDATE operations SET pointee = ?, modifie_par = ?, modifie_le = {MAINTENANT}"
                         " WHERE (id IN (SELECT value FROM json_each(?)) OR partage IN (SELECT partage FROM operations"
                         " WHERE partage IS NOT NULL AND id IN (SELECT value FROM json_each(?)))) AND pointee <> ?",
                         (int(pointee), personne_id, *[json.dumps([int(i) for i in ids])] * 2, int(pointee))).rowcount
        if n:
            actions.noter(conn, personne_id, "opérations pointées" if pointee else "opérations dépointées",
                          f"{n} ligne{'s' if n > 1 else ''}")
    return n


def ajouter(conn: sqlite3.Connection, personne_id: int | None, op: dict) -> int:
    """Saisie à la main. Sans catégorie, les règles classent la ligne."""
    inconnus = [c for c in op if c not in CHAMPS_LIBRES + CHAMPS_RELEVE]
    if inconnus:
        raise ValueError(f"Le champ « {inconnus[0]} » ne se saisit pas ici.")
    manquants = [c for c in ("date", "type", "libelle", "montant") if op.get(c) in (None, "")]
    if manquants:
        raise ValueError(f"Il manque : {', '.join(manquants)}.")
    valeurs = {c: _valider(c, v) for c, v in op.items() if not (c in ("categorie", "sous_categorie", "compte") and not v)}
    with transaction(conn):
        if "categorie" in valeurs:
            valeurs["classee_main"] = 1
        else:
            valeurs["categorie"], valeurs["sous_categorie"] = classement.charger_classeur(conn).classer(valeurs["libelle"])
        if "compte" not in valeurs:
            valeurs["compte"] = referentiels.compte_courant(conn) or ""
        valeurs["cree_par"] = personne_id
        noms = ", ".join(valeurs)
        op_id = conn.execute(f"INSERT INTO operations ({noms}) VALUES ({', '.join('?' * len(valeurs))})",
                             tuple(valeurs.values())).lastrowid
        actions.noter(conn, personne_id, "opération ajoutée", _resume(lire(conn, op_id)))
    return op_id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, op_id: int) -> None:
    with transaction(conn):
        avant = lire(conn, op_id)
        if avant is None:
            return
        if avant["partage"]:
            raise ValueError(f"{PARTAGEE} : annule d'abord le partage pour la supprimer.")
        if avant["banque"]:
            banque_journal.ecarter(conn, op_id)
        conn.execute("DELETE FROM operations WHERE id = ?", (op_id,))
        actions.noter(conn, personne_id, "opération supprimée", _resume(avant))


# ================================================================== partage
def parts(conn: sqlite3.Connection, op_id: int) -> list[dict]:
    """Les parts d'une opération, celle du relevé d'abord ; elle seule si elle n'est pas partagée."""
    op = lire(conn, op_id)
    if op is None:
        raise ValueError("Cette opération n'existe plus.")
    if not op["partage"]:
        return [op]
    return [_ligne(r) for r in conn.execute(f"{_SELECT} WHERE o.partage = ? ORDER BY o.id <> o.partage, o.id",
                                            (op["partage"],))]


def _reunir(conn: sqlite3.Connection, op: dict) -> int:
    """Remet l'opération du relevé à son montant entier et efface ses autres parts ; rend son id."""
    origine = op["partage"]
    if not origine:
        return op["id"]
    conn.execute("DELETE FROM operations WHERE partage = ? AND id <> partage", (origine,))
    conn.execute("UPDATE operations SET montant = montant_releve, montant_releve = NULL, partage = NULL WHERE id = ?",
                 (origine,))
    return origine


def partager(conn: sqlite3.Connection, personne_id: int | None, op_id: int, morceaux: list[dict]) -> list[dict]:
    """Partage une opération entre plusieurs catégories. `morceaux` : catégorie, sous-catégorie et montant (centimes) de
    chaque part ; leur somme est le montant de l'opération. La première part garde la ligne du relevé (son id, sa
    référence) ; déjà partagée, elle l'est à nouveau. Rend les parts."""
    if not isinstance(morceaux, list) or len(morceaux) < 2:
        raise ValueError("Il faut au moins deux parts.")
    valeurs = []
    for m in morceaux:
        montant = _valider("montant", m.get("montant"))
        if not montant:
            raise ValueError("Le montant de chaque part est supérieur à zéro.")
        valeurs.append((_valider("categorie", m.get("categorie")), _valider("sous_categorie", m.get("sous_categorie")),
                        montant))
    with transaction(conn):
        op = lire(conn, op_id)
        if op is None:
            raise ValueError("Cette opération n'existe plus.")
        if not op["budget"]:
            raise ValueError("Une opération hors budget ne se partage pas : elle ne compte dans aucune catégorie.")
        total = op["montant_releve"] or op["montant"]
        reste = total - sum(v[2] for v in valeurs)
        if reste:
            raise ValueError(f"Les parts doivent faire {en_euros(total)} : " + (
                f"{en_euros(reste)} restent à répartir." if reste > 0 else f"il y a {en_euros(-reste)} de trop."))
        origine = _reunir(conn, op)
        (categorie, sous_categorie, montant), *autres = valeurs
        conn.execute("UPDATE operations SET montant_releve = montant, partage = id, montant = ?, categorie = ?,"
                     f" sous_categorie = ?, classee_main = 1, modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                     (montant, categorie, sous_categorie, personne_id, origine))
        conn.executemany(
            "INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, pointee, recurrente,"
            " commentaire, budget, date_reglement, import_id, banque, banque_carte, classee_main, cree_par, partage)"
            " SELECT date, type, ?, ?, libelle, ?, compte, pointee, recurrente, commentaire, budget, date_reglement,"
            " import_id, banque, banque_carte, 1, ?, id FROM operations WHERE id = ?",
            [(c, s, m, personne_id, origine) for c, s, m in autres])
        actions.noter(conn, personne_id, "opération partagée",
                      f"{op['date']} · {op['libelle']} · {en_euros(total)} : " + ", ".join(
                          f"{c} {en_euros(m)}" for c, _, m in valeurs))
        return parts(conn, origine)


def annuler_partage(conn: sqlite3.Connection, personne_id: int | None, op_id: int) -> dict:
    """Réunit les parts : l'opération reprend son montant du relevé et la catégorie de sa première part."""
    with transaction(conn):
        op = lire(conn, op_id)
        if op is None:
            raise ValueError("Cette opération n'existe plus.")
        origine = _reunir(conn, op)
        if op["partage"]:
            conn.execute(f"UPDATE operations SET modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                         (personne_id, origine))
            actions.noter(conn, personne_id, "partage annulé", _resume(lire(conn, origine)))
        return lire(conn, origine)


# ===================================================================== état
def _plus_recente(*dates: str | None) -> str | None:
    return max((d for d in dates if d), key=lambda d: d[:10], default=None)


def derniere_date(conn: sqlite3.Connection) -> str | None:
    """Le journal est « à jour au » : la fin du dernier relevé ou, si elle est plus récente, la dernière lecture de la banque."""
    return _plus_recente(fin_des_releves(conn), banque_journal.jour_lu(conn))


def derniere_date_du_compte(conn: sqlite3.Connection, compte: str) -> str | None:
    """La même chose pour un compte ; sans relevé ni lecture à lui, la date du journal."""
    return _plus_recente(fin_des_releves_du_compte(conn, compte), banque_journal.jour_lu(conn, compte))


def date_complete(conn: sqlite3.Connection) -> str | None:
    """Jusqu'où les dépenses sont toutes connues : avec des cartes à débit différé, la banque ne suffit pas, il faut leurs
    relevés."""
    cartes = conn.execute("SELECT 1 FROM comptes c JOIN operations o ON o.compte = c.nom WHERE c.nature = 'carte' LIMIT 1").fetchone()
    return fin_des_releves(conn) if cartes else derniere_date(conn)


def fin_des_releves(conn: sqlite3.Connection) -> str | None:
    """La fin du dernier relevé bancaire importé (PayPal à part), à défaut la date de la dernière opération."""
    fin = conn.execute("SELECT max(fin) FROM imports WHERE lower(source) <> 'paypal'").fetchone()[0]
    return fin or conn.execute("SELECT max(date) FROM operations WHERE banque IS NULL").fetchone()[0]


def fin_des_releves_du_compte(conn: sqlite3.Connection, compte: str) -> str | None:
    """Jusqu'où va le relevé de ce compte. Ses relevés se reconnaissent à son numéro ; un compte courant sans numéro
    prend le dernier relevé de compte (jamais celui d'une carte). Sans relevé, la date du journal."""
    ligne = conn.execute("SELECT id, nature, numero_compte, numero_carte FROM comptes WHERE nom = ?", (compte,)).fetchone()
    sources = [f"{nom} {numero.strip()}".lower() for nom, numero in
               (("compte", ligne["numero_compte"]), ("carte", ligne["numero_carte"])) if numero] if ligne else []
    for source in sources:
        fin = conn.execute("SELECT max(fin) FROM imports WHERE lower(source) = ? OR compte_id = ?",
                           (source, ligne["id"])).fetchone()[0]
        if fin:
            return fin
    if ligne and ligne["nature"] != "carte":
        fin = conn.execute("SELECT max(fin) FROM imports WHERE compte_id = ?", (ligne["id"],)).fetchone()[0] or conn.execute(
            "SELECT max(fin) FROM imports WHERE compte_id IS NULL AND (lower(source) = 'compte'"
            " OR lower(source) LIKE 'compte %')").fetchone()[0]
        if fin:
            return fin
    return fin_des_releves(conn)


def annees(conn: sqlite3.Connection) -> list[int]:
    """De l'année de la première opération (ou de cette année) jusqu'à l'an prochain."""
    cette_annee = Date.today().year
    premiere = conn.execute("SELECT min(substr(date, 1, 4)) FROM operations").fetchone()[0]
    debut = min(int(premiere), cette_annee) if premiere else cette_annee
    return list(range(debut, cette_annee + 2))
