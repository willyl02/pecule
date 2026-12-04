"""Fabrique un classeur Excel inventé, avec les feuilles, tableaux et colonnes du vrai (docs/reference/reprise.md),
rempli avec le foyer fictif. Il sert aux tests de la reprise et de la comparaison ; le dépôt ne contient aucun
classeur.
"""
from __future__ import annotations

from datetime import datetime, time
from pathlib import Path

import openpyxl
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.table import Table, TableStyleInfo

from ..reprise.classeur import HYPOTHESES_PARAMETRES, MOIS, TAUX_LIVRET
from .foyer import FoyerFictif

FEUILLES = ["Tableau de bord", "Prévision annuelle", "Transactions", "Cartes", "PayPal", "Charges récurrentes",
            "Échelonnés", "Revenus récurrents", "Surveillance", "Épargne", "Explorateur", "Tendances", "Analyse",
            "Graphiques", "Données graph", "Import CSV", "Journal imports", "Paramètres", "Taxe foncière",
            "Impôt sur le revenu", "Fiscalité locale", "Lisez-moi", "Code VBA", "Flux budget", "Eau", "Électricité"]
EN_TETES = {
    "tblTransactions": ["Date", "Type", "Catégorie", "Sous-catégorie", "Libellé", "Montant", "Compte", "Pointé",
                        "Récurrent", "Commentaire", "Année", "Mois", "Budget", "Règlement carte", "Référence", "À pointer"],
    "tblPayPal": ["Date", "Heure", "Marchand", "Nature", "Type PayPal", "État", "Montant", "N° de transaction",
                  "Catégorie", "Sous-catégorie", "Correspondance bancaire", "Écart (j)"],
    "tblCharges": ["Libellé", "Catégorie", "Sous-catégorie", "Montant\npar échéance", "Périodicité", "Occ. / an",
                   "Coût annuel", "Coût\nmensualisé", "Jour de\nprélèvement", "Commentaire", "Contrôle doublon",
                   "Projection", "Prévision", "Libellé bancaire", "1er mois"],
    "tblRevenus": ["Libellé", "Catégorie", "Sous-catégorie", "Montant\npar échéance", "Périodicité", "Occ. / an",
                   "Total annuel", "Montant\nmensualisé", "Jour\nd'encaissement", "Commentaire", "Projection"],
    "tblImports": ["Date d'import", "Source", "Période début", "Période fin", "Lignes", "Montant total", "Fichier",
                   "Remarque"],
}
LIGNES_VIDES_EN_FIN = 5   # comme le vrai, dont les tableaux vont plus loin que les données
NATURES_HORS = {"Revenu": "Revenu", "Paiements non ventilés": "Non classé", "Banque": "Hors budget"}


def _jour(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso) if iso else None


def _euros(centimes: int | None) -> float | None:
    return None if centimes is None else centimes / 100


def _oui(v) -> str:
    return "Oui" if v else "Non"


def _tableau(ws, nom: str, lignes: list[list], colonne: str = "A", ligne_entete: int = 4) -> None:
    en_tetes = EN_TETES[nom]
    for i, titre in enumerate(en_tetes, start=1):
        ws.cell(ligne_entete, i, titre)
    for r, valeurs in enumerate(lignes, start=ligne_entete + 1):
        for i, v in enumerate(valeurs, start=1):
            ws.cell(r, i, v)
    fin = ligne_entete + max(1, len(lignes) + LIGNES_VIDES_EN_FIN)
    derniere = openpyxl.utils.get_column_letter(len(en_tetes))
    table = Table(displayName=nom, ref=f"{colonne}{ligne_entete}:{derniere}{fin}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)


def _parametres(ws, foyer: FoyerFictif) -> None:
    ws["A1"], ws["A2"] = "Paramètres", "Poste de pilotage (classeur inventé pour les tests)."
    for col, titre in {"A": "Catégorie", "B": "Type", "C": "Nb sous-cat.", "D": "Catégorie", "E": "Sous-catégorie",
                       "F": "Taux du Livret A", "G": "Type", "H": "Compte", "I": "Découvert autorisé",
                       "J": "Périodicité", "K": "Occ. / an", "L": "1er mois", "M": "Mot-clé (libellé bancaire)",
                       "N": "Catégorie", "O": "Sous-catégorie", "Q": "Hypothèse / taux de calcul", "R": "Valeur",
                       "S": "Origine, source, commentaire", "U": "Catégorie banque", "V": "Sous-catégorie banque",
                       "W": "→ Notre catégorie", "X": "→ Notre sous-catégorie", "AH": "Catégorie",
                       "AI": "Nature 50/30/20"}.items():
        ws[f"{col}4"] = titre
    for r, c in enumerate(foyer.categories, start=5):
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = c["nom"], c["type"], len(c["sous_categories"])
        # comme le vrai : des étiquettes qui ne sont pas des natures (Revenu, Non classé, Hors budget)
        hors = NATURES_HORS["Revenu"] if c["type"] == "Revenu" else NATURES_HORS.get(c["nom"])
        ws[f"AH{r}"], ws[f"AI{r}"] = c["nom"], c["nature"] or hors
    sous = [(c["nom"], s) for c in foyer.categories for s in c["sous_categories"]]
    for r, (cat, nom) in enumerate(sous, start=5):
        ws[f"D{r}"], ws[f"E{r}"] = cat, nom
    ws["G5"], ws["G6"] = "Revenu", "Dépense"
    courant = next((c for c in foyer.comptes if c["nom"] == "Compte courant"),
                   next(c for c in foyer.comptes if c["nature"] == "courant"))
    for r, c in enumerate(foyer.comptes, start=5):
        ws[f"H{r}"] = c["nom"]
    ws["I5"] = _euros(courant["decouvert"])
    for r, p in enumerate(foyer.periodicites, start=5):
        ws[f"J{r}"], ws[f"K{r}"] = p["nom"], p["occurrences"]
        ws[f"L{r}"] = MOIS[p["premier_mois"] - 1].capitalize() if p["premier_mois"] else None
    for r, (mot, cat, sc) in enumerate(foyer.regles, start=5):
        ws[f"M{r}"], ws[f"N{r}"], ws[f"O{r}"] = mot, cat, sc or None
    hypotheses = {h["cle"]: h for h in foyer.hypotheses}
    ws[TAUX_LIVRET] = hypotheses.get("taux_livret_a", {}).get("valeur")
    for cellule, cle in HYPOTHESES_PARAMETRES.items():
        h = hypotheses.get(cle)
        if h:
            ligne = cellule[1:]
            ws[f"Q{ligne}"], ws[cellule], ws[f"S{ligne}"] = h["libelle"], h["valeur"], h["commentaire"] or None
    ws["Q9"], ws["R9"] = "Année analysée (tableau de bord & analyse)", 2026
    ws["Q10"], ws["R10"] = "Dossier de sauvegarde (vide = à côté du classeur)", None
    ws["Q11"], ws["R11"] = "Nombre de sauvegardes conservées", 20
    for r, (cb, sb, cat, sc) in enumerate(foyer.correspondances, start=5):
        ws[f"U{r}"], ws[f"V{r}"], ws[f"W{r}"], ws[f"X{r}"] = cb, sb or None, cat, sc or None


def valeurs_tableau_de_bord(foyer: FoyerFictif, annee: int) -> dict[str, object]:
    """Ce que le tableau de bord du classeur afficherait (docs/reference/tableau-de-bord.md), calculé à part sur le
    foyer : à passer en `valeurs_calculees` pour que le contrôle des chiffres soit tout vert."""
    def somme(genre: str, mois: int | None = None) -> int:
        return sum(o["montant"] for o in foyer.operations if o["type"] == genre and o["budget"]
                   and o["date"].startswith(str(annee)) and (mois is None or int(o["date"][5:7]) == mois))
    revenus, depenses = somme("Revenu"), somme("Dépense")
    valeurs: dict[str, object] = {"Tableau de bord!C3": annee, "Tableau de bord!C6": revenus / 100,
                                  "Tableau de bord!C7": depenses / 100, "Tableau de bord!C8": (revenus - depenses) / 100}
    for mois in range(1, 13):
        valeurs[f"Tableau de bord!C{15 + mois}"] = somme("Revenu", mois) / 100
        valeurs[f"Tableau de bord!D{15 + mois}"] = somme("Dépense", mois) / 100
    return valeurs


def fabriquer(chemin: Path, foyer: FoyerFictif, *, valeurs_calculees: dict[str, object] | None = None,
              abimer: dict | None = None) -> None:
    """Écrit le classeur. `valeurs_calculees` : « Feuille!A1 » → valeur, pour les cellules de résultat.
    `abimer` : montant_ligne_3 (valeur d'erreur écrite dans le montant de la 3e opération), ligne_vide (numéro
    de l'opération dont la ligne est vidée), categorie_inconnue (catégorie donnée à une opération)."""
    abimer = abimer or {}
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    feuilles = {nom: wb.create_sheet(nom) for nom in FEUILLES}

    ops = []
    for o in foyer.operations:
        jour = _jour(o["date"])
        ops.append([jour, o["type"], o["categorie"], o["sous_categorie"] or None, o["libelle"], _euros(o["montant"]),
                    o["compte"], _oui(o["pointee"]), _oui(o["recurrente"]), o["commentaire"] or None, jour.year,
                    jour.month, _oui(o["budget"]), _jour(o["date_reglement"]), o["reference"] or None,
                    None if o["pointee"] else "À pointer"])
    tx = feuilles["Transactions"]
    tx["A1"] = "Transactions"
    _tableau(tx, "tblTransactions", ops)

    pp = feuilles["PayPal"]
    _tableau(pp, "tblPayPal", [[_jour(p["date"]), time.fromisoformat(p["heure"]), p["marchand"] or None, p["nature"],
                                p["type_paypal"], p["etat"], _euros(p["montant"]), p["numero"], p["categorie"],
                                p["sous_categorie"] or None, _jour(p["correspondance_date"]), p["ecart_jours"]]
                               for p in foyer.paypal])
    _tableau(feuilles["Journal imports"], "tblImports",
             [[datetime.fromisoformat(i["date_import"]), i["source"], _jour(i["debut"]), _jour(i["fin"]), i["lignes"],
               _euros(i["montant"]), i["fichier"], i["remarque"] or None] for i in foyer.imports])
    _tableau(feuilles["Charges récurrentes"], "tblCharges", [])
    _tableau(feuilles["Revenus récurrents"], "tblRevenus", [])

    _parametres(feuilles["Paramètres"], foyer)
    wb.defined_names["Decouvert_Autorise"] = DefinedName("Decouvert_Autorise", attr_text="'Paramètres'!$I$5")
    prevision = feuilles["Prévision annuelle"]
    prevision["A24"] = "BUDGETS VARIABLES"
    for r, c in enumerate([c for c in foyer.categories if c["budget_variable"]][:9], start=25):
        prevision[f"A{r}"] = c["nom"]

    if "montant_ligne_3" in abimer:
        cellule = tx["F7"]
        cellule.value = abimer["montant_ligne_3"]
        cellule.data_type = "e"
    if "categorie_inconnue" in abimer:
        ligne = 5 if abimer.get("ligne_vide") != 1 else 6
        tx[f"C{ligne}"] = abimer["categorie_inconnue"]
    if "ligne_vide" in abimer:
        for colonne in range(1, len(EN_TETES["tblTransactions"]) + 1):
            tx.cell(4 + abimer["ligne_vide"], colonne).value = None
    for adresse, valeur in (valeurs_calculees or {}).items():
        feuille, cellule = adresse.rsplit("!", 1)
        feuilles[feuille][cellule] = valeur
    wb.save(chemin)
