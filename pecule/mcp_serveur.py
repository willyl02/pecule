"""Le connecteur Claude : un serveur MCP sur la base de Pécule, en lecture seule à deux exceptions près.

Claude Desktop lance « pecule --mcp » et dialogue avec lui par l'entrée et la sortie standard (rien d'autre ne doit
y être écrit). Chaque outil de lecture ouvre une connexion de lecture (toute écriture y est refusée), calcule avec les
mêmes fonctions que les pages de Pécule, ferme la connexion et rend un dictionnaire JSON. Les montants sont en
centimes. Deux écritures : `enregistrer_analyse` (le texte de l'analyse du bilan d'un mois) et
`enregistrer_credits` (créer ou mettre à jour des crédits, comme l'import d'un fichier de la page Crédits).
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import (__version__, a_traiter, analyse, bilan, bilan_annuel, budget, budgets_en_direct, cagnotte, cartes, comparer,
               compteurs, db, echelonnes, epargne, explorateur, fiscalite, impot, journal, patrimoine, paypal, prevision,
               projets, qui_achete, rappels, recurrent, referentiels, surveillance, tableau_de_bord, tendances)
from . import credits as les_credits
from .projection import projeter

INSTRUCTIONS = """\
Pécule tient les finances d'un foyer : le journal des opérations bancaires, les charges et revenus récurrents, la
prévision de l'année et ses analyses, les cartes bancaires et PayPal, la surveillance, les livrets d'épargne, les
compteurs d'eau et d'électricité et la fiscalité (taxe foncière, fiscalité locale, impôt sur le revenu). Les données
sont dans une base SQLite sur le PC du foyer.

Repères :
- Lecture seule, avec deux exceptions : enregistrer_analyse, qui range dans Pécule ton analyse du bilan d'un mois ;
  enregistrer_credits, qui crée ou met à jour des crédits (par exemple d'après des captures de l'espace client que
  l'utilisateur te donne). Ne les appelle que si on te le demande. Pour tout le reste, l'utilisateur passe par
  Pécule.
- Montants en centimes, entiers et positifs : 123456 veut dire 1 234,56 €. Le type (« Dépense » ou « Revenu »)
  donne le sens. Écris les montants en euros dans tes réponses.
- Dates au format AAAA-MM-JJ ; du et au sont inclus.
- Vision budget : les analyses (résumé, tableau de bord, analyse, tendances, budget) ne comptent que les opérations
  « dans le budget » ; le journal (operations) montre tout, avec le champ budget de chaque ligne.
- Une opération a une catégorie et une sous-catégorie ; « À classer » veut dire pas encore classée. categories
  donne la liste, avec la nature de chaque catégorie (Besoin, Envie, Épargne).
- statut donne les années présentes et la date de la dernière opération : les chiffres ne vont pas plus loin que
  le dernier import de relevés ou la dernière lecture de la banque.
- La surveillance (page « À vérifier » de Pécule) est calculée à la date de la dernière opération du journal (son
  champ au), pas à celle du jour : une charge « pas encore prélevée » peut simplement attendre le prochain import.
- eau et electricite : les factures du compteur, les reçues (statut « réel ») puis celles que Pécule projette
  (statut « projection »), l'année par année et les hypothèses. fiscalite (page « Impôts ») : la taxe foncière (onglet taxe_fonciere),
  la fiscalité locale du logement (locale) ou l'impôt sur le revenu (impot), une ligne par année, réelle quand l'avis
  est saisi, sinon projetée. Montants en centimes, ici signés : une régularisation, un écart, un solde peuvent être
  négatifs ; les lignes d'un avis d'impôt sont signées comme sur l'avis (un crédit est négatif). Un contrôle de
  l'impôt tolère 1 € d'écart.
- bilan_du_mois : le bilan d'un mois (par défaut le dernier mois complet) — revenus, dépenses, solde et taux
  d'épargne face à « d'habitude » (moyenne des douze mois d'avant), ce qui a bougé par sous-catégorie, besoin / envie /
  épargne, les plus grosses dépenses, le patrimoine et l'analyse déjà rangée. patrimoine : comptes, livrets, biens et
  dettes, un point par fin de mois ; les dettes comprennent le restant dû des crédits (dont_credits), sauf tant que le
  foyer n'a pas dit si une dette saisie à la main est l'un d'eux (credits → a_dire). projection_patrimoine : les années
  qui viennent en trois scénarios ; c'est une simulation, dis-le. projets_epargne : les projets d'épargne du foyer (montant à réunir, échéance,
  déjà mis de côté, à mettre de côté par mois, date estimée au rythme du livret). La prevision donne aussi les
  hypothèses « Et si… » du foyer (et_si) et la prévision qu'elles donneraient, à côté de la prévision elle-même. Le reste à vivre du mois est dans tableau_de_bord (projection → reste_a_vivre) :
  ce qu'on peut encore dépenser d'ici la fin du mois en gardant le solde voulu, daté du dernier relevé.
- Le taux d'épargne compte les versements sur les livrets comme de l'épargne. Pour l'année et le mois en cours, préfère
  taux_epargne_prevu, taux_prevu et solde_prevu (avec les revenus, les charges et le reste des budgets encore attendus) :
  tant que les relevés ne sont pas tous importés, le taux du jour ne veut rien dire.
- Dans la prevision, repris_de sur une ligne : l'année n'a pas encore son propre réglage, celui de cette année-là
  s'applique ; a_preparer dit ce que l'année emprunte encore (l'utilisateur les copie avec « Préparer » dans la page).
- budgets_du_mois : où en est chaque budget ce mois-ci (dépensé, reste, rythme). cagnotte : les dépenses que le
  foyer prévoit lui-même (vacances, travaux…) et combien garder par mois ou sur chaque prime pour les payer. qui_achete_quoi : les dépenses de chaque personne
  d'après ses cartes ; « Commun » est ce qui n'est à personne en particulier. bilan_de_l_annee : une année en cours se
  compare à la même période de l'année d'avant (comparaison), jamais à l'année entière.
- Si la banque est reliée, les soldes sont les siens et ses opérations (banque : true) comptent déjà, en attendant le relevé qui
  les complétera ; un achat par carte n'a son acheteur qu'une fois le relevé de la carte importé.
- Une opération partagée entre plusieurs catégories apparaît en plusieurs lignes ; montant_releve est alors son montant
  entier sur le relevé.
- comparer : deux périodes face à face, par catégorie et par commerce ; préfère-le à deux resume_periode quand on te
  demande ce qui a changé. a_traiter : ce qui attend un geste dans Pécule (relevé en retard, opérations à classer, charge
  pas passée ou qui a augmenté, abonnement pas noté, découvert prévu…). rappels : les dates de l'année à venir et les
  garanties.
- credits : les crédits du foyer par rubrique (immobilier, banque, organisme), chacun avec son restant dû estimé
  aujourd'hui, sa mensualité, sa fin estimée, ses intérêts restants et ses échéances retrouvées dans le journal.
"""

MOIS_INVALIDE = {"erreur": "Mois invalide : AAAA-MM."}
_MOIS = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
BASE_ABSENTE = "Pécule n'a pas encore de base : ouvre Pécule une première fois."
LECTURE = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
ECRITURE_ANALYSE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                   openWorldHint=False)
ECRITURE_CREDITS = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True,
                                   openWorldHint=False)
BASE_NON_MIGREE = "Ouvre Pécule une fois après sa mise à jour, puis recommence."
COMMANDE_BILAN = """\
Fais le bilan du mois de Pécule ({quel}).

1. Appelle l'outil bilan_du_mois{argument} et lis-le en entier ; si une hausse ou une baisse t'interroge, regarde
   les opérations du mois concernées (outil operations).
2. Écris en français, pour le foyer (« vous »), une analyse de 150 à 300 mots : ce qui va bien, ce qui a bougé et
   pourquoi, puis une ou deux pistes concrètes. Sans jugement, montants en euros. Texte simple : des paragraphes
   séparés par une ligne vide, et si besoin une liste dont chaque ligne commence par « - ». Pas de titre, pas de
   tableau, pas de mise en forme.
3. Enregistre-la avec l'outil enregistrer_analyse (le mois AAAA-MM du bilan, ton texte), puis dis-le : elle
   s'affiche en tête de la page Bilan de Pécule, pour les deux personnes du foyer.
"""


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


def _ou_erreur(calcul: Callable[..., dict], *arguments, **options) -> dict:
    """Le résultat, ou l'explication quand ce qui est demandé ne va pas."""
    try:
        return calcul(*arguments, **options)
    except ValueError as e:
        return {"erreur": str(e)}


_CHAMPS_OPERATION = ("date", "type", "categorie", "sous_categorie", "libelle", "montant", "compte", "commentaire",
                     "budget", "pointee", "montant_releve", "banque")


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
        except sqlite3.OperationalError as e:     # une base pas encore passée à la version de ce Pécule
            if "no such table" in str(e):
                return {"erreur": BASE_NON_MIGREE}
            raise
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
        cours. Une charge dont `suspendue_le` est rempli est en pause (abonnement arrêté) : elle ne compte pas."""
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
        ventilés regroupés par libellé ; et les virements notés d'avance, encore attendus au relevé."""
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

    def bilan_ou_erreur(c: sqlite3.Connection, mois: str | None) -> dict:
        mois = mois or bilan.mois_par_defaut(c)
        if mois is None:
            return {"erreur": "Aucune opération dans Pécule : rien à faire le bilan."}
        try:
            return bilan.calculer(c, mois)
        except ValueError as e:
            return {"erreur": str(e)}

    @serveur.tool(name="bilan_du_mois", annotations=LECTURE)
    def lire_bilan_du_mois(mois: str | None = None) -> dict[str, Any]:
        """Le bilan d'un mois (AAAA-MM ; sans mois, le dernier mois complet) : revenus, dépenses, solde et taux
        d'épargne face à « d'habitude » (moyenne des douze mois d'avant), les hausses et baisses de dépense par
        sous-catégorie, besoin / envie / épargne face à la cible, les cinq plus grosses dépenses, le patrimoine en fin
        de mois et l'analyse déjà enregistrée (ou rien). Vision budget."""
        return lire(lambda c: bilan_ou_erreur(c, mois))

    @serveur.tool(name="bilan_de_l_annee", annotations=LECTURE)
    def lire_bilan_de_l_annee(annee: int) -> dict[str, Any]:
        """Le bilan d'une année : revenus, dépenses, solde et taux d'épargne face à la même période de l'année d'avant
        (avant, comparaison ; rien si le journal ne la couvre pas), mois par mois, par catégorie avec l'écart, besoin /
        envie / épargne, les plus gros achats, les prélèvements dont le montant a changé, le patrimoine au début et à la
        fin, ce qui a été payé sur chaque crédit. Vision budget, arrêté au dernier relevé (au)."""
        return lire(lambda c: bilan_annuel.calculer(c, annee, date.today()))

    @serveur.tool(name="budgets_du_mois", annotations=LECTURE)
    def lire_budgets_du_mois(mois: str | None = None) -> dict[str, Any]:
        """Les budgets d'un mois (AAAA-MM ; sans mois, le mois en cours) : pour chaque catégorie, le budget, ce qui est
        déjà dépensé, ce qu'il reste, la moyenne des six mois d'avant et l'état (ok, vite : le rythme ne tient pas
        jusqu'à la fin du mois, depasse, attente : aucun relevé encore ce mois-ci, sans : pas de budget)."""
        def calcul(c):
            if mois is None:
                return budgets_en_direct.calculer(c, date.today())
            if not _MOIS.fullmatch(mois):
                return MOIS_INVALIDE
            return budgets_en_direct.calculer(c, date.today(), (int(mois[:4]), int(mois[5:7])))
        return lire(calcul)

    @serveur.tool(name="cagnotte", annotations=LECTURE)
    def lire_cagnotte() -> dict[str, Any]:
        """La cagnotte des dépenses prévues à la main (révision, vacances, travaux…) ; les charges, même annuelles, n'en
        font pas partie. Ce qui est déjà de côté, combien verser à partir de maintenant (`plan`, ou `versement` choisi et
        `trou` s'il ne suffit pas), chaque dépense et ce qui est couvert, et combien garder sur chaque prime à venir."""
        return lire(lambda c: cagnotte.calculer(c, date.today()))

    @serveur.tool(name="qui_achete_quoi", annotations=LECTURE)
    def lire_qui_achete_quoi(annee: int | None = None, mois: str | None = None) -> dict[str, Any]:
        """Les dépenses de chaque personne du foyer par catégorie, d'après les comptes et les cartes qui sont à elle
        (personne 0, « Commun » : un compte sans titulaire). mois (AAAA-MM) ou annee entière ; sans rien, le dernier
        mois du journal. Vision budget, sans l'épargne."""
        if mois is not None and not _MOIS.fullmatch(mois):
            return MOIS_INVALIDE
        return lire(lambda c: qui_achete.calculer(c, date.today(), annee=annee, mois=mois))

    @serveur.tool(name="comparer", annotations=LECTURE)
    def lire_comparaison(du: str | None = None, au: str | None = None, avec: str = "avant", avec_du: str | None = None,
                         avec_au: str | None = None, type: str = "Dépense") -> dict[str, Any]:
        """Deux périodes face à face. La première : du et au, ou sans dates le dernier mois complet. L'autre (avec) :
        avant (la même durée juste avant), an-dernier, moyenne-3, moyenne-6 ou moyenne-12 (les mois d'avant), ou dates
        (avec_du et avec_au). type : Dépense ou Revenu. Par catégorie (et sous), puis par commerce : ici, autre, ecart et
        part. Une période pas encore toute relevée se compare au même jour de l'autre (arret). L'épargne est à part.
        Vision budget."""
        return lire(lambda c: _ou_erreur(comparer.calculer, c, date.today(), du=du, au=au, avec=avec, avec_du=avec_du,
                                         avec_au=avec_au, genre=type))

    @serveur.tool(name="a_traiter", annotations=LECTURE)
    def lire_a_traiter() -> dict[str, Any]:
        """Ce qui attend un geste dans Pécule, le plus pressé d'abord : découvert prévu, rappels, garanties qui finissent,
        relevés en retard, opérations à classer, charges pas passées ou qui ont changé de montant, abonnements qui ne
        sont pas dans les charges, dépenses prévues passées, crédits soldés, valeurs à mettre à jour."""
        return lire(lambda c: {"lignes": [{k: l[k] for k in ("titre", "detail", "presse")}
                                          for l in a_traiter.lister(c, date.today())["lignes"]]})

    @serveur.tool(name="rappels", annotations=LECTURE)
    def lire_rappels() -> dict[str, Any]:
        """Les dates de l'année à venir (genre : rappel du foyer, garantie qui finit, credit : dernière mensualité,
        plusieurs-fois, depense : prévue à la main, charge : celles qui ne tombent pas tous les mois) avec retard et
        bientot, et les garanties. Une date AAAA-MM n'est connue qu'au mois près."""
        return lire(lambda c: {"dates": rappels.dates(c, date.today()), "garanties": rappels.garanties(c, date.today())})

    @serveur.tool(name="patrimoine", annotations=LECTURE)
    def lire_patrimoine() -> dict[str, Any]:
        """Le patrimoine mois par mois : comptes courants, livrets, biens et dettes, et le net (comptes + livrets + biens
        − dettes). Les dettes : celles saisies à la main et le restant dû des crédits (dont_credits, détail dans credits).
        L'évolution sur un an et la liste des biens et dettes saisis."""
        return lire(patrimoine.calculer)

    @serveur.tool(name="projection_patrimoine", annotations=LECTURE)
    def lire_projection_patrimoine(annees: int = 5, mensuel: int | None = None, ecart: int = 10000, biens: float = 0.0,
                                   liberees: bool = False) -> dict[str, Any]:
        """Le patrimoine net des années qui viennent (annees : 1, 3, 5, 10 ou 20), un point par an, en trois scénarios :
        milieu (mensuel mis de côté chaque mois, en centimes ; sans lui, le rythme des douze derniers mois), prudent et
        haut (ecart en moins et en plus par mois, en centimes). biens : leur évolution par an (0.02 = 2 %). liberees :
        garder aussi les mensualités des crédits finis. Les crédits suivent leur échéancier, les livrets gagnent leurs
        intérêts. Une simulation, sans la hausse des prix."""
        def calcul(c):
            r = patrimoine.reglages(json.dumps({"annees": annees, "mensuel": mensuel, "ecart": ecart, "biens": biens,
                                                "liberees": liberees}))
            p = patrimoine.projeter(c, r)
            return {**{k: v for k, v in p.items() if k != "passe"}, "points": p["points"][11::12]}
        return lire(lambda c: _ou_erreur(calcul, c))

    @serveur.tool(name="projets_epargne", annotations=LECTURE)
    def lire_projets_epargne() -> dict[str, Any]:
        """Les projets d'épargne du foyer, dans leur ordre : le montant à réunir (cible), l'échéance (AAAA-MM ou
        rien), ce qui est déjà mis de côté (la part du solde du livret rattaché, les projets d'un même livret se
        servant dans leur ordre, ou la saisie sans livret), le reste, ce qu'il faut mettre de côté par mois pour tenir
        l'échéance (mensuel), le rythme du livret par mois, le mois où le projet serait atteint à ce rythme
        (atteint_le, sans les intérêts) et le statut (atteint, passé, dans les temps, en retard)."""
        return lire(lambda c: projets.calculer(c, date.today()))

    @serveur.tool(name="credits", annotations=LECTURE)
    def lire_credits() -> dict[str, Any]:
        """Les crédits du foyer : chaque crédit (type famille : immobilier, consommation, auto, travaux, etudes,
        renouvelable, carte, autre ; rubrique : immobilier, banque ou organisme) avec ce qui reste dû d'après la banque
        (restant_du à la date restant_au), le calcul (restant estimé aujourd'hui, mensualité, fin estimée AAAA-MM,
        intérêts restants, disponible sur le plafond, projection mois par mois), les achats en plusieurs fois d'un
        crédit renouvelable (utilisations) et le journal (échéances retrouvées avec le libellé bancaire, statut du
        mois), et ses remboursements anticipés (anticipes : date, montant, effet duree, mensualite, solde ou solde_apres, statut du suivi
        au journal) ; pour une réserve, ses utilisations (tirages) et la base de la barre « remboursé »
        (calcul.base_remboursement, depuis). Puis les totaux, ceux de chaque rubrique, la répartition par type et la projection (restant dû et
        mensualités de chaque crédit, mois par mois)."""
        return lire(lambda c: les_credits.calculer(c, date.today()))

    @serveur.tool(name="enregistrer_credits", annotations=ECRITURE_CREDITS)
    def ecrire_credits(credits: list[dict[str, Any]]) -> dict[str, Any]:
        """Crée ou met à jour des crédits dans Pécule, comme « Importer un fichier » de la page Crédits. Un crédit
        déjà là (même référence, sinon même nom) est remplacé par ce que tu envoies : renvoie tous ses champs, pas
        seulement ceux qui changent (lis-les d'abord avec l'outil credits). Tout ou rien : une erreur n'enregistre
        rien. Chaque crédit : nom et famille (immobilier, consommation, auto, travaux, etudes, renouvelable, carte,
        autre) obligatoires ; rubrique (immobilier, banque, organisme ; déduite si absente) ; preteur, reference,
        titulaires, compte, libelle_bancaire (un mot du prélèvement) ; montants en centimes : capital_emprunte,
        restant_du, plafond, mensualite, prochain_montant ; dates AAAA-MM-JJ : restant_au (la date du restant dû),
        prochaine_date, debut, fin ; taux et taeg en fraction (1,41 % = 0.0141) ; jour (de prélèvement, 1 à 31),
        duree_mois, assurance (vrai/faux) ; details : liste de paires [libellé, valeur] pour tout le reste du
        contrat ; utilisations : les achats en plusieurs fois d'un crédit renouvelable ou d'une carte, de la même
        forme. N'y mets jamais d'adresse postale."""
        if not Path(chemin).is_file():
            return {"erreur": BASE_ABSENTE}
        conn = db.connecter(chemin)
        try:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'credits'").fetchone():
                return {"erreur": BASE_NON_MIGREE}
            bilan_import = les_credits.importer(conn, None, {"credits": credits})
        except ValueError as e:
            return {"erreur": str(e)}
        finally:
            conn.close()
        return {"ok": True, **bilan_import}

    @serveur.tool(name="enregistrer_analyse", annotations=ECRITURE_ANALYSE)
    def ecrire_analyse(mois: str, texte: str) -> dict[str, Any]:
        """Range dans Pécule ton analyse du bilan d'un mois (AAAA-MM), qui remplace la
        précédente et s'affiche en tête de la page Bilan. Texte simple en français, 4 000 caractères au plus. Ne
        l'appelle que si on te demande le bilan du mois ou d'enregistrer une analyse."""
        if not Path(chemin).is_file():
            return {"erreur": BASE_ABSENTE}
        conn = db.connecter(chemin)
        try:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'analyses'").fetchone():
                return {"erreur": BASE_NON_MIGREE}
            caracteres = bilan.enregistrer_analyse(conn, mois, texte)
        except ValueError as e:
            return {"erreur": str(e)}
        finally:
            conn.close()
        return {"ok": True, "mois": mois, "caracteres": caracteres}

    @serveur.prompt(name="bilan_du_mois", title="Bilan du mois",
                    description="Claude lit le bilan d'un mois, écrit une analyse pour le foyer et la range dans "
                                "Pécule.")
    def commande_bilan_du_mois(mois: str | None = None) -> str:
        """mois : AAAA-MM, facultatif (par défaut le dernier mois complet)."""
        if mois:
            return COMMANDE_BILAN.format(quel=f"mois {mois}", argument=f" avec mois = « {mois} »")
        return COMMANDE_BILAN.format(quel="le dernier mois complet", argument=" sans mois")

    return serveur
