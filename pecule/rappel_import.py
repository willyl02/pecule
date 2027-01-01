"""Le rappel d'import : tous les calculs partent du journal, alors Pécule prévient quand il prend du retard.

Chaque relevé (compte suivi, cartes) est regardé à part. Une carte ou un compte dont plus rien n'arrive depuis deux mois,
quand d'autres sont à jour, est tenu pour fermé. Le seuil est le même pour tout le foyer ; « plus tard » ne vaut que
pour la personne qui l'a demandé.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import actions, alertes, banque_journal, journal, personnes, referentiels
from .db import transaction
from .tableau_de_bord import compte_suivi

CLE_SEUIL, PREFERENCE = "rappel_import_jours", "rappel_import_apres"
SEUILS = (0, 5, 10, 15, 30)          # 0 : jamais
SEUIL = 10
FERME = 60
PLUS_TARD = 3


def seuil(conn: sqlite3.Connection) -> int:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (CLE_SEUIL,)).fetchone()
    return int(ligne[0]) if ligne and str(ligne[0]).isdigit() and int(ligne[0]) in SEUILS else SEUIL


def regler(conn: sqlite3.Connection, personne_id: int | None, jours: int) -> None:
    if jours not in SEUILS:
        raise ValueError(f"Le rappel se règle sur : {', '.join(str(s) for s in SEUILS)} jours.")
    with transaction(conn):
        conn.execute("INSERT INTO meta (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE"
                     " SET valeur = excluded.valeur", (CLE_SEUIL, str(jours)))
        actions.noter(conn, personne_id, "rappel d'import", f"après {jours} jours" if jours else "jamais")


def plus_tard(conn: sqlite3.Connection, personne_id: int, aujourdhui: date) -> None:
    personnes.definir_preference(conn, personne_id, PREFERENCE, (aujourdhui + timedelta(days=PLUS_TARD)).isoformat())


def _releves(conn: sqlite3.Connection) -> dict[str, str]:
    """Nom du compte → jusqu'où vont ses relevés (PayPal à part)."""
    dates: dict[str, str] = {}
    suivi = compte_suivi(conn)
    if suivi:
        au = journal.derniere_date_du_compte(conn, suivi)
        if au:
            dates[suivi] = au                # la banque lue chaque jour vaut un relevé du compte
    for source, fin in conn.execute("SELECT source, max(fin) FROM imports WHERE lower(source) LIKE 'carte %'"
                                    " AND fin IS NOT NULL GROUP BY lower(source)"):
        nom = referentiels.compte_pour_carte(conn, source.split()[-1]) or source
        dates[nom] = max(fin, dates.get(nom, ""))
    for nom, fin in conn.execute("SELECT c.nom, max(i.fin) FROM imports i JOIN comptes c ON c.id = i.compte_id"     # les autres banques
                                 " WHERE c.nature <> 'carte' AND i.fin IS NOT NULL GROUP BY c.id"):
        dates.setdefault(nom, max(fin, banque_journal.jour_lu(conn, nom) or ""))
    return dates


def etat(conn: sqlite3.Connection, aujourdhui: date, personne_id: int | None = None) -> dict:
    limite, dates = seuil(conn), _releves(conn)
    recent = min(max(dates.values()), journal.fin_des_releves(conn) or "9999") if dates else None    # les relevés, pas la banque
    retards = []
    for nom, au in dates.items():
        jour = date.fromisoformat(au[:10])
        if (date.fromisoformat(recent[:10]) - jour).days > FERME:
            continue
        retards.append({"compte": nom, "au": au[:10], "jours": max((aujourdhui - jour).days, 0)})
    en_retard = [r for r in retards if limite and r["jours"] > limite]
    reporte = personnes.preference(conn, personne_id, PREFERENCE) if personne_id else None
    return {"seuil": limite, "seuils": list(SEUILS), "releves": sorted(retards, key=lambda r: -r["jours"]),
            "en_retard": sorted(en_retard, key=lambda r: -r["jours"]),
            "jours": max((r["jours"] for r in en_retard), default=0),
            "montrer": bool(en_retard) and alertes.montre(conn, personne_id, "import") and not (reporte and aujourdhui.isoformat() < reporte)}
