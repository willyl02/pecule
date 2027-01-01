"""Le menu : le Tableau de bord et les Rappels en haut, six thèmes qui s'ouvrent et se ferment (chacun son icône et sa
couleur, `--th-<id>` dans app.css), les Réglages et l'Aide en bas.

Une page garde son identifiant, donc son adresse, quand elle change de titre ou de thème : son ancien titre (`avant`)
reste connu de la recherche. `complet` : son titre là où son thème n'est pas affiché à côté. Une page dont le lot n'est
pas encore livré est au menu, grisée, avec « bientôt »."""
from __future__ import annotations

LOT_LIVRE = 6


def _p(id: str, titre: str, lot: int, icone: str, *, complet: str = "", avant: str = "") -> dict:
    return {"id": id, "titre": titre, "lot": lot, "icone": icone, "complet": complet or titre, "avant": avant}


def _g(id: str, groupe: str, icone: str, *pages: dict) -> dict:
    return {"id": id, "groupe": groupe, "icone": icone, "pages": list(pages)}


MENU: list[dict] = [
    _g("haut", "", "", _p("tableau-de-bord", "Tableau de bord", 2, "gauge"),
       _p("rappels", "Rappels", 1, "bell")),
    _g("quotidien", "Au quotidien", "soleil", _p("importer", "Importer", 1, "upload"),
       _p("classer", "À classer", 1, "tag"),
       _p("surveillance", "À vérifier", 4, "coches", avant="Surveillance"),
       _p("journal", "Journal", 1, "list")),
    _g("comptes", "Mes comptes", "bank", _p("comptes", "Comptes", 4, "wallet"),
       _p("cartes-paypal", "Cartes & PayPal", 4, "card"),
       _p("epargne", "Épargne", 4, "piggy"),
       _p("patrimoine", "Patrimoine", 1, "balance")),
    _g("budget", "Mon budget", "euro", _p("revenus", "Revenus", 2, "income"),
       _p("fiches-de-paie", "Fiches de paie", 7, "receipt"),
       _p("charges", "Charges", 2, "repeat"),
       _p("budget", "Budget", 3, "pie"),
       _p("prevision", "Prévision", 2, "trend")),
    _g("credits", "Crédits", "pourcent",
       _p("credits", "Vue d'ensemble", 4, "gauge", complet="Vue d'ensemble des crédits", avant="Synthèse"),
       _p("credits-immobilier", "Immobilier", 4, "home", complet="Crédits immobiliers"),
       _p("credits-banque", "Conso banque", 4, "bank", complet="Crédits à la consommation de la banque"),
       _p("credits-organismes", "Organismes et cartes", 4, "store", complet="Organismes de crédit et cartes de magasin"),
       _p("echelonnes", "En plusieurs fois", 2, "split")),
    _g("comprendre", "Comprendre", "ampoule", _p("bilan", "Bilan", 6, "calendar"),
       _p("comparer", "Comparer", 1, "compare"),
       _p("graphiques", "Graphiques", 3, "bars"),
       _p("tendances", "Tendances", 3, "wave"),
       _p("analyse", "Analyse", 3, "chart"),
       _p("explorateur", "Explorateur", 3, "search")),
    _g("maison", "Maison et impôts", "home", _p("eau", "Eau", 5, "drop"),
       _p("electricite", "Électricité", 5, "bolt"),
       _p("fiscalite", "Impôts", 5, "receipt", avant="Fiscalité")),
    _g("bas", "", "", _p("reglages", "Réglages", 1, "settings"),
       _p("aide", "Aide", 1, "help")),
]

PAGES: dict[str, dict] = {p["id"]: p for g in MENU for p in g["pages"]}


def menu_pour_api() -> list[dict]:
    return [{**g, "pages": [{**p, "pret": p["lot"] <= LOT_LIVRE} for p in g["pages"]]} for g in MENU]
