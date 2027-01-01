"""API : qui suis-je, personnes, préférences, journal des actions."""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .. import (
    __version__,
    a_classer,
    actions,
    alertes,
    apparence,
    banque_journal,
    claude_desktop,
    config,
    journal,
    logos,
    palettes,
    patrimoine,
    personnes,
    rappel_import,
    tuiles,
    vues,
)
from ..personnes import Personne
from .navigation import PAGES
from .securite import conn, personne, personne_ou_installation

routeur = APIRouter()

PREFERENCES: dict[str, set[str]] = {
    "theme": {"auto", "clair", "sombre"},
    "densite": {"confortable", "compacte"},
    "centimes": {"oui", "non"},
    "page_ouverture": set(PAGES),
    "palette": set(palettes.PALETTES),
    "accent": set(palettes.ACCENTS),
    "raccourci_claude": {"oui", "non"},   # le raccourci Claude Desktop en bas du menu (oui par défaut)
}


class PersonneEnvoyee(BaseModel):
    id: int | None = None
    nom: str
    logins: list[str] = []
    ce_pc: bool = False


class StyleEnvoye(BaseModel):
    base: dict
    mode: str


class PreferenceEnvoyee(BaseModel):
    cle: str
    valeur: str | None = None


@routeur.get("/moi")
def moi(request: Request, c: sqlite3.Connection = Depends(conn)) -> dict:
    qui = request.state.personne
    commun = {"version": __version__, "annee": date.today().year, "annees": journal.annees(c),
              "journal_a_jour": journal.fin_des_releves(c), "banque_principale": banque_journal.jour_lu(c) is not None,
              "journal_en_retard": rappel_import.etat(c, date.today())["jours"], "local": request.state.local, "login": request.state.login,
              "demo": config.est_demo(),
              "claude_desktop": bool(request.state.local) and claude_desktop.est_installe(),
              "palettes": [{"id": n, "libelle": x["libelle"], "clair": x["clair"], "sombre": x["sombre"]}
                           for n, x in palettes.PALETTES.items()],
              "accents": [{"id": n, "libelle": x["libelle"], "clair": x["clair"][0], "sombre": x["sombre"][0]}
                          for n, x in palettes.ACCENTS.items()],
              "styles": apparence.catalogue()}
    if not isinstance(qui, Personne):
        return {**commun, "installation": True, "id": None, "nom": None, "preferences": {},
                "logo_banque": None}
    return {**commun, "installation": False, "id": qui.id, "nom": qui.nom,
            "preferences": personnes.preferences(c, qui.id), "logo_banque": logos.choisi(c, qui.id),
            "a_classer": a_classer.nombre(c)}


@routeur.get("/personnes")
def lister_personnes(c: sqlite3.Connection = Depends(conn), _: Personne = Depends(personne)) -> list[dict]:
    return personnes.lister(c)


@routeur.post("/personnes")
def enregistrer_personne(corps: PersonneEnvoyee, c: sqlite3.Connection = Depends(conn),
                         qui: Personne | None = Depends(personne_ou_installation)) -> dict:
    id = personnes.enregistrer(c, id=corps.id, nom=corps.nom, logins=corps.logins, ce_pc=corps.ce_pc)
    actions.noter(c, qui.id if qui else None, "personne enregistrée", " ".join(corps.nom.split()))
    return {"id": id}


@routeur.delete("/personnes/{id}")
def supprimer_personne(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    nom = next((p["nom"] for p in personnes.lister(c) if p["id"] == id), None)
    personnes.supprimer(c, id)
    if nom:
        actions.noter(c, qui.id, "personne supprimée", nom)
    return {"ok": True}


@routeur.post("/preferences")
def definir_preference(corps: PreferenceEnvoyee, c: sqlite3.Connection = Depends(conn),
                       qui: Personne = Depends(personne)) -> dict:
    # la composition du Tableau de bord ou d'une zone d'une section (objet JSON), ou rien (vue d'origine)
    if corps.cle == vues.PREFERENCE or tuiles.zone_de_preference(corps.cle):
        if corps.valeur is None:
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
            return {"ok": True}
        try:
            donnee = json.loads(corps.valeur)
        except ValueError:
            raise ValueError("La vue n'est pas lisible.") from None
        composition = tuiles.valider(tuiles.depuis_liste(donnee) if isinstance(donnee, list) else donnee)
        personnes.definir_preference(c, qui.id, corps.cle, json.dumps(composition, separators=(",", ":"),
                                                                      ensure_ascii=False))
        return {"ok": True}
    if corps.cle == "apparence":   # les styles clair et sombre (objet JSON), ou rien (le style Pécule)
        if corps.valeur is None:
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
            return {"ok": True}
        try:
            donnee = json.loads(corps.valeur)
        except ValueError:
            raise ValueError("L'apparence n'est pas lisible.") from None
        valeur = apparence.valider(donnee, _palette(c, qui))
        personnes.definir_preference(c, qui.id, corps.cle, json.dumps(valeur, separators=(",", ":")))
        return {"ok": True}
    if corps.cle == "adresse_banque":   # le site qu'ouvre « Ma banque » (Tableau de bord), ou rien
        if not (corps.valeur or "").strip():
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
        else:
            personnes.definir_preference(c, qui.id, corps.cle, personnes.adresse_web(corps.valeur))
        return {"ok": True}
    if corps.cle == "temps_travail":   # le salaire net mensuel et les heures par semaine, ou rien
        if corps.valeur is None:
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
        else:
            personnes.definir_preference(c, qui.id, corps.cle, personnes.temps_travail(corps.valeur))
        return {"ok": True}
    if corps.cle == alertes.PREFERENCE:   # ce qui prévient, ou rien (les choix d'origine)
        if corps.valeur is None:
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
            return {"ok": True}
        try:
            donnee = json.loads(corps.valeur)
        except ValueError:
            donnee = None
        personnes.definir_preference(c, qui.id, corps.cle, json.dumps(alertes.valider(donnee), separators=(",", ":")))
        return {"ok": True}
    if corps.cle == "projection_patrimoine":   # l'horizon et les montants des trois scénarios, ou rien
        if corps.valeur is None:
            c.execute("DELETE FROM preferences WHERE personne_id = ? AND cle = ?", (qui.id, corps.cle))
        else:
            personnes.definir_preference(c, qui.id, corps.cle, json.dumps(patrimoine.reglages(corps.valeur),
                                                                          separators=(",", ":")))
        return {"ok": True}
    permises = PREFERENCES.get(corps.cle)
    if permises is None:
        raise ValueError(f"Préférence inconnue : {corps.cle}.")
    if corps.valeur not in permises:
        raise ValueError(f"Valeur refusée pour {corps.cle} : {corps.valeur}.")
    personnes.definir_preference(c, qui.id, corps.cle, corps.valeur)
    return {"ok": True}


def _palette(c: sqlite3.Connection, qui: Personne) -> str:
    choix = personnes.preferences(c, qui.id).get("palette")
    return choix if choix in palettes.PALETTES else "pecule"


@routeur.post("/apparence/verifier")
def verifier_apparence(corps: StyleEnvoye, c: sqlite3.Connection = Depends(conn),
                       qui: Personne = Depends(personne)) -> dict:
    """Les problèmes de lisibilité d'un style personnalisé et ses jetons, pour l'aperçu de l'écran Apparence."""
    if corps.mode not in apparence.MODES:
        raise ValueError(f"Thème inconnu : {corps.mode}.")
    base = apparence.couleurs(corps.base)
    return {"problemes": apparence.verifier(base, corps.mode, _palette(c, qui)),
            "jetons": apparence.jetons(base, corps.mode == "sombre")}


@routeur.get("/actions")
def lister_actions(limite: int = 200, c: sqlite3.Connection = Depends(conn),
                   _: Personne = Depends(personne)) -> list[dict]:
    return actions.lister(c, limite=max(1, min(limite, 1000)))
