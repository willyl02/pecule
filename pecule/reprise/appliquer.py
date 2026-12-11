"""Appliquer la reprise du classeur : aperçu (ce que contient le classeur, ses anomalies, ce qui a changé dans
Pécule depuis la dernière reprise), puis remplacement de toutes les données reprises (après une sauvegarde).

Tant que la bascule n'est pas faite, le classeur fait foi : la reprise se relance autant de fois que nécessaire.
Les personnes, leurs identités, leurs préférences et le journal des actions sont gardés.
(spec § 10, docs/reference/reprise.md)
"""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import actions, classement, patrimoine, projection, sauvegardes
from ..classement import A_CLASSER, Classeur, non_classee
from ..db import transaction
from .classeur import DonneesClasseur, lire

DUREE_APERCU = 30 * 60
_horloge = time.monotonic
_APERCUS: dict[str, tuple[float, DonneesClasseur, bytes]] = {}  # id → (expire, données, classeur)
ENTITES = ("categories", "sous_categories", "comptes", "periodicites", "regles", "correspondances", "hypotheses",
           "operations", "imports", "paypal", "charges", "revenus", "echelonnes", "saisies_prevision",
           "blocs_budget", "livrets", "factures", "taxe_fonciere", "dechets", "impot_revenu")
HYPOTHESES_DE_PECULE = (projection.HYPOTHESE_PLANCHER,)
TABLES_REMPLACEES = ("operations", "paypal", "imports", "regles", "correspondances", "sous_categories", "categories",
                     "comptes", "periodicites", "hypotheses", "charges", "revenus", "echelonnes", "prevision_modes",
                     "prevision_reglages", "prevision_saisies", "rapprochements", "budget_blocs",
                     "livrets_soldes", "livrets", "factures", "taxe_fonciere", "dechets", "impot_revenu")
# Ce que la reprise laisse en place ne compte pas comme une modification à perdre : le patrimoine (biens et dettes)
# et les analyses du mois écrites par Claude.
SANS_EFFET = {"reprise du classeur", "réglage des sauvegardes", "accès téléphone", *patrimoine.ACTIONS,
              "analyse du mois écrite par Claude", "analyse du mois supprimée"}


@dataclass
class ApercuReprise:
    id: str
    fichier: str
    comptes: dict[str, int]
    anomalies: list[str] = field(default_factory=list)
    modifie_depuis: list[dict] = field(default_factory=list)
    reprise_le: str | None = None


def _comptes(d: DonneesClasseur) -> dict[str, int]:
    saisies = len(d.prevision["saisies"]) if d.prevision else 0
    return {e: saisies if e == "saisies_prevision" else len(getattr(d, e)) for e in ENTITES}


def _meta(conn: sqlite3.Connection, cle: str) -> str | None:
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return ligne[0] if ligne else None


def reprise_le(conn: sqlite3.Connection) -> str | None:
    """Quand la dernière reprise a été faite (ISO), ou None."""
    return _meta(conn, "reprise_le")


def modifie_depuis(conn: sqlite3.Connection) -> list[dict]:
    """Ce qui a été fait dans Pécule depuis la dernière reprise (depuis toujours s'il n'y en a pas eu)."""
    depuis = reprise_le(conn) or "0000"
    return [a for a in actions.depuis(conn, depuis) if a["quoi"] not in SANS_EFFET]


def _dossier_donnees(conn: sqlite3.Connection) -> Path:
    fichier = next(r["file"] for r in conn.execute("PRAGMA database_list") if r["name"] == "main")
    return Path(fichier).parent


def copie_gardee(conn: sqlite3.Connection) -> Path:
    """Où la reprise garde une copie du classeur repris (pour la comparaison)."""
    return _dossier_donnees(conn) / "reprise" / "derniere-copie.xlsm"


def preparer(conn: sqlite3.Connection, chemin: Path) -> ApercuReprise:
    """Lit le classeur et décrit ce que la reprise fera ; rien n'est écrit. L'aperçu est gardé 30 minutes."""
    donnees = lire(chemin)
    maintenant = _horloge()
    for cle in [c for c, (expire, _, _) in _APERCUS.items() if expire <= maintenant]:
        _APERCUS.pop(cle, None)
    ident = secrets.token_urlsafe(12)
    _APERCUS[ident] = (maintenant + DUREE_APERCU, donnees, Path(chemin).read_bytes())
    return ApercuReprise(ident, Path(chemin).name, _comptes(donnees), list(donnees.anomalies), modifie_depuis(conn),
                         reprise_le(conn))


def executer(conn: sqlite3.Connection, personne_id: int | None, apercu_id: str) -> dict:
    """La reprise annoncée par un aperçu (une seule fois)."""
    entree = _APERCUS.pop(apercu_id, None)
    if entree is None or entree[0] <= _horloge():
        raise ValueError("Cet aperçu a expiré ou a déjà servi : choisis à nouveau le classeur.")
    _, donnees, contenu = entree
    try:
        return remplacer_tout(conn, personne_id, donnees, contenu)
    except Exception:
        _APERCUS[apercu_id] = entree   # rien n'a été écrit : l'aperçu reste valable
        raise


def _classee_main(classeur: Classeur, op: dict) -> int:
    """Classée à la main : une catégorie autre que celle que donneraient les règles (À classer sans règle)."""
    if non_classee(op["categorie"], op["sous_categorie"]):
        return 0
    attendu = classeur.par_regle(op["libelle"]) or A_CLASSER
    return int((op["categorie"], op["sous_categorie"]) != attendu)


def _ecrire(conn: sqlite3.Connection, d: DonneesClasseur, quand: str) -> None:
    # les hypothèses propres à Pécule (le classeur ne les connaît pas) survivent au remplacement
    gardees = [dict(r) for r in conn.execute(
        f"SELECT cle, libelle, valeur, commentaire FROM hypotheses WHERE cle IN"
        f" ({', '.join('?' * len(HYPOTHESES_DE_PECULE))})", HYPOTHESES_DE_PECULE)]
    for table in TABLES_REMPLACEES:
        conn.execute(f"DELETE FROM {table}")
    ids = {}
    for ordre, c in enumerate(d.categories, start=1):
        ids[c["nom"]] = conn.execute(
            "INSERT INTO categories (nom, type, nature, budget_variable, ordre) VALUES (?, ?, ?, ?, ?)",
            (c["nom"], c["type"], c["nature"], int(c["budget_variable"]), ordre)).lastrowid
    for ordre, s in enumerate(d.sous_categories, start=1):
        conn.execute("INSERT INTO sous_categories (categorie_id, nom, ordre) VALUES (?, ?, ?)",
                     (ids[s["categorie"]], s["nom"], ordre))
    for ordre, c in enumerate(d.comptes, start=1):
        conn.execute("INSERT INTO comptes (nom, nature, numero_compte, numero_carte, decouvert, ordre)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (c["nom"], c["nature"], c["numero_compte"], c["numero_carte"], c["decouvert"], ordre))
    for ordre, p in enumerate(d.periodicites, start=1):
        conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs, ordre)"
                     " VALUES (?, ?, ?, ?, ?)",
                     (p["nom"], p["occurrences"], p["premier_mois"], int(p["mois_consecutifs"]), ordre))
    for ordre, (mot, cat, sc) in enumerate(d.regles, start=1):
        conn.execute("INSERT INTO regles (mot_cle, categorie, sous_categorie, ordre) VALUES (?, ?, ?, ?)",
                     (mot, cat, sc, ordre))
    conn.executemany("INSERT INTO correspondances (cat_banque, sc_banque, categorie, sous_categorie) VALUES (?, ?, ?, ?)",
                     d.correspondances)
    conn.executemany("INSERT INTO hypotheses (cle, libelle, valeur, commentaire) VALUES (:cle, :libelle, :valeur,"
                     " :commentaire)", d.hypotheses)
    conn.executemany("INSERT OR IGNORE INTO hypotheses (cle, libelle, valeur, commentaire) VALUES (:cle, :libelle,"
                     " :valeur, :commentaire)", gardees)
    conn.executemany("INSERT INTO imports (date_import, source, debut, fin, lignes, montant, fichier, remarque)"
                     " VALUES (:date_import, :source, :debut, :fin, :lignes, :montant, :fichier, :remarque)", d.imports)
    classeur = Classeur(d.regles, d.correspondances)
    conn.executemany(
        "INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, pointee, recurrente,"
        " commentaire, budget, date_reglement, reference, classee_main, cree_le) VALUES (:date, :type, :categorie,"
        " :sous_categorie, :libelle, :montant, :compte, :pointee, :recurrente, :commentaire, :budget, :date_reglement,"
        " :reference, :classee_main, :cree_le)",
        [{**op, "classee_main": _classee_main(classeur, op), "cree_le": quand} for op in d.operations])
    conn.executemany(
        "INSERT INTO paypal (date, heure, marchand, nature, type_paypal, etat, montant, numero, categorie,"
        " sous_categorie, correspondance_date, ecart_jours) VALUES (:date, :heure, :marchand, :nature, :type_paypal,"
        " :etat, :montant, :numero, :categorie, :sous_categorie, :correspondance_date, :ecart_jours)", d.paypal)
    _ecrire_lot2(conn, d, quand)
    conn.executemany("INSERT INTO budget_blocs (categorie, bloc, modifie_le) VALUES (?, ?, ?)",
                     [(b["categorie"], b["bloc"], quand) for b in d.blocs_budget])
    _ecrire_lot4(conn, d, quand)
    _ecrire_lot5(conn, d, quand)


def _ecrire_lot5(conn: sqlite3.Connection, d: DonneesClasseur, quand: str) -> None:
    """Les réglages des deux compteurs (remis à zéro sans leur feuille), leurs factures reçues, les avis de taxe
    foncière, les années du service déchets et les avis d'impôt. Les hypothèses de la simulation sont déjà écrites
    avec les autres."""
    for compteur in ("eau", "electricite"):
        r = d.compteurs.get(compteur, {"categorie": None, "sous_categorie": None, "derive_prix": 0.0,
                                       "derive_volume": 0.0, "mensualite": None})
        conn.execute("UPDATE compteurs SET categorie = :categorie, sous_categorie = :sous_categorie,"
                     " derive_prix = :derive_prix, derive_volume = :derive_volume, mensualite = :mensualite,"
                     " modifie_par = NULL, modifie_le = :quand WHERE id = :id", {**r, "id": compteur, "quand": quand})
    if d.factures:
        champs = [c for c in d.factures[0] if c != "compteur"]
        conn.executemany(f"INSERT INTO factures (compteur, {', '.join(champs)}, cree_le) VALUES"
                         f" (:compteur, {', '.join(':' + c for c in champs)}, :cree_le)",
                         [{**f, "cree_le": quand} for f in d.factures])
    for table, lignes in (("taxe_fonciere", d.taxe_fonciere), ("dechets", d.dechets),
                          ("impot_revenu", d.impot_revenu)):
        if lignes:
            champs = list(lignes[0])
            conn.executemany(f"INSERT INTO {table} ({', '.join(champs)}, modifie_le) VALUES"
                             f" ({', '.join(':' + c for c in champs)}, :modifie_le)",
                             [{**ligne, "modifie_le": quand} for ligne in lignes])


def _ecrire_lot4(conn: sqlite3.Connection, d: DonneesClasseur, quand: str) -> None:
    """Les livrets et leurs soldes de l'année analysée (rien sans année lisible ni solde saisi)."""
    for ordre, l in enumerate(d.livrets, start=1):
        livret = conn.execute("INSERT INTO livrets (titulaire, categorie, sous_categorie, ordre, cree_le)"
                              " VALUES (?, ?, ?, ?, ?)",
                              (l["titulaire"], l["categorie"], l["sous_categorie"], ordre, quand)).lastrowid
        if l["annee"] is not None and (l["solde_debut"] is not None or l["solde_releve"] is not None):
            conn.execute("INSERT INTO livrets_soldes (livret_id, annee, solde_debut, solde_releve, modifie_le)"
                         " VALUES (?, ?, ?, ?, ?)", (livret, l["annee"], l["solde_debut"], l["solde_releve"], quand))


def _ecrire_lot2(conn: sqlite3.Connection, d: DonneesClasseur, quand: str) -> None:
    """Le récurrent, la prévision et le rapprochement ; le compte rapproché devient le compte suivi."""
    champs = ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire", "projection",
              "prevision", "libelle_bancaire", "premier_mois", "doublon_verifie")
    conn.executemany(f"INSERT INTO charges ({', '.join(champs)}, ordre, cree_le) VALUES"
                     f" ({', '.join(':' + c for c in champs)}, :ordre, :cree_le)",
                     [{**c, "ordre": i, "cree_le": quand} for i, c in enumerate(d.charges, start=1)])
    champs = ("libelle", "categorie", "sous_categorie", "montant", "periodicite", "jour", "commentaire", "projection")
    conn.executemany(f"INSERT INTO revenus ({', '.join(champs)}, ordre, cree_le) VALUES"
                     f" ({', '.join(':' + c for c in champs)}, :ordre, :cree_le)",
                     [{**r, "ordre": i, "cree_le": quand} for i, r in enumerate(d.revenus, start=1)])
    conn.executemany("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie,"
                     " sous_categorie, paye_via, cree_le) VALUES (:marchand, :montant_total, :echeances,"
                     " :premiere_echeance, :categorie, :sous_categorie, :paye_via, :cree_le)",
                     [{**e, "cree_le": quand} for e in d.echelonnes])
    if d.prevision:
        annee = d.prevision["annee"]
        conn.executemany("INSERT INTO prevision_modes (annee, mois, mode) VALUES (?, ?, ?)",
                         [(annee, m, mode) for m, mode in d.prevision["modes"].items()])
        conn.executemany("INSERT INTO prevision_reglages (annee, poste, categorie, valeur) VALUES (?, ?, ?, ?)",
                         [(annee, poste, cat, v) for (poste, cat), v in d.prevision["reglages"].items()])
        conn.executemany("INSERT INTO prevision_saisies (annee, poste, categorie, mois, valeur) VALUES (?, ?, ?, ?, ?)",
                         [(annee, poste, cat, m, v) for (poste, cat, m), v in d.prevision["saisies"].items()])
    conn.execute("DELETE FROM meta WHERE cle = 'compte_rapproche'")
    if d.rapprochement:
        r = d.rapprochement
        conn.execute("INSERT INTO rapprochements (compte, solde_depart, solde_releve, modifie_le) VALUES (?, ?, ?, ?)",
                     (r["compte"], r["solde_depart"], r["solde_releve"], quand))
        conn.execute("INSERT INTO meta (cle, valeur) VALUES ('compte_rapproche', ?)", (r["compte"],))


def remplacer_tout(conn: sqlite3.Connection, personne_id: int | None, donnees: DonneesClasseur,
                   contenu: bytes | None = None) -> dict:
    """Sauvegarde, puis remplace toutes les données du lot 1 par celles du classeur. Rend sauvegarde (chemin),
    comptes par entité, anomalies, hors_liste, copie (le classeur gardé pour la comparaison, ou None)."""
    copie_base = sauvegardes.sauvegarder(conn, "avant-reprise")
    quand = datetime.now().isoformat(timespec="seconds")
    nom = donnees.chemin.name if donnees.chemin else "classeur"
    comptes = _comptes(donnees)
    with transaction(conn):
        _ecrire(conn, donnees, quand)
        conn.execute("INSERT INTO meta (cle, valeur) VALUES ('reprise_le', ?)"
                     " ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur", (quand,))
        actions.noter(conn, personne_id, "reprise du classeur",
                      f"{nom} : {comptes['operations']} opérations, {comptes['imports']} imports, "
                      f"{comptes['paypal']} lignes PayPal ; {len(donnees.anomalies)} anomalie(s) ; "
                      f"sauvegarde {copie_base.name}")
    copie = None
    try:
        if contenu is None and donnees.chemin and donnees.chemin.exists():
            contenu = donnees.chemin.read_bytes()
        if contenu is not None:
            copie = copie_gardee(conn)
            copie.parent.mkdir(parents=True, exist_ok=True)
            copie.write_bytes(contenu)
    except OSError:
        copie = None   # la copie ne sert qu'à la comparaison : la reprise est faite
    return {"sauvegarde": str(copie_base), "comptes": comptes, "anomalies": list(donnees.anomalies),
            "hors_liste": hors_liste(conn), "copie": str(copie) if copie else None}


def hors_liste(conn: sqlite3.Connection) -> list[str]:
    """Les classements du journal absents du référentiel : « Catégorie » si la catégorie manque,
    « Catégorie / Sous-catégorie » si seule la sous-catégorie manque."""
    cats = {r[0] for r in conn.execute("SELECT nom FROM categories")}
    hors = classement._hors_liste(conn)
    trouves = set()
    for cat, sc in conn.execute("SELECT DISTINCT categorie, sous_categorie FROM operations"):
        if non_classee(cat, sc) or not hors(cat, sc):
            continue
        trouves.add(cat if cat not in cats else f"{cat} / {sc}")
    return sorted(trouves)
