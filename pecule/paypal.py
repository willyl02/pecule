"""Le relevé PayPal tel que la page le montre : les lignes de l'année, leur nature, leur correspondance avec le débit
bancaire, et une synthèse (docs/reference/cartes-paypal.md § 2). L'import et le rapprochement sont dans
imports/paypal.py ; ici, on ne fait que lire."""
from __future__ import annotations

import sqlite3

from .imports.paypal import ACHAT, PRELEVEMENT

NATURES = (ACHAT, PRELEVEMENT, "Remboursement", "Autorisation", "Retrait", "Dépôt", "Autre")
_CHAMPS = ("id", "date", "heure", "marchand", "nature", "etat", "montant", "categorie", "sous_categorie",
           "correspondance_date", "ecart_jours")


def lister(conn: sqlite3.Connection, annee: int, nature: str | None = None) -> dict:
    """Les lignes PayPal de l'année (date PayPal), les plus récentes d'abord, filtrées sur `nature` si elle est
    donnée ; la synthèse porte sur toute l'année, sans le filtre."""
    if nature and nature not in NATURES:
        raise ValueError(f"Nature PayPal inconnue : « {nature} ».")
    bornes = (f"{annee}-01-01", f"{annee}-12-31")
    filtre, args = ("", bornes) if not nature else (" AND nature = ?", (*bornes, nature))
    lignes = []
    for r in conn.execute(f"SELECT {', '.join(_CHAMPS)} FROM paypal WHERE date >= ? AND date <= ?{filtre}"
                          " ORDER BY date DESC, heure DESC, id DESC", args):
        ligne = {k: r[k] for k in _CHAMPS}
        ligne["apparie"] = bool(r["correspondance_date"]) if r["nature"] == PRELEVEMENT else None
        lignes.append(ligne)
    s = conn.execute(
        "SELECT coalesce(sum(nature = ?), 0), coalesce(sum(CASE WHEN nature = ? THEN abs(montant) END), 0),"
        " coalesce(sum(nature = ?), 0),"
        " coalesce(sum(nature = ? AND coalesce(correspondance_date, '') <> ''), 0),"
        " coalesce(sum(CASE WHEN nature = 'Remboursement' THEN montant END), 0)"
        " FROM paypal WHERE date >= ? AND date <= ?", (ACHAT, ACHAT, PRELEVEMENT, PRELEVEMENT, *bornes)).fetchone()
    achats, total_achats, prelevements, apparies, remboursements = s
    return {"natures": list(NATURES), "lignes": lignes,
            "synthese": {"achats": achats, "total_achats": total_achats, "prelevements": prelevements,
                         "apparies": apparies, "non_apparies": prelevements - apparies,
                         "remboursements": remboursements}}
