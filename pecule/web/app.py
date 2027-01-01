"""L'application FastAPI de Pécule."""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .. import config, db
from . import (
    api_anticiper,
    api_banque,
    api_bilan,
    api_cartes,
    api_classement,
    api_claude,
    api_comprendre,
    api_comptes,
    api_credits,
    api_documents,
    api_epargne,
    api_fiscalite,
    api_imports,
    api_journal,
    api_logos,
    api_maison,
    api_mises_a_jour,
    api_paie,
    api_personnes,
    api_prevision,
    api_rappels,
    api_recurrent,
    api_referentiels,
    api_reprise,
    api_sauvegardes,
    api_surveillance,
    api_tableau_de_bord,
    api_telephone,
    api_tuiles,
    securite,
)
from . import api_assistant
from .navigation import menu_pour_api

STATIC = Path(__file__).resolve().parent.parent / "static"
SANS_CACHE = {"Cache-Control": "no-cache"}
mimetypes.add_type("application/manifest+json", ".webmanifest")


def create_app(chemin_base: Path | None = None) -> FastAPI:
    chemin = Path(chemin_base) if chemin_base else config.chemin_base()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connecter(chemin)
    try:
        db.migrer(conn)
    finally:
        conn.close()

    app = FastAPI(title="Pécule", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.chemin_base = chemin
    securite.installer(app)

    @app.middleware("http")
    async def cache(request, call_next):
        """L'interface est revalidée à chaque ouverture (une mise à jour sert ses nouveaux scripts tout de suite,
        sinon 304) ; les réponses de l'API ne sont jamais gardées."""
        reponse = await call_next(request)
        if "cache-control" not in reponse.headers:
            reponse.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return reponse
    app.include_router(api_paie.routeur, prefix="/api")
    app.include_router(api_personnes.routeur, prefix="/api")
    api_referentiels.installer(app)
    app.include_router(api_classement.routeur, prefix="/api")
    app.include_router(api_journal.routeur, prefix="/api")
    app.include_router(api_recurrent.routeur, prefix="/api")
    app.include_router(api_tableau_de_bord.routeur, prefix="/api")
    app.include_router(api_tuiles.routeur, prefix="/api")
    app.include_router(api_prevision.routeur, prefix="/api")
    app.include_router(api_rappels.routeur, prefix="/api")
    app.include_router(api_comprendre.routeur, prefix="/api")
    app.include_router(api_cartes.routeur, prefix="/api")
    app.include_router(api_surveillance.routeur, prefix="/api")
    app.include_router(api_epargne.routeur, prefix="/api")
    app.include_router(api_credits.routeur, prefix="/api")
    app.include_router(api_anticiper.routeur, prefix="/api")
    app.include_router(api_comptes.routeur, prefix="/api")
    app.include_router(api_banque.routeur, prefix="/api")
    app.include_router(api_banque.retour)
    app.include_router(api_bilan.routeur, prefix="/api")
    app.include_router(api_maison.routeur, prefix="/api")
    app.include_router(api_fiscalite.routeur, prefix="/api")
    app.include_router(api_claude.routeur, prefix="/api")
    app.include_router(api_assistant.routeur, prefix="/api")
    app.include_router(api_imports.routeur, prefix="/api")
    app.include_router(api_logos.routeur, prefix="/api")
    app.include_router(api_documents.routeur, prefix="/api")
    api_sauvegardes.installer(app)
    app.include_router(api_reprise.routeur, prefix="/api")
    app.include_router(api_telephone.routeur, prefix="/api")
    api_mises_a_jour.installer(app)

    @app.get("/api/navigation", dependencies=[Depends(securite.personne_ou_installation)])
    def navigation() -> list[dict]:
        return menu_pour_api()

    @app.get("/", include_in_schema=False)
    def accueil() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers=SANS_CACHE)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
