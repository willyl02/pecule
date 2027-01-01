"""Import des relevés : un aperçu d'abord (rien n'est écrit), puis l'import lui-même.

L'aperçu joue l'import entier dans une transaction annulée : ce qu'il annonce (couverture, lignes nouvelles et déjà
présentes, à classer) est exactement ce que fera l'import. Ses fichiers sont gardés 30 minutes en mémoire, avec les
choix faits dans l'aperçu : le compte qui reçoit un relevé quand rien ne le dit, le sens de ses montants.

L'import : une sauvegarde d'abord (sans elle, pas d'import), puis dans une seule transaction les relevés bancaires
(compte, puis cartes, chacun par date), puis PayPal ; chaque fichier est dédoublonné contre ce qui est déjà écrit,
fichiers précédents du lot compris. Enfin les règlements de carte sont neutralisés et PayPal rapproché.
(docs/reference/import.md)
"""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import date as Date
from datetime import datetime
from pathlib import PurePath

from .. import actions, banque_journal, classement, credits, referentiels, releves_livrets, sauvegardes, virements
from ..db import transaction
from . import cartes, couverture, paypal
from .dedoublonnage import Deduplicateur, DeduplicateurSouple
from .libelles import Correcteur, Correction
from .releves import LigneBanque, LigneIllisible, Releve, ReleveInconnu, reconnaitre_tous

DUREE_APERCU = 30 * 60  # secondes
_horloge = time.monotonic
_RANG = {"compte": 0, "carte": 1, "livret": 2, "paypal": 3}
EXEMPLES = 3                       # lignes montrées dans l'aperçu d'un fichier d'une autre banque


@dataclass
class _Attente:
    expire: float
    fichiers: list[tuple[str, bytes]]
    bloque: str | None             # pourquoi l'import ne peut pas encore se faire
    choix: dict[str, dict]         # clé du relevé → {destination, inverse}


_APERCUS: dict[str, _Attente] = {}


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
    cle: str = ""                       # « 0.1 » : le deuxième relevé du premier fichier
    destination: str | None = None      # « compte:3 », « livret:2 » ou « nouveau:Nom » ; None : à choisir
    question: str | None = None         # pourquoi le compte reste à choisir
    modifiable: bool = False            # le compte se change dans l'aperçu
    format: str = ""
    lues: int = 0
    exemples: list[dict] = field(default_factory=list)
    solde: int | None = None            # annoncé par la banque
    solde_au: Date | None = None
    ignorees: dict[str, int] = field(default_factory=dict)
    inverse: bool = False
    etiquette: str = ""                 # le nom du compte, tel que le fichier l'écrit
    signe_douteux: bool = False         # plus d'entrées que de sorties : les montants sont peut-être à l'envers


@dataclass
class Apercu:
    id: str
    fichiers: list[ApercuFichier]
    destinations: list[dict] = field(default_factory=list)       # {valeur, nom, genre} : où un relevé peut aller

    def en_dict(self) -> dict:
        return {"id": self.id, "fichiers": [asdict(f) for f in self.fichiers], "destinations": self.destinations}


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


def _remarque(connues: int, par_reference: int, ignorees: dict[str, int]) -> str:
    morceaux = []
    if connues:
        deja = "ligne déjà présente ignorée" if connues == 1 else "lignes déjà présentes ignorées"
        morceaux.append(f"{connues} {deja}, dont {par_reference} par référence")
    morceaux += [f"{_pluriel(n, 'ligne')} {raison}, laissée{'s' if n > 1 else ''} de côté" for raison, n in ignorees.items()]
    return " ; ".join(morceaux)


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
                   classeur: classement.Classeur, f: ApercuFichier, fin_prec: Date | None, souple: bool) -> None:
    dedup = DeduplicateurSouple(conn, compte, releve.lignes) if souple else Deduplicateur(conn, compte, releve.debut, fin_prec)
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


def _souvenir(conn: sqlite3.Connection, releve: Releve) -> sqlite3.Row | None:
    """Le dernier import de ce compte-là (même numéro) ou de ce genre de fichier : son compte, et le sens des montants."""
    return conn.execute(
        "SELECT c.id, c.nom, i.inverse FROM imports i JOIN comptes c ON c.id = i.compte_id"
        " WHERE (? <> '' AND lower(i.source) = lower(?)) OR (? <> '' AND i.empreinte = ?) ORDER BY i.id DESC LIMIT 1",
        (releve.numero, releve.source, releve.empreinte, releve.empreinte)).fetchone()


def _choisie(conn: sqlite3.Connection, personne_id: int | None, releve: Releve, valeur: str) -> tuple[str, int, str]:
    """La destination choisie dans l'aperçu ; un nouveau compte est créé (et défait avec l'aperçu)."""
    genre, _, quoi = valeur.partition(":")
    if genre == "nouveau":
        connu = conn.execute("SELECT id, nom FROM comptes WHERE lower(nom) = lower(?)", (quoi.strip(),)).fetchone()
        if connu is None:
            id = referentiels.enregistrer_compte(conn, personne_id, id=None, nom=quoi, nature="courant",
                                                 numero_compte=releve.numero or None, numero_carte=None, decouvert=0)
            connu = conn.execute("SELECT id, nom FROM comptes WHERE id = ?", (id,)).fetchone()
        return "compte", connu["id"], connu["nom"]
    table = {"compte": "comptes", "livret": "livrets"}.get(genre)
    ligne = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (quoi,)).fetchone() if table else None
    if ligne is None:
        raise ValueError("Ce compte n'existe plus : choisis-en un autre.")
    return genre, ligne["id"], ligne["nom"] if genre == "compte" else releves_livrets.nom(ligne)


def _place(conn: sqlite3.Connection, releve: Releve, souvenir: sqlite3.Row | None) -> tuple[str, int, str] | None:
    """Où va un relevé de compte : (« compte » ou « livret », id, nom) ; None quand il faut le demander."""
    livret = releves_livrets.livret_du_numero(conn, releve.numero)
    if livret:
        return "livret", livret["id"], releves_livrets.nom(livret)
    nom = referentiels.compte_au_numero(conn, releve.numero) or (souvenir["nom"] if souvenir else None)
    if nom is None and releve.format:         # une autre banque : le seul compte courant, s'il n'a jamais rien reçu
        if not conn.execute("SELECT 1 FROM imports WHERE lower(source) LIKE 'compte%' OR compte_id IS NOT NULL").fetchone():
            nom = referentiels.compte_courant(conn)
    elif nom is None and not _numero_jamais_vu(conn, releve):
        nom = referentiels.compte_courant(conn, releve.numero)
    ligne = conn.execute("SELECT id, nom FROM comptes WHERE nom = ?", (nom,)).fetchone() if nom else None
    return ("compte", ligne["id"], ligne["nom"]) if ligne else None


def _destinations(conn: sqlite3.Connection) -> list[dict]:
    return [{"valeur": f"compte:{c['id']}", "nom": c["nom"], "genre": "Comptes"} for c in conn.execute(
                "SELECT id, nom FROM comptes WHERE nature <> 'epargne' ORDER BY ordre, id")] + [
            {"valeur": f"livret:{l['id']}", "nom": releves_livrets.nom(l), "genre": "Épargne"} for l in conn.execute(
                "SELECT id, nom, titulaire FROM livrets ORDER BY ordre, id")]


def _decrire(f: ApercuFichier, releve: Releve) -> None:
    """Ce que l'aperçu montre d'un fichier d'une autre banque, pour qu'un coup d'œil suffise à le vérifier."""
    f.format, f.lues, f.ignorees = releve.format, len(releve.lignes), releve.ignorees
    f.solde, f.solde_au = releve.solde or (None, None)
    f.etiquette = releve.etiquette
    recentes = sorted(releve.lignes, key=lambda l: l.date, reverse=True)[:EXEMPLES]
    f.exemples = [{"date": l.date, "libelle": l.libelle, "montant": l.montant} for l in recentes]
    entrees = sum(l.montant > 0 for l in releve.lignes)
    f.signe_douteux = releve.format in ("CSV", "Excel", "QIF") and 2 * entrees > len(releve.lignes) and f.lues > 1


def _importer(conn: sqlite3.Connection, personne_id: int | None, fichiers: list[tuple[str, bytes]],
              choix: dict[str, dict]) -> _Resultat:
    """Écrit tout le lot dans la transaction ouverte par l'appelant."""
    lus: list[tuple[str, Releve, tuple[str, int, str] | None, bool]] = []
    en_erreur: list[ApercuFichier] = []
    for i, (nom, contenu) in enumerate(fichiers):
        try:
            for j, releve in enumerate(reconnaitre_tous(nom, contenu)):
                cle, place, inverse = f"{i}.{j}", None, False
                if releve.genre == "compte":
                    voulu, souvenir = choix.get(cle, {}), _souvenir(conn, releve)
                    place = (_choisie(conn, personne_id, releve, voulu["destination"]) if voulu.get("destination")
                             else _place(conn, releve, souvenir))
                    inverse = voulu.get("inverse", bool(souvenir and souvenir["inverse"]) if releve.format else False)
                    if inverse:
                        releve.lignes = [replace(l, montant=-l.montant) for l in releve.lignes]
                    if place and place[0] == "livret":
                        releve.genre, releve.source = "livret", f"Livret {releve.numero or place[2]}"
                    elif place and not releve.source:
                        releve.source = place[2] if place[2].lower().startswith("compte ") else f"Compte {place[2]}"
                lus.append((cle, releve, place, inverse))
        except (ReleveInconnu, LigneIllisible) as e:
            en_erreur.append(ApercuFichier(nom=PurePath(nom).name, erreur=str(e)))
    lus.sort(key=lambda x: (_RANG[x[1].genre], x[1].source.lower(), x[1].debut, x[0]))
    classeur = classement.charger_classeur(conn)
    quand = datetime.now().isoformat(timespec="seconds")
    resultats = []
    for cle, releve, place, inverse in lus:
        f = ApercuFichier(nom=releve.nom_fichier, genre=releve.genre, source=releve.source or releve.etiquette or releve.format,
                          debut=releve.debut, fin=releve.fin, cle=cle, lues=len(releve.lignes), inverse=inverse,
                          destination=choix.get(cle, {}).get("destination") or (place and f"{place[0]}:{place[1]}") or None,
                          modifiable=bool(releve.format) or cle in choix)
        resultats.append(f)
        if releve.format:
            _decrire(f, releve)
        if releve.genre == "livret":       # ses mouvements restent sur le livret : rien au journal
            f.compte = place[2]
            r = releves_livrets.ecrire(conn, personne_id, place[1], releve, Date.today())
            f.nouvelles, f.connues, f.montant = r["nouvelles"], r["connues"], sum(l.montant for l in releve.lignes)
            continue
        if releve.genre == "compte":
            if place is None:
                _decrire(f, releve)
                f.modifiable = True
                f.question = (f"Le numéro {releve.numero} n'est pas celui d'un de tes comptes : dis où va ce relevé."
                              if releve.numero else "Ce fichier ne dit pas de quel compte il vient : dis où il va.")
                continue
            compte_id, compte = place[1:]
        elif releve.genre == "carte":
            compte = _compte_carte(conn, personne_id, releve.numero)
            compte_id = conn.execute("SELECT id FROM comptes WHERE nom = ?", (compte,)).fetchone()["id"]
        else:
            compte, compte_id = "PayPal", None
        f.compte = compte
        souple = bool(releve.format) or bool(releve.genre == "compte" and conn.execute(
            "SELECT 1 FROM imports WHERE compte_id = ? AND empreinte IS NOT NULL", (compte_id,)).fetchone())
        fin_prec = couverture.fin_du_compte(conn, compte_id) if souple else couverture.fin_precedente(conn, releve.source)
        f.statut, f.jours = couverture.statut(fin_prec, releve.debut)
        if f.statut == couverture.TROU and not releve.periode_sure:
            f.statut = couverture.ECART
        import_id = conn.execute(
            "INSERT INTO imports (date_import, source, debut, fin, fichier, personne_id, compte_id, empreinte, inverse)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (quand, releve.source, releve.debut.isoformat(), releve.fin.isoformat(), releve.nom_fichier,
             personne_id, compte_id, releve.empreinte or None, int(inverse))).lastrowid
        if releve.genre == "paypal":
            r = paypal.importer(conn, releve, import_id, classeur)
            f.nouvelles, f.connues, f.a_classer, f.montant = r["ajoutees"], r["deja"], r["a_classer"], r["total_achats"]
            remarque = f"{_pluriel(r['achats'], 'achat')}, {r['prelevements']} prélèvement{'s' if r['prelevements'] > 1 else ''} bancaire{'s' if r['prelevements'] > 1 else ''}"
            if r["deja"]:
                remarque += f", {_pluriel(r['deja'], 'ligne')} déjà présente{'s' if r['deja'] > 1 else ''}"
        else:
            _ecrire_banque(conn, personne_id, releve, compte, import_id, classeur, f, fin_prec, souple)
            remarque = _remarque(f.connues, f.connues_par_reference, releve.ignorees)
        conn.execute("UPDATE imports SET lignes = ?, montant = ?, remarque = ? WHERE id = ?",
                     (f.nouvelles, f.montant, remarque, import_id))
    banque_journal.reporter(conn)             # les lignes lues à la banque laissent la place à celles du relevé
    neutralises, ecarts = cartes.neutraliser(conn)
    rapprochement = paypal.rapprocher(conn)
    return _Resultat(resultats + en_erreur, neutralises, ecarts, rapprochement)


def _en_attente(apercu_id: str) -> _Attente:
    entree = _APERCUS.get(apercu_id)
    if entree is None or entree.expire <= _horloge():
        _APERCUS.pop(apercu_id, None)
        raise ValueError("Cet aperçu a expiré ou a déjà servi : dépose à nouveau les relevés.")
    return entree


def _apercevoir(conn: sqlite3.Connection, ident: str, fichiers: list[tuple[str, bytes]], choix: dict[str, dict]) -> Apercu:
    try:
        with transaction(conn):
            raise _Annuler(_importer(conn, None, fichiers, choix))
    except _Annuler as annule:
        lus = annule.resultat.fichiers
    bloque = ("Un des fichiers est en erreur : retire-le (ou corrige le problème), puis dépose à nouveau les relevés."
              if any(f.erreur for f in lus) else
              "Choisis d'abord le compte de chaque relevé." if any(f.question for f in lus) else None)
    _APERCUS[ident] = _Attente(_horloge() + DUREE_APERCU, fichiers, bloque, choix)
    return Apercu(ident, lus, _destinations(conn) if any(f.modifiable for f in lus) else [])


def preparer(conn: sqlite3.Connection, fichiers: list[tuple[str, bytes]]) -> Apercu:
    """L'aperçu du lot : rien n'est écrit."""
    if not fichiers:
        raise ValueError("Choisis au moins un relevé.")
    maintenant = _horloge()
    for cle in [c for c, a in _APERCUS.items() if a.expire <= maintenant]:
        _APERCUS.pop(cle, None)
    return _apercevoir(conn, secrets.token_urlsafe(12), list(fichiers), {})


def choisir(conn: sqlite3.Connection, apercu_id: str, choix: dict[str, dict]) -> Apercu:
    """Le même aperçu, avec le compte (et le sens des montants) choisi pour certains relevés."""
    return _apercevoir(conn, apercu_id, _en_attente(apercu_id).fichiers, choix)


def executer(conn: sqlite3.Connection, personne_id: int | None, apercu_id: str) -> dict:
    """Importe le lot d'un aperçu : sauvegarde, écriture, neutralisation des règlements de carte, PayPal.
    Rend sauvegarde (chemin), fichiers, neutralises, ecarts (règlements du lot qui ne collent pas à leurs achats),
    paypal (bilan du rapprochement), anticipes (les remboursements anticipés surveillés retrouvés dans le lot),
    virements (ceux notés d'avance, retrouvés dans le lot)."""
    entree = _en_attente(apercu_id)
    if entree.bloque:
        raise ValueError(entree.bloque)
    fichiers = entree.fichiers
    copie = sauvegardes.sauvegarder(conn, "avant-import")
    with transaction(conn):
        resultat = _importer(conn, personne_id, fichiers, entree.choix)
        if any(f.erreur or f.question for f in resultat.fichiers):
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
