"""La banque d'abord : ses soldes font foi, et ses opérations comptent au journal en attendant leur relevé.

Une opération débitée qu'aucun relevé n'a encore entre au journal comme ligne provisoire (`operations.banque`). Quand le
relevé l'apporte, elle prend son libellé, son compte (celui de la carte qui a payé) et son classement, et garde ce qui a
été fait à la main : rien ne compte deux fois. Chaque lecture et chaque import refont ce rapprochement (`reporter`).

Un seul réglage décide de tout ça (`MODE`) : avec « les relevés d'abord », la banque est seulement montrée à côté.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta

from . import actions, classement
from .db import transaction

MODE, RYTHME, HEURES = "banque_mode", "banque_rythme", "banque_heures"
CHOIX = {MODE: ("banque", "releves"), RYTHME: ("3", "2", "1", "0")}      # le premier est celui d'origine ; rythme : lectures par jour
HEURES_D_ORIGINE = {3: ["07:00", "13:00", "19:00"], 2: ["08:00", "18:00"], 1: ["08:00"], 0: []}
ECART = 3                                 # jours entre la banque et la ligne du relevé
ANCIENNE = 7                              # jours avant la fin du relevé : là, une ligne devrait déjà être en face
TOLERANCE, AUTOUR = 2, 3                  # centimes et jours, entre un débit groupé et les achats de sa carte
_BANALS = {"VIR", "VIRT", "VRT", "VIREMENT", "VIREMENTS", "SEPA", "PRLV", "PRELEVEMENT", "CB", "CARTE", "ACHAT", "PAIEMENT", "PAR",
           "FACT", "FACTURE", "INST", "INSTANTANE", "RECU", "EMIS", "FAVEUR", "DE", "DU", "LE", "LA", "EN", "POUR", "REF", "RETRAIT",
           "DAB", "CHEQUE", "CHQ", "EUR", "FR", "FRA", "FRANCE", "MANDAT", "MOTIF", "NUM", "NO"}
_HEURE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
_MASQUE = re.compile(r"[X*]+\s?(\d{4})(?!\d)", re.IGNORECASE)
_LIENS = ("virements_operations", "virements_ecartes", "credits_anticipes", "garanties")


# -------------------------------------------------------------------- réglages
def reglages(conn: sqlite3.Connection) -> dict:
    lus = dict(conn.execute("SELECT cle, valeur FROM meta WHERE cle IN (?, ?, ?)", (MODE, RYTHME, HEURES)).fetchall())
    valeur = lambda cle: lus.get(cle) if lus.get(cle) in CHOIX[cle] else CHOIX[cle][0]
    rythme, heures = int(valeur(RYTHME)), (lus.get(HEURES) or "").split(",")
    return {"mode": valeur(MODE), "rythme": rythme, "heures": heures if heures != [""] and len(heures) == rythme else HEURES_D_ORIGINE[rythme]}


def principale(conn: sqlite3.Connection) -> bool:
    return reglages(conn)["mode"] == "banque"


def regler(conn: sqlite3.Connection, personne_id: int | None, *, mode: str | None = None, rythme: int | None = None,
           heures: list[str] | None = None) -> dict:
    if heures is not None:
        heures = sorted(heures)
        if len(heures) != (reglages(conn)["rythme"] if rythme is None else rythme) or not all(_HEURE.fullmatch(h) for h in heures):
            raise ValueError("Donne une heure pour chaque lecture.")
        minutes = [int(h[:2]) * 60 + int(h[3:]) for h in heures]
        if any(b - a < 60 for a, b in zip(minutes, minutes[1:])):
            raise ValueError("Laisse au moins une heure entre deux lectures.")
    with transaction(conn):
        for cle, valeur in ((MODE, mode), (RYTHME, None if rythme is None else str(rythme)), (HEURES, None if heures is None else ",".join(heures))):
            if valeur is None:
                continue
            if cle in CHOIX and valeur not in CHOIX[cle]:
                raise ValueError("Ce choix n'existe pas.")
            conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                         (cle, valeur))
            actions.noter(conn, personne_id, "réglage de la banque", f"{cle.removeprefix('banque_')} : {valeur}")
    suivre(conn)
    return reglages(conn)


# ---------------------------------------------------------- ce que la banque change
def jour_lu(conn: sqlite3.Connection, compte: str | None = None) -> str | None:
    """Jusqu'où la banque tient le journal à jour : le jour de la dernière lecture de ce compte (ou du plus récent). None si
    elle ne compte pas."""
    if not principale(conn):
        return None
    return conn.execute("SELECT max(substr(b.lu_le, 1, 10)) FROM banque_comptes b JOIN comptes c ON c.id = b.compte_id"
                        " WHERE ? IS NULL OR c.nom = ?", (compte, compte)).fetchone()[0]


_SIGNE = "CASE o.type WHEN 'Revenu' THEN {0} ELSE -{0} END"
_EN_AVANCE = f"""SELECT coalesce(sum({_SIGNE.format("o.montant")}), 0) FROM operations o WHERE o.compte = ? AND substr(o.date, 1, 10) > ?
 AND (o.banque IS NOT NULL OR EXISTS (SELECT 1 FROM banque_operations x JOIN banque_comptes b ON b.id = x.banque_compte_id
 JOIN comptes c ON c.id = b.compte_id WHERE c.nom = o.compte AND x.passee = 1 AND x.date > substr(b.lu_le, 1, 10)
 AND x.montant = {_SIGNE.format("coalesce(o.montant_releve, o.montant)")} AND abs(julianday(x.date) - julianday(substr(o.date, 1, 10))) <= {ECART}))"""


def en_avance(conn: sqlite3.Connection, compte: str, apres: str, *, des_releves: bool = False) -> int:
    """Ce que la banque a déjà passé, donc déjà compté dans son solde, mais daté d'après ce jour (des frais datés de demain).
    Zéro pour un jour d'avant la lecture : ce solde-là ne les comptait pas. `des_releves` : sans les lignes provisoires."""
    lu = conn.execute("SELECT max(substr(b.lu_le, 1, 10)) FROM banque_comptes b JOIN comptes c ON c.id = b.compte_id WHERE c.nom = ?",
                      (compte,)).fetchone()[0]
    if lu is None or apres < lu:
        return 0
    return conn.execute(_EN_AVANCE + (" AND o.banque IS NULL" if des_releves else ""), (compte, apres)).fetchone()[0]


def depart(conn: sqlite3.Connection, compte: str) -> int | None:
    """Le solde de départ qui amène le compte au solde lu à la banque, opérations passées en avance comprises. Un relevé importé
    ensuite ne change donc pas ce solde, et les jours d'après s'y ajoutent. None : la banque ne dit rien de ce compte."""
    if not principale(conn):
        return None
    b = conn.execute("SELECT b.solde, substr(b.lu_le, 1, 10) AS jour FROM banque_comptes b JOIN comptes c ON c.id = b.compte_id"
                     " WHERE c.nom = ? AND b.solde IS NOT NULL AND b.lu_le IS NOT NULL", (compte,)).fetchone()
    if b is None:
        return None
    return b["solde"] - conn.execute(
        "SELECT coalesce(sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END), 0) FROM operations"
        " WHERE compte = ? AND substr(date, 1, 10) <= ?", (compte, b["jour"])).fetchone()[0] - en_avance(conn, compte, b["jour"])


def verification(conn: sqlite3.Connection, compte: str) -> dict | None:
    """Le solde lu à la banque face à celui du journal, le jour de la lecture : plus rien à pointer ni à valider. `ecart` est None
    sans solde de départ, ou quand des achats par carte attendent encore le relevé qui dira leur carte. None : pas de banque."""
    attendu = depart(conn, compte)
    if attendu is None:
        return None
    b = conn.execute("SELECT b.solde, b.lu_le FROM banque_comptes b JOIN comptes c ON c.id = b.compte_id WHERE c.nom = ?",
                     (compte,)).fetchone()
    donne = conn.execute("SELECT solde_depart FROM rapprochements WHERE compte = ?", (compte,)).fetchone()
    cartes_en_attente = bool(cartes(conn)) and conn.execute(
        "SELECT 1 FROM operations WHERE compte = ? AND banque_carte = 1 AND date <= ?", (compte, b["lu_le"][:10])).fetchone() is not None
    journal = None if donne is None else b["solde"] - attendu + donne[0]
    return {"solde": b["solde"], "lu_le": b["lu_le"], "journal": journal, "depart": attendu, "cartes_en_attente": cartes_en_attente,
            "ecart": None if journal is None or cartes_en_attente else journal - b["solde"]}


def pointage_utile(conn: sqlite3.Connection) -> bool:
    """Le pointage ne sert qu'à vérifier un solde à la main : la banque lue le fait toute seule. Il reste si elle ne compte pas, ou
    si un autre compte, qu'elle ne lit pas, se vérifie encore avec le solde de son relevé."""
    return jour_lu(conn) is None or conn.execute(
        "SELECT 1 FROM rapprochements r JOIN comptes c ON c.nom = r.compte WHERE r.solde_releve IS NOT NULL AND c.nature IN ('courant', 'autre')"
        " AND c.id NOT IN (SELECT compte_id FROM banque_comptes WHERE compte_id IS NOT NULL AND solde IS NOT NULL AND lu_le IS NOT NULL)"
    ).fetchone() is not None


# ------------------------------------------------------------------- rapprocher
def _jour(texte: str) -> date:
    return date.fromisoformat(texte[:10])


def cartes(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT nom FROM comptes WHERE nature = 'carte'")}


def lues(conn: sqlite3.Connection) -> list[dict]:
    """Les opérations de la dernière lecture, les plus récentes d'abord."""
    return [dict(r) for r in conn.execute(
        "SELECT o.*, c.nom AS compte, c.id AS compte_id, b.id AS source FROM banque_operations o"
        " JOIN banque_comptes b ON b.id = o.banque_compte_id JOIN comptes c ON c.id = b.compte_id ORDER BY o.date DESC, o.id")]


def _lignes(conn: sqlite3.Connection, provisoires: bool, depuis: str = "") -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, substr(date, 1, 10) AS date, compte, libelle, banque AS source, banque_carte AS carte, import_id, classee_main,"
        " partage, CASE type WHEN 'Revenu' THEN 1 ELSE -1 END * coalesce(montant_releve, montant) AS montant FROM operations"
        f" WHERE (partage IS NULL OR partage = id) AND banque IS {'NOT ' if provisoires else ''}NULL AND date >= ? ORDER BY date, id",
        (depuis,))]


def lignes_des_releves(conn: sqlite3.Connection, operations: list[dict]) -> list[dict]:
    """Les lignes du journal, hors provisoires, qui peuvent être en face de ces opérations."""
    if not operations:
        return []
    return _lignes(conn, False, (min(_jour(o["date"]) for o in operations) - timedelta(days=ECART)).isoformat())


def apparier(operations: list[dict], lignes: list[dict], noms_cartes: set[str]) -> tuple[dict[int, dict], set[tuple[int, int]]]:
    """Chaque opération et sa ligne : même montant, à trois jours près, les plus proches d'abord ; un achat par carte se
    cherche aussi sur les comptes de carte. Rend aussi les paires qui n'avaient pas d'autre candidate."""
    par_montant: dict[int, list[dict]] = {}
    for l in lignes:
        par_montant.setdefault(l["montant"], []).append(l)
    paires, essais_o, essais_l = [], {}, {}
    for rang, o in enumerate(operations):
        for l in par_montant.get(o["montant"], []):
            ecart = abs((_jour(l["date"]) - _jour(o["date"])).days)
            if ecart <= ECART and (l["compte"] == o["compte"] or (o["carte"] and l["compte"] in noms_cartes)):
                paires.append((ecart, l["libelle"] != o["libelle"], rang, l["id"], o, l))
                essais_o[o["id"]] = essais_o.get(o["id"], 0) + 1
                essais_l[l["id"]] = essais_l.get(l["id"], 0) + 1
    trouvees, servies, sures = {}, set(), set()
    for _, _, _, _, o, l in sorted(paires, key=lambda p: p[:4]):
        if o["id"] not in trouvees and l["id"] not in servies:
            trouvees[o["id"]] = l
            servies.add(l["id"])
            if essais_o[o["id"]] == essais_l[l["id"]] == 1:
                sures.add((o["id"], l["id"]))
    return trouvees, sures


# ---------------------------------------------------------------- les libellés
def _cle(libelle: str) -> str:
    """Ce qui reste d'un libellé d'un mois à l'autre ; vide s'il ne dit rien de précis."""
    mots = [m for m in classement._normaliser(libelle).split() if len(m) > 1 and not any(c.isdigit() for c in m)]
    return " ".join(mots) if set(mots) - _BANALS else ""


def _traductions(conn: sqlite3.Connection) -> dict[str, str]:
    """Clé du libellé de la banque → le libellé du relevé, quand il n'y en a jamais eu qu'un (aux chiffres près)."""
    par_cle: dict[str, list[str]] = {}
    for r in conn.execute("SELECT cle, libelle FROM banque_libelles ORDER BY vu_le"):
        par_cle.setdefault(r["cle"], []).append(r["libelle"])
    return {c: l[-1] for c, l in par_cle.items() if len({_cle(x) or x for x in l}) == 1}


class _Redacteur:
    """Écrit une opération de la banque comme le relevé l'écrira : son libellé, son classement, son compte."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn, self.classeur, self.traductions = conn, classement.charger_classeur(conn), _traductions(conn)
        self.cartes = {r["numero_carte"]: r["nom"] for r in conn.execute(
            "SELECT nom, numero_carte FROM comptes WHERE nature = 'carte' AND numero_carte IS NOT NULL")}

    def libelle(self, o: dict) -> str:
        return self.traductions.get(_cle(o["libelle"]), o["libelle"])

    def _classer(self, o: dict, libelle: str) -> tuple[str, str]:
        regle = self.classeur.par_regle(libelle) or self.classeur.par_regle(o["libelle"])
        if regle:
            return regle
        for r in self.conn.execute("SELECT categorie, sous_categorie FROM operations WHERE libelle = ? AND type = ? AND banque IS NULL"
                                   " AND partage IS NULL ORDER BY date DESC, id DESC LIMIT 1",
                                   (libelle, "Dépense" if o["montant"] < 0 else "Revenu")):
            if not classement.non_classee(r["categorie"], r["sous_categorie"]):
                return r["categorie"], r["sous_categorie"]
        return self.classeur.classer(libelle)

    def _debit_groupe(self, o: dict, libelle: str) -> bool:
        """Le règlement d'une carte à débit différé : ses achats comptent déjà un par un."""
        if o["montant"] >= 0 or not self.cartes and not cartes(self.conn):
            return False
        if "DIFFERE" in classement._normaliser(f"{libelle} {o['libelle']}"):
            return True
        return any(abs(r["total"] + o["montant"]) <= TOLERANCE for r in self.conn.execute(
            "SELECT sum(CASE o.type WHEN 'Dépense' THEN o.montant ELSE -o.montant END) AS total FROM operations o JOIN comptes c"
            " ON c.nom = o.compte WHERE c.nature = 'carte' AND abs(julianday(o.date_reglement) - julianday(?)) <= ?"
            " GROUP BY o.compte HAVING count(*) > 1", (o["date"], AUTOUR)))

    def ecrire(self, o: dict) -> None:
        libelle = self.libelle(o)
        masque = _MASQUE.search(o["libelle"]) if o["carte"] else None
        groupe = not o["carte"] and self._debit_groupe(o, libelle)
        self.conn.execute(
            "INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget, date_reglement, banque,"
            " banque_carte) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (o["date"], "Dépense" if o["montant"] < 0 else "Revenu", *self._classer(o, libelle), libelle, abs(o["montant"]),
             self.cartes.get(masque[1], o["compte"]) if masque else o["compte"], int(not groupe), o["date"] if groupe else None,
             o["source"], o["carte"]))


# ------------------------------------------------------------------- compléter
def _completer(conn: sqlite3.Connection, provisoire: dict, ligne: dict) -> None:
    """Le relevé a apporté l'opération : une seule ligne reste. La provisoire garde son classement fait à la main, son partage
    et ses liens, et prend tout le reste du relevé ; une ligne déjà travaillée, elle, l'emporte."""
    p, l = provisoire["id"], ligne["id"]
    liee = any(conn.execute(f"SELECT 1 FROM {t} WHERE operation_id = ?", (l,)).fetchone() for t in _LIENS)
    if ligne["import_id"] is None or ligne["classee_main"] or ligne["partage"] or liee:
        for t in _LIENS:
            conn.execute(f"UPDATE OR IGNORE {t} SET operation_id = ? WHERE operation_id = ?", (l, p))
        if provisoire["classee_main"] and not ligne["classee_main"] and not ligne["partage"] and not provisoire["partage"]:
            conn.execute("UPDATE operations SET (categorie, sous_categorie, budget, classee_main) = (SELECT categorie, sous_categorie,"
                         " budget, 1 FROM operations WHERE id = ?) WHERE id = ?", (p, l))
        conn.execute("DELETE FROM operations WHERE id = ?", (p,))
        return
    conn.execute("UPDATE operations SET (categorie, sous_categorie) = (SELECT categorie, sous_categorie FROM operations WHERE id = ?)"
                 " WHERE id = ? AND classee_main = 0 AND partage IS NULL", (l, p))
    conn.execute("UPDATE operations SET commentaire = (SELECT commentaire FROM operations WHERE id = ?) WHERE id = ?"
                 " AND coalesce(commentaire, '') = ''", (l, p))
    conn.execute("UPDATE operations SET (date, libelle, compte, date_reglement, import_id, cree_par, cree_le) = (SELECT date, libelle,"
                 " compte, date_reglement, import_id, cree_par, cree_le FROM operations WHERE id = ?), banque = NULL, banque_carte = 0"
                 " WHERE id = ? OR partage = ?", (l, p, p))
    conn.execute("UPDATE operations SET reference = (SELECT reference FROM operations WHERE id = ?) WHERE id = ?", (l, p))
    conn.execute("DELETE FROM operations WHERE id = ?", (l,))


def _couverte(conn: sqlite3.Connection, p: dict) -> bool:
    """Un relevé du compte va bien au-delà de ce jour-là et n'a pas cette opération : c'est lui qui a raison. Un achat par
    carte peut, lui, attendre le relevé d'une carte."""
    return not p["carte"] and conn.execute(
        "SELECT 1 FROM imports i JOIN comptes c ON c.nom = ? WHERE (i.compte_id = c.id OR lower(i.source) = 'compte ' ||"
        " lower(trim(c.numero_compte))) AND i.debut <= ? AND i.fin >= ?",
        (p["compte"], p["date"], (_jour(p["date"]) + timedelta(days=ANCIENNE)).isoformat())).fetchone() is not None


def _fin_propre(conn: sqlite3.Connection, compte: str) -> date | None:
    """Jusqu'où vont les relevés de ce compte ; None s'il n'en a jamais eu : tout vient alors de la banque."""
    from .journal import fin_des_releves_du_compte
    if not conn.execute("SELECT 1 FROM operations WHERE compte = ? AND banque IS NULL LIMIT 1", (compte,)).fetchone():
        return None
    fin = fin_des_releves_du_compte(conn, compte)
    return _jour(fin) if fin else None


def reporter(conn: sqlite3.Connection) -> int:
    """Met les lignes provisoires d'accord avec la dernière lecture et avec les relevés importés. Rend combien sont entrées."""
    with transaction(conn):
        _livrets(conn)
        if not principale(conn):
            conn.execute("DELETE FROM operations WHERE banque IS NOT NULL")
            return 0
        annoncees, provisoires = lues(conn), _lignes(conn, True)
        passees = [o for o in annoncees if o["passee"]]
        if not passees and not provisoires:
            return 0
        noms_cartes, lignes = cartes(conn), lignes_des_releves(conn, passees + provisoires)
        au_releve, sures = apparier(passees, lignes, noms_cartes)
        for o in passees:
            l = au_releve.get(o["id"])
            if l and (o["id"], l["id"]) in sures and l["import_id"] is not None and (cle := _cle(o["libelle"])):
                conn.execute("INSERT INTO banque_libelles (cle, libelle, vu_le) VALUES (?, ?, ?) ON CONFLICT (cle, libelle)"
                             " DO UPDATE SET vu_le = max(vu_le, excluded.vu_le)", (cle, l["libelle"], l["date"]))
        redacteur = _Redacteur(conn)
        en_place, _ = apparier([{**o, "libelle": redacteur.libelle(o)} for o in passees], provisoires, noms_cartes)
        ecartees = [dict(r) for r in conn.execute("SELECT source, date, montant FROM banque_ecartees")]
        fins: dict[str, date | None] = {}
        entrees, servies = 0, {l["id"] for l in au_releve.values()}
        for o in passees:
            l, p = au_releve.get(o["id"]), en_place.get(o["id"])
            if l:
                if p:
                    _completer(conn, p, l)
                continue
            if p:
                if _couverte(conn, p):
                    conn.execute("DELETE FROM operations WHERE id = ?", (p["id"],))
                elif p["source"] != o["source"]:          # la même banque, reliée à nouveau
                    conn.execute("UPDATE operations SET banque = ? WHERE id = ? OR partage = ?", (o["source"], p["id"], p["id"]))
                continue
            marque = {k: o[k] for k in ("source", "date", "montant")}
            if marque in ecartees:
                ecartees.remove(marque)
                continue
            if o["compte"] not in fins:
                fins[o["compte"]] = _fin_propre(conn, o["compte"])
            fin = fins[o["compte"]]
            if fin and _jour(o["date"]) < fin - timedelta(days=ANCIENNE if o["carte"] else ECART):
                continue                                  # le relevé va plus loin et ne l'a pas : il a raison
            redacteur.ecrire(o)
            entrees += 1
        seules = [p for p in provisoires if p["id"] not in {x["id"] for x in en_place.values()}]
        au_releve, _ = apparier(seules, [l for l in lignes if l["id"] not in servies], noms_cartes)
        fenetres = {r["id"]: r["lues_depuis"] for r in conn.execute("SELECT id, lues_depuis FROM banque_comptes")}
        for p in seules:
            depuis = fenetres.get(p["source"])
            if p["id"] in au_releve:
                _completer(conn, p, au_releve[p["id"]])
            elif _couverte(conn, p) or (depuis and p["date"] >= depuis):     # la banque l'a retirée
                conn.execute("DELETE FROM operations WHERE id = ?", (p["id"],))
        return entrees


def _livrets(conn: sqlite3.Connection) -> None:
    """Le solde d'un livret lu à la banque devient son dernier solde connu : un par mois suffit, et le premier de janvier
    reste (il donne le solde au 31 décembre). Un solde saisi à la main ce jour-là l'emporte."""
    if not principale(conn):
        conn.execute("DELETE FROM livrets_soldes_dates WHERE banque = 1")
        return
    for b in conn.execute("SELECT livret_id, solde, substr(lu_le, 1, 10) AS jour FROM banque_comptes WHERE livret_id IS NOT NULL"
                          " AND solde IS NOT NULL AND lu_le IS NOT NULL").fetchall():
        premier = conn.execute("SELECT min(date) FROM livrets_soldes_dates WHERE livret_id = ? AND date BETWEEN ? AND ?",
                               (b["livret_id"], f"{b['jour'][:4]}-01-01", f"{b['jour'][:4]}-01-31")).fetchone()[0]
        conn.execute("DELETE FROM livrets_soldes_dates WHERE livret_id = ? AND banque = 1 AND substr(date, 1, 7) = ? AND date <> ?"
                     " AND date < ?", (b["livret_id"], b["jour"][:7], premier or "", b["jour"]))
        conn.execute("INSERT INTO livrets_soldes_dates (livret_id, date, solde, banque) VALUES (?, ?, ?, 1)"
                     " ON CONFLICT (livret_id, date) DO UPDATE SET solde = excluded.solde WHERE banque = 1", (b["livret_id"], b["jour"], b["solde"]))


def suivre(conn: sqlite3.Connection) -> None:
    """Après une lecture : le journal, puis tout ce qui guettait une ligne (règlements de carte, PayPal, virements, crédits)."""
    from . import credits, virements
    from .imports import cartes as reglements
    from .imports import paypal
    with transaction(conn):
        if reporter(conn):
            reglements.neutraliser(conn)
            paypal.rapprocher(conn)
    credits.rapprocher_anticipes(conn)
    virements.rapprocher(conn)


def ecarter(conn: sqlite3.Connection, op_id: int) -> None:
    """Avant de supprimer une ligne provisoire : la prochaine lecture ne la remettra pas."""
    conn.execute("INSERT INTO banque_ecartees (source, date, montant) SELECT o.banque, substr(o.date, 1, 10), CASE o.type WHEN"
                 " 'Revenu' THEN o.montant ELSE -o.montant END FROM operations o JOIN banque_comptes b ON b.id = o.banque WHERE o.id = ?",
                 (op_id,))
