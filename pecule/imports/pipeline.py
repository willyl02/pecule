"""Import des relevés : un aperçu d'abord (rien n'est écrit), puis l'import lui-même.

L'aperçu joue l'import entier dans une transaction annulée : ce qu'il annonce (couverture, lignes nouvelles et déjà
présentes, à classer) est exactement ce que fera l'import. Ses fichiers sont gardés 30 minutes en mémoire.

L'import : une sauvegarde d'abord (sans elle, pas d'import), puis dans une seule transaction les relevés bancaires
(compte, puis cartes, chacun par date), puis PayPal ; chaque fichier est dédoublonné contre ce qui est déjà écrit,
fichiers précédents du lot compris. Enfin les règlements de carte sont neutralisés et PayPal rapproché.
(docs/reference/import.md)
"""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import asdict, dataclass, replace
from datetime import date as Date
from datetime import datetime
from pathlib import PurePath

from .. import actions, classement, credits, referentiels, releves_livrets, sauvegardes, virements
from ..db import transaction
from . import cartes, couverture, paypal
from .dedoublonnage import Deduplicateur
from .libelles import Correcteur, Correction
from .releves import LigneBanque, LigneIllisible, Releve, ReleveInconnu, reconnaitre

DUREE_APERCU = 30 * 60  # secondes
_horloge = time.monotonic
_APERCUS: dict[str, tuple[float, list[tuple[str, bytes]], bool]] = {}  # id → (expire, fichiers, en erreur)
_RANG = {"compte": 0, "carte": 1, "livret": 2, "paypal": 3}


@dataclass
class ApercuFichier:
    nom: str
    genre: str | None = None
    source: str | None = None
    compte: str | None = None
    debut: Date | None = None
    fin: Date | None = None
    statut: str | None = None
    jours: int = 0
    nouvelles: int = 0
    connues: int = 0
    connues_par_reference: int = 0
    corrigees: int = 0        # lignes déjà présentes dont le libellé, faux dans l'export, est corrigé
    a_classer: int = 0
    montant: int = 0          # centimes : somme des montants des lignes nouvelles (achats seulement pour PayPal)
    erreur: str | None = None


@dataclass
class Apercu:
    id: str
    fichiers: list[ApercuFichier]

    def en_dict(self) -> dict:
        return {"id": self.id, "fichiers": [asdict(f) for f in self.fichiers]}


@dataclass
class _Resultat:
    fichiers: list[ApercuFichier]
    neutralises: int
    ecarts: list[cartes.EcartReglement]
    paypal: dict


class _Annuler(Exception):
    def __init__(self, resultat: _Resultat):
        self.resultat = resultat


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _remarque(connues: int, par_reference: int) -> str:
    if not connues:
        return ""
    deja = "ligne déjà présente ignorée" if connues == 1 else "lignes déjà présentes ignorées"
    return f"{connues} {deja}, dont {par_reference} par référence"


def _compte_carte(conn: sqlite3.Connection, personne_id: int | None, numero: str) -> str:
    """Le compte de la carte ; une carte inconnue reçoit son compte « Carte NNNN »."""
    connu = referentiels.compte_pour_carte(conn, numero)
    if connu:
        return connu
    nom = f"Carte {numero}"
    if not conn.execute("SELECT 1 FROM comptes WHERE lower(nom) = lower(?)", (nom,)).fetchone():
        referentiels.enregistrer_compte(conn, personne_id, id=None, nom=nom, nature="carte", numero_compte=None,
                                        numero_carte=numero, decouvert=0)
    return nom


def _corriger_connue(conn: sqlite3.Connection, compte: str, ligne: LigneBanque, juste: Correction,
                     classement_: tuple[str, str]) -> bool:
    """Une ligne importée avec le libellé faux de la banque le perd ; son classement suit, sauf s'il a été fait à la main."""
    ou = (compte, ligne.reference.strip(), ligne.date.isoformat(), ligne.libelle.strip())
    filtre = "compte = ? AND reference = ? AND date = ? AND libelle = ? AND reference <> ''"
    conn.execute(f"UPDATE operations SET categorie = ?, sous_categorie = ? WHERE {filtre}"
                 " AND classee_main = 0 AND partage IS NULL", (*classement_, *ou))
    return conn.execute(f"UPDATE operations SET libelle = ? WHERE {filtre}", (juste.libelle, *ou)).rowcount > 0


def _ecrire_banque(conn: sqlite3.Connection, personne_id: int | None, releve: Releve, compte: str, import_id: int,
                   classeur: classement.Classeur, f: ApercuFichier, fin_prec: Date | None) -> None:
    dedup = Deduplicateur(conn, compte, releve.debut, fin_prec)
    carte = releve.genre == "carte"
    correcteur = None if carte else Correcteur(conn)
    for ligne in releve.lignes:
        juste = correcteur.corriger(ligne) if correcteur else None
        classe = classeur.par_regle(juste.libelle) or (juste.categorie, juste.sous_categorie) if juste else None
        trouvee = dedup.connue(ligne) or (juste and dedup.connue(replace(ligne, libelle=juste.libelle)))
        if trouvee:
            if juste and trouvee == "reference":
                f.corrigees += _corriger_connue(conn, compte, ligne, juste, classe)
            f.connues += 1
            f.connues_par_reference += trouvee == "reference"
            continue
        libelle = juste.libelle if juste else ligne.libelle.strip()
        categorie, sous_categorie = classe or classeur.classer(libelle, ligne.cat_banque, ligne.sc_banque)
        if carte:
            commentaire = f"Achat carte {releve.numero} - {ligne.cat_banque} / {ligne.sc_banque}"
            reglement = ligne.date_valeur.isoformat() if ligne.date_valeur else None
        else:
            commentaire = ""
            reglement = ligne.date.isoformat() if "DEBIT DIFFERE" in libelle.upper() else None
        conn.execute(
            "INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, pointee, recurrente,"
            " commentaire, budget, date_reglement, reference, import_id, cree_par)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 1, ?, ?, ?, ?)",
            (ligne.date.isoformat(), "Dépense" if ligne.montant < 0 else "Revenu", categorie, sous_categorie, libelle,
             abs(ligne.montant), compte, commentaire, reglement, ligne.reference.strip(), import_id, personne_id))
        dedup.ajouter(ligne)
        f.nouvelles += 1
        f.montant += abs(ligne.montant)
        f.a_classer += classement.non_classee(categorie, sous_categorie)


def _numero_jamais_vu(conn: sqlite3.Connection, releve: Releve) -> bool:
    """Un relevé dont le numéro n'est déclaré nulle part, alors que d'autres relevés de compte sont déjà venus sous un
    autre numéro : sans doute un livret, pas le compte courant."""
    voulu = releve.numero.lstrip("0")
    if any("".join(r[0].split()).lstrip("0") == voulu for r in conn.execute(
            "SELECT numero_compte FROM comptes WHERE numero_compte IS NOT NULL")):
        return False
    vus = {n.lstrip("0") for r in conn.execute("SELECT DISTINCT source FROM imports WHERE lower(source) LIKE 'compte %'")
           if (n := r[0].split()[-1]).isdigit()}
    return bool(vus) and not any(v.endswith(voulu) or voulu.endswith(v) for v in vus)


def _importer(conn: sqlite3.Connection, personne_id: int | None, fichiers: list[tuple[str, bytes]]) -> _Resultat:
    """Écrit tout le lot dans la transaction ouverte par l'appelant."""
    lus: list[tuple[int, Releve]] = []
    en_erreur: list[ApercuFichier] = []
    for i, (nom, contenu) in enumerate(fichiers):
        try:
            releve = reconnaitre(nom, contenu)
            if releve.genre == "compte" and releves_livrets.livret_du_numero(conn, releve.numero):
                releve.genre, releve.source = "livret", f"Livret {releve.numero}"
            lus.append((i, releve))
        except (ReleveInconnu, LigneIllisible) as e:
            en_erreur.append(ApercuFichier(nom=PurePath(nom).name, erreur=str(e)))
    lus.sort(key=lambda x: (_RANG[x[1].genre], x[1].source.lower(), x[1].debut, x[0]))
    classeur = classement.charger_classeur(conn)
    quand = datetime.now().isoformat(timespec="seconds")
    resultats = []
    for _, releve in lus:
        f = ApercuFichier(nom=releve.nom_fichier, genre=releve.genre, source=releve.source, debut=releve.debut,
                          fin=releve.fin)
        resultats.append(f)
        if releve.genre == "livret":       # ses mouvements restent sur le livret : rien au journal
            livret = releves_livrets.livret_du_numero(conn, releve.numero)
            f.compte = releves_livrets.nom(livret)
            r = releves_livrets.ecrire(conn, personne_id, livret["id"], releve, Date.today())
            f.nouvelles, f.connues, f.montant = r["nouvelles"], r["connues"], sum(l.montant for l in releve.lignes)
            continue
        if releve.genre == "compte":
            if _numero_jamais_vu(conn, releve):
                f.erreur = (f"Le numéro {releve.numero} n'est pas celui de ton compte habituel. Si c'est un livret, importe ce "
                            "relevé depuis Épargne ; si c'est un autre compte, déclare-le avec son numéro dans Réglages → "
                            "Comptes.")
                continue
            compte = referentiels.compte_courant(conn, releve.numero)
            if compte is None:
                f.erreur = (f"Aucun compte courant ne correspond au numéro {releve.numero} : déclare-le, avec son "
                            "numéro, dans Réglages → Comptes.")
                continue
        elif releve.genre == "carte":
            compte = _compte_carte(conn, personne_id, releve.numero)
        else:
            compte = "PayPal"
        f.compte = compte
        fin_prec = couverture.fin_precedente(conn, releve.source)
        f.statut, f.jours = couverture.statut(fin_prec, releve.debut)
        import_id = conn.execute(
            "INSERT INTO imports (date_import, source, debut, fin, fichier, personne_id) VALUES (?, ?, ?, ?, ?, ?)",
            (quand, releve.source, releve.debut.isoformat(), releve.fin.isoformat(), releve.nom_fichier,
             personne_id)).lastrowid
        if releve.genre == "paypal":
            r = paypal.importer(conn, releve, import_id, classeur)
            f.nouvelles, f.connues, f.a_classer, f.montant = r["ajoutees"], r["deja"], r["a_classer"], r["total_achats"]
            remarque = f"{_pluriel(r['achats'], 'achat')}, {r['prelevements']} prélèvement{'s' if r['prelevements'] > 1 else ''} bancaire{'s' if r['prelevements'] > 1 else ''}"
            if r["deja"]:
                remarque += f", {_pluriel(r['deja'], 'ligne')} déjà présente{'s' if r['deja'] > 1 else ''}"
        else:
            _ecrire_banque(conn, personne_id, releve, compte, import_id, classeur, f, fin_prec)
            remarque = _remarque(f.connues, f.connues_par_reference)
        conn.execute("UPDATE imports SET lignes = ?, montant = ?, remarque = ? WHERE id = ?",
                     (f.nouvelles, f.montant, remarque, import_id))
    neutralises, ecarts = cartes.neutraliser(conn)
    rapprochement = paypal.rapprocher(conn)
    return _Resultat(resultats + en_erreur, neutralises, ecarts, rapprochement)


def _purger() -> None:
    maintenant = _horloge()
    for cle in [c for c, (expire, _, _) in _APERCUS.items() if expire <= maintenant]:
        _APERCUS.pop(cle, None)


def preparer(conn: sqlite3.Connection, fichiers: list[tuple[str, bytes]]) -> Apercu:
    """L'aperçu du lot : rien n'est écrit."""
    if not fichiers:
        raise ValueError("Choisis au moins un relevé.")
    _purger()
    try:
        with transaction(conn):
            raise _Annuler(_importer(conn, None, fichiers))
    except _Annuler as annule:
        resultat = annule.resultat
    ident = secrets.token_urlsafe(12)
    _APERCUS[ident] = (_horloge() + DUREE_APERCU, list(fichiers), any(f.erreur for f in resultat.fichiers))
    return Apercu(ident, resultat.fichiers)


def executer(conn: sqlite3.Connection, personne_id: int | None, apercu_id: str) -> dict:
    """Importe le lot d'un aperçu : sauvegarde, écriture, neutralisation des règlements de carte, PayPal.
    Rend sauvegarde (chemin), fichiers, neutralises, ecarts (règlements du lot qui ne collent pas à leurs achats),
    paypal (bilan du rapprochement), anticipes (les remboursements anticipés surveillés retrouvés dans le lot),
    virements (ceux notés d'avance, retrouvés dans le lot)."""
    entree = _APERCUS.get(apercu_id)
    if entree is None or entree[0] <= _horloge():
        _APERCUS.pop(apercu_id, None)
        raise ValueError("Cet aperçu a expiré ou a déjà servi : dépose à nouveau les relevés.")
    _, fichiers, en_erreur = entree
    if en_erreur:
        raise ValueError("Un des fichiers est en erreur : retire-le (ou corrige le problème), puis dépose à nouveau "
                         "les relevés.")
    copie = sauvegardes.sauvegarder(conn, "avant-import")
    with transaction(conn):
        resultat = _importer(conn, personne_id, fichiers)
        if any(f.erreur for f in resultat.fichiers):
            raise ValueError("Un des fichiers est en erreur : dépose à nouveau les relevés pour voir lequel.")
        ajoutees = sum(f.nouvelles for f in resultat.fichiers)
        actions.noter(conn, personne_id, "import",
                      f"{_pluriel(len(resultat.fichiers), 'fichier')}, {_pluriel(ajoutees, 'ligne')} "
                      f"ajoutée{'s' if ajoutees > 1 else ''} ; sauvegarde {copie.name}")
    _APERCUS.pop(apercu_id, None)
    anticipes = credits.rapprocher_anticipes(conn)        # les remboursements anticipés surveillés, enfin au journal
    retrouves = virements.rapprocher(conn)                # les virements notés d'avance, enfin sur un relevé
    banque = [f for f in resultat.fichiers if f.genre in ("compte", "carte")]
    ecarts = []
    if banque:
        debut, fin = min(f.debut for f in banque), max(f.fin for f in banque)
        ecarts = [asdict(e) for e in resultat.ecarts if debut <= e.date <= fin]
    return {"sauvegarde": str(copie), "fichiers": [asdict(f) for f in resultat.fichiers],
            "neutralises": resultat.neutralises, "ecarts": ecarts, "paypal": resultat.paypal, "anticipes": anticipes,
            "virements": retrouves}
