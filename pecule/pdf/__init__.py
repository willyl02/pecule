"""Lire un PDF (spec lot 8) : extraire son texte, reconnaître le document, en tirer les champs d'un formulaire."""
from __future__ import annotations

import sqlite3

from .compteurs import EAU, ECHEANCIER_ELECTRICITE, ELECTRICITE
from .impots import DECHETS, IMPOT, TAXE_FONCIERE
from .texte import Lecteur, PdfIllisible, PdfProtege, PdfSansTexte, extraire

LECTEURS: tuple[Lecteur, ...] = (EAU, ECHEANCIER_ELECTRICITE, ELECTRICITE, TAXE_FONCIERE, IMPOT, DECHETS)


def reconnaitre(texte: str) -> Lecteur | None:
    """Le premier lecteur qui reconnaît le document ; None pour un document inconnu."""
    return next((lecteur for lecteur in LECTEURS if lecteur.reconnait(texte)), None)


INCONNU = "Ce document n'est pas reconnu : saisis-le à la main."


def _existant(conn: sqlite3.Connection, s: dict) -> int | None:
    """La facture du même compteur, même date et même fin, ou l'année déjà saisie (taxe foncière, impôt, déchets)."""
    c = s["champs"]
    if s["page"] in ("eau", "electricite"):
        ligne = conn.execute("SELECT id FROM factures WHERE compteur = ? AND date_facture = ? AND fin = ?",
                             (s["page"], c.get("date_facture"), c.get("fin"))).fetchone()
        return ligne[0] if ligne else None
    table = {"taxe_fonciere": "taxe_fonciere", "impot": "impot_revenu", "locale": "dechets"}.get(s["onglet"])
    if table is None or c.get("annee") is None:
        return None
    return c["annee"] if conn.execute(f"SELECT 1 FROM {table} WHERE annee = ?", (c["annee"],)).fetchone() else None


def lire_document(contenu: bytes, conn: sqlite3.Connection, nom: str) -> dict:
    """Lit un PDF en mémoire, sans rien écrire : ce qu'il est, les saisies à vérifier, et si elles existent déjà."""
    document = {"fichier": nom, "statut": "pret", "type": None, "titre": nom, "message": "", "saisies": [],
                "controles": []}
    try:
        texte = extraire(contenu)
    except (PdfSansTexte, PdfProtege, PdfIllisible) as erreur:
        statut = {PdfSansTexte: "sans_texte", PdfProtege: "protege", PdfIllisible: "illisible"}[type(erreur)]
        return {**document, "statut": statut, "message": str(erreur)}
    lecteur = reconnaitre(texte)
    if lecteur is None:
        return {**document, "statut": "inconnu", "message": INCONNU}
    try:
        lecture = lecteur.lire(texte)
    except Exception:  # noqa: BLE001 — une mise en page inattendue ne doit pas empêcher de lire les autres fichiers
        return {**document, "statut": "illisible", "type": lecteur.type,
                "message": "Ce document a été reconnu, mais sa mise en page n'a pas pu être lue : saisis-le à la main."}
    saisies = [{**s, "existant": _existant(conn, s)} for s in lecture["saisies"]]
    document |= {"type": lecteur.type, "titre": lecteur.titre(texte), "saisies": saisies,
                 "controles": lecture["controles"]}
    if not saisies:
        return {**document, "statut": "rien", "message": lecture["rien"] or "Document reconnu, mais rien à enregistrer."}
    if all(s["existant"] is not None for s in saisies):
        document["message"] = "Déjà enregistré : le formulaire s'ouvre en modification."
    elif any(s["onglet"] == "echeancier" for s in saisies):
        document["message"] = "Vérifie les prélèvements et la charge fixe à mettre à jour."
    elif any(s["manquants"] for s in saisies):
        document["message"] = "Vérifie les champs trouvés et complète ceux qui manquent."
    else:
        document["message"] = "Vérifie les champs trouvés avant d'enregistrer."
    return document
