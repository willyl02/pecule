"""Le bandeau latéral : groupes et pages, avec le lot qui livre chaque page (spec § 8 et § 15)."""
from __future__ import annotations

LOT_LIVRE = 6


def _p(id: str, titre: str, lot: int, icone: str) -> dict:
    return {"id": id, "titre": titre, "lot": lot, "icone": icone}


MENU: list[dict] = [
    {"groupe": "Aujourd'hui", "pages": [_p("tableau-de-bord", "Tableau de bord", 2, "gauge"),
                                         _p("prevision", "Prévision", 2, "trend"),
                                         _p("rappels", "Rappels", 1, "bell")]},
    {"groupe": "Opérations", "pages": [_p("journal", "Journal", 1, "list"),
                                        _p("classer", "À classer", 1, "tag"),
                                        _p("importer", "Importer", 1, "upload"),
                                        _p("cartes-paypal", "Cartes & PayPal", 4, "card")]},
    {"groupe": "Récurrent", "pages": [_p("charges", "Charges", 2, "repeat"),
                                       _p("revenus", "Revenus", 2, "income")]},
    {"groupe": "Comprendre", "pages": [_p("bilan", "Bilan", 6, "calendar"),
                                        _p("analyse", "Analyse", 3, "chart"),
                                        _p("comparer", "Comparer", 1, "compare"),
                                        _p("tendances", "Tendances", 3, "wave"),
                                        _p("explorateur", "Explorateur", 3, "search"),
                                        _p("budget", "Budget", 3, "pie"),
                                        _p("graphiques", "Graphiques", 3, "bars")]},
    {"groupe": "Maison", "pages": [_p("eau", "Eau", 5, "drop"),
                                    _p("electricite", "Électricité", 5, "bolt"),
                                    _p("fiscalite", "Fiscalité", 5, "receipt")]},
    {"groupe": "Crédits", "pages": [_p("credits", "Synthèse", 4, "gauge"),
                                     _p("credits-immobilier", "Immobilier", 4, "home"),
                                     _p("credits-banque", "Conso banque", 4, "bank"),
                                     _p("credits-organismes", "Organismes et cartes", 4, "store"),
                                     _p("echelonnes", "En plusieurs fois", 2, "split")]},
    {"groupe": "", "pages": [_p("comptes", "Comptes", 4, "wallet"),
                             _p("epargne", "Épargne", 4, "piggy"),
                             _p("surveillance", "Surveillance", 4, "eye")]},
    {"groupe": "", "pages": [_p("reglages", "Réglages", 1, "settings"),
                             _p("aide", "Aide", 1, "help")]},
]

PAGES: dict[str, dict] = {p["id"]: p for g in MENU for p in g["pages"]}


def menu_pour_api() -> list[dict]:
    return [{"groupe": g["groupe"], "pages": [{**p, "pret": p["lot"] <= LOT_LIVRE} for p in g["pages"]]}
            for g in MENU]
