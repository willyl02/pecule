"""Fabrique de lignes et d'opérations inventées pour les tests d'import."""
from datetime import date

from pecule.imports.releves import LigneBanque, LignePayPal

COURANT = "Compte courant"
CARTE_A = "Carte 1111 (Personne A)"


def banque(jour: date, libelle: str, montant: int, reference: str = "", *, cat: str = "", sc: str = "",
           valeur: date | None = None) -> LigneBanque:
    return LigneBanque(numero_ligne=2, date=jour, libelle=libelle, montant=montant, reference=reference,
                       cat_banque=cat, sc_banque=sc, date_valeur=valeur)


def paypal(jour: date, heure: str, nom: str, type_paypal: str, montant: int, numero: str,
           etat: str = "Terminé") -> LignePayPal:
    return LignePayPal(numero_ligne=2, date=jour, heure=heure, nom=nom, type_paypal=type_paypal, etat=etat,
                       montant=montant, numero=numero)


def operation(conn, jour: str, libelle: str, montant: int, *, compte: str = COURANT, reference: str = "",
              categorie: str = "À classer", sous_categorie: str = "À classer", commentaire: str = "",
              date_reglement: str | None = None, budget: int = 1) -> int:
    """Une opération déjà au journal ; montant signé (négatif : dépense)."""
    return conn.execute(
        "INSERT INTO operations (date, type, libelle, montant, compte, reference, categorie, sous_categorie,"
        " commentaire, date_reglement, budget) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (jour, "Dépense" if montant < 0 else "Revenu", libelle, abs(montant), compte, reference, categorie,
         sous_categorie, commentaire, date_reglement, budget)).lastrowid


def un_import(conn, source: str, debut: str, fin: str) -> int:
    return conn.execute("INSERT INTO imports (date_import, source, debut, fin) VALUES ('2026-04-02T09:00:00', ?, ?, ?)",
                        (source, debut, fin)).lastrowid
