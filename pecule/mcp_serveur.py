"""Le connecteur Claude : un serveur MCP en lecture seule sur la base de Pécule.

Claude Desktop lance « pecule --mcp » et dialogue avec lui par l'entrée et la sortie standard (rien d'autre ne doit
y être écrit). Chaque outil ouvre une connexion de lecture (toute écriture y est refusée), calcule avec les mêmes
fonctions que les pages de Pécule, ferme la connexion et rend un dictionnaire JSON. Les montants sont en centimes.
Les factures (eau, électricité) et les impôts viendront avec leurs lots.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import (__version__, analyse, budget, cartes, compteurs, db, echelonnes, epargne, explorateur, fiscalite,
               impot, journal, paypal, prevision, recurrent, referentiels, surveillance, tableau_de_bord, tendances)
from .projection import projeter

INSTRUCTIONS = """\
Pécule tient les finances d'un foyer : le journal des opérations bancaires, les charges et revenus récurrents, la
prévision de l'année et ses analyses, les cartes bancaires et PayPal, la surveillance, les livrets d'épargne, les
compteurs d'eau et d'électricité et la fiscalité (taxe foncière, fiscalité locale, impôt sur le revenu). Les données
sont dans une base SQLite sur le PC du foyer.

Repères :
- Lecture seule : tu peux tout lire, rien modifier. Pour changer quelque chose, l'utilisateur passe par Pécule.
- Montants en centimes, entiers et positifs : 123456 veut dire 1 234,56 €. Le type (« Dépense » ou « Revenu »)
  donne le sens. Écris les montants en euros dans tes réponses.
- Dates au format AAAA-MM-JJ ; du et au sont inclus.
- Vision budget : les analyses (résumé, tableau de bord, analyse, tendances, budget) ne comptent que les opérations
  « dans le budget » ; le journal (operations) montre tout, avec le champ budget de chaque ligne.
- Une opération a une catégorie et une sous-catégorie ; « À classer » veut dire pas encore classée. categories
  donne la liste, avec la nature de chaque catégorie (Besoin, Envie, Épargne).
- statut donne les années présentes et la date de la dernière opération : les chiffres ne vont pas plus loin que
  le dernier import de relevés.
- La surveillance est calculée à la date de la dernière opération du journal (son champ au), pas à celle du jour :
  une charge « pas encore prélevée » peut simplement attendre le prochain import.
- eau et electricite : les factures du compteur, les reçues (statut « réel ») puis celles que Pécule projette
  (statut « projection »), l'année par année et les hypothèses. fiscalite : la taxe foncière (onglet taxe_fonciere),
  la fiscalité locale du logement (locale) ou l'impôt sur le revenu (impot), une ligne par année, réelle quand l'avis
  est saisi, sinon projetée. Montants en centimes, ici signés : une régularisation, un écart, un solde peuvent être
  négatifs ; les lignes d'un avis d'impôt sont signées comme sur l'avis (un crédit est négatif). Un contrôle de
  l'impôt tolère 1 € d'écart.
"""

BASE_ABSENTE = "Pécule n'a pas encore de base : ouvre Pécule une première fois."
LECTURE = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def _resume(conn: sqlite3.Connection, du: str, au: str) -> dict:
    """Revenus, dépenses, solde et détail par catégorie d'une période (vision budget)."""
    bornes = (journal._valider("date", du), journal._valider("date", au))
    lignes = conn.execute(
        "SELECT categorie, type, sum(montant) AS montant, count(*) AS nombre FROM operations"
        " WHERE budget = 1 AND date >= ? AND date <= ? GROUP BY categorie, type"
        " ORDER BY type = 'Dépense', sum(montant) DESC, categorie", bornes).fetchall()
    par = [{"categorie": r["categorie"], "type": r["type"], "montant": r["montant"], "nombre": r["nombre"]}
           for r in lignes]
    revenus = sum(l["montant"] for l in par if l["type"] == "Revenu")
    depenses = sum(l["montant"] for l in par if l["type"] == "Dépense")
    return {"du": du, "au": au, "revenus": revenus, "depenses": depenses, "solde": revenus - depenses,
            "par_categorie": par}


_CHAMPS_OPERATION = ("date", "type", "categorie", "sous_categorie", "libelle", "montant", "compte", "commentaire",
                     "budget", "pointee")


def creer(chemin: Path) -> MCPServer:
    """Le serveur, sur la base `chemin` (qui peut ne pas encore exister : les outils le disent alors)."""
    serveur = MCPServer(name="Pécule", instructions=INSTRUCTIONS, version=__version__)

    def lire(calcul: Callable[[sqlite3.Connection], dict]) -> dict[str, Any]:
        try:
            conn = db.connecter_lecture(chemin)
        except FileNotFoundError:
            return {"erreur": BASE_ABSENTE}
        try:
            return {"montants": "centimes", **calcul(conn)}
        finally:
            conn.close()

    outil = serveur.tool(annotations=LECTURE)

    @outil
    def statut() -> dict[str, Any]:
        """État de la base : nombre d'opérations, première et dernière date, années présentes, version de
        Pécule."""
        def calcul(c):
            nombre, premiere, derniere = c.execute("SELECT count(*), min(date), max(date) FROM operations").fetchone()
            annees = [r[0] for r in c.execute(
                "SELECT DISTINCT CAST(substr(date, 1, 4) AS INTEGER) FROM operations ORDER BY 1")]
            return {"version": __version__, "operations": nombre, "premiere_date": premiere, "derniere_date": derniere,
                    "annees": annees, "categories": c.execute("SELECT count(*) FROM categories").fetchone()[0],
                    "comptes": [r[0] for r in c.execute("SELECT nom FROM comptes ORDER BY ordre, id")]}
        return lire(calcul)

    @outil
    def operations(du: str | None = None, au: str | None = None, texte: str | None = None,
                   categorie: str | None = None, sous_categorie: str | None = None, compte: str | None = None,
                   type: str | None = None, limite: int = 200) -> dict[str, Any]:
        """Les opérations du journal, les plus récentes d'abord (500 au plus). texte cherche dans le libellé, le
        commentaire, la catégorie et la sous-catégorie (sans tenir compte des accents) ou un montant exact.
        type : « Dépense » ou « Revenu ». Les sommes portent sur toute la sélection."""
        def calcul(c):
            filtre = journal.Filtre(du=du, au=au, texte=texte, categorie=categorie, sous_categorie=sous_categorie,
                                    compte=compte, type=type)
            r = journal.lister(c, filtre, par_page=max(1, min(limite, 500)))
            lignes = [{k: l[k] for k in _CHAMPS_OPERATION} for l in r["lignes"]]
            return {"lignes": lignes, "total": r["total"], "revenus": r["revenus"], "depenses": r["depenses"],
                    "tronque": r["total"] > len(lignes)}
        return lire(calcul)

    @outil
    def resume_periode(du: str, au: str) -> dict[str, Any]:
        """Revenus, dépenses et solde d'une période, et le détail par catégorie (vision budget)."""
        return lire(lambda c: _resume(c, du, au))

    # les fonctions dont le nom serait celui d'un module de Pécule sont nommées autrement, l'outil garde le sien
    @serveur.tool(name="tableau_de_bord", annotations=LECTURE)
    def lire_tableau_de_bord(annee: int) -> dict[str, Any]:
        """Les indicateurs de l'année (revenus, dépenses, solde, taux d'épargne, charges fixes, reste à vivre), les
        douze mois, le rapprochement du compte suivi et la projection du mois en cours."""
        def calcul(c):
            compte = tableau_de_bord.compte_suivi(c)
            return {"compte_suivi": compte, "indicateurs": tableau_de_bord.indicateurs(c, annee),
                    "douze_mois": tableau_de_bord.douze_mois(c, annee, compte),
                    "rapprochement": tableau_de_bord.rapprochement(c, compte),
                    "projection": projeter(c, compte, date.today())}
        return lire(calcul)

    @serveur.tool(name="prevision", annotations=LECTURE)
    def lire_prevision(annee: int) -> dict[str, Any]:
        """La prévision de l'année : catégorie par catégorie et mois par mois, réel et prévu, et le mode de chaque
        mois (Réel, Prévision, Simulation)."""
        return lire(lambda c: prevision.calculer(c, annee, date.today()))

    @outil
    def charges() -> dict[str, Any]:
        """Les charges récurrentes (montant, périodicité, mois, catégorie) et leur synthèse de l'année en
        cours."""
        return lire(lambda c: {"charges": recurrent.lister(c, "charges"),
                               "synthese": recurrent.synthese(c, date.today().year)})

    @outil
    def revenus() -> dict[str, Any]:
        """Les revenus récurrents (montant, périodicité, mois, catégorie)."""
        return lire(lambda c: {"revenus": recurrent.lister(c, "revenus")})

    @serveur.tool(name="echelonnes", annotations=LECTURE)
    def lire_echelonnes() -> dict[str, Any]:
        """Les paiements échelonnés : échéances, montants payés et restants."""
        return lire(lambda c: echelonnes.lister(c, date.today()))

    @serveur.tool(name="analyse", annotations=LECTURE)
    def lire_analyse(annee: int, type: str = "Dépense") -> dict[str, Any]:
        """L'analyse croisée de l'année : chaque catégorie mois par mois (total, moyenne, part) et le classement
        des sous-catégories. type : « Dépense », « Revenu » ou « Tous »."""
        return lire(lambda c: {"croise": analyse.croise(c, annee, type),
                               "sous_categories": analyse.sous_categories(c, annee, type)})

    @outil
    def detail_categorie(annee: int, categorie: str, type: str = "Dépense") -> dict[str, Any]:
        """Une catégorie de l'année, sous-catégorie par sous-catégorie et mois par mois."""
        return lire(lambda c: analyse.detail_categorie(c, annee, type, categorie))

    @serveur.tool(name="tendances", annotations=LECTURE)
    def lire_tendances(annee: int) -> dict[str, Any]:
        """Le Pareto des sous-catégories de dépense (zones A, B, C), la moyenne mobile sur trois mois avec les mois
        au-dessus de la moyenne, et la règle 50/30/20 (besoins, envies, épargne)."""
        return lire(lambda c: {"pareto": tendances.pareto(c, annee),
                               "moyenne_mobile": tendances.moyenne_mobile(c, annee, date.today()),
                               "cinquante_trente_vingt": tendances.cinquante_trente_vingt(c, annee)})

    @outil
    def explorer(annee: int, periode: str = "Année entière", type: str = "Tous", categorie: str | None = None,
                 sous_categorie: str | None = None, compte: str | None = None,
                 hors_budget: bool = False) -> dict[str, Any]:
        """Une sélection d'opérations et ce qu'elle pèse : total, nombre, moyennes, part de l'année, comparaison
        avec l'année précédente, mois par mois et les 15 plus grosses. periode : « Année entière »,
        « 1er trimestre » à « 4e trimestre », « 1er semestre », « 2e semestre » ou un mois (« Janvier »…).
        Un filtre absent veut dire « tous »."""
        selection = explorateur.Selection(annee, periode, type, categorie, sous_categorie, compte, hors_budget)
        return lire(lambda c: explorateur.explorer(c, selection))

    @serveur.tool(name="budget", annotations=LECTURE)
    def lire_budget(annee: int) -> dict[str, Any]:
        """D'où vient l'argent de l'année et où il va : socle incompressible, dépenses pilotables, épargne, par
        catégorie, et le schéma des flux (nœuds et liens)."""
        return lire(lambda c: budget.flux(c, annee))

    @outil
    def categories() -> dict[str, Any]:
        """Les catégories (type, nature) et leurs sous-catégories, dans l'ordre de Pécule, et les comptes."""
        def calcul(c):
            return {"categories": [{"nom": x["nom"], "type": x["type"], "nature": x["nature"],
                                    "sous_categories": [s["nom"] for s in x["sous_categories"]]}
                                   for x in referentiels.lister_categories(c)],
                    "comptes": [{"nom": x["nom"], "nature": x["nature"]} for x in referentiels.lister_comptes(c)]}
        return lire(calcul)

    @serveur.tool(name="cartes", annotations=LECTURE)
    def lire_cartes(annee: int) -> dict[str, Any]:
        """Les cartes bancaires de l'année : synthèse par carte (achats, panier moyen, règlements prélevés, écart),
        rapprochement mois par mois (achats détaillés face aux prélèvements de fin de mois) et répartition des
        achats par catégorie, par mois et par sous-catégorie."""
        return lire(lambda c: cartes.vue(c, annee))

    @serveur.tool(name="paypal", annotations=LECTURE)
    def lire_paypal(annee: int, nature: str | None = None) -> dict[str, Any]:
        """Les opérations PayPal de l'année, avec leur nature (Achat, Prélèvement bancaire…) et, pour un
        prélèvement, l'opération bancaire correspondante du journal. nature absente : toutes."""
        return lire(lambda c: paypal.lister(c, annee, nature))

    @serveur.tool(name="surveillance", annotations=LECTURE)
    def lire_surveillance() -> dict[str, Any]:
        """Les quatre contrôles, à la date de la dernière opération du journal (au) : charges attendues pas encore
        prélevées, écarts de montant des charges, libellés jamais vus des 60 derniers jours, paiements non
        ventilés regroupés par libellé."""
        return lire(surveillance.calculer)

    @serveur.tool(name="epargne", annotations=LECTURE)
    def lire_epargne(annee: int) -> dict[str, Any]:
        """Les livrets d'épargne de l'année : solde au 1er janvier, versements, retraits, solde estimé, intérêts
        projetés, solde au 31 décembre et solde relevé, avec les totaux et le contrôle d'attribution (mouvements
        d'épargne du journal, part attribuée aux livrets, reste à reclasser)."""
        return lire(lambda c: epargne.calculer(c, annee))

    @serveur.tool(name="eau", annotations=LECTURE)
    def lire_eau() -> dict[str, Any]:
        """Le compteur d'eau : en ce moment (volume et coût sur 12 mois, prix moyen, mensualité), hypothèses, chaque
        facture (index, volume, montant par bloc, total calculé et imprimé, écart, statut « réel » ou « projection »),
        l'année par année face à ce que le journal a prélevé, et la prochaine facture attendue."""
        return lire(lambda c: compteurs.vue(c, "eau", date.today()))

    @serveur.tool(name="electricite", annotations=LECTURE)
    def lire_electricite() -> dict[str, Any]:
        """Le compteur d'électricité, comme eau : une facture par an, deux cadrans possibles, mensualités réglées et
        solde de chaque facture (positif : à payer, négatif : remboursé)."""
        return lire(lambda c: compteurs.vue(c, "electricite", date.today()))

    onglets_fiscalite = {"taxe_fonciere": lambda c: fiscalite.taxe_fonciere(c, date.today()),
                         "locale": lambda c: fiscalite.fiscalite_locale(c, date.today()),
                         "impot": impot.calculer}

    @serveur.tool(name="fiscalite", annotations=LECTURE)
    def lire_fiscalite(onglet: str = "taxe_fonciere") -> dict[str, Any]:
        """La fiscalité, par onglet. taxe_fonciere : base, taux et cotisation de chaque collectivité, frais, total
        calculé face à l'avis. locale : ce que coûte le logement (taxe foncière et service déchets), la facture
        déchets, les levées de bac, la simulation d'une levée en moins et le coût qu'aurait eu la TEOM. impot : les
        avis d'impôt sur le revenu, leurs contrôles (revenu fiscal, barème, prélèvement à la source), le crédit pour
        frais de garde, l'exonération des heures supplémentaires et la synthèse des années."""
        calcul = onglets_fiscalite.get(onglet)
        if calcul is None:
            return {"erreur": "onglet : taxe_fonciere, locale ou impot"}
        return lire(calcul)

    return serveur
