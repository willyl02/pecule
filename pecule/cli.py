"""La commande « pecule » : sans option, l'application de bureau (icône près de l'horloge, navigateur).

  --serve          le serveur seul, sans icône ni navigateur (pour essayer, ou sur une machine sans bureau)
  --demo           une base temporaire remplie par un foyer inventé, avec un bandeau « Démo »
  --port N         le port (8771 par défaut ; le suivant s'il est pris)
  --no-browser     ne pas ouvrir l'interface au démarrage
  --at-login       lancé à l'ouverture de session Windows (sans ouvrir l'interface)
  --after-update   relancé par l'installateur après une mise à jour
  --mcp            le connecteur Claude : lecture seule, sauf l'analyse du mois et les crédits (lancé par Claude Desktop)
  --retirer-claude retire Pécule de Claude Desktop (lancé par la désinstallation)
"""
from __future__ import annotations

import argparse
import atexit
import logging
import os
import shutil
import tempfile
from pathlib import Path

from . import __version__, config, desktop


def _analyseur() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="pecule", description="Pécule — les finances du foyer, sur ton PC.")
    a.add_argument("--version", action="version", version=f"Pécule {__version__}")
    a.add_argument("--serve", action="store_true", help="serveur seul, sans icône ni navigateur")
    a.add_argument("--demo", action="store_true", help="base temporaire remplie par un foyer inventé")
    a.add_argument("--port", type=int, default=config.PORT, help=f"port d'écoute ({config.PORT} par défaut)")
    a.add_argument("--no-browser", action="store_true", help="ne pas ouvrir l'interface")
    a.add_argument("--at-login", action="store_true", help=argparse.SUPPRESS)
    a.add_argument("--after-update", action="store_true", help=argparse.SUPPRESS)
    a.add_argument("--quit", action="store_true", help="fermer la copie de Pécule en cours")
    a.add_argument("--mcp", action="store_true", help="connecteur Claude (lancé par Claude Desktop lui-même)")
    a.add_argument("--retirer-claude", action="store_true", help=argparse.SUPPRESS)
    return a


def _projets_demo(conn, personne_id: int) -> None:
    """Des projets d'épargne fictifs (le classeur n'en a pas) : deux sur le livret de la démo, un à la main."""
    from . import projets

    livret = conn.execute("SELECT id FROM livrets ORDER BY ordre, id LIMIT 1").fetchone()
    livret_id = livret[0] if livret else None
    projets.enregistrer(conn, personne_id, id=None, nom="Vacances d'été", cible=150000, echeance="2027-07",
                        livret_id=livret_id)
    projets.enregistrer(conn, personne_id, id=None, nom="Coussin de sécurité", cible=500000, livret_id=livret_id)
    projets.enregistrer(conn, personne_id, id=None, nom="Vélo", cible=90000, echeance="2027-04", mis_de_cote=30000)


def _credits_demo(conn, personne_id: int) -> None:
    """Des crédits fictifs : le crédit immobilier des charges de la démo (raccordé au journal), un prêt personnel
    à raccorder, un crédit renouvelable avec un achat en plusieurs fois et une carte de magasin."""
    from datetime import date

    from . import credits
    from .echeancier import plus_mois

    aujourdhui = date.today()
    debut_mois = aujourdhui.replace(day=1)
    le_5 = debut_mois.replace(day=5) if aujourdhui.day < 5 else plus_mois(debut_mois.replace(day=5), 1)
    credits.importer(conn, personne_id, {"credits": [
        {"nom": "Prêt immobilier", "famille": "immobilier", "preteur": "Banque Exemple", "reference": "000111",
         "titulaires": "Personne A et Personne B", "capital_emprunte": 18000000, "restant_du": 9850000,
         "restant_au": debut_mois.isoformat(), "taux": 0.013, "mensualite": 84512, "jour": 5,
         "prochaine_date": le_5.isoformat(), "debut": "2016-03-05", "duree_mois": 300, "assurance": True,
         "compte": "Compte courant", "libelle_bancaire": "CREDIT IMMO EXEMPLE",
         "details": [["Type de contrat", "Prêt à taux fixe"], ["Date de fin de déblocage", "2016-03-05"]]},
        {"nom": "Prêt auto", "famille": "auto", "preteur": "Banque Exemple", "reference": "000222",
         "titulaires": "Personne B", "capital_emprunte": 1500000, "restant_du": 640000,
         "restant_au": debut_mois.isoformat(), "taeg": 0.049, "mensualite": 21000, "jour": 10,
         "debut": "2023-05-10", "duree_mois": 72, "assurance": False,
         "details": [["Reports d'échéance restants", "2 sur 12 mois"]]},
        {"nom": "Réserve d'argent", "famille": "renouvelable", "rubrique": "organisme", "preteur": "Organisme Exemple",
         "reference": "000333",
         "titulaires": "Personne A", "plafond": 300000, "restant_du": 45000, "restant_au": debut_mois.isoformat(),
         "taeg": 0.21, "mensualite": 0, "jour": 5,
         "utilisations": [{"nom": "Lave-linge en 10 fois", "restant_du": 45000, "restant_au": debut_mois.isoformat(),
                           "mensualite": 5000, "taux": 0.0, "jour": 5,
                           "details": [["Montant financé", "500,00 €"]]}]},
        {"nom": "Carte magasin", "famille": "carte", "preteur": "Magasin Exemple", "titulaires": "Personne B",
         "plafond": 150000, "restant_du": 0, "restant_au": debut_mois.isoformat(), "mensualite": 0,
         "prochain_montant": 12000, "prochaine_date": plus_mois(debut_mois.replace(day=21), 0).isoformat(),
         "details": [["Mode de paiement", "Débit différé"]]},
    ]})


def preparer_demo(dossier: Path | None = None) -> Path:
    """Une base de démonstration : le foyer fictif repris comme un classeur, deux personnes. Rien n'est écrit
    ailleurs que dans ce dossier (effacé en quittant s'il est temporaire)."""
    from . import db, personnes
    from .demo.classeur import fabriquer, valeurs_de_la_demo
    from .demo.foyer import FoyerFictif
    from .reprise import appliquer
    from .reprise.classeur import lire

    if dossier is None:
        dossier = Path(tempfile.mkdtemp(prefix="pecule-demo-"))
        atexit.register(shutil.rmtree, dossier, True)
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    os.environ["PECULE_DATA"] = str(dossier)
    os.environ["PECULE_DEMO"] = "1"
    conn = db.connecter(config.chemin_base())
    try:
        db.migrer(conn)
        conn.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)"
                     " ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur", (str(dossier / "sauvegardes"),))
        a = personnes.enregistrer(conn, id=None, nom="Personne A", logins=["a@exemple.fr"], ce_pc=True)
        b = personnes.enregistrer(conn, id=None, nom="Personne B", logins=["b@exemple.fr"], ce_pc=False)
        classeur = dossier / "classeur-demo.xlsx"
        foyer = FoyerFictif()
        # Deux passes : une reprise d'essai donne les chiffres de Pécule à poser dans le classeur, puis la vraie.
        fabriquer(classeur, foyer, valeurs_calculees=valeurs_de_la_demo(foyer, 2026))
        appliquer.remplacer_tout(conn, a, lire(classeur))
        for carte, titulaire in (("1111", a), ("2222", b)):      # chacun sa carte, le compte est commun
            conn.execute("UPDATE comptes SET titulaire_id = ? WHERE numero_carte = ?", (titulaire, carte))
        _projets_demo(conn, a)
        _credits_demo(conn, a)
    finally:
        conn.close()
    return dossier


def serveur(*, port: int) -> int:
    """Le serveur seul, au premier plan (Ctrl+C pour l'arrêter)."""
    import uvicorn

    from .web.app import create_app

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    os.environ["PECULE_PORT"] = str(port)
    app = create_app()
    sauvegarde = desktop.SauvegardeQuotidienne(config.chemin_base(), lambda m: logging.warning(m))
    sauvegarde.demarrer()
    from . import assistant, banque
    assistant.PLANIFICATEUR.demarrer(config.chemin_base())   # l'analyse du bilan faite toute seule, si réglée
    banque.LECTEUR.demarrer(config.chemin_base())            # la banque lue toute seule, si elle est reliée
    print(f"Pécule {__version__}{' (démo)' if config.est_demo() else ''} : {desktop.url_pour(port)}")
    try:
        uvicorn.run(app, host=config.HOTE, port=port, log_level="warning", proxy_headers=False)
    finally:
        sauvegarde.arreter()
    return 0


def retirer_de_claude() -> None:
    """Retire de Claude Desktop l'entrée de cette installation-ci (désinstallation), sans jamais échouer."""
    from . import claude_desktop

    try:
        claude_desktop.ecrire(retirer=True, seulement_le_mien=True)
    except Exception:   # JSON abîmé, fichier verrouillé… : la désinstallation continue
        logging.getLogger(__name__).debug("Claude Desktop non modifié", exc_info=True)

def main(argv: list[str] | None = None) -> int:
    args = _analyseur().parse_args(argv)
    if args.quit:
        desktop.quitter_copie_en_cours()
        return 0
    if args.retirer_claude:   # la désinstallation : jamais d'erreur, rien d'affiché
        retirer_de_claude()
        return 0
    if args.mcp:   # la sortie standard appartient au protocole : rien d'autre n'y est écrit
        from . import mcp_serveur

        mcp_serveur.creer(config.chemin_base()).run()
        return 0
    if args.demo:
        preparer_demo()
    if args.serve:
        return serveur(port=args.port)
    return desktop.main(port=args.port, at_login=args.at_login, after_update=args.after_update,
                        no_browser=args.no_browser, no_tray=False)
