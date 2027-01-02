"""Lire les relevés des autres banques : OFX, QIF, CAMT.053, et tout CSV ou classeur dont on comprend les colonnes.

Rien ici n'est propre à une banque. Un tableau se reconnaît à ses en-têtes (une date, un libellé, un montant ou un
débit et un crédit), où qu'ils soient dans le fichier, ou à son contenu quand il n'en a pas. Un fichier peut porter
plusieurs comptes : il donne alors plusieurs relevés. (docs/reference/formats.md § 5)
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree

from ..argent import en_centimes
from . import lecture
from .releves import LigneBanque, LigneIllisible, Releve, ReleveInconnu

LIGNES_MAX = 50_000
_EN_ATTENTE = frozenset({"pending", "reverted", "declined", "failed", "cancelled", "canceled", "authorized", "authorised",
                         "en attente", "en cours", "a venir", "refuse", "refusee", "annule", "annulee", "rejete",
                         "rejetee", "echoue", "echouee", "autorise", "autorisee"})
_EUROS = frozenset({"", "eur", "euro", "euros"})
_DEBIT, _CREDIT = frozenset({"d", "debit", "dbit", "debiteur", "db"}), frozenset({"c", "credit", "crdt", "crediteur", "cr"})
# un libellé fait de ces seuls mots ne dit pas chez qui : on y joint le détail
_PASSE_PARTOUT = frozenset(("achat carte cb cheque chq credit dab de debit du echeance emis en europeen facture faveur frais inst "
                            "instantane operation paiement par payment permanent prelevement prlv recu retrait sepa transfer "
                            "vir virement votre x").split())
ATTENTE, MONNAIE, SANS_MONTANT = "en attente ou annulées", "dans une autre monnaie", "sans montant"


# ================================================================== textes, dates, montants
def _plier(texte: str) -> str:
    """Sans accents, casse, ponctuation ni parenthèses : « Débit (EUR) » donne « debit »."""
    sans = unicodedata.normalize("NFKD", re.sub(r"\([^)]*\)", " ", texte)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", sans))


def _propre(texte: str) -> str:
    return " ".join(texte.split())


def _libelle(court: str, complet: str) -> tuple[str, str]:
    """(libellé, libellé complet). Le détail remplace un libellé qu'il prolonge, et complète un libellé passe-partout."""
    court, complet = _propre(court), _propre(complet)
    if not court:
        return complet or "Sans libellé", ""
    if complet and complet.upper().startswith(court.upper()):
        return complet, complet
    mots = [m for m in _plier(court).split() if not m.isdigit()]
    if complet and all(m in _PASSE_PARTOUT for m in mots):
        return f"{court} {complet}", complet
    return court, complet


def _compacte(s: str) -> Date | None:
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(?!\d{1,5}$)", s.strip())
    try:
        return Date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def _mois_d_abord(s: str) -> Date | None:
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b", s.strip())
    try:
        return Date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[1]), int(m[2])) if m else None
    except ValueError:
        return None


def _lecteur_de_dates(valeurs: list[str]) -> Callable[[str], Date | None]:
    """L'écriture qui lit le plus de dates de la colonne ; à égalité le jour d'abord, comme en France."""
    connues = {v for v in valeurs if v.strip()}
    return max((lecture.date, _compacte, _mois_d_abord), key=lambda lire: sum(lire(v) is not None for v in connues))


def _separateur_decimal(valeurs: list[str]) -> str:
    """Le signe suivi d'un ou deux chiffres en fin de montant, le plus souvent ; la virgule si rien ne le dit."""
    vus = Counter(m[1] for v in valeurs if (m := re.search(r"([.,])\d{1,2}\D*$", v)))
    return max(",.", key=lambda c: vus[c])


_RESTE = re.compile(r"[\s'’\"€$£]|[A-Za-z]")


def _centimes(valeur: str, decimale: str) -> int | None:
    """Centimes signés ; None si vide. ValueError si ce n'est pas un montant."""
    t = _RESTE.sub("", valeur).replace("−", "-").replace("–", "-")
    if not t or t in "-+":
        return None
    negatif = "-" in t or (t.startswith("(") and t.endswith(")"))
    t = re.sub(r"[-+()]", "", t)
    entiers, _, fraction = t.partition(decimale)
    entiers = entiers.replace(",", "").replace(".", "")
    if not (entiers + fraction).isdigit():
        raise ValueError(f"« {valeur.strip()} » n'est pas un montant")
    c = en_centimes(Decimal(f"{entiers or 0}.{fraction or 0}"))
    return -c if negatif else c


def _en_euros(cellule: str) -> bool:
    return _plier(cellule) in _EUROS


def _est_numero(texte: str) -> str:
    """Le numéro de compte que porte ce texte, sans espaces ; vide si ce n'en est pas un (une date, un horodatage…)."""
    t = re.sub(r"[\s=\"'.-]", "", texte).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}|\d{9,23}|\d{5,}[A-Z]\d{2,}", t):
        return ""
    if re.match(r"(19|20)\d\d(0[1-9]|1[0-2])([0-2]\d|3[01])", t) and len(t) in (12, 14) or re.fullmatch(r"1[6-9]\d{8}(\d{3})?", t):
        return ""
    return t


def _empreinte(genre: str, *details: str) -> str:
    """De quoi retrouver, la fois d'après, le compte choisi pour un fichier qui ne dit pas le sien."""
    return f"{genre}:{hashlib.sha256('|'.join(details).encode()).hexdigest()[:16]}"


def _releve(nom: str, format_: str, lignes: list[LigneBanque], *, numero: str = "", etiquette: str = "", empreinte: str = "",
            periode: tuple[Date, Date] | None = None, solde: tuple[int, Date] | None = None,
            ignorees: Counter | None = None) -> Releve:
    dates = [l.date for l in lignes]
    if not dates and periode is None:
        raise ReleveInconnu(f"« {nom} » ({format_}) ne contient aucune opération lisible.")
    debut, fin = min(dates, default=periode and periode[0]), max(dates, default=periode and periode[1])
    sure = bool(periode and periode[0] <= debut and fin <= periode[1])
    if sure:
        debut, fin = periode[0], max(fin, min(periode[1], Date.today()))
    return Releve(nom, "compte", f"Compte {numero}" if numero else "", numero, debut, fin, lignes, format=format_,
                  periode_sure=sure, solde=solde, ignorees=dict(ignorees or {}), etiquette=_propre(etiquette),
                  empreinte=empreinte or _empreinte(format_, numero, _plier(etiquette)))


# ============================================================================== tableaux (CSV, classeur)
_ROLES: list[tuple[str, tuple[str, ...]]] = [
    ("date", (r"date( de)? comptabilisation|date comptable|date d ecriture|booking date|posting date|completed date|date de fin"
              r"|date( de)? traitement|buchungstag",
              r"date( d| de l)? ?operation|date ?op|date( de)? transaction|transaction date|date d achat|date",
              r"(?!.*(valeur|value|debut|start)).*\bdate\b.*", r".*\bdate\b.*")),
    ("valeur", (r"date( de)? ?val(eur)?|value date|valeur",)),
    ("montant", (r"montant( de l| d)?( operation| transaction| net| signe)?( en)?( euros?| eur)?|(transaction |net )?amount( eur)?"
                 r"|somme|mouvement|betrag|importe|importo|bedrag",)),
    ("debit", (r"(montant )?(au )?debits?( en)?( euros?| eur)?|(paid|money) out|withdrawals?|sorties?|depenses?",)),
    ("credit", (r"(montant )?(au )?credits?( en)?( euros?| eur)?|(paid|money) in|deposits?|entrees?|recettes?",)),
    ("solde", (r"solde( .*)?|(account |running )?balance|accountbalance|saldo",)),
    ("devise", (r"devise( .*)?|(account )?currency|monnaie|ccy",)),
    ("etat", (r"state|etat|statut( .*)?|status",)),
    ("frais", (r"fees?|frais|commissions?",)),
    ("reference", (r"reference( bancaire| operation| de l operation)?|ref|(numero|n|no)( de l| de| d)? ?(operation|transaction)"
                   r"|(transaction )?id|identifiant( .*)?",)),
    ("compte", (r"(numero|n|no)( de| du)? compte|account ?num(ber)?|iban( du compte)?|compte|account",)),
    ("nom_compte", (r"account ?(label|name)|(libelle|nom|intitule)( de| du)? compte",)),
    ("categorie", (r"category ?parent|categorie parente?|categorie( operation)?|rubrique", r"category")),
    ("sous_categorie", (r"sous ?categorie( operation)?|sub ?category|category",)),
    ("libelle", (r"libelle (simplifie|court)",
                 r"libell\w*( de l| d)?( operation)?|label|(transaction )?description|intitule|designation|partner name|payee"
                 r"|beneficiaire|(counterparty|merchant) name|(nom du )?tiers|name|nom|merchant|marchand|contrepartie",
                 r"operations?|nature( .*)?|details?|transaction|motif|objet|communication")),
    ("complet", (r"detail( de l ecriture| de l operation)?|libelle( de l| d)? ?operation|libelle complet"
                 r"|informations? complementaires?|payment reference|motif|memo|details|communication|description",)),
]
_ROLES_LUS = [(role, [re.compile(m) for m in motifs]) for role, motifs in _ROLES]
_COMPTE_ECRIT = re.compile(r"(numero|n|no)( de| du)? compte.*|compte( n| no| numero)?|iban.*|account number")


@dataclass
class _Tableau:
    roles: dict[str, int]
    entete: list[str]
    avant: list[list[str]]                    # les lignes au-dessus des en-têtes : souvent le numéro du compte
    lignes: list[tuple[int, list[str]]]       # (numéro dans le fichier, cellules)

    def cellule(self, ligne: list[str], role: str) -> str:
        i = self.roles.get(role)
        return ligne[i] if i is not None and i < len(ligne) else ""

    def colonne(self, *roles: str) -> list[str]:
        return [c for _, l in self.lignes for role in roles if (c := self.cellule(l, role))]


def _roles(cellules: list[str]) -> dict[str, int] | None:
    """Le rôle de chaque colonne d'après les en-têtes ; None si ce ne sont pas ceux d'un relevé."""
    noms = [_plier(c) for c in cellules]
    if sum(bool(n) for n in noms) < 3 or any(lecture.date(c) for c in cellules):
        return None
    roles: dict[str, int] = {}
    for role, motifs in _ROLES_LUS:
        i = next((i for m in motifs for i, n in enumerate(noms) if n and i not in roles.values() and m.fullmatch(n)), None)
        if i is not None:
            roles[role] = i
    return roles if "date" in roles and roles.keys() & {"montant", "debit", "credit"} else None


def _est_montant(cellule: str) -> bool:
    return bool(re.fullmatch(r"[-+−(]?[\d\s.,']*\d[.,]\d{2}\)?-?\s?(€|EUR)?", cellule))


def _sans_entete(lignes: list[tuple[int, list[str]]]) -> _Tableau | None:
    """Un export sans en-têtes : la date, les montants et le libellé se reconnaissent à leur contenu."""
    par_colonne = Counter(i for _, l in lignes for i, c in enumerate(l) if lecture.date(c))
    if not par_colonne:
        return None
    jour = min(par_colonne, key=lambda i: (-par_colonne[i], i))
    datees = [(n, l) for n, l in lignes if jour < len(l) and lecture.date(l[jour])]
    largeur = Counter(len(l) for _, l in datees).most_common(1)[0][0]
    datees = [(n, l) for n, l in datees if len(l) == largeur]
    colonnes = [[l[i] for _, l in datees] for i in range(largeur)]
    dates = [i for i, c in enumerate(colonnes) if all(lecture.date(v) for v in c)]
    nombres = [i for i, c in enumerate(colonnes) if any(c) and all(not v or _est_montant(v) for v in c)]
    textes = [i for i, c in enumerate(colonnes) if i not in dates + nombres and any(re.search(r"[A-Za-z]{3}", v) for v in c)]
    if not (dates and nombres and textes):
        return None
    roles = {"date": dates[0], "libelle": max(textes, key=lambda i: sum(map(len, colonnes[i])))}
    if len(dates) > 1:
        roles["valeur"] = dates[1]
    pleines = [i for i in nombres if all(colonnes[i])]
    if pleines:
        roles["montant"] = next((i for i in pleines if any(re.match(r"[-−(]", v) for v in colonnes[i])), pleines[0])
    elif len(nombres) >= 2 and all(bool(a) != bool(b) for a, b in zip(colonnes[nombres[0]], colonnes[nombres[1]], strict=True)):
        roles["debit"], roles["credit"] = nombres[:2]
    else:
        return None
    return _Tableau(roles, [], [l for n, l in lignes if n < datees[0][0]], datees)


def _tableaux(lignes: list[tuple[int, list[str]]]) -> list[_Tableau]:
    entetes = [(i, r) for i, (_, l) in enumerate(lignes) if (r := _roles(l))]
    trouves = []
    for k, (i, roles) in enumerate(entetes):
        depuis = entetes[k - 1][0] + 1 if k else 0
        jusque = entetes[k + 1][0] if k + 1 < len(entetes) else len(lignes)
        au_dessus = []
        for _, l in reversed(lignes[depuis:i]):
            if any(lecture.date(c) for c in l[:1]):
                break                          # une opération du tableau précédent
            au_dessus.insert(0, l)
        if "libelle" not in roles:             # aucun en-tête connu : la colonne la plus bavarde
            libres = [c for c in range(len(lignes[i][1])) if c not in roles.values()]
            if not libres:
                continue
            roles["libelle"] = max(libres, key=lambda c: sum(len(l[c]) for _, l in lignes[i + 1:jusque] if c < len(l)))
        trouves.append(_Tableau(roles, lignes[i][1], au_dessus, lignes[i + 1:jusque]))
    if trouves:
        return trouves
    seul = _sans_entete(lignes)
    return [seul] if seul else []


def _numero_au_dessus(avant: list[list[str]]) -> str:
    for ligne in avant:
        for i, cellule in enumerate(ligne):
            if _COMPTE_ECRIT.fullmatch(_plier(cellule)):
                suite = next((re.sub(r"[\s=\"]", "", c) for c in ligne[i + 1:] if c), "")
                if sum(c.isdigit() for c in suite) >= 5:
                    return suite.upper()
    for ligne in avant:
        for cellule in ligne:
            if n := _est_numero(cellule):
                return n
            if (m := re.search(r"(?:n\s?[°ºo]|compte)\s*:?\s*(\d[\d ]{7,}\d)", cellule, re.I)) and (n := _est_numero(m[1])):
                return n
    return ""


def _sens(t: _Tableau) -> int | None:
    """La colonne qui dit « débit » ou « crédit » à côté d'un montant sans signe."""
    for i in range(max((len(l) for _, l in t.lignes), default=0)):
        valeurs = {_plier(l[i]) for _, l in t.lignes if i < len(l) and l[i]}
        if valeurs and valeurs & _DEBIT and valeurs <= _DEBIT | _CREDIT:
            return i
    return None


def _lire_tableau(nom: str, format_: str, t: _Tableau, numero_du_nom: str) -> list[Releve]:
    lire_date = _lecteur_de_dates(t.colonne("date"))
    decimale = _separateur_decimal(t.colonne("montant", "debit", "credit", "solde", "frais"))
    sens = _sens(t) if "montant" in t.roles and not any(re.search(r"[-−(]", v) for v in t.colonne("montant")) else None
    groupes: dict[tuple[str, str], list[tuple[LigneBanque, int | None]]] = {}
    ignorees: Counter = Counter()
    illisibles = ""
    for numero_ligne, l in t.lignes:
        def nombre(role: str, n: int = numero_ligne, ligne: list[str] = l) -> int | None:
            cellule = t.cellule(ligne, role)
            try:
                return _centimes(cellule, decimale)
            except ValueError:
                raise LigneIllisible(nom, n, f"le montant « {cellule} » est illisible.") from None

        brut = t.cellule(l, "date")
        jour = lire_date(brut)
        en_attente = _plier(t.cellule(l, "etat")) in _EN_ATTENTE
        if jour is None and not en_attente:
            if brut and any(c.isdigit() for c in brut) and (t.cellule(l, "montant") or t.cellule(l, "debit") or t.cellule(l, "credit")):
                illisibles = illisibles or brut
            continue
        if en_attente:
            ignorees[ATTENTE] += 1
            continue
        if not _en_euros(t.cellule(l, "devise")):
            ignorees[MONNAIE] += 1
            continue
        if "montant" in t.roles:
            montant = nombre("montant")
            if montant and sens is not None and sens < len(l) and _plier(l[sens]) in _DEBIT:
                montant = -montant
        else:
            debit, credit = nombre("debit"), nombre("credit")
            montant = None if debit is None and credit is None else abs(credit or 0) - abs(debit or 0)
        if montant is None:
            ignorees[SANS_MONTANT] += 1
            continue
        montant -= abs(nombre("frais") or 0)
        if not montant:
            continue
        libelle, complet = _libelle(t.cellule(l, "libelle"), t.cellule(l, "complet"))
        ligne = LigneBanque(numero_ligne, jour, libelle, montant, _propre(t.cellule(l, "reference")),
                            _propre(t.cellule(l, "categorie")), _propre(t.cellule(l, "sous_categorie")),
                            lire_date(t.cellule(l, "valeur")), complet)
        compte = re.sub(r"[\s=\"]", "", t.cellule(l, "compte")).upper()
        groupes.setdefault((compte, t.cellule(l, "nom_compte")), []).append((ligne, nombre("solde")))
    if not groupes:
        if illisibles:
            raise ReleveInconnu(f"« {nom} » : Rubaro ne sait pas lire ses dates (« {illisibles} »).")
        if ignorees[MONNAIE]:
            raise ReleveInconnu(f"« {nom} » n'est pas en euros : Rubaro ne compte qu'en euros.")
        return []
    ecrit = _numero_au_dessus(t.avant) or numero_du_nom
    sortie = []
    for i, ((compte, etiquette), lues) in enumerate(groupes.items()):
        numero = compte if sum(c.isdigit() for c in compte) >= 5 else "" if len(groupes) > 1 else ecrit
        lignes = [x[0] for x in lues]
        recente = lues[-1] if lignes[-1].date > lignes[0].date else max(lues, key=lambda x: x[0].date)
        nom_du_compte = etiquette or (compte if not numero else "")
        sortie.append(_releve(
            nom, format_, lignes, numero=numero, etiquette=nom_du_compte if len(groupes) > 1 or not numero else etiquette,
            solde=None if recente[1] is None else (recente[1], recente[0].date), ignorees=ignorees if i == 0 else None,
            empreinte="" if numero else _empreinte(format_, *(_plier(c) for c in t.entete), str(sorted(t.roles.items())),
                                                   _plier(nom_du_compte))))
    return sortie


def _numero_du_nom(nom: str) -> str:
    return next((n for bloc in re.split(r"[_\s.()-]+", nom) if (n := _est_numero(bloc))), "")


def _nettes(cellules: list[str]) -> list[str]:
    """Les cellules sans blancs ni l'habillage d'Excel (« ="0001" »)."""
    return [re.sub(r'^="?(.*?)"?$', r"\1", c.replace("\xa0", " ").replace("\u202f", " ").strip()) for c in cellules]


def _csv(nom: str, texte: str) -> list[Releve]:
    meilleurs: list[_Tableau] = []
    for sep in ";\t,|":
        if sep not in texte:
            continue
        try:
            lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=sep)
            lignes = [(lecteur.line_num, _nettes(l)) for l in lecteur if any(c.strip() for c in l)]
        except csv.Error:
            continue
        if any(c.count("\n") > 5 for _, l in lignes for c in l):       # un guillemet jamais refermé : ligne par ligne
            lignes = [(n, _nettes(lecture.decouper(l, sep))) for n, l in enumerate(texte.splitlines(), 1) if l.strip()]
        trouves = _tableaux(lignes[:LIGNES_MAX])
        if sum(len(t.lignes) for t in trouves) > sum(len(t.lignes) for t in meilleurs) or (trouves and not meilleurs):
            meilleurs = trouves
    return [r for t in meilleurs for r in _lire_tableau(nom, "CSV", t, _numero_du_nom(nom))]


def _classeur(nom: str, contenu: bytes) -> list[Releve]:
    import openpyxl

    def texte(v) -> str:
        if isinstance(v, datetime | Date):
            return v.strftime("%Y-%m-%d")
        return f"{v:.2f}" if isinstance(v, float) else "" if v is None else str(v)
    try:
        classeur = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
        feuille = classeur.worksheets[0]
        lignes = [(n, _nettes([texte(v) for v in l])) for n, l in
                  enumerate(feuille.iter_rows(values_only=True, max_row=LIGNES_MAX), 1) if any(v is not None for v in l)]
    except Exception:                          # un fichier .zip, un classeur abîmé ou protégé : openpyxl lève de tout
        raise ReleveInconnu(f"« {nom} » ne s'ouvre pas comme un classeur Excel.") from None
    return [r for t in _tableaux(lignes) for r in _lire_tableau(nom, "Excel", t, _numero_du_nom(nom))]


# ========================================================================================== OFX
def _ofx(nom: str, texte: str) -> list[Releve]:
    def valeur(bloc: str, balise: str) -> str:
        m = re.search(rf"<{balise}>([^<\r\n]*)", bloc, re.I)
        return html.unescape(m[1]).strip() if m else ""

    def montant(ecrit: str, n: int) -> int | None:
        try:
            return en_centimes(Decimal(ecrit.replace(" ", "").replace(",", "."))) if ecrit else None
        except InvalidOperation:
            raise LigneIllisible(nom, n, f"le montant « {ecrit} » est illisible.") from None

    releves, etranger = [], False
    for m in re.finditer(r"<(STMTRS|CCSTMTRS)>(.*?)(?=</\1>|<(?:CC)?STMTRS>|\Z)", texte, re.S | re.I):
        bloc = m[2]
        if valeur(bloc, "CURDEF").upper() not in ("", "EUR"):
            etranger = True
            continue
        liste = re.search(r"<BANKTRANLIST>(.*?)(?:</BANKTRANLIST>|\Z)", bloc, re.S | re.I)
        lues = []
        for t in re.finditer(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|\Z)", liste[1] if liste else "", re.S | re.I):
            n = texte.count("\n", 0, m.start(2) + liste.start(1) + t.start()) + 1
            jour, somme = _compacte(valeur(t[1], "DTPOSTED")[:8]), montant(valeur(t[1], "TRNAMT"), n)
            if jour is None or not somme:
                continue
            libelle, complet = _libelle(valeur(t[1], "NAME") or valeur(t[1], "PAYEE"), valeur(t[1], "MEMO"))
            lues.append((valeur(t[1], "TRNTYPE").upper(), LigneBanque(
                n, jour, libelle, somme, valeur(t[1], "FITID"), "", "", _compacte(valeur(t[1], "DTAVAIL")[:8]), complet)))
        if lues and all(l.montant > 0 for _, l in lues):                # des montants sans signe : le type le donne
            sorties = {"DEBIT", "CHECK", "PAYMENT", "POS", "ATM", "CASH", "FEE", "SRVCHG", "DIRECTDEBIT", "REPEATPMT"}
            lues = [(g, _signee(l, -1) if g in sorties else l) for g, l in lues]
        bornes = [_compacte(valeur(liste[1] if liste else "", b)[:8]) for b in ("DTSTART", "DTEND")]
        solde, au = montant(valeur(bloc, "BALAMT"), 1), _compacte(valeur(bloc, "DTASOF")[:8])
        releves.append(_releve(nom, "OFX", [l for _, l in lues], numero=re.sub(r"\s", "", valeur(bloc, "ACCTID")).upper(),
                               periode=tuple(bornes) if all(bornes) else None,
                               solde=(solde, au) if solde is not None and au else None))
    if not releves:
        raise ReleveInconnu(f"« {nom} » n'est pas en euros : Rubaro ne compte qu'en euros." if etranger
                            else f"« {nom} » (OFX) ne contient aucun relevé de compte.")
    return releves


def _signee(l: LigneBanque, signe: int) -> LigneBanque:
    return LigneBanque(l.numero_ligne, l.date, l.libelle, signe * l.montant, l.reference, l.cat_banque, l.sc_banque,
                       l.date_valeur, l.libelle_complet)


# ========================================================================================== QIF
def _qif(nom: str, texte: str) -> list[Releve]:
    sections: dict[str, list[tuple[int, dict[str, str]]]] = {}
    compte, genre, fiche, debut = "", "", {}, 1
    for n, ligne in enumerate(texte.splitlines(), 1):
        ligne = ligne.rstrip()
        if ligne.startswith("!"):
            genre, fiche, debut = _plier(ligne), {}, n + 1
        elif ligne.startswith("^"):
            if genre == "account":
                compte = fiche.get("N", compte)
            elif genre in ("type bank", "type ccard", "type cash", "type oth a", "type oth l") and fiche:
                sections.setdefault(compte, []).append((debut, fiche))
            fiche, debut = {}, n + 1
        elif ligne:
            fiche.setdefault(ligne[0].upper(), ligne[1:].strip())
    fiches = [f for liste in sections.values() for _, f in liste]

    def ecrite(f: dict[str, str]) -> str:
        return f.get("D", "").replace("'", "/").replace(" ", "")
    lire_date = _lecteur_de_dates([ecrite(f) for f in fiches])
    decimale = _separateur_decimal([f.get("T") or f.get("U", "") for f in fiches])
    releves = []
    for compte, liste in sections.items():
        lignes, ignorees = [], Counter()
        for n, f in liste:
            jour = lire_date(ecrite(f))
            try:
                montant = _centimes(f.get("T") or f.get("U", ""), decimale)
            except ValueError:
                raise LigneIllisible(nom, n, f"le montant « {f.get('T')} » est illisible.") from None
            libelle, complet = _libelle(f.get("P", ""), f.get("M", ""))
            if _plier(libelle) in ("opening balance", "solde initial", "solde d ouverture"):
                continue
            if jour is None or not montant:
                ignorees[SANS_MONTANT] += jour is not None
                continue
            cat, _, sous = ("" if f.get("L", "").startswith("[") else f.get("L", "")).partition(":")
            lignes.append(LigneBanque(n, jour, libelle, montant, "", cat.strip(), sous.strip(), None, complet))
        if lignes:
            releves.append(_releve(nom, "QIF", lignes, etiquette=compte, ignorees=ignorees, numero=_numero_du_nom(nom) if len(sections) == 1 else ""))
    if not releves:
        raise ReleveInconnu(f"« {nom} » (QIF) ne contient aucune opération lisible.")
    return releves


# ===================================================================================== CAMT.053
def _camt(nom: str, contenu: bytes) -> list[Releve]:
    if b"<!DOCTYPE" in contenu or b"<!ENTITY" in contenu:
        raise ReleveInconnu(f"« {nom} » n'est pas un relevé CAMT valide.")
    try:
        racine = ElementTree.fromstring(contenu)
    except ElementTree.ParseError:
        raise ReleveInconnu(f"« {nom} » n'est pas un fichier XML lisible.") from None
    for e in racine.iter():
        e.tag = e.tag.rpartition("}")[2]

    def texte(e, *chemins: str) -> str:
        return next((v for c in chemins if (v := _propre(e.findtext(c) or ""))), "")

    def signe(e) -> int:
        return -1 if texte(e, "CdtDbtInd").upper().startswith("DB") else 1

    def jour(e, chemin: str) -> Date | None:
        return lecture.date(texte(e, f"{chemin}/Dt", f"{chemin}/DtTm"))

    def centimes(e) -> int:
        try:
            return en_centimes(Decimal(texte(e, "Amt") or "0"))
        except InvalidOperation:
            raise ReleveInconnu(f"« {nom} » : le montant « {texte(e, 'Amt')} » est illisible.") from None

    releves, etranger = [], False
    for s in [e for e in racine.iter() if e.tag in ("Stmt", "Rpt", "Ntfctn")]:
        lignes, ignorees = [], Counter()
        for n, e in enumerate(s.findall("Ntry"), 1):
            if texte(e, "Sts/Cd", "Sts").upper() not in ("", "BOOK"):
                ignorees[ATTENTE] += 1
                continue
            monnaie = e.find("Amt")
            if monnaie is not None and monnaie.get("Ccy", "EUR") != "EUR":
                ignorees[MONNAIE] += 1
                etranger = True
                continue
            quand = jour(e, "BookgDt") or jour(e, "ValDt")
            montant = signe(e) * centimes(e)
            if quand is None or not montant:
                continue
            d = e.find("NtryDtls/TxDtls")
            autre = "Cdtr" if montant < 0 else "Dbtr"
            qui = "" if d is None else texte(d, f"RltdPties/{autre}/Nm", f"RltdPties/{autre}/Pty/Nm")
            motif = "" if d is None else texte(d, "RmtInf/Ustrd", "AddtlTxInf")
            libelle, complet = _libelle(qui or texte(e, "AddtlNtryInf") or motif, motif)
            lignes.append(LigneBanque(n, quand, libelle, montant, texte(e, "AcctSvcrRef", "NtryRef"), "", "", jour(e, "ValDt"), complet))
        debut, fin = lecture.date(texte(s, "FrToDt/FrDtTm", "FrToDt/FrDt")), lecture.date(texte(s, "FrToDt/ToDtTm", "FrToDt/ToDt"))
        final = next((b for b in s.findall("Bal") if texte(b, "Tp/CdOrPrtry/Cd") == "CLBD"), None)
        if not lignes and not (debut and fin):
            continue
        releves.append(_releve(
            nom, "CAMT.053", lignes, numero=re.sub(r"\s", "", texte(s, "Acct/Id/IBAN", "Acct/Id/Othr/Id")).upper(),
            etiquette=texte(s, "Acct/Nm"), periode=(debut, fin) if debut and fin else None, ignorees=ignorees,
            solde=(signe(final) * centimes(final), jour(final, "Dt")) if final is not None and jour(final, "Dt") else None))
    if not releves:
        raise ReleveInconnu(f"« {nom} » n'est pas en euros : Rubaro ne compte qu'en euros." if etranger
                            else f"« {nom} » (CAMT) ne contient aucune opération lisible.")
    return releves


# ========================================================================================== entrée
def lire(nom: str, contenu: bytes) -> list[Releve]:
    """Les relevés du fichier, un par compte ; liste vide si aucun format n'est reconnu."""
    if contenu[:4] == b"PK\x03\x04":
        return _classeur(nom, contenu)
    if contenu[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ReleveInconnu(f"« {nom} » est un ancien classeur Excel (.xls) : ouvre-le, enregistre-le en CSV ou en .xlsx, "
                            "puis dépose-le à nouveau.")
    texte = lecture.texte(contenu)
    tete = texte[:4000]
    if re.search(r"<OFX>", tete, re.I):
        return _ofx(nom, texte)
    if "BkToCstmr" in tete:
        return _camt(nom, contenu)
    if re.match(r"\s*!(type|account|option|clear)\b", tete, re.I):
        return _qif(nom, texte)
    return _csv(nom, texte)


def est_standard(contenu: bytes) -> bool:
    """Un format qui se reconnaît à son contenu, quel que soit le nom du fichier."""
    tete = contenu[:4000]
    return contenu[:4] == b"PK\x03\x04" or contenu[:4] == b"\xd0\xcf\x11\xe0" or bool(
        re.search(rb"<OFX>|BkToCstmr", tete, re.I) or re.match(rb"(?:\xef\xbb\xbf)?\s*!(type|account|option|clear)\b", tete, re.I))
