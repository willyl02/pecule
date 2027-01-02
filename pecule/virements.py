"""Les virements de compte à compte, ou entre un compte et un livret : notés d'avance, puis guettés au relevé.

Un virement n'écrit rien au journal. Chaque côté qui passe par un compte attend sa ligne : la sortie du compte de départ,
l'entrée du compte d'arrivée (un livret n'a pas de relevé, son mouvement se lit sur le compte en face). Quand la ligne
arrive, Rubaro la relie et la classe : au livret, dont le solde suit, ou hors budget entre deux comptes (ni une dépense
ni un revenu). Une ligne du bon montant qui ne ressemble pas à un virement est proposée, jamais prise d'office ; refusée, elle ne
revient plus pour ce virement. Un paiement PayPal n'est proposé que si PayPal est un des deux bouts.

Entre-temps, la banque reliée peut déjà l'avoir. Si elle compte au journal (`banque_journal`), sa ligne provisoire est
reliée comme celle d'un relevé, qui la complétera. Sinon, ou tant qu'elle ne fait que l'annoncer, le virement est dit « à la
banque » et rien n'est écrit.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta

from . import actions, epargne, journal
from .classement import _normaliser
from .db import en_lecture_seule, transaction

AVANT, APRES = 5, 30                     # jours autour de la date notée où la ligne est cherchée
PROCHE = 5                               # à la banque, une ligne qui ne dit pas « virement » doit tomber à peu de jours
AUTRES = {"PRLV", "PRELEVEMENT", "CHEQUE", "CHQ", "ECHEANCE", "COTISATION", "FRAIS", "CB", "CARTE", "RETRAIT"}
COTES = {"depart": ("de", "Dépense"), "arrivee": ("vers", "Revenu")}
MOTS = {"VIR", "VIRT", "VRT", "VIREMENT", "VIREMENTS", "LIVRET", "EPARGNE"}
CHAMPS = ("categorie", "sous_categorie", "budget", "classee_main")


def bouts(conn: sqlite3.Connection) -> list[dict]:
    """Ce qu'un virement peut relier : les comptes (sans les cartes), puis les livrets."""
    from .mes_comptes import lister       # mes_comptes lit ce module
    return ([{"ref": f"compte:{c['id']}", "nom": c["nom"], "genre": "compte"} for c in lister(conn) if c["nature"] != "carte"]
            + [{"ref": f"livret:{l['id']}", "nom": l["nom"] or l["titulaire"], "genre": "livret"}
               for l in epargne.lister_livrets(conn)])


def _jour(texte) -> str:
    try:
        return date.fromisoformat(texte or "").isoformat()
    except (TypeError, ValueError):
        raise ValueError("Donne la date du virement.") from None


def ajouter(conn: sqlite3.Connection, personne_id: int | None, *, de: str, vers: str, montant: int, date: str,
            note: str = "") -> int:
    """Note un virement : `de` et `vers` sont des références de `bouts` (« compte:3 », « livret:2 »)."""
    connus = {b["ref"]: b for b in bouts(conn)}
    if de not in connus or vers not in connus:
        raise ValueError("Choisis le compte de départ et le compte d'arrivée.")
    if de == vers:
        raise ValueError("Le départ et l'arrivée sont le même compte.")
    if connus[de]["genre"] == connus[vers]["genre"] == "livret":
        raise ValueError("Un virement entre deux livrets n'apparaît sur aucun relevé importé : Rubaro ne peut pas le guetter.")
    if isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0:
        raise ValueError("Le montant du virement est plus grand que zéro.")
    jour = _jour(date)
    valeurs = {"date": jour, "montant": montant, "note": " ".join((note or "").split())[:120], "cree_par": personne_id}
    for bout, ref in (("de", de), ("vers", vers)):
        genre, id = ref.split(":")
        valeurs[f"{bout}_{genre}_id"] = int(id)
    with transaction(conn):
        id = conn.execute(f"INSERT INTO virements ({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})",
                          tuple(valeurs.values())).lastrowid
        actions.noter(conn, personne_id, "virement noté",
                      f"{connus[de]['nom']} → {connus[vers]['nom']} : {montant / 100:.2f} € le {jour}")
    return id


def supprimer(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """Oublie le virement. Sa ligne du journal, s'il en a une, reste comme elle est."""
    with transaction(conn):
        if conn.execute("DELETE FROM virements WHERE id = ?", (id,)).rowcount:
            actions.noter(conn, personne_id, "virement supprimé", str(id))


def _lire(conn: sqlite3.Connection) -> list[dict]:
    """Chaque virement, le nom de ses deux bouts et ses côtés à voir sur un relevé."""
    comptes = {r["id"]: r["nom"] for r in conn.execute("SELECT id, nom FROM comptes")}
    livrets = {l["id"]: l for l in epargne.lister_livrets(conn)}
    avec_releve = {r[0] for r in conn.execute("SELECT DISTINCT compte FROM operations")}
    relies = {(r["virement_id"], r["cote"]): r["operation_id"] for r in conn.execute("SELECT * FROM virements_operations")}
    sortie = []
    for r in conn.execute("SELECT * FROM virements ORDER BY date, id"):
        v = {"id": r["id"], "date": r["date"], "montant": r["montant"], "note": r["note"], "cotes": [], "_livret": None}
        for cote, (bout, genre) in COTES.items():
            compte, livret = r[f"{bout}_compte_id"], r[f"{bout}_livret_id"]
            v[bout] = comptes[compte] if compte else livrets[livret]["nom"] or livrets[livret]["titulaire"]
            v[f"{bout}_ref"] = f"compte:{compte}" if compte else f"livret:{livret}"
            if livret:
                v["_livret"] = livrets[livret]
            else:
                v["cotes"].append({"cote": cote, "compte": comptes[compte], "attendu": comptes[compte] in avec_releve,
                                   "_type": genre, "_operation_id": relies.get((r["id"], cote))})
        if not any(c["attendu"] for c in v["cotes"]):        # aucun relevé encore : on attend tout le monde
            for c in v["cotes"]:
                c["attendu"] = True
        sortie.append(v)
    return sortie


def _candidates(conn: sqlite3.Connection, v: dict, cote: dict, pris: set[int]) -> list[dict]:
    jour = date.fromisoformat(v["date"])
    lignes = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, montant, categorie, sous_categorie, classee_main FROM releve WHERE compte = ? AND type = ?"
        " AND montant = ? AND substr(date, 1, 10) BETWEEN ? AND ?"
        " AND id NOT IN (SELECT operation_id FROM virements_ecartes WHERE virement_id = ?) ORDER BY date, id",
        (cote["compte"], cote["_type"], v["montant"], (jour - timedelta(days=AVANT)).isoformat(),
         (jour + timedelta(days=APRES)).isoformat(), v["id"])) if r["id"] not in pris]
    return [o for o in lignes if "PAYPAL" not in _normaliser(o["libelle"]).split() or _sure(v, o)]


def _pris(conn: sqlite3.Connection) -> set[int]:
    return {r[0] for r in conn.execute("SELECT operation_id FROM virements_operations UNION SELECT operation_id"
                                       " FROM credits_anticipes WHERE operation_id IS NOT NULL")}


def _sure(v: dict, op: dict) -> bool:
    """La ligne dit qu'elle est un virement, et personne ne l'a classée ailleurs à la main."""
    livret = v["_livret"]
    la_sienne = livret and (op["categorie"], op["sous_categorie"]) == (livret["categorie"], livret["sous_categorie"])
    if op["classee_main"] and not la_sienne:
        return False
    noms = {m for m in _normaliser(f"{v['de']} {v['vers']}").split() if len(m) >= 4} - {"COMPTE", "COURANT"}
    texte = set(_normaliser(op["libelle"]).split()) | set(_normaliser(op["categorie"]).split())
    return bool(la_sienne or texte & (MOTS | noms))


def _relier(conn: sqlite3.Connection, v: dict, cote: str, op_id: int) -> None:
    op = conn.execute(f"SELECT partage, {', '.join(CHAMPS)} FROM operations WHERE id = ?", (op_id,)).fetchone()
    avant = None
    if op["partage"] is None:             # une ligne partagée garde ses parts
        avant = json.dumps({c: op[c] for c in CHAMPS}, ensure_ascii=False)
        if v["_livret"]:
            conn.execute("UPDATE operations SET categorie = ?, sous_categorie = ?, classee_main = 1 WHERE id = ?",
                         (v["_livret"]["categorie"], v["_livret"]["sous_categorie"], op_id))
        else:
            conn.execute("UPDATE operations SET budget = 0 WHERE id = ?", (op_id,))
    conn.execute("INSERT INTO virements_operations (virement_id, cote, operation_id, avant) VALUES (?, ?, ?, ?)",
                 (v["id"], cote, op_id, avant))


def rapprocher(conn: sqlite3.Connection) -> list[dict]:
    """Relie les virements en attente aux lignes arrivées, les plus proches en date d'abord. Rend ceux trouvés cette
    fois-ci. En lecture seule (connecteur Claude), rien n'est cherché : l'application le fera."""
    if en_lecture_seule(conn):
        return []
    paires, pris = [], _pris(conn)
    for v in _lire(conn):
        for cote in v["cotes"]:
            if cote["_operation_id"] is None:
                paires += [(abs((date.fromisoformat(o["date"][:10]) - date.fromisoformat(v["date"])).days), v["id"], o["id"],
                            cote["cote"], v, o, cote) for o in _candidates(conn, v, cote, pris) if _sure(v, o)]
    trouves, faits = [], set()
    for _, v_id, op_id, nom, v, o, cote in sorted(paires, key=lambda p: p[:4]):
        if (v_id, nom) in faits or op_id in pris:
            continue
        faits.add((v_id, nom))
        pris.add(op_id)
        with transaction(conn):
            _relier(conn, v, nom, op_id)
            actions.noter(conn, None, "virement retrouvé", f"{v['de']} → {v['vers']} : {o['libelle']}")
        trouves.append({"virement_id": v_id, "de": v["de"], "vers": v["vers"], "compte": cote["compte"], "date": o["date"],
                        "libelle": o["libelle"], "montant": o["montant"]})
    return trouves


def _a_la_banque(conn: sqlite3.Connection, virements: list[dict]) -> dict[tuple[int, str], dict]:
    """(virement, côté) → l'opération lue à la banque qui est sans doute la sienne, et qu'aucun relevé n'a encore : même
    compte, même sens, même montant, les plus proches en date d'abord. Un simple signalement : rien n'est relié."""
    from .banque import en_attente
    cherches = [(v, c) for v in virements for c in v["cotes"] if c["_operation_id"] is None]
    lues = en_attente(conn) if cherches else []
    for r in conn.execute("SELECT compte, substr(date, 1, 10) AS date, CASE type WHEN 'Revenu' THEN montant ELSE -montant END AS montant"
                          " FROM releve WHERE banque IS NOT NULL AND id IN (SELECT operation_id FROM virements_operations)"):
        deja = next((o for o in lues if all(o[k] == r[k] for k in ("compte", "date", "montant"))), None)
        if deja:                            # sa ligne provisoire est déjà celle d'un virement
            lues.remove(deja)
    paires = []
    for v, c in cherches:
        signe = -1 if c["cote"] == "depart" else 1
        for o in lues:
            if o["compte"] != c["compte"] or o["montant"] != signe * v["montant"]:
                continue
            mots = _normaliser(o["libelle"]).split()
            ecart = (date.fromisoformat(o["date"]) - date.fromisoformat(v["date"])).days
            sure = _sure(v, {"libelle": o["libelle"], "categorie": "", "sous_categorie": "", "classee_main": 0})
            if -AVANT <= ecart <= APRES and (sure or (abs(ecart) <= PROCHE and not {*mots[:1]} & AUTRES and "PAYPAL" not in mots)):
                paires.append((not sure, abs(ecart), v["id"], o["id"], c["cote"], o))
    trouves, servies = {}, set()
    for _, _, v_id, o_id, cote, o in sorted(paires, key=lambda p: p[:5]):
        if (v_id, cote) not in trouves and o_id not in servies:
            trouves[v_id, cote] = {k: o[k] for k in ("date", "libelle", "passee")}
            servies.add(o_id)
    return trouves


def lister(conn: sqlite3.Connection) -> list[dict]:
    """Les virements, ceux qui attendent d'abord, puis les derniers retrouvés. Statut : « attendu », « à la banque » (elle
    l'annonce, le relevé manque), « à moitié » (un relevé sur deux), « pas retrouvé » (le relevé va au-delà de la période
    cherchée), « retrouvé »."""
    virements, pris = _lire(conn), _pris(conn)
    annonces = _a_la_banque(conn, virements)
    for v in virements:
        limite = (date.fromisoformat(v["date"]) + timedelta(days=APRES)).isoformat()
        for c in v["cotes"]:
            op_id = c.pop("_operation_id")
            o = op_id and conn.execute("SELECT id, date, libelle, montant, banque IS NOT NULL AS banque FROM releve WHERE id = ?", (op_id,)).fetchone()
            c["operation"] = dict(o) if o else None
            c["banque"] = annonces.get((v["id"], c["cote"]))
            c["propositions"] = [] if op_id else [{k: o[k] for k in ("id", "date", "libelle", "montant")}
                                                  for o in _candidates(conn, v, c, pris)]
            au = journal.derniere_date_du_compte(conn, c["compte"]) if c["attendu"] and not op_id else None
            c["depasse"] = bool(au and au[:10] > limite)
            c.pop("_type")
        v.pop("_livret")
        attendus = [c for c in v["cotes"] if c["attendu"]]
        vus = sum(c["operation"] is not None for c in attendus)
        v["statut"] = ("retrouvé" if vus == len(attendus) else "pas retrouvé" if any(c["depasse"] for c in attendus)
                       else "à la banque" if any(c["banque"] for c in v["cotes"])
                       else "à moitié" if vus else "attendu")
    attente = [v for v in virements if v["statut"] != "retrouvé"]
    return attente + [v for v in reversed(virements) if v["statut"] == "retrouvé"]


def relier(conn: sqlite3.Connection, personne_id: int | None, id: int, cote: str, operation_id: int) -> None:
    """« C'est celle-ci » : relie une ligne proposée."""
    with transaction(conn):
        v = next((x for x in _lire(conn) if x["id"] == id), None)
        c = next((x for x in v["cotes"] if x["cote"] == cote), None) if v else None
        if c is None or c["_operation_id"] is not None:
            raise ValueError("Ce virement n'attend plus cette ligne.")
        if operation_id not in {o["id"] for o in _candidates(conn, v, c, _pris(conn))}:
            raise ValueError("Cette ligne ne correspond pas au virement.")
        _relier(conn, v, cote, operation_id)
        actions.noter(conn, personne_id, "virement confirmé", f"{v['de']} → {v['vers']}")


def ecarter(conn: sqlite3.Connection, personne_id: int | None, id: int, operation_id: int) -> None:
    """« Pas celle-ci » sur une ligne proposée : elle ne l'est plus pour ce virement. La ligne ne change pas."""
    with transaction(conn):
        v, pris = next((x for x in _lire(conn) if x["id"] == id), None), _pris(conn)
        if v is None or not any(o["id"] == operation_id for c in v["cotes"] if c["_operation_id"] is None
                                for o in _candidates(conn, v, c, pris)):
            raise ValueError("Cette ligne n'est plus proposée pour ce virement.")
        conn.execute("INSERT OR IGNORE INTO virements_ecartes (virement_id, operation_id) VALUES (?, ?)", (id, operation_id))
        actions.noter(conn, personne_id, "ligne écartée d'un virement", f"{v['de']} → {v['vers']}")


def reproposer(conn: sqlite3.Connection, personne_id: int | None, id: int, operation_id: int) -> None:
    """« Annuler » après « Pas celle-ci »."""
    with transaction(conn):
        if conn.execute("DELETE FROM virements_ecartes WHERE virement_id = ? AND operation_id = ?", (id, operation_id)).rowcount:
            actions.noter(conn, personne_id, "ligne proposée de nouveau pour un virement", str(id))


def detacher(conn: sqlite3.Connection, personne_id: int | None, id: int, cote: str) -> None:
    """« Pas celle-ci » : la ligne retrouve son classement d'avant et n'est plus proposée pour ce virement."""
    with transaction(conn):
        r = conn.execute("SELECT operation_id, avant FROM virements_operations WHERE virement_id = ? AND cote = ?",
                         (id, cote)).fetchone()
        if r is None:
            return
        if r["avant"]:
            avant = json.loads(r["avant"])
            conn.execute(f"UPDATE operations SET {', '.join(f'{c} = ?' for c in CHAMPS)} WHERE id = ? AND partage IS NULL",
                         (*(avant[c] for c in CHAMPS), r["operation_id"]))
        conn.execute("DELETE FROM virements_operations WHERE virement_id = ? AND cote = ?", (id, cote))
        conn.execute("INSERT OR IGNORE INTO virements_ecartes (virement_id, operation_id) VALUES (?, ?)", (id, r["operation_id"]))
        actions.noter(conn, personne_id, "virement détaché", str(id))
