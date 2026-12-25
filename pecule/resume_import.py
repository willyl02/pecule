"""Le résumé du dernier import : ce que les relevés ont apporté, les prélèvements qui ont bougé, ce qui manque et ce qui
reste à classer. Il se recalcule sur le journal d'aujourd'hui : une ligne classée depuis n'est plus à classer."""
from __future__ import annotations

import sqlite3
from datetime import date

from . import budgets_en_direct, classement, echeancier, referentiels, surveillance

PLUS_GROSSES = 5
ECART_MIN, ECART_PART = 100, 0.02        # un prélèvement a bougé au-delà de 1 € et de 2 %


def _mouvements(conn: sqlite3.Connection, ids: set[int], rattaches: dict[int, list[dict]]) -> list[dict]:
    """Les charges dont le dernier prélèvement, arrivé dans cet import, n'a pas le montant du précédent."""
    trouves, fixees = [], echeancier.echeances_fixees(conn)
    for c in conn.execute("SELECT id, libelle, montant FROM charges WHERE suspendue_le IS NULL ORDER BY ordre, id"):
        siens = rattaches.get(c["id"], [])
        if len(siens) < 2 or siens[-1]["id"] not in ids:
            continue
        # le dernier prélèvement d'avant cet import ; tout l'historique dans le même import : l'avant-dernier
        avant = next((p for p in reversed(siens[:-1]) if p["id"] not in ids), siens[-2])
        ecart = siens[-1]["montant"] - avant["montant"]
        if abs(ecart) < ECART_MIN or abs(ecart) < avant["montant"] * ECART_PART:
            continue
        trouves.append({"charge_id": c["id"], "libelle": c["libelle"], "date": siens[-1]["date"][:10],
                        "avant": avant["montant"], "apres": siens[-1]["montant"], "ecart": ecart,
                        "declare": c["montant"], "a_jour": c["montant"] == siens[-1]["montant"]
                        or surveillance.prevu_par_l_echeancier(fixees.get(c["id"]), siens[-1])})
    return sorted(trouves, key=lambda m: -m["ecart"])


def _operations(conn: sqlite3.Connection, lots: list[dict]) -> list[dict]:
    """Les opérations du lot. Celles d'un import repris de l'ancien classeur ne lui sont pas liées : ce sont alors
    celles de ses comptes, sur ses dates."""
    colonnes = "SELECT id, date, type, libelle, montant, categorie, sous_categorie, compte, budget FROM releve"
    ops = [dict(r) for r in conn.execute(f"{colonnes} WHERE import_id IN ({', '.join('?' * len(lots))})",
                                         [l["id"] for l in lots])]
    if not ops:
        for l in lots:
            genre, _, numero = l["source"].partition(" ")
            if not l["lignes"] or not l["debut"] or genre.lower() not in ("compte", "carte"):
                continue
            compte = (referentiels.compte_pour_carte if genre.lower() == "carte" else referentiels.compte_courant)(
                conn, numero)
            ops += [dict(r) for r in conn.execute(f"{colonnes} WHERE compte = ? AND substr(date, 1, 10) BETWEEN ? AND ?",
                                                  (compte, l["debut"][:10], l["fin"][:10]))]
    return sorted(ops, key=lambda o: (o["date"], o["id"]))


def dernier(conn: sqlite3.Connection, aujourdhui: date) -> dict | None:
    """Le dernier lot importé (tous ses fichiers) ; None si rien n'a encore été importé."""
    quand = conn.execute("SELECT max(date_import) FROM imports").fetchone()[0]
    if quand is None:
        return None
    lots = [dict(r) for r in conn.execute(
        "SELECT i.id, i.source, i.debut, i.fin, i.lignes, p.nom AS personne FROM imports i"
        " LEFT JOIN personnes p ON p.id = i.personne_id WHERE i.date_import = ? ORDER BY i.id", (quand,))]
    ops = _operations(conn, lots)
    comptees = [o for o in ops if o["budget"]]
    rattaches = surveillance.rattacher(conn)
    charges = {p["id"] for siens in rattaches.values() for p in siens}
    epargne = {r[0] for r in conn.execute("SELECT nom FROM categories WHERE nature = 'Épargne'")}
    controles = surveillance.calculer(conn)
    ids = {o["id"] for o in ops}
    grosses = sorted((o for o in comptees if o["type"] == "Dépense" and o["id"] not in charges
                      and o["categorie"] not in epargne), key=lambda o: (-o["montant"], o["id"]))
    budgets = budgets_en_direct.calculer(conn, aujourdhui)
    return {
        "quand": quand, "personne": lots[0]["personne"],
        "sources": [{k: l[k] for k in ("source", "debut", "fin", "lignes")} for l in lots],
        "lignes": len(ops),
        "depenses": sum(o["montant"] for o in comptees if o["type"] == "Dépense"),
        "revenus": sum(o["montant"] for o in comptees if o["type"] == "Revenu"),
        "a_classer": sum(1 for o in ops if classement.non_classee(o["categorie"], o["sous_categorie"])),
        "mouvements": _mouvements(conn, ids, rattaches),
        "manquants": [a for a in controles["attendues"] if a["dernier"]],
        "nouveaux": [{k: n[k] for k in ("id", "date", "libelle", "montant", "type")} for n in controles["nouveaux"]
                     if n["id"] in ids][:PLUS_GROSSES],
        "plus_grosses": [{k: o[k] for k in ("id", "date", "libelle", "montant", "categorie")}
                         for o in grosses[:PLUS_GROSSES]],
        "budgets": [{k: l[k] for k in ("categorie", "budget", "depense", "reste", "etat")} for l in budgets["lignes"]
                    if l["etat"] in ("depasse", "vite")], "budgets_mois": budgets["mois"]}
