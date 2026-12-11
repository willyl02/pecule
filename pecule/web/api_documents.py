"""API de lecture des PDF (spec lot 8) : chaque fichier est lu en mémoire et rien n'est écrit ; la personne vérifie
ensuite le formulaire pré-rempli de la bonne page et l'enregistre par la route habituelle (`depuis_pdf`)."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, File, UploadFile
from starlette.concurrency import run_in_threadpool

from ..pdf import lire_document
from .securite import conn, personne

routeur = APIRouter(dependencies=[Depends(personne)])
TAILLE_MAX = 10 * 1024 * 1024  # octets par fichier


@routeur.post("/documents/lire")
async def lire(fichiers: list[UploadFile] = File(...), c: sqlite3.Connection = Depends(conn)) -> dict:
    documents = []
    for f in fichiers:
        nom = f.filename or "document.pdf"
        contenu = await f.read(TAILLE_MAX + 1)
        if len(contenu) > TAILLE_MAX:
            documents.append({"fichier": nom, "statut": "trop_gros", "type": None, "titre": nom,
                              "message": f"« {nom} » dépasse 10 Mo.", "saisies": [], "controles": []})
            continue
        documents.append(await run_in_threadpool(lire_document, contenu, c, nom))
    return {"documents": documents}
