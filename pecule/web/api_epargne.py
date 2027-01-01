"""API de la page Épargne : le calcul de l'année, les livrets et leurs soldes (centimes). Une erreur de saisie
(`ValueError`) devient une réponse 400 avec son message."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, StrictInt
from starlette.concurrency import run_in_threadpool

from .. import epargne, patrimoine, personnes, projets, releves_livrets, virements
from ..db import transaction
from ..personnes import Personne
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])


class Livret(BaseModel):
    titulaire: str
    categorie: str
    sous_categorie: str
    type: str | None = None
    taux: float | None = None
    nom: str | None = None
    plafond: int | None = None
    nouvelle_sous_categorie: bool = False


class Soldes(BaseModel):
    annee: int
    solde_debut: int | None = None
    solde_releve: int | None = None


@routeur.get("/epargne")
def lire_epargne(annee: int, c: sqlite3.Connection = Depends(conn)) -> dict:
    couples = [{"categorie": r["categorie"], "sous_categorie": r["sous_categorie"]} for r in c.execute(
        "SELECT c.nom AS categorie, s.nom AS sous_categorie FROM sous_categories s JOIN categories c"
        " ON c.id = s.categorie_id WHERE c.nature = 'Épargne' ORDER BY c.ordre, c.id, s.ordre, s.id")]
    titulaires = {r[0] for r in c.execute("SELECT nom FROM personnes UNION SELECT titulaire FROM livrets")}
    categories = [r["nom"] for r in c.execute("SELECT nom FROM categories WHERE nature = 'Épargne' ORDER BY ordre, id")]
    return {**epargne.calculer(c, annee), "sous_categories_epargne": couples, "categories_epargne": categories,
            "types": list(epargne.TYPES), "plafonds_usuels": epargne.PLAFONDS_USUELS,
            "titulaires_connus": sorted(titulaires, key=str.casefold)}


@routeur.post("/livrets")
def creer_livret(corps: Livret, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": epargne.enregistrer_livret(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/livrets/{id}")
def modifier_livret(id: int, corps: Livret, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    return {"id": epargne.enregistrer_livret(c, qui.id, id=id, **corps.model_dump())}


@routeur.delete("/livrets/{id}")
def supprimer_livret(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    epargne.supprimer_livret(c, qui.id, id)
    return {"ok": True}


@routeur.put("/livrets/{id}/soldes")
def regler_soldes(id: int, corps: Soldes, c: sqlite3.Connection = Depends(conn),
                  qui: Personne = Depends(personne)) -> dict:
    epargne.regler_soldes(c, qui.id, id, corps.annee, solde_debut=corps.solde_debut, solde_releve=corps.solde_releve)
    return {"ok": True}


class SoldeADate(BaseModel):
    date: str
    solde: int | None = None


@routeur.put("/livrets/{id}/solde-a-date")
def regler_solde_a_date(id: int, corps: SoldeADate, c: sqlite3.Connection = Depends(conn),
                        qui: Personne = Depends(personne)) -> dict:
    epargne.regler_solde_a_date(c, qui.id, id, date=corps.date, solde=corps.solde)
    return {"ok": True}


TAILLE_MAX = 5 * 1024 * 1024     # octets par relevé de livret


@routeur.post("/livrets/releves/apercu")
async def lire_releves(fichiers: list[UploadFile] = File(...), c: sqlite3.Connection = Depends(conn)) -> dict:
    """Les relevés de la banque choisis pour les livrets : ce qu'ils contiennent, et leur livret s'il est connu."""
    lus = []
    for f in fichiers:
        contenu = await f.read(TAILLE_MAX + 1)
        if len(contenu) > TAILLE_MAX:
            raise ValueError(f"« {f.filename} » est trop gros pour être un relevé.")
        lus.append((f.filename or "relevé", contenu))
    return await run_in_threadpool(releves_livrets.preparer, c, lus)


class ChoixReleve(BaseModel):
    livret_id: StrictInt | None = None
    solde: StrictInt | None = None
    date: str | None = None


class ChoixReleves(BaseModel):
    choix: list[ChoixReleve]


@routeur.post("/livrets/releves/{jeton}")
def importer_releves(jeton: str, corps: ChoixReleves, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> list[dict]:
    return releves_livrets.executer(c, qui.id, jeton, [x.model_dump() for x in corps.choix], date.today())


@routeur.delete("/livrets/{id}/releves")
def oublier_releves(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    releves_livrets.oublier(c, qui.id, id)
    return {"ok": True}


@routeur.get("/livrets")
def lister_livrets(c: sqlite3.Connection = Depends(conn)) -> list[dict]:
    """Les livrets pour le bandeau latéral (une entrée par livret sous « Épargne »)."""
    return [{"id": l["id"], "nom": l["nom"], "titulaire": l["titulaire"], "type": l["type"]}
            for l in epargne.lister_livrets(c)]


@routeur.get("/livrets/{id}/tableau")
def tableau_livret(id: int, annee: int, versement: int | None = None, c: sqlite3.Connection = Depends(conn)) -> dict:
    tableau = epargne.tableau_livret(c, id, annee, aujourdhui=date.today(), versement_mensuel=versement)
    return {**tableau, "virements": [v for v in virements.lister(c) if v["statut"] != "retrouvé"
                                     and f"livret:{id}" in (v["de_ref"], v["vers_ref"])]}



# --- le patrimoine (spec lot 6 § 6.4) ------------------------------------------------------------------------------

class Element(BaseModel):
    nom: str
    genre: str
    date: str | None = None      # à la création : la première valeur, facultative
    valeur: int | None = None


class Valeur(BaseModel):
    valeur: int


@routeur.get("/patrimoine")
def lire_patrimoine(c: sqlite3.Connection = Depends(conn)) -> dict:
    return patrimoine.calculer(c)


@routeur.post("/patrimoine/elements")
def creer_element(corps: Element, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    with transaction(c):     # l'élément et sa première valeur, ou rien
        id = patrimoine.enregistrer_element(c, qui.id, id=None, nom=corps.nom, genre=corps.genre)
        if corps.valeur is not None or corps.date:
            patrimoine.enregistrer_valeur(c, qui.id, id, date=corps.date or "", valeur=corps.valeur)
    return {"id": id}


@routeur.put("/patrimoine/elements/{id}")
def modifier_element(id: int, corps: Element, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    return {"id": patrimoine.enregistrer_element(c, qui.id, id=id, nom=corps.nom, genre=corps.genre)}


class EstUnCredit(BaseModel):
    dans_credits: bool


@routeur.put("/patrimoine/elements/{id}/credit")
def dire_si_credit(id: int, corps: EstUnCredit, c: sqlite3.Connection = Depends(conn),
                   qui: Personne = Depends(personne)) -> dict:
    patrimoine.dire_si_credit(c, qui.id, id, corps.dans_credits)
    return {"ok": True}


@routeur.get("/patrimoine/projection")
def projection_patrimoine(c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return patrimoine.projeter(c, patrimoine.reglages(personnes.preference(c, qui.id, "projection_patrimoine")))


@routeur.delete("/patrimoine/elements/{id}")
def supprimer_element(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    patrimoine.supprimer_element(c, qui.id, id)
    return {"ok": True}


@routeur.put("/patrimoine/elements/{id}/valeurs/{date}")
def regler_valeur(id: int, date: str, corps: Valeur, c: sqlite3.Connection = Depends(conn),
                  qui: Personne = Depends(personne)) -> dict:
    patrimoine.enregistrer_valeur(c, qui.id, id, date=date, valeur=corps.valeur)
    return {"ok": True}


@routeur.delete("/patrimoine/elements/{id}/valeurs/{date}")
def supprimer_valeur(id: int, date: str, c: sqlite3.Connection = Depends(conn),
                     qui: Personne = Depends(personne)) -> dict:
    patrimoine.supprimer_valeur(c, qui.id, id, date)
    return {"ok": True}


# --- les projets d'épargne (lot 10) ---------------------------------------------------------------------------------

class Projet(BaseModel):
    nom: str
    cible: int
    echeance: str | None = None
    livret_id: int | None = None
    mis_de_cote: int = 0


@routeur.get("/projets")
def lire_projets(c: sqlite3.Connection = Depends(conn)) -> dict:
    return projets.calculer(c, date.today())


@routeur.post("/projets")
def creer_projet(corps: Projet, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    return {"id": projets.enregistrer(c, qui.id, id=None, **corps.model_dump())}


@routeur.put("/projets/{id}")
def modifier_projet(id: int, corps: Projet, c: sqlite3.Connection = Depends(conn),
                    qui: Personne = Depends(personne)) -> dict:
    return {"id": projets.enregistrer(c, qui.id, id=id, **corps.model_dump())}


@routeur.post("/projets/{id}/monter")
def monter_projet(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    projets.monter(c, qui.id, id)
    return {"ok": True}


@routeur.delete("/projets/{id}")
def supprimer_projet(id: int, c: sqlite3.Connection = Depends(conn), qui: Personne = Depends(personne)) -> dict:
    projets.supprimer(c, qui.id, id)
    return {"ok": True}
