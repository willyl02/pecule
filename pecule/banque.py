"""La connexion à la banque : le solde et les opérations de chaque jour.

Une lecture remplace la précédente (un achat annoncé puis débité ne compte donc pas deux fois) et une opération « attend son
relevé » tant qu'aucune ligne d'un relevé n'a son montant à trois jours près. La banque ne dit pas quelle carte a payé :
c'est le relevé de la carte qui le dit. Ce que les comptes et le journal en font est dans `banque_journal`.

Une lecture sans personne devant l'écran est limitée à quatre en vingt-quatre heures par la loi. Rubaro compte toutes les
siennes comme ça (il ne dit pas à la banque qui regarde) : trois au plus toutes seules, aux heures choisies, et la quatrième se garde pour le bouton.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import actions, banque_api, banque_journal, classement, db, epargne, journal, referentiels
from .argent import arrondir
from .banque_api import ErreurBanque
from .banque_journal import ANCIENNE, ECART
from .db import transaction

log = logging.getLogger(__name__)

PAYS = "FR"
JOURS_LUS, JOURS_MAX = 35, 85             # jours demandés à la banque : au moins, et au plus si le relevé est ancien
JUSTE_AVANT = timedelta(minutes=30)       # lue si peu avant l'heure choisie : cette lecture-là suffit
BIENTOT_RENDUE = timedelta(hours=4)       # la dernière lecture sert aussi toute seule si le bouton en retrouve une d'ici là
PAR_JOUR, JOURNEE = 4, timedelta(hours=24)   # lectures permises par la loi
PERIMEE = timedelta(hours=36)             # au-delà, le témoin signale une lecture ancienne
APRES_ECHEC = timedelta(hours=6)
DUREE = timedelta(days=180)               # ce que la loi permet au plus ; certaines banques donnent moins
BIENTOT = 14                              # jours avant la fin où Rubaro propose de renouveler
ATTENTE = 30 * 60                         # secondes pour donner son accord à la banque
SOLDES = ("CLBD", "ITBD", "OPBD", "CLAV", "ITAV", "XPCD")      # du plus comparable au moins sûr
COMPTABLES = {"CLBD", "ITBD"}
_CARTE = re.compile(r"^(?:CB|CARTE|ACHAT CB|ACHAT CARTE|PAIEMENT CB|PAIEMENT CARTE|PAIEMENT PAR CARTE|RETRAIT)\b")
_AUTRE = re.compile(r"^(?:PRLV|PRELEVEMENT|VIR|VIREMENT|CHEQUE|CHQ|ECHEANCE|COTISATION|FRAIS)\b")
_JOUR = re.compile(r"(?<!\d)(\d{2})[/.-]?(\d{2})(?:[/.-]?(\d{4}|\d{2}))?(?!\d)")

_ATTENTES: dict[str, dict] = {}           # jeton de l'aller-retour → {expire, banque, connexion_id, personne_id, jusqu_au}
_VERROU = threading.Lock()


def _maintenant() -> datetime:
    return datetime.now().replace(microsecond=0)


# ------------------------------------------------------------ ce que dit la banque
def _centimes(montant: dict | None) -> int | None:
    if not isinstance(montant, dict) or (montant.get("currency") or "EUR") != "EUR":
        return None
    try:
        return arrondir(Decimal(str(montant.get("amount"))) * 100)
    except (InvalidOperation, ValueError):
        return None


def _jour(texte) -> date | None:
    try:
        return date.fromisoformat(str(texte or "")[:10])
    except ValueError:
        return None


def jour_de_l_achat(libelle: str, debit: date) -> date | None:
    """Le jour écrit dans le libellé d'un paiement par carte, s'il tombe dans les quarante jours avant le débit."""
    for jour, mois, annee in _JOUR.findall(libelle):
        for an in ([int(annee) % 2000 + 2000] if annee else [debit.year, debit.year - 1]):
            try:
                d = date(an, int(mois), int(jour))
            except ValueError:
                continue
            if 0 <= (debit - d).days <= 40:
                return d
    return None


def operation(t: dict) -> dict | None:
    """Une opération de la banque : jour, libellé, montant signé, par carte ou non, débitée ou seulement annoncée."""
    montant = _centimes(t.get("transaction_amount"))
    jour = next((j for c in ("booking_date", "transaction_date", "value_date") if (j := _jour(t.get(c)))), None)
    if not montant or jour is None:
        return None
    debit = t.get("credit_debit_indicator") == "DBIT"
    montant = -abs(montant) if debit else abs(montant)
    textes = t.get("remittance_information") or []
    textes = [textes] if isinstance(textes, str) else textes
    en_face = (t.get("creditor") if debit else t.get("debtor")) or {}
    libelle = " ".join(" ".join(str(x) for x in textes if x).split()) or str(en_face.get("name") or "").strip()
    plat = classement._normaliser(libelle)
    passee = t.get("status") in (None, "", "BOOK")
    carte = bool(_CARTE.match(plat)) or (not passee and debit and not _AUTRE.match(plat))
    if carte and passee:
        jour = jour_de_l_achat(libelle, jour) or jour
    return {"date": jour.isoformat(), "libelle": libelle[:200] or "Opération sans libellé", "montant": montant,
            "carte": int(carte), "passee": int(passee)}


def _solde(reponse: dict) -> tuple[int, str, int] | None:
    connus = {}
    for s in reponse.get("balances") or []:
        montant = _centimes(s.get("balance_amount"))
        if montant is not None:
            if s.get("credit_debit_indicator") == "DBIT":
                montant = -abs(montant)
            connus.setdefault(s.get("balance_type") or "", (montant, _jour(s.get("reference_date") or s.get("last_change_date_time"))))
    genre = next((g for g in SOLDES if g in connus), next(iter(connus), None))
    if genre is None:
        return None
    montant, jour = connus[genre]
    return montant, (jour or date.today()).isoformat(), int(genre in COMPTABLES)


# ------------------------------------------------------------------- autoriser
def banques() -> list[str]:
    return sorted({str(b["name"]) for b in banque_api.api().appel("GET", "/aspsps", params={"country": PAYS}).get("aspsps") or []
                   if b.get("name") and "personal" in (b.get("psu_types") or ["personal"])}, key=db.sans_accents)


def adresse_de_retour(connues: list[str], nom_reseau: str | None) -> tuple[str, bool]:
    """L'adresse où la banque renvoie, et si Rubaro y répond (elle est en https : c'est le cas de l'accès depuis le
    téléphone). Sinon la page ne s'affiche pas, et son adresse se recopie."""
    directe = f"https://{nom_reseau}/banque/retour" if nom_reseau else None
    if directe and (not connues or directe in connues):
        return directe, True
    return (connues[0] if connues else "https://localhost:8771/banque/retour"), False


def commencer(conn: sqlite3.Connection, personne_id: int | None, banque: str, nom_reseau: str | None,
              connexion_id: int | None = None) -> dict:
    """Prépare l'accord à donner sur le site de la banque : {url, automatique}."""
    if connexion_id is not None:
        ligne = conn.execute("SELECT banque FROM banque_connexions WHERE id = ?", (connexion_id,)).fetchone()
        if ligne is None:
            raise ValueError("Cette connexion n'existe plus.")
        banque = ligne["banque"]
    banque = (banque or "").strip()
    etat = banque_api.verifier()
    if not etat["retours"]:
        raise ValueError("L'application n'a pas d'adresse de retour : ajoute-la sur le site d'Enable Banking (étape 1).")
    client = banque_api.api()
    choisie = next((b for b in client.appel("GET", "/aspsps", params={"country": PAYS}).get("aspsps") or []
                    if b.get("name") == banque), None)
    if choisie is None:
        raise ValueError("Choisis ta banque dans la liste.")
    secondes = choisie.get("maximum_consent_validity")
    duree = min(DUREE, timedelta(seconds=int(secondes))) if secondes else DUREE
    jusqu_au = datetime.now(timezone.utc).replace(microsecond=0) + duree - timedelta(minutes=5)
    adresse, automatique = adresse_de_retour(etat["retours"], nom_reseau)
    jeton = uuid.uuid4().hex
    url = client.appel("POST", "/auth", json={
        "access": {"valid_until": jusqu_au.isoformat()}, "aspsp": {"name": banque, "country": PAYS}, "state": jeton,
        "redirect_url": adresse, "psu_type": "personal"}).get("url")
    if not str(url or "").startswith("https://"):
        raise ErreurBanque("Enable Banking n'a pas donné la page de la banque : réessaie plus tard.")
    maintenant = time.monotonic()
    for j in [j for j, a in _ATTENTES.items() if a["expire"] < maintenant]:
        _ATTENTES.pop(j, None)
    _ATTENTES[jeton] = {"expire": maintenant + ATTENTE, "banque": banque, "connexion_id": connexion_id,
                        "personne_id": personne_id, "jusqu_au": jusqu_au.date().isoformat()}
    return {"url": url, "automatique": automatique}


def _cible(conn: sqlite3.Connection, iban: str, type_: str, pris: set[str]) -> str | None:
    """Le compte ou le livret de Rubaro dont le numéro est dans cet IBAN ; à défaut, le seul compte courant."""
    sans_espaces = "".join(iban.split()).upper()
    for table, genre in (("comptes", "compte"), ("livrets", "livret")):
        colonne = "numero_compte" if genre == "compte" else "numero"
        for r in conn.execute(f"SELECT id, {colonne} AS numero FROM {table} WHERE {colonne} IS NOT NULL ORDER BY id"):
            numero = "".join(r["numero"].split()).lstrip("0").upper()
            if len(numero) >= 5 and numero in sans_espaces and f"{genre}:{r['id']}" not in pris:
                return f"{genre}:{r['id']}"
    if type_ == "CACC" and (nom := referentiels.compte_courant(conn)):
        id = conn.execute("SELECT id FROM comptes WHERE nom = ?", (nom,)).fetchone()["id"]
        return None if f"compte:{id}" in pris else f"compte:{id}"
    return None


def terminer(conn: sqlite3.Connection, *, code: str | None, jeton: str | None, erreur: str | None = None) -> int:
    """Le retour de la banque : l'accord devient une connexion, ou en renouvelle une (ses comptes gardent leur place)."""
    attente = _ATTENTES.get(jeton or "")
    if attente is None or attente["expire"] < time.monotonic():
        raise ValueError("Cette autorisation a déjà servi ou a trop attendu : recommence depuis Rubaro.")
    _ATTENTES.pop(jeton)
    if erreur or not code:
        raise ValueError("La banque n'a pas donné son accord. Recommence depuis Rubaro quand tu veux.")
    session = banque_api.api().appel("POST", "/sessions", json={"code": code})
    recus = [c for c in session.get("accounts") or [] if isinstance(c, dict) and c.get("uid")]
    if not session.get("session_id") or not recus:
        raise ValueError("La banque n'a donné aucun compte : relie d'abord tes comptes sur le site d'Enable Banking"
                         " (étape 3), puis recommence.")
    jusqu_au = (_jour((session.get("access") or {}).get("valid_until")) or _jour(attente["jusqu_au"])).isoformat()
    comptes = []
    for c in recus:
        iban = "".join(str((c.get("account_id") or {}).get("iban") or "").split())
        comptes.append({"uid": str(c["uid"]), "iban": iban, "type": c.get("cash_account_type") or "", "fin": iban[-4:],
                        "empreinte": str(c.get("identification_hash") or c["uid"]),
                        "nom": " ".join(str(c.get("product") or c.get("details") or "").split())[:60]})
    for j in [j for j, a in _ATTENTES.items() if a["personne_id"] == attente["personne_id"]]:
        _ATTENTES.pop(j, None)             # les essais abandonnés de la même personne
    with transaction(conn):
        id = attente["connexion_id"]
        if id is None or not conn.execute("SELECT 1 FROM banque_connexions WHERE id = ?", (id,)).fetchone():
            # les mêmes comptes qu'une connexion déjà là : c'est elle qu'on renouvelle
            voulues = {c["empreinte"] for c in comptes}
            id = next((r["id"] for r in conn.execute("SELECT id FROM banque_connexions ORDER BY id") if voulues & {
                x[0] for x in conn.execute("SELECT empreinte FROM banque_comptes WHERE connexion_id = ?", (r["id"],))}), None)
        if id is None:
            id = conn.execute("INSERT INTO banque_connexions (banque, session, valide_jusqu_au, personne_id) VALUES (?, ?, ?, ?)",
                              (attente["banque"], session["session_id"], jusqu_au, attente["personne_id"])).lastrowid
        else:
            conn.execute("UPDATE banque_connexions SET banque = ?, session = ?, valide_jusqu_au = ?, finie = 0, erreur = NULL,"
                         " essai_le = NULL, lue_le = NULL WHERE id = ?", (attente["banque"], session["session_id"], jusqu_au, id))
        connus = {r["empreinte"]: r["id"] for r in conn.execute(
            "SELECT id, empreinte FROM banque_comptes WHERE connexion_id = ?", (id,))}
        for empreinte, compte in connus.items():
            if empreinte not in {c["empreinte"] for c in comptes}:
                conn.execute("DELETE FROM banque_comptes WHERE id = ?", (compte,))
        for c in comptes:
            if c["empreinte"] in connus:
                conn.execute("UPDATE banque_comptes SET uid = ? WHERE id = ?", (c["uid"], connus[c["empreinte"]]))
                continue
            genre, _, quoi = (_cible(conn, c["iban"], c["type"], _pris(conn)) or "").partition(":")
            conn.execute("INSERT INTO banque_comptes (connexion_id, uid, empreinte, nom, fin_iban, compte_id, livret_id)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?)", (id, c["uid"], c["empreinte"], c["nom"], c["fin"],
                                                           quoi if genre == "compte" else None, quoi if genre == "livret" else None))
        actions.noter(conn, attente["personne_id"], "banque connectée", attente["banque"])
    return id


def _pris(conn: sqlite3.Connection, sauf: int | None = None) -> set[str]:
    return {f"compte:{r['compte_id']}" if r["compte_id"] else f"livret:{r['livret_id']}" for r in conn.execute(
        "SELECT id, compte_id, livret_id FROM banque_comptes WHERE compte_id IS NOT NULL OR livret_id IS NOT NULL")
        if r["id"] != sauf}


def cibles(conn: sqlite3.Connection) -> list[dict]:
    """Ce qu'un compte de la banque peut être dans Rubaro (une carte n'a pas de compte à la banque)."""
    return [{"ref": f"compte:{r['id']}", "nom": r["nom"], "genre": "Comptes"} for r in conn.execute(
                "SELECT id, nom FROM comptes WHERE nature NOT IN ('carte', 'epargne') ORDER BY ordre, id")] + [
            {"ref": f"livret:{l['id']}", "nom": l["nom"] or l["titulaire"], "genre": "Épargne"} for l in epargne.lister_livrets(conn)]


def rattacher(conn: sqlite3.Connection, personne_id: int | None, id: int, ref: str) -> None:
    """Dit quel compte de Rubaro est ce compte de la banque ; vide : Rubaro ne le lit pas."""
    compte = conn.execute("SELECT * FROM banque_comptes WHERE id = ?", (id,)).fetchone()
    if compte is None:
        raise ValueError("Ce compte n'existe plus.")
    if ref and ref not in {c["ref"] for c in cibles(conn)}:
        raise ValueError("Choisis un compte de la liste.")
    if ref in _pris(conn, sauf=id):
        raise ValueError("Ce compte de Rubaro est déjà relié à un autre compte de la banque.")
    genre, _, quoi = ref.partition(":")
    with transaction(conn):
        conn.execute("DELETE FROM operations WHERE banque = ?", (id,))
        conn.execute("UPDATE banque_comptes SET compte_id = ?, livret_id = ?, solde = NULL, solde_au = NULL, lu_le = NULL WHERE id = ?",
                     (quoi if genre == "compte" else None, quoi if genre == "livret" else None, id))
        conn.execute("DELETE FROM banque_operations WHERE banque_compte_id = ?", (id,))
        conn.execute("UPDATE banque_connexions SET lue_le = NULL WHERE id = ?", (compte["connexion_id"],))
        actions.noter(conn, personne_id, "compte de la banque relié", compte["fin_iban"] and f"…{compte['fin_iban']}")


def deconnecter(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """Oublie la connexion et ce qu'elle a lu, lignes provisoires comprises ; la banque en est prévenue si c'est possible."""
    ligne = conn.execute("SELECT banque, session FROM banque_connexions WHERE id = ?", (id,)).fetchone()
    if ligne is None:
        return
    try:
        banque_api.api().appel("DELETE", f"/sessions/{ligne['session']}")
    except ErreurBanque:
        pass                               # déjà finie, ou pas de réseau : elle s'éteindra à sa date
    with transaction(conn):
        conn.execute("DELETE FROM operations WHERE banque IN (SELECT id FROM banque_comptes WHERE connexion_id = ?)", (id,))
        conn.execute("DELETE FROM banque_connexions WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "banque déconnectée", ligne["banque"])


def oublier_cle(conn: sqlite3.Connection, personne_id: int | None) -> None:
    for r in conn.execute("SELECT id FROM banque_connexions").fetchall():
        deconnecter(conn, personne_id, r["id"])
    banque_api.oublier_cle()


# ------------------------------------------------------------------------ lire
def _depuis(conn: sqlite3.Connection, compte_id: int, aujourdhui: date) -> date:
    """Assez loin pour rejoindre le dernier relevé importé."""
    nom = conn.execute("SELECT nom FROM comptes WHERE id = ?", (compte_id,)).fetchone()["nom"]
    au = _jour(journal.fin_des_releves_du_compte(conn, nom))
    voulu = min(aujourdhui - timedelta(days=JOURS_LUS), au - timedelta(days=ECART) if au else aujourdhui)
    return max(voulu, aujourdhui - timedelta(days=JOURS_MAX))


def _operations(client, uid: str, depuis: date) -> list[dict]:
    lues, suite, vues = [], None, set()
    while True:
        page = client.appel("GET", f"/accounts/{uid}/transactions",
                            params={"date_from": depuis.isoformat(), **({"continuation_key": suite} if suite else {})})
        lues += [o for t in page.get("transactions") or [] if (o := operation(t))]
        suite = page.get("continuation_key")
        if not suite or suite in vues:
            return lues
        vues.add(suite)


def lire(conn: sqlite3.Connection, id: int) -> None:
    """Lit la banque maintenant. Tout ou rien : une lecture qui échoue laisse la précédente en place, et dit pourquoi."""
    with _VERROU:
        connexion = conn.execute("SELECT * FROM banque_connexions WHERE id = ?", (id,)).fetchone()
        if connexion is None:
            raise ValueError("Cette connexion n'existe plus.")
        comptes = conn.execute("SELECT * FROM banque_comptes WHERE connexion_id = ? AND (compte_id IS NOT NULL OR livret_id"
                               " IS NOT NULL)", (id,)).fetchall()
        if not comptes:
            raise ValueError("Dis d'abord à Rubaro quels comptes de la banque il doit suivre.")
        quand, aujourdhui = _maintenant(), date.today()
        try:
            if connexion["finie"] or connexion["valide_jusqu_au"] < aujourdhui.isoformat():
                raise ErreurBanque("L'autorisation donnée à la banque est finie : renouvelle-la.", "fin")
            client, lus = banque_api.api(), []
            for c in comptes:
                solde = _solde(client.appel("GET", f"/accounts/{c['uid']}/balances"))
                depuis = _depuis(conn, c["compte_id"], aujourdhui) if c["compte_id"] else None
                lus.append((c["id"], solde, depuis, _operations(client, c["uid"], depuis) if depuis else []))
        except ErreurBanque as e:
            conn.execute("UPDATE banque_connexions SET essai_le = ?, erreur = ?, finie = ? WHERE id = ?",
                         (quand.isoformat(), str(e), int(e.genre == "fin"), id))
            if e.genre == "limite":
                conn.execute("INSERT INTO banque_lectures (connexion_id, le, refusee) VALUES (?, ?, 1)", (id, quand.isoformat()))
            raise
        with transaction(conn):
            for compte_id, solde, depuis, operations in lus:
                if solde:
                    conn.execute("UPDATE banque_comptes SET solde = ?, solde_au = ?, solde_sur = ? WHERE id = ?", (*solde, compte_id))
                conn.execute("UPDATE banque_comptes SET lu_le = ?, lues_depuis = ? WHERE id = ?",
                             (quand.isoformat(), depuis and depuis.isoformat(), compte_id))
                conn.execute("DELETE FROM banque_operations WHERE banque_compte_id = ?", (compte_id,))
                conn.executemany("INSERT INTO banque_operations (banque_compte_id, date, libelle, montant, carte, passee)"
                                 f" VALUES ({compte_id}, :date, :libelle, :montant, :carte, :passee)", operations)
            conn.execute("UPDATE banque_connexions SET lue_le = ?, essai_le = NULL, erreur = NULL WHERE id = ?",
                         (quand.isoformat(), id))
            conn.execute("DELETE FROM banque_lectures WHERE le <= ? OR (connexion_id = ? AND refusee = 1)",
                         ((quand - JOURNEE).isoformat(), id))
            conn.execute("INSERT INTO banque_lectures (connexion_id, le) VALUES (?, ?)", (id, quand.isoformat()))
        banque_journal.suivre(conn)


def lectures(conn: sqlite3.Connection, id: int) -> dict:
    """Combien de lectures la banque permet encore, et l'heure de la prochaine quand il n'en reste plus. `rendue` : quand la plus
    ancienne sortira du compte."""
    quand = _maintenant()
    faites = [(datetime.fromisoformat(r["le"]), r["refusee"]) for r in conn.execute(
        "SELECT le, refusee FROM banque_lectures WHERE connexion_id = ? AND le > ? ORDER BY le",
        (id, (quand - JOURNEE).isoformat()))]
    bonnes = [le for le, refusee in faites if not refusee]
    refus = [le for le, refusee in faites if refusee and quand - le < APRES_ECHEC]      # une lecture réussie les efface
    restantes, prochaine = max(PAR_JOUR - len(bonnes), 0), None
    if refus:
        restantes, prochaine = 0, refus[-1] + APRES_ECHEC
    elif not restantes:
        prochaine = bonnes[-PAR_JOUR] + JOURNEE
    return {"restantes": restantes, "sur": PAR_JOUR, "prochaine": prochaine.isoformat() if prochaine else None,
            "rendue": (bonnes[0] + JOURNEE).isoformat() if bonnes else None}


def lire_si_besoin(conn: sqlite3.Connection) -> int:
    """Les lectures faites toutes seules, aux heures choisies ; si Rubaro était fermé à cette heure-là, dès qu'il est ouvert. Jamais
    avant la première heure du jour, sauf pour une banque jamais lue. Rend combien ont eu lieu."""
    if not banque_api.etat()["configuree"]:
        return 0
    heures = banque_journal.reglages(conn)["heures"]
    if not heures:
        return 0
    quand, faites = _maintenant(), 0
    prevues = [p for h in heures if (p := datetime.fromisoformat(f"{quand:%Y-%m-%d}T{h}:00")) <= quand]
    for c in conn.execute("SELECT * FROM banque_connexions WHERE finie = 0 AND id IN (SELECT connexion_id FROM banque_comptes"
                          " WHERE compte_id IS NOT NULL OR livret_id IS NOT NULL)").fetchall():
        if c["lue_le"] and (not prevues or datetime.fromisoformat(c["lue_le"]) >= prevues[-1] - JUSTE_AVANT):
            continue
        essai = c["essai_le"] and datetime.fromisoformat(c["essai_le"])
        if essai and quand - essai < APRES_ECHEC and not (prevues and essai < prevues[-1]):
            continue
        permises = lectures(conn, c["id"])
        if permises["restantes"] < 2 and not (permises["restantes"] and quand + BIENTOT_RENDUE >= datetime.fromisoformat(permises["rendue"])):
            continue                                      # la dernière reste pour le bouton
        try:
            lire(conn, c["id"])
            faites += 1
        except ErreurBanque as e:
            log.warning("lecture de la banque : %s", e.genre)
    return faites


# ------------------------------------------------------------------- rapprocher
def en_attente(conn: sqlite3.Connection, compte_id: int | None = None) -> list[dict]:
    """Les opérations lues à la banque qu'aucune ligne d'un relevé n'a encore : même montant, à trois jours près, les plus
    proches d'abord. Un achat par carte se cherche aussi sur les comptes de carte."""
    lues = banque_journal.lues(conn)
    if not lues:
        return []
    cartes = banque_journal.cartes(conn)
    vues, _ = banque_journal.apparier(lues, banque_journal.lignes_des_releves(conn, lues), cartes)
    classeur = classement.charger_classeur(conn)
    fins: dict[str, str] = {}              # jusqu'où vont les relevés : du compte, et du plus en retard des comptes de carte
    for nom in {o["compte"] for o in lues} | cartes:
        fins[nom] = journal.fin_des_releves_du_compte(conn, nom) or ""
    fin_cartes = min((fins[c] for c in cartes), default="9999")
    attente = []
    for o in lues:
        if o["id"] in vues or (compte_id is not None and o["compte_id"] != compte_id):
            continue
        regle = classeur.par_regle(o["libelle"])
        fin = _jour(min(fins[o["compte"]], fin_cartes) if o["carte"] else fins[o["compte"]])
        attente.append({**{k: o[k] for k in ("id", "date", "libelle", "montant", "compte", "compte_id")},
                        "carte": bool(o["carte"]), "passee": bool(o["passee"]), "categorie": regle[0] if regle else None,
                        "ancienne": bool(fin and _jour(o["date"]) < fin - timedelta(days=ANCIENNE))})
    return attente


def _ecart(conn: sqlite3.Connection, b: sqlite3.Row, attente: list[dict]) -> int | None:
    """Solde de la banque − (solde d'après les relevés + ce qui attend le sien) ; None quand la comparaison n'aurait pas de sens :
    solde de départ inconnu, solde non comptable, ou achats d'une carte à débit différé dont le débit groupé manque."""
    from .tableau_de_bord import depart_des_releves
    nom = conn.execute("SELECT nom FROM comptes WHERE id = ?", (b["compte_id"],)).fetchone()["nom"]
    if b["solde"] is None or not b["solde_sur"] or not conn.execute(
            "SELECT 1 FROM rapprochements WHERE compte = ?", (nom,)).fetchone():
        return None
    jour = (b["lu_le"] or b["solde_au"])[:10]
    siennes = [o for o in attente if o["compte_id"] == b["compte_id"] and o["passee"]]
    differe = conn.execute("SELECT 1 FROM comptes WHERE nature = 'carte'").fetchone()
    if differe and any(o["carte"] for o in siennes):
        return None
    lignes = conn.execute("SELECT coalesce(sum(CASE type WHEN 'Revenu' THEN montant ELSE -montant END), 0) FROM operations"
                          " WHERE compte = ? AND banque IS NULL AND substr(date, 1, 10) <= ?", (nom, jour)).fetchone()[0]
    lignes += banque_journal.en_avance(conn, nom, jour, des_releves=True)
    return b["solde"] - depart_des_releves(conn, nom) - lignes - sum(o["montant"] for o in siennes)


def apercu(conn: sqlite3.Connection, compte_id: int | None = None) -> dict:
    """Pour les pages des comptes : le solde lu à la banque et ce qui attend son relevé. `connectee` : il y a une banque."""
    lignes, principale = conn.execute("SELECT * FROM banque_connexions").fetchall(), banque_journal.principale(conn)
    if not lignes:
        return {"connectee": False, "principale": principale, "soldes": {}, "attente": [], "lue_le": None, "souci": None, "temoin": None}
    attente = en_attente(conn, compte_id)
    soldes = {r["compte_id"]: {"solde": r["solde"], "au": r["solde_au"], "lu_le": r["lu_le"], "ecart": _ecart(conn, r, attente)} for r in conn.execute(
        "SELECT * FROM banque_comptes WHERE compte_id IS NOT NULL AND solde IS NOT NULL")
        if compte_id in (None, r["compte_id"])}
    lues = [c["lue_le"] for c in lignes if c["lue_le"]]
    return {"connectee": True, "principale": principale, "soldes": soldes, "attente": attente, "lue_le": min(lues) if lues else None,
            "souci": next((c["erreur"] for c in lignes if c["erreur"]), None), "temoin": temoin(conn, date.today())}


def soldes(conn: sqlite3.Connection) -> dict[str, dict]:
    """Nom du compte → son dernier solde lu à la banque."""
    return {r["nom"]: {"solde": r["solde"], "au": r["solde_au"]} for r in conn.execute(
        "SELECT c.nom, b.solde, b.solde_au FROM banque_comptes b JOIN comptes c ON c.id = b.compte_id WHERE b.solde IS NOT NULL")}


# ------------------------------------------------------------------------ état
def connexions(conn: sqlite3.Connection, aujourdhui: date) -> list[dict]:
    sortie = []
    for c in conn.execute("SELECT * FROM banque_connexions ORDER BY id"):
        reste = (_jour(c["valide_jusqu_au"]) - aujourdhui).days
        sortie.append({"id": c["id"], "banque": c["banque"], "valide_jusqu_au": c["valide_jusqu_au"], "reste": max(reste, 0),
                       "etat": "finie" if c["finie"] or reste < 0 else "bientot" if reste <= BIENTOT else "ouverte",
                       "lue_le": c["lue_le"], "erreur": c["erreur"], "lectures": lectures(conn, c["id"]),
                       "comptes": [{"id": b["id"], "nom": b["nom"], "fin_iban": b["fin_iban"], "solde": b["solde"],
                                    "solde_au": b["solde_au"], "ref": f"compte:{b['compte_id']}" if b["compte_id"] else
                                    f"livret:{b['livret_id']}" if b["livret_id"] else ""} for b in conn.execute(
                                        "SELECT * FROM banque_comptes WHERE connexion_id = ? ORDER BY id", (c["id"],))]})
    return sortie


def temoin(conn: sqlite3.Connection, aujourdhui: date) -> dict | None:
    """La pastille à côté du logo : « ok », « attention » ou « coupee », la raison en clair, et les lectures qui restent. Avec
    plusieurs banques, la moins bien portante. None : aucune banque reliée."""
    vues = []
    for c in connexions(conn, aujourdhui):
        suivie = any(x["ref"] for x in c["comptes"])
        ancienne = c["lue_le"] and _maintenant() - datetime.fromisoformat(c["lue_le"]) > PERIMEE
        etat_, raison = (("coupee", "l'accès est fini, renouvelle-le") if c["etat"] == "finie"
                         else ("attention", "dis quels comptes suivre") if not suivie
                         else ("attention", c["erreur"]) if c["erreur"]
                         else ("attention", "pas encore lue") if not c["lue_le"]
                         else ("attention", f"l'accès finit dans {c['reste']} jour{'s' if c['reste'] > 1 else ''}") if c["etat"] == "bientot"
                         else ("attention", "pas lue depuis longtemps") if ancienne else ("ok", "connectée"))
        vues.append({"etat": etat_, "banque": c["banque"], "raison": raison, "lue_le": c["lue_le"],
                     "lisible": suivie and c["etat"] != "finie", **c["lectures"]})
    if not vues:
        return None
    pire = min(vues, key=lambda v: ("coupee", "attention", "ok").index(v["etat"]))
    lisibles = [v for v in vues if v["lisible"]]
    compte = min(lisibles, key=lambda v: v["restantes"]) if lisibles else pire
    return {**pire, "lisible": bool(lisibles), **{k: compte[k] for k in ("restantes", "sur", "prochaine")}}


def etat(conn: sqlite3.Connection, aujourdhui: date, nom_reseau: str | None) -> dict:
    """Ce que montre le guide des Réglages."""
    cle = banque_api.etat()
    adresse, automatique = adresse_de_retour(cle["retours"], nom_reseau)
    maintenant = time.monotonic()
    return {"cle": {k: cle[k] for k in ("configuree", "nom", "active")}, "retour": {"adresse": adresse, "automatique": automatique},
            "attente": any(a["expire"] > maintenant for a in _ATTENTES.values()),
            "connexions": connexions(conn, aujourdhui), "cibles": cibles(conn), "reglages": banque_journal.reglages(conn)}


class Lecteur:
    """Un fil discret qui regarde toutes les cinq minutes si une lecture est due."""
    ATTENTE, PREMIER = 5 * 60, 20

    def __init__(self):
        self._chemin: Path | None = None
        self._fil: threading.Thread | None = None

    def demarrer(self, chemin: Path) -> None:
        self._chemin = Path(chemin)
        if self._fil is None:
            self._fil = threading.Thread(target=self._tourner, name="pecule-banque", daemon=True)
            self._fil.start()

    def _tourner(self) -> None:
        pause, premier = self.PREMIER, True
        while True:
            time.sleep(pause)
            pause = self.ATTENTE
            if self._chemin is None or not self._chemin.is_file():
                continue
            try:
                conn = db.connecter(self._chemin)
                try:
                    if premier:             # ce que la dernière lecture a laissé, avant même d'en faire une autre
                        premier = False
                        banque_journal.suivre(conn)
                    lire_si_besoin(conn)
                finally:
                    conn.close()
            except Exception as e:   # le fil ne doit jamais mourir ; le détail pourrait contenir des données de la banque
                log.error("lecture de la banque : %s", type(e).__name__)


LECTEUR = Lecteur()
