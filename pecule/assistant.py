"""Claude dans Pécule : la messagerie du Tableau de bord, et l'analyse du bilan du mois faite toute seule.

Pécule appelle l'API de Claude avec la clé du foyer. La clé est rangée dans un fichier du dossier de données, jamais
dans la base (elle ne part donc pas dans les sauvegardes) ; à défaut, Pécule lit ANTHROPIC_API_KEY. L'écran n'en voit
que les quatre derniers caractères.

Claude lit les données avec les outils du connecteur (mcp_serveur : les mêmes que pour Claude Desktop, en lecture
seule sauf enregistrer_analyse). La conversation de chaque personne est gardée message par message, telle que l'API
l'a rendue, et rejouée à l'identique à la question suivante. Un tour (la question, les allers-retours avec les outils,
la réponse) n'est enregistré qu'une fois fini : une erreur en route ne laisse rien de bancal.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import anthropic

from . import bilan, config, db, mcp_serveur
from .db import transaction

log = logging.getLogger(__name__)

FICHIER_CLE = "claude-api.json"
MODELES: list[dict[str, str]] = [
    {"id": "claude-opus-5-5", "nom": "Claude Opus 5.5", "detail": "Fin et fiable : le bon choix pour la plupart des questions.",
     "prix": "4 $ / 20 $ le million de jetons (entrée / sortie)"},
    {"id": "claude-sonnet-5-5", "nom": "Claude Sonnet 5.5", "detail": "Rapide et précis, deux fois moins cher.",
     "prix": "2 $ / 10 $ le million de jetons"},
    {"id": "claude-haiku-5-5", "nom": "Claude Haiku 5.5", "detail": "Le plus rapide et de loin le moins cher, pour les questions simples.",
     "prix": "0,10 $ / 0,50 $ le million de jetons"},
    {"id": "claude-fable-5-2", "nom": "Claude Fable 5.2", "detail": "Le plus puissant, pour les questions de fond ; le plus cher et le plus lent.",
     "prix": "8 $ / 40 $ le million de jetons"},
]
NOMS = {m["id"]: m["nom"] for m in MODELES}
MODELE_DEFAUT = "claude-opus-5-5"
SANS_REPLI = {"claude-haiku-5-5"}   # pas de repli côté serveur si Claude refuse : la réponse dit simplement non
BETA_REPLI = "server-side-fallback-2026-07-01"
MODES = ("jamais", "import", "mois")
JOUR_DEFAUT = 5
MAX_JETONS = 16000
MAX_TOURS = 15          # allers-retours avec les outils pour une question
QUESTION_MAX = 4000
APRES_ECHEC = timedelta(hours=6)

SYSTEME = mcp_serveur.INSTRUCTIONS + """
Ici, tu réponds dans la messagerie de Pécule (la tuile « Demander à Claude » du Tableau de bord), à une personne du
foyer, sur son épargne, ses revenus, ses dépenses, ses imports, ses factures, ses impôts…
- Va chercher les chiffres avec les outils plutôt que de supposer, et dis de quelle période tu parles.
- Réponds en français, simplement et brièvement : quelques phrases ou une courte liste, les montants en euros.
- Mise en forme simple : des paragraphes séparés par une ligne vide, des listes dont chaque ligne commence par « - »,
  **gras** pour un chiffre clé. Pas de titre ni de tableau.
- Tu ne modifies rien dans Pécule (sauf l'analyse du bilan, si on te la demande) : pour importer un relevé, classer
  une opération ou changer un réglage, dis où le faire dans Pécule (Importer, Journal, Réglages…).
"""


class AssistantErreur(ValueError):
    """Une erreur à montrer telle quelle (en français) : renvoyée en 400 par l'API de Pécule."""


# --- la clé ----------------------------------------------------------------------------------------------------------

def _fichier_cle() -> Path:
    return config.dossier_donnees() / FICHIER_CLE


def _cle_du_fichier() -> str | None:
    try:
        cle = json.loads(_fichier_cle().read_text(encoding="utf-8")).get("cle")
    except (OSError, ValueError, AttributeError):
        return None
    return cle if isinstance(cle, str) and cle else None


def cle_api() -> str | None:
    return _cle_du_fichier() or os.environ.get("ANTHROPIC_API_KEY") or None


def etat_cle() -> dict:
    """Configurée ou non, d'où elle vient, ses quatre derniers caractères : jamais la clé elle-même."""
    fichier = _cle_du_fichier()
    cle = fichier or os.environ.get("ANTHROPIC_API_KEY") or None
    if not cle:
        return {"configuree": False, "fin": None, "source": None}
    return {"configuree": True, "fin": cle[-4:], "source": "fichier" if fichier else "environnement"}


def enregistrer_cle(cle: Any) -> None:
    cle = cle.strip() if isinstance(cle, str) else ""
    if not cle.startswith("sk-ant-") or len(cle) < 30 or len(cle) > 300 or any(c.isspace() for c in cle):
        raise ValueError("Ce n'est pas une clé d'API Claude : elle commence par « sk-ant- » (console.anthropic.com).")
    fichier = _fichier_cle()
    provisoire = fichier.with_suffix(".tmp")
    descripteur = os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descripteur, "w", encoding="utf-8") as f:
        json.dump({"cle": cle}, f)
    os.replace(provisoire, fichier)


def oublier_cle() -> None:
    _fichier_cle().unlink(missing_ok=True)


# --- les réglages (table meta : communs au foyer) ---------------------------------------------------------------------

def _meta(conn: sqlite3.Connection, cle: str) -> str | None:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return ligne["valeur"] if ligne else None


def _ecrire_meta(conn: sqlite3.Connection, cle: str, valeur: str | None) -> None:
    conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                 (cle, valeur))


def reglages(conn: sqlite3.Connection) -> dict:
    modele = _meta(conn, "assistant_modele")
    mode = _meta(conn, "analyse_auto")
    try:
        jour = int(_meta(conn, "analyse_jour") or JOUR_DEFAUT)
    except ValueError:
        jour = JOUR_DEFAUT
    return {"modele": modele if modele in NOMS else MODELE_DEFAUT,
            "analyse": {"mode": mode if mode in MODES else "jamais", "jour": jour if 1 <= jour <= 28 else JOUR_DEFAUT}}


def regler(conn: sqlite3.Connection, *, modele: Any = None, mode: Any = None, jour: Any = None) -> dict:
    if modele is not None and modele not in NOMS:
        raise ValueError(f"Modèle inconnu : {modele}.")
    if mode is not None and mode not in MODES:
        raise ValueError(f"Fréquence inconnue : {mode}.")
    if jour is not None and (not isinstance(jour, int) or isinstance(jour, bool) or not 1 <= jour <= 28):
        raise ValueError("Le jour de l'analyse va du 1er au 28 du mois.")
    with transaction(conn):
        if modele is not None:
            _ecrire_meta(conn, "assistant_modele", modele)
        if mode is not None:
            _ecrire_meta(conn, "analyse_auto", mode)
        if jour is not None:
            _ecrire_meta(conn, "analyse_jour", str(jour))
    return reglages(conn)


def etat_analyse(conn: sqlite3.Connection) -> dict:
    return {"essai_le": _meta(conn, "analyse_auto_essai"), "erreur": _meta(conn, "analyse_auto_erreur")}


# --- la conversation --------------------------------------------------------------------------------------------------

def fabrique_client(cle: str) -> Any:
    return anthropic.Anthropic(api_key=cle, max_retries=2)


def _ligne(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "role": r["role"], "texte": r["texte"], "modele": r["modele"],
            "nom_modele": NOMS.get(r["modele"] or "", r["modele"]), "cree_le": r["cree_le"]}


def messages(conn: sqlite3.Connection, personne_id: int) -> list[dict]:
    """Ce qui s'affiche dans la messagerie : les questions et les réponses, sans les allers-retours avec les outils."""
    return [_ligne(r) for r in conn.execute(
        "SELECT id, role, texte, modele, cree_le FROM assistant_messages WHERE personne_id = ? AND texte IS NOT NULL"
        " ORDER BY id", (personne_id,))]


def effacer(conn: sqlite3.Connection, personne_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM assistant_messages WHERE personne_id = ?", (personne_id,))


def _historique(conn: sqlite3.Connection, personne_id: int) -> list[dict]:
    return [{"role": r["role"], "content": json.loads(r["contenu"])} for r in conn.execute(
        "SELECT role, contenu FROM assistant_messages WHERE personne_id = ? ORDER BY id", (personne_id,))]


def _async(coroutine):
    """Les outils du connecteur sont asynchrones ; ici on attend leur résultat (dans un fil à part si une boucle
    tourne déjà dans celui-ci)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(1) as fil:
        return fil.submit(asyncio.run, coroutine).result()


class _Outils:
    def __init__(self, chemin: Path):
        self.serveur = mcp_serveur.creer(chemin)
        self.liste = [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
                      for t in _async(self.serveur.list_tools())]
        self.noms = {t["name"] for t in self.liste}

    def appeler(self, bloc: dict) -> dict:
        nom, entree = bloc["name"], bloc.get("input") or {}
        resultat = {"type": "tool_result", "tool_use_id": bloc["id"]}
        if nom not in self.noms:
            return {**resultat, "content": f"Outil inconnu : {nom}.", "is_error": True}
        try:
            r = _async(self.serveur.call_tool(nom, entree))
        except Exception as e:   # arguments refusés, base illisible… : Claude le lit et se reprend
            return {**resultat, "content": f"Erreur : {e}", "is_error": True}
        texte = "\n".join(getattr(c, "text", "") for c in r.content) or "{}"
        return {**resultat, "content": texte, **({"is_error": True} if r.is_error else {})}


def _message_d_erreur(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "La clé d'API Claude est refusée : vérifie-la dans Réglages → Claude."
    if isinstance(e, anthropic.PermissionDeniedError):
        return "Cette clé d'API n'a pas le droit d'utiliser ce modèle : choisis-en un autre dans Réglages → Claude."
    if isinstance(e, anthropic.NotFoundError):
        return "Ce modèle n'est pas disponible avec ta clé : choisis-en un autre dans Réglages → Claude."
    if isinstance(e, anthropic.RateLimitError):
        return "Claude reçoit trop de demandes pour le moment : réessaie dans une minute."
    if isinstance(e, anthropic.BadRequestError):
        detail = ""
        if isinstance(e.body, dict):
            detail = str((e.body.get("error") or {}).get("message") or "")
        if "credit" in detail.lower():
            return "Le crédit du compte Claude est épuisé : recharge-le sur console.anthropic.com (Billing)."
        return ("Claude n'a pas accepté la demande" + (f" ({detail[:200]})" if detail else "")
                + ". Si ça se répète, commence une nouvelle conversation.")
    if isinstance(e, anthropic.APIConnectionError):
        return "Impossible de joindre Claude : vérifie la connexion à internet, puis réessaie."
    if isinstance(e, anthropic.APIStatusError):
        return "Claude est indisponible ou surchargé pour le moment : réessaie un peu plus tard."
    return f"Claude n'a pas pu répondre : {e}"


def _bloc(b: Any) -> dict:
    return b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else dict(b)


def _boucle(conn: sqlite3.Connection, chemin: Path, systeme: str, historique: list[dict]) -> tuple[list[dict], str, str]:
    """Interroge Claude jusqu'à sa réponse finale, en exécutant les outils qu'il demande. Rend les messages ajoutés
    à l'historique (réponses de Claude et résultats des outils), le texte final et le modèle qui a répondu."""
    cle = cle_api()
    if not cle:
        raise AssistantErreur("Ajoute d'abord ta clé d'API Claude dans Réglages → Claude.")
    modele = reglages(conn)["modele"]
    client = fabrique_client(cle)
    outils = _Outils(chemin)
    repli = {} if modele in SANS_REPLI else {"betas": [BETA_REPLI], "fallbacks": "default"}
    # le texte stable d'abord (mis en cache), la date du jour après
    systeme_blocs = [{"type": "text", "text": systeme},
                     {"type": "text", "text": f"Aujourd'hui, nous sommes le {date.today().isoformat()}."}]
    ajoutes: list[dict] = []
    for _ in range(MAX_TOURS):
        try:
            r = client.beta.messages.create(
                model=modele, max_tokens=MAX_JETONS, system=systeme_blocs, tools=outils.liste,
                messages=historique + ajoutes, cache_control={"type": "ephemeral"}, **repli)
        except anthropic.APIError as e:
            raise AssistantErreur(_message_d_erreur(e)) from e
        if r.stop_reason == "refusal":
            raise AssistantErreur("Claude n'a pas voulu répondre à cette question. Reformule-la, ou commence une"
                                  " nouvelle conversation.")
        contenu = [_bloc(b) for b in r.content]
        ajoutes.append({"role": "assistant", "content": contenu})
        if r.stop_reason == "pause_turn":
            continue
        demandes = [b for b in contenu if b.get("type") == "tool_use"]
        if r.stop_reason == "tool_use" and demandes:
            ajoutes.append({"role": "user", "content": [outils.appeler(b) for b in demandes]})
            continue
        texte = "\n\n".join(b["text"] for b in contenu if b.get("type") == "text" and b.get("text")).strip()
        if r.stop_reason == "max_tokens":
            texte = (texte + "\n\n(Réponse coupée : elle était trop longue.)").strip()
        if not texte:
            texte = "(Claude n'a rien répondu.)"
        return ajoutes, texte, r.model or modele
    raise AssistantErreur("Claude a fait trop de recherches pour cette question : pose-la plus précisément.")


_VERROUS: dict[int, threading.Lock] = {}
_VERROU_GLOBAL = threading.Lock()


def demander(conn: sqlite3.Connection, chemin: Path, personne_id: int, question: Any) -> list[dict]:
    """Pose une question à Claude dans la conversation de la personne ; rend la question et la réponse affichables."""
    question = question.strip() if isinstance(question, str) else ""
    if not question:
        raise ValueError("Écris ta question.")
    if len(question) > QUESTION_MAX:
        raise ValueError(f"Ta question dépasse {QUESTION_MAX} caractères : raccourcis-la.")
    with _VERROU_GLOBAL:
        verrou = _VERROUS.setdefault(personne_id, threading.Lock())
    if not verrou.acquire(blocking=False):
        raise AssistantErreur("Claude répond encore à ta question précédente.")
    try:
        demande = {"role": "user", "content": [{"type": "text", "text": question}]}
        ajoutes, texte, modele = _boucle(conn, chemin, SYSTEME, _historique(conn, personne_id) + [demande])
        maintenant = datetime.now().isoformat(timespec="seconds")
        lignes = [(demande, question)] + [(m, None) for m in ajoutes[:-1]] + [(ajoutes[-1], texte)]
        ids = []
        with transaction(conn):
            for m, visible in lignes:
                ids.append(conn.execute(
                    "INSERT INTO assistant_messages (personne_id, role, contenu, texte, modele, cree_le)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (personne_id, m["role"], json.dumps(m["content"], ensure_ascii=False), visible,
                     modele if m["role"] == "assistant" else None, maintenant)).lastrowid)
        return [_ligne(r) for r in conn.execute(
            "SELECT id, role, texte, modele, cree_le FROM assistant_messages WHERE id IN (?, ?) ORDER BY id",
            (ids[0], ids[-1]))]
    finally:
        verrou.release()


# --- l'analyse du bilan -----------------------------------------------------------------------------------------------

def analyser(conn: sqlite3.Connection, chemin: Path, mois: str | None = None) -> dict:
    """Le bilan du mois (par défaut le dernier mois complet) analysé par Claude et rangé en tête de la page Bilan."""
    mois = mois or bilan.mois_par_defaut(conn)
    if not mois:
        raise AssistantErreur("Pas encore de mois à analyser : importe d'abord un relevé.")
    avant = conn.execute("SELECT ecrit_le FROM analyses WHERE mois = ?", (mois,)).fetchone()
    commande = mcp_serveur.COMMANDE_BILAN.format(quel=f"mois {mois}", argument=f" avec mois = « {mois} »")
    _, texte, _ = _boucle(conn, chemin, mcp_serveur.INSTRUCTIONS,
                          [{"role": "user", "content": [{"type": "text", "text": commande}]}])
    apres = conn.execute("SELECT texte, ecrit_le FROM analyses WHERE mois = ?", (mois,)).fetchone()
    if apres is None or (avant is not None and apres["ecrit_le"] == avant["ecrit_le"]):
        bilan.enregistrer_analyse(conn, mois, texte)   # Claude a répondu sans ranger son analyse : on la range
        apres = conn.execute("SELECT texte FROM analyses WHERE mois = ?", (mois,)).fetchone()
    return {"mois": mois, "texte": apres["texte"]}


def analyse_due(conn: sqlite3.Connection, aujourdhui: date) -> str | None:
    """Le mois à analyser maintenant d'après le réglage (« après l'import » ou « chaque mois le jour N »), ou None :
    jamais en démonstration, ni sans clé, ni le mois en cours, ni un mois déjà analysé."""
    r = reglages(conn)["analyse"]
    if r["mode"] == "jamais" or config.est_demo() or not cle_api():
        return None
    if r["mode"] == "mois" and aujourdhui.day < r["jour"]:
        return None
    mois = bilan.mois_par_defaut(conn)
    if not mois or mois >= aujourdhui.strftime("%Y-%m"):
        return None
    if conn.execute("SELECT 1 FROM analyses WHERE mois = ?", (mois,)).fetchone():
        return None
    return mois


def analyse_programmee(conn: sqlite3.Connection, chemin: Path, aujourdhui: date | None = None) -> str | None:
    """Fait l'analyse si elle est due ; après un échec, attend six heures avant de réessayer. Rend le mois analysé."""
    aujourdhui = aujourdhui or date.today()
    mois = analyse_due(conn, aujourdhui)
    if not mois:
        return None
    essai = _meta(conn, "analyse_auto_essai")
    if _meta(conn, "analyse_auto_erreur") and essai:
        try:
            if datetime.now() - datetime.fromisoformat(essai) < APRES_ECHEC:
                return None
        except ValueError:
            pass
    with transaction(conn):
        _ecrire_meta(conn, "analyse_auto_essai", datetime.now().isoformat(timespec="seconds"))
    try:
        analyser(conn, chemin, mois)
    except ValueError as e:
        with transaction(conn):
            _ecrire_meta(conn, "analyse_auto_erreur", str(e))
        log.warning("analyse programmée de %s : %s", mois, e)
        return None
    with transaction(conn):
        _ecrire_meta(conn, "analyse_auto_erreur", None)
    return mois


class Planificateur:
    """Un fil discret qui regarde toutes les 30 minutes (et juste après un import) si l'analyse est due."""
    ATTENTE = 30 * 60
    PREMIER = 60

    def __init__(self):
        self._chemin: Path | None = None
        self._reveil = threading.Event()
        self._fil: threading.Thread | None = None
        self._verrou = threading.Lock()

    def demarrer(self, chemin: Path) -> None:
        with self._verrou:
            self._chemin = Path(chemin)
            if self._fil is None:
                self._fil = threading.Thread(target=self._tourner, name="pecule-analyse", daemon=True)
                self._fil.start()

    def reveiller(self) -> None:
        self._reveil.set()

    def _tourner(self) -> None:
        attente = self.PREMIER
        while True:
            self._reveil.wait(attente)
            self._reveil.clear()
            attente = self.ATTENTE
            chemin = self._chemin
            if chemin is None or not chemin.is_file():
                continue
            try:
                conn = db.connecter(chemin)
                try:
                    analyse_programmee(conn, chemin)
                finally:
                    conn.close()
            except Exception:   # le fil ne doit jamais mourir : il réessaiera au prochain passage
                log.exception("analyse programmée")


PLANIFICATEUR = Planificateur()
