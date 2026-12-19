# /// script
# requires-python = ">=3.10"
# dependencies = ["pyjwt[crypto]>=2.8", "requests>=2.31"]
# ///
"""Essai Enable Banking : récupérer ses opérations par l'API et les comparer à un relevé CSV de la banque.

Script autonome, à lancer sur son propre PC (rien n'est envoyé ailleurs qu'à Enable Banking) :

    uv run essai_enable_banking.py --csv "C:\\chemin\\vers\\releve.csv"

Il lit la clé privée de l'application Enable Banking (le fichier .pem téléchargé à sa création, posé à côté du
script), ouvre la page de connexion de la banque, puis écrit dans le dossier `essai_eb_sortie` :
  - un CSV par compte avec les opérations renvoyées par l'API (`api_compte_<n>.csv`) ;
  - `comparaison.csv` : chaque opération de l'API face à la ligne du relevé CSV qui lui correspond (même montant,
    date à ±3 jours), avec les deux libellés côte à côte ;
  - `rapport.txt` : des comptes et des pourcentages seulement (aucun montant, date, libellé ni numéro), qu'on peut
    partager pour savoir si l'API remplace bien l'import des relevés.

Ces fichiers contiennent les opérations bancaires : ils restent sur le PC. La clé .pem ne se partage jamais.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
import unicodedata
import uuid
import webbrowser
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from statistics import mean
from urllib.parse import parse_qs, urlparse

API = "https://api.enablebanking.com"
ECART_JOURS = 3


# ---------------------------------------------------------------- utilitaires sans réseau

def plier(texte: str) -> str:
    """Majuscules, sans accents, espaces réduits : la forme sous laquelle on compare deux libellés."""
    t = unicodedata.normalize("NFKD", texte or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def centimes(texte: str) -> int | None:
    """« -1 234,56 », « 12.30 », « +5 » → centimes ; None si vide. Le dernier de « , » et « . » est la décimale."""
    t = re.sub(r"[\s\"'€\xa0]", "", texte or "").replace("−", "-")
    if not t:
        return None
    i = max(t.rfind(","), t.rfind("."))
    if i >= 0:
        t = t[:i].replace(",", "").replace(".", "") + "." + t[i + 1:]
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def lire_date(texte: str) -> date | None:
    """JJ/MM/AAAA, JJ/MM/AA ou AAAA-MM-JJ (heure ignorée)."""
    t = (texte or "").strip().split(" ")[0].split("T")[0]
    m = re.match(r"^(\d{1,4})[/.-](\d{1,2})[/.-](\d{1,4})$", t)
    if not m:
        return None
    a, b, c = m.groups()
    try:
        if len(a) == 4:
            return date(int(a), int(b), int(c))
        return date(int(c) + (2000 if len(c) == 2 else 0), int(b), int(a))
    except ValueError:
        return None


def decouper(ligne: str, sep: str) -> list[str]:
    champs, courant, dedans, i = [], [], False, 0
    while i < len(ligne):
        c = ligne[i]
        if c == '"':
            if dedans and ligne[i + 1:i + 2] == '"':
                courant.append('"')
                i += 1
            else:
                dedans = not dedans
        elif c == sep and not dedans:
            champs.append("".join(courant))
            courant = []
        else:
            courant.append(c)
        i += 1
    champs.append("".join(courant))
    return champs


def texte_du_fichier(contenu: bytes) -> str:
    if contenu.startswith(b"\xef\xbb\xbf"):
        return contenu[3:].decode("utf-8", errors="replace")
    try:
        return contenu.decode("utf-8")
    except UnicodeDecodeError:
        return contenu.decode("cp1252", errors="replace")


@dataclass
class LigneCsv:
    fichier: str
    date: date
    date_valeur: date | None
    libelle: str
    montant: int
    detail: str = ""       # 3e colonne : « Libellé opération », plus long que le libellé simplifié
    cat_banque: str = ""   # 7e et 8e colonnes : la catégorie de la banque, que Pécule sait traduire
    sc_banque: str = ""


COLONNES_CSV = {"libelle": "libellé simplifié (2e col.)", "detail": "libellé opération (3e col.)"}
MOTS_TYPE = {"CB", "CARTE", "PRLV", "PRELEVEMENT", "VIR", "VIREMENT", "INST", "SEPA", "CHQ", "CHEQUE", "RETRAIT",
             "DAB", "PAIEMENT", "ECHEANCE", "FRAIS", "COTIS", "COTISATION", "REMISE", "AVOIR", "REMBOURSEMENT",
             "FACTURE", "ACHAT", "DEBIT", "CREDIT", "INTERETS", "PRET"}
_DATE_DANS_LIBELLE = re.compile(r"\b\d{2}[/.-]\d{2}(?:[/.-]\d{2,4})?\b|\b\d{6}\b")


def date_du_libelle(libelle: str, autour: date | None) -> date | None:
    """La date écrite dans le libellé (JJMMAA, JJ/MM/AA ou JJ/MM), l'année prise près de `autour` si absente."""
    t = plier(libelle)
    for m in re.finditer(r"(?<!\d)(\d{2})[/.-]?(\d{2})[/.-]?(\d{2}|\d{4})?(?!\d)", t):
        j, mo, a = m.groups()
        annees = [2000 + int(a) if a and len(a) == 2 else int(a)] if a else \
            [(autour or date.today()).year, (autour or date.today()).year - 1]
        for an in annees:
            try:
                d = date(an, int(mo), int(j))
            except ValueError:
                continue
            if autour is None or abs((d - autour).days) <= 62:
                return d
    return None


def premier_mot(libelle: str) -> str:
    """Le premier mot du libellé s'il dit le type d'opération (CB, PRLV, VIR…), « autre » sinon : jamais un nom."""
    mots = re.findall(r"[A-Z]+", plier(libelle))
    return mots[0] if mots and mots[0] in MOTS_TYPE else "autre"


def lire_releve(chemin: Path) -> tuple[list[LigneCsv], Counter]:
    """Les lignes d'un relevé CSV de la banque, lu comme Pécule le lit : date en 1re colonne, libellé en 2e,
    débit en 9e, crédit en 10e, date de valeur en 12e. Renvoie aussi le nombre de colonnes vu par ligne."""
    lignes = texte_du_fichier(chemin.read_bytes()).splitlines()
    if not lignes:
        return [], Counter()
    entete = lignes[0]
    sep = ";" if entete.count(";") >= max(entete.count(","), entete.count("\t"), 1) else (
        "\t" if entete.count("\t") >= entete.count(",") and entete.count("\t") else ",")
    trouvees, colonnes = [], Counter()
    for brute in lignes[1:]:
        if not brute.strip():
            continue
        champs = decouper(brute, sep)
        colonnes[len(champs)] += 1
        if len(champs) < 12:
            continue
        jour = lire_date(champs[0])
        if jour is None:
            continue
        montant = centimes(champs[8]) or centimes(champs[9])
        if not montant:
            continue
        trouvees.append(LigneCsv(chemin.name, jour, lire_date(champs[11]), champs[1].strip(), montant, champs[2].strip(),
                                  champs[6].strip(), champs[7].strip()))
    return trouvees, colonnes


@dataclass
class OperationApi:
    compte: int
    brute: dict
    date: date | None
    date_valeur: date | None
    montant: int | None
    libelle: str           # remittance_information, lignes jointes par un espace
    contrepartie: str      # nom du créancier pour un débit, du débiteur pour un crédit
    statut: str


def operation(compte: int, t: dict) -> OperationApi:
    montant_brut = (t.get("transaction_amount") or {}).get("amount")
    montant = centimes(str(montant_brut)) if montant_brut is not None else None
    debit = t.get("credit_debit_indicator") == "DBIT"
    if montant is not None and debit and montant > 0:
        montant = -montant
    remise = t.get("remittance_information") or []
    if isinstance(remise, str):
        remise = [remise]
    partie = (t.get("creditor") if debit else t.get("debtor")) or {}
    return OperationApi(
        compte=compte, brute=t,
        date=lire_date(t.get("booking_date") or t.get("transaction_date") or t.get("value_date") or ""),
        date_valeur=lire_date(t.get("value_date") or ""),
        montant=montant, libelle=" ".join(str(r).strip() for r in remise if r).strip(),
        contrepartie=str(partie.get("name") or "").strip(), statut=str(t.get("status") or ""))


def similarite(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, plier(a), plier(b)).ratio()


def verdict(api: str, csv_: str) -> str:
    a, c = plier(api), plier(csv_)
    if not a or not c:
        return "vide"
    if api.strip() == csv_.strip():
        return "identique"
    if a == c:
        return "identique (casse/espaces)"
    if c in a:
        return "API contient CSV"
    if a in c:
        return "CSV contient API"
    sa, sc = a.replace(" ", ""), c.replace(" ", "")
    if sa == sc or sc in sa or sa in sc:
        return "identique sans espaces"
    return "différent"


def candidats(op: OperationApi) -> dict[str, str]:
    """Les textes de l'API qui pourraient faire le libellé du relevé."""
    sortie = {"remittance": op.libelle, "contrepartie": op.contrepartie}
    if op.libelle and op.contrepartie:
        sortie["contrepartie + remittance"] = f"{op.contrepartie} {op.libelle}"
    code = (op.brute.get("bank_transaction_code") or {}).get("description") or ""
    if code and op.libelle:
        sortie["code + remittance"] = f"{code} {op.libelle}"
    return {k: v for k, v in sortie.items() if v}


class Classeur:
    """Les règles de Pécule (mot-clé contenu dans le libellé, le plus long d'abord) et ses correspondances de
    catégories de la banque, lues dans sa base sans la modifier."""

    def __init__(self, base: Path):
        import sqlite3
        conn = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
        try:
            regles = [(str(m).strip().upper(), c, sc) for m, c, sc in
                      conn.execute("SELECT mot_cle, categorie, sous_categorie FROM regles") if str(m or "").strip()]
            self.correspondances = {(str(cb or "").strip().upper(), str(sb or "").strip().upper()): (c, sc)
                                    for cb, sb, c, sc in conn.execute(
                                        "SELECT cat_banque, sc_banque, categorie, sous_categorie FROM correspondances")}
        finally:
            conn.close()
        self.regles = sorted(regles, key=lambda r: (-len(r[0]), r[0]))

    def regle(self, libelle: str) -> tuple[str, str, str] | None:
        texte = (libelle or "").upper()
        return next((r for r in self.regles if r[0] in texte), None)

    def classer(self, libelle: str, cat_banque: str = "", sc_banque: str = "") -> tuple[str, tuple | None]:
        """(« règle », « correspondance » ou « aucune », catégorie) comme Pécule à l'import."""
        if r := self.regle(libelle):
            return "règle", (r[1], r[2])
        cb = cat_banque.strip().upper()
        if cb:
            c = self.correspondances.get((cb, sc_banque.strip().upper())) or self.correspondances.get((cb, ""))
            if c:
                return "correspondance", c
        return "aucune", None


def base_pecule(argument: str | None) -> Path | None:
    if argument:
        return Path(argument)
    import os
    for racine in (os.environ.get("PECULE_DATA"), os.environ.get("LOCALAPPDATA") and
                   str(Path(os.environ["LOCALAPPDATA"]) / "Pecule")):
        if racine and (Path(racine) / "pecule.db").is_file():
            return Path(racine) / "pecule.db"
    return None


@dataclass
class Paire:
    op: OperationApi
    ligne: LigneCsv | None
    source: str = ""
    score: float = 0.0
    colonne: str = "libelle"

    @property
    def libelle_csv(self) -> str:
        return getattr(self.ligne, self.colonne) if self.ligne else ""


def meilleur_texte(op: OperationApi, ligne: LigneCsv) -> tuple[str, str, float]:
    """(texte de l'API, colonne du CSV, ressemblance) du couple le plus ressemblant."""
    textes = candidats(op)
    essais = [(k, col, similarite(v, getattr(ligne, col))) for k, v in textes.items() for col in COLONNES_CSV
              if getattr(ligne, col)]
    return max(essais, key=lambda e: e[2], default=("", "libelle", 0.0))


def rapprocher(ops: list[OperationApi], lignes: list[LigneCsv]) -> list[Paire]:
    """Une ligne CSV au plus par opération : même montant, date à ±3 jours ; parmi les candidates, la date la plus
    proche puis le libellé le plus ressemblant."""
    libres = list(range(len(lignes)))
    paires = []
    for op in sorted(ops, key=lambda o: (o.date or date.min)):
        meilleur, cle_meilleure = None, None
        for i in libres:
            ligne = lignes[i]
            if op.montant is None or ligne.montant != op.montant or op.date is None:
                continue
            ecart = abs((ligne.date - op.date).days)
            if ecart > ECART_JOURS:
                continue
            score = meilleur_texte(op, ligne)[2]
            cle = (ecart, -score)
            if cle_meilleure is None or cle < cle_meilleure:
                meilleur, cle_meilleure = i, cle
        if meilleur is None:
            paires.append(Paire(op, None))
            continue
        libres.remove(meilleur)
        ligne = lignes[meilleur]
        source, colonne, score = meilleur_texte(op, ligne)
        paires.append(Paire(op, ligne, source, score, colonne))
    return paires


# ---------------------------------------------------------------- rapport (structure seulement)

def pct(n: int, total: int) -> str:
    return f"{round(100 * n / total)} %" if total else "—"


def champs_remplis(transactions: list[dict]) -> list[str]:
    """Pour chaque champ vu (et sous-champ d'un niveau), la part des opérations où il est rempli. Les noms de
    champs sont ceux de l'API, pas des données."""
    compte = Counter()
    for t in transactions:
        for cle, val in t.items():
            if isinstance(val, dict):
                for sous, v in val.items():
                    if v not in (None, "", [], {}):
                        compte[f"{cle}.{sous}"] += 1
            elif val not in (None, "", [], {}):
                compte[cle] += 1
    vus = sorted({c for t in transactions for c, v in t.items() if not isinstance(v, dict)} | set(compte))
    return [f"{c} {pct(compte[c], len(transactions))}" for c in vus]


def rapport(jours: int, comptes: list[dict], par_compte: dict[int, list[dict]], soldes: dict[int, list[str]],
            paires: list[Paire] | None, lignes_csv: list[LigneCsv], colonnes_csv: Counter,
            fichiers_csv: int, classeur: Classeur | None = None) -> str:
    r = ["Essai Enable Banking — rapport (structure et comptes seulement, aucune valeur)",
         f"Généré le {date.today():%Y-%m} · période demandée : {jours} jours", ""]
    r.append(f"Comptes renvoyés par la banque : {len(comptes)}")
    for n, compte in enumerate(comptes, start=1):
        ts = par_compte.get(n, [])
        ops = [operation(n, t) for t in ts]
        statuts = Counter(o.statut or "?" for o in ops)
        r.append(f"\nCompte {n} : type {compte.get('cash_account_type') or '?'}, devise {compte.get('currency') or '?'}, "
                 f"produit renseigné : {'oui' if compte.get('product') else 'non'}, "
                 f"{len(ts)} opérations ({', '.join(f'{k} {v}' for k, v in statuts.most_common()) or 'aucune'})")
        r.append(f"  Types de solde : {', '.join(soldes.get(n, [])) or 'aucun'}")
        if not ts:
            continue
        r.append(f"  Débits {sum(1 for o in ops if (o.montant or 0) < 0)}, crédits {sum(1 for o in ops if (o.montant or 0) > 0)}, "
                 f"montant illisible {sum(1 for o in ops if o.montant is None)}, sans date {sum(1 for o in ops if o.date is None)}")
        r.append("  Champs remplis : " + " · ".join(champs_remplis(ts)))
        lignes_remise = Counter(len(t.get("remittance_information") or []) for t in ts)
        r.append("  Lignes de remittance_information : " + ", ".join(f"{k} ligne(s) : {v}" for k, v in sorted(lignes_remise.items())))
        longueurs = [len(o.libelle) for o in ops if o.libelle]
        if longueurs:
            maj = sum(1 for o in ops if o.libelle and o.libelle == o.libelle.upper())
            r.append(f"  Libellé : longueur moyenne {round(mean(longueurs))} car., max {max(longueurs)} ; "
                     f"tout en majuscules {pct(maj, len(longueurs))}")
            types = Counter(premier_mot(o.libelle) for o in ops if o.libelle)
            r.append("  Premier mot du libellé (type d'opération) : " + ", ".join(f"{k} {v}" for k, v in types.most_common()))
            dates = sum(1 for o in ops if _DATE_DANS_LIBELLE.search(o.libelle))
            r.append(f"  Libellé contenant une date ou un nombre à 6 chiffres : {pct(dates, len(ops))}")
            for statut in sorted({o.statut for o in ops}):
                du_statut = [o for o in ops if o.statut == statut]
                lg = [len(o.libelle) for o in du_statut if o.libelle]
                r.append(f"  Statut {statut or '?'} : {len(du_statut)} op. ; dates remplies : "
                         + ", ".join(f"{c} {pct(sum(1 for o in du_statut if o.brute.get(c)), len(du_statut))}"
                                     for c in ("booking_date", "transaction_date", "value_date"))
                         + (f" ; libellé moyen {round(mean(lg))} car." if lg else "")
                         + f" ; types : {', '.join(f'{k} {v}' for k, v in Counter(premier_mot(o.libelle) for o in du_statut).most_common(4))}")
        same = sum(1 for o in ops if o.date and o.date_valeur and o.date == o.date_valeur)
        r.append(f"  Date d'opération = date de valeur : {pct(same, len(ops))}")
        codes = Counter(bool((t.get('bank_transaction_code') or {}).get('code')) for t in ts)
        r.append(f"  Code d'opération bancaire présent : {pct(codes[True], len(ts))} ; "
                 f"code commerçant (MCC) présent : {pct(sum(1 for t in ts if t.get('merchant_category_code')), len(ts))}")

    r.append("")
    if paires is None:
        r.append("Comparaison : aucun relevé CSV donné (--csv).")
        return "\n".join(r) + "\n"
    r.append(f"Comparaison avec {fichiers_csv} relevé(s) CSV")
    r.append(f"  Colonnes par ligne dans les CSV : {', '.join(f'{k} col. : {v}' for k, v in sorted(colonnes_csv.items()))}")
    rapprochees = [p for p in paires if p.ligne]
    numeros = {f: i for i, f in enumerate(sorted({l.fichier for l in lignes_csv}), start=1)}
    debut = date.today() - timedelta(days=jours)
    dans_periode = [l for l in lignes_csv if l.date >= debut]
    utilisees = {id(p.ligne) for p in rapprochees}
    r.append(f"  Opérations API rapprochées d'une ligne CSV : {len(rapprochees)}/{len(paires)} ({pct(len(rapprochees), len(paires))})")
    for statut in sorted({p.op.statut for p in paires}):
        du = [p for p in paires if p.op.statut == statut]
        r.append(f"    statut {statut or '?'} : {sum(1 for p in du if p.ligne)}/{len(du)} ; fichiers CSV : "
                 + (", ".join(f"fichier {numeros[f]} : {v}" for f, v in Counter(p.ligne.fichier for p in du if p.ligne).most_common()) or "aucun"))
    non = Counter(p.op.statut or "?" for p in paires if not p.ligne)
    if non:
        r.append(f"  Opérations API sans pendant, par statut : {', '.join(f'{k} {v}' for k, v in non.most_common())}")
    r.append(f"  Lignes CSV de la période sans pendant dans l'API : "
             f"{sum(1 for l in dans_periode if id(l) not in utilisees)}/{len(dans_periode)}")
    if not rapprochees:
        return "\n".join(r) + "\n"
    for col, nom in COLONNES_CSV.items():
        verdicts = Counter(verdict(p.op.libelle, getattr(p.ligne, col)) for p in rapprochees)
        r.append(f"  Libellé API vs {nom} : " + ", ".join(f"{k} {v} ({pct(v, len(rapprochees))})" for k, v in verdicts.most_common()))
    r.append("  Colonne du CSV la plus proche : " + ", ".join(f"{COLONNES_CSV[k]} {v}" for k, v in Counter(p.colonne for p in rapprochees).most_common()))
    meme_type = sum(1 for p in rapprochees if premier_mot(p.op.libelle) == premier_mot(p.ligne.libelle))
    r.append(f"  Même premier mot (CB, PRLV…) que le libellé simplifié : {pct(meme_type, len(rapprochees))}")
    contient = sum(1 for p in rapprochees if p.ligne.libelle and plier(p.ligne.libelle) in plier(p.op.libelle))
    r.append(f"  Le libellé API contient le libellé simplifié du CSV : {pct(contient, len(rapprochees))}")
    sources = Counter(p.source or "aucune" for p in rapprochees)
    r.append("  Texte de l'API le plus proche du libellé CSV : " + ", ".join(f"{k} {v}" for k, v in sources.most_common()))
    tranches = Counter("≥ 0,9" if p.score >= 0.9 else "0,7–0,9" if p.score >= 0.7 else "< 0,7" for p in rapprochees)
    r.append(f"  Ressemblance (0 à 1) : moyenne {mean(p.score for p in rapprochees):.2f} ; "
             + ", ".join(f"{k} : {tranches[k]}" for k in ("≥ 0,9", "0,7–0,9", "< 0,7")))
    ecarts = Counter(abs((p.ligne.date - p.op.date).days) for p in rapprochees)
    r.append("  Écart de date (jours, |API − CSV|) : " + ", ".join(f"{k} j : {v}" for k, v in sorted(ecarts.items())))
    longueur = Counter("API plus long" if len(p.op.libelle) > len(p.libelle_csv) else
                       "API plus court" if len(p.op.libelle) < len(p.libelle_csv) else "même longueur"
                       for p in rapprochees)
    r.append("  Longueur du libellé : " + ", ".join(f"{k} {v}" for k, v in longueur.most_common()))
    for f, i in numeros.items():
        du_fichier = [l for l in dans_periode if l.fichier == f]
        orphelines = [l for l in du_fichier if id(l) not in utilisees]
        r.append(f"  Fichier {i} : {len(du_fichier)} lignes dans la période, {len(du_fichier) - len(orphelines)} rapprochées"
                 + (f" ; sans pendant : {', '.join(f'{k} {v}' for k, v in Counter(premier_mot(l.libelle) for l in orphelines).most_common())}"
                    f" (dont « débit différé » : {sum(1 for l in orphelines if 'DEBIT DIFFERE' in plier(l.detail + ' ' + l.libelle))})"
                    if orphelines else ""))

    seules = [p for p in paires if not p.ligne]
    if seules:
        r.append("\nOpérations API sans pendant : la ligne CSV de même montant la plus proche en date")
        for statut in sorted({p.op.statut for p in seules}):
            du = [p for p in seules if p.op.statut == statut]
            ecarts = Counter()
            for p in du:
                memes = [abs((l.date - p.op.date).days) for l in lignes_csv if l.montant == p.op.montant and p.op.date]
                e = min(memes) if memes else None
                ecarts["aucune" if e is None else "4–7 j" if e <= 7 else "8–31 j" if e <= 31 else "32–62 j" if e <= 62 else "> 62 j"] += 1
            r.append(f"  statut {statut or '?'} ({len(du)}) : " + ", ".join(f"{k} {v}" for k, v in ecarts.most_common())
                     + f" ; premiers mots : {', '.join(f'{k} {v}' for k, v in Counter(premier_mot(p.op.libelle) for p in du).most_common(4))}"
                     + f" ; libellé avec date : {pct(sum(1 for p in du if _DATE_DANS_LIBELLE.search(p.op.libelle)), len(du))}")
        avant = sum(1 for p in seules if p.op.date and lignes_csv and p.op.date < min(l.date for l in lignes_csv))
        r.append(f"  dont datées avant la 1re ligne des CSV : {avant}")
        libres = [l for l in lignes_csv if id(l) not in utilisees]
        debut_csv = min((l.date for l in lignes_csv), default=None)
        for statut in sorted({p.op.statut for p in seules}):
            du = [p for p in seules if p.op.statut == statut]
            dates = [(p, date_du_libelle(p.op.libelle, p.op.date)) for p in du]
            avec = [(p, d) for p, d in dates if d]
            ecarts = Counter(((p.op.date - d).days if p.op.date else None) for p, d in avec)
            retrouvees = sum(1 for p, d in avec if any(l.montant == p.op.montant and abs((l.date - d).days) <= 1 for l in libres))
            hors = sum(1 for p, d in avec if debut_csv and d < debut_csv)
            r.append(f"  statut {statut or '?'} : date lisible dans le libellé {len(avec)}/{len(du)} ; "
                     f"rapprochées avec cette date (±1 j) : {retrouvees} ; date du libellé avant le début des CSV : {hors} ; "
                     f"écart date API − date du libellé : {', '.join(f'{k} j : {v}' for k, v in sorted(ecarts.items(), key=lambda e: (e[0] is None, e[0] or 0))[:8])}")
    rapprochees_ok = [p for p in rapprochees]
    dates_ok = [(p, date_du_libelle(p.op.libelle, p.op.date)) for p in rapprochees_ok]
    for statut in sorted({p.op.statut for p in rapprochees_ok}):
        du = [(p, d) for p, d in dates_ok if p.op.statut == statut]
        egal = sum(1 for p, d in du if d and d == p.ligne.date)
        r.append(f"  Rapprochées {statut or '?'} : date du libellé = date du CSV {egal}/{len(du)} ; "
                 f"date du libellé lisible {sum(1 for _, d in du if d)}/{len(du)}")
    cartes = {}
    for f in sorted({l.fichier for l in lignes_csv}):
        m = re.search(r"(?<!\d)(\d{4})(?!\d)", re.sub(r"\d{8}", "", f))
        if m and any(mot in plier(f) for mot in ("FACTURETTE", "CARTE", "CB")):
            cartes[f"carte du fichier {numeros.get(f, '?')}"] = m.group(1)
    if cartes:
        r.append("  Numéro de carte (4 chiffres) écrit dans le libellé API : " + ", ".join(
            f"{nom} : BOOK {sum(1 for p in paires if p.op.statut == 'BOOK' and num in p.op.libelle)}, "
            f"OTHR {sum(1 for p in paires if p.op.statut == 'OTHR' and num in p.op.libelle)}" for nom, num in cartes.items())
            + " ; parmi les OTHR rapprochées, libellé avec le n° de SA carte : "
            + str(sum(1 for p in rapprochees if p.op.statut == 'OTHR' and p.ligne and
                      any(num in p.op.libelle for nom, num in cartes.items() if nom.endswith(str(numeros.get(p.ligne.fichier)))))))

    if classeur is None:
        r.append("\nClassement Pécule : base introuvable (--base), test sauté.")
        return "\n".join(r) + "\n"
    r.append(f"\nClassement avec tes règles Pécule ({len(classeur.regles)} règles, {len(classeur.correspondances)} correspondances)")
    for statut in sorted({p.op.statut for p in rapprochees}):
        du = [p for p in rapprochees if p.op.statut == statut]
        issues = Counter()
        par_csv = Counter()
        for p in du:
            par_c, cat_c = classeur.classer(p.ligne.libelle, p.ligne.cat_banque, p.ligne.sc_banque)
            par_a, cat_a = classeur.classer(p.op.libelle)
            par_csv[par_c] += 1
            if cat_c == cat_a:
                issues["même catégorie" if cat_c else "à classer des deux côtés"] += 1
            elif cat_a is None:
                issues["perdue avec l'API (CSV classé par " + par_c + ")"] += 1
            elif cat_c is None:
                issues["gagnée avec l'API"] += 1
            else:
                issues["catégorie différente"] += 1
        r.append(f"  statut {statut or '?'} ({len(du)}) : " + ", ".join(f"{k} {v} ({pct(v, len(du))})" for k, v in issues.most_common()))
        r.append(f"    côté CSV, classées par : {', '.join(f'{k} {v}' for k, v in par_csv.most_common())}")
    return "\n".join(r) + "\n"


# ---------------------------------------------------------------- écriture des fichiers locaux

def ecrire_csv(chemin: Path, entete: list[str], lignes: list[list]) -> None:
    with chemin.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(entete)
        w.writerows(lignes)


def euros(c: int | None) -> str:
    if c is None:
        return ""
    return f"{'-' if c < 0 else ''}{abs(c) // 100},{abs(c) % 100:02d}"


def ecrire_operations(dossier: Path, n: int, ts: list[dict]) -> None:
    lignes = []
    for t in ts:
        o = operation(n, t)
        lignes.append([t.get("booking_date") or "", t.get("value_date") or "", t.get("transaction_date") or "",
                       euros(o.montant), (t.get("transaction_amount") or {}).get("currency") or "", o.libelle,
                       o.contrepartie, (t.get("bank_transaction_code") or {}).get("description") or "",
                       t.get("entry_reference") or "", o.statut])
    ecrire_csv(dossier / f"api_compte_{n}.csv",
               ["date_operation", "date_valeur", "date_transaction", "montant", "devise", "libelle", "contrepartie",
                "code_operation", "reference", "statut"], lignes)
    (dossier / f"api_compte_{n}.json").write_text(json.dumps(ts, ensure_ascii=False, indent=1), encoding="utf-8")


def ecrire_comparaison(dossier: Path, paires: list[Paire], classeur: Classeur | None = None) -> None:
    ecrire_csv(dossier / "comparaison.csv",
               ["compte_api", "date_api", "date_csv", "montant", "libelle_api", "contrepartie_api", "libelle_csv", "libelle_operation_csv",
                "verdict", "texte_api_le_plus_proche", "ressemblance", "fichier_csv", "statut_api"]
               + (["categorie_csv", "categorie_api"] if classeur else []),
               [[p.op.compte, p.op.date or "", p.ligne.date if p.ligne else "", euros(p.op.montant), p.op.libelle,
                 p.op.contrepartie, p.ligne.libelle if p.ligne else "", p.ligne.detail if p.ligne else "",
                 verdict(p.op.libelle, p.libelle_csv) if p.ligne else "sans pendant", f"{p.source} / {COLONNES_CSV[p.colonne]}" if p.ligne else "",
                 f"{p.score:.2f}".replace(".", ",") if p.ligne else "", p.ligne.fichier if p.ligne else "",
                 p.op.statut] + ([" / ".join(classeur.classer(p.ligne.libelle, p.ligne.cat_banque, p.ligne.sc_banque)[1] or ("à classer",))
                                  if p.ligne else "", " / ".join(classeur.classer(p.op.libelle)[1] or ("à classer",))]
                                 if classeur else []) for p in paires])


# ---------------------------------------------------------------- API Enable Banking

class Api:
    def __init__(self, cle: bytes, application: str, origine: str = API):
        import jwt
        import requests
        self._jwt, self._requests, self._cle, self._app, self.origine = jwt, requests, cle, application, origine
        self._jeton, self._expire = "", 0

    def _entetes(self) -> dict:
        maintenant = int(datetime.now(timezone.utc).timestamp())
        if maintenant > self._expire - 60:
            self._expire = maintenant + 3600
            self._jeton = self._jwt.encode(
                {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": maintenant, "exp": self._expire},
                self._cle, algorithm="RS256", headers={"kid": self._app})
        return {"Authorization": f"Bearer {self._jeton}"}

    def appel(self, methode: str, chemin: str, **kw) -> dict:
        r = self._requests.request(methode, self.origine + chemin, headers=self._entetes(), timeout=60, **kw)
        if r.status_code == 429:
            raise SystemExit("\nLa banque refuse : trop de lectures aujourd'hui (limite de la DSP2 pour les accès sans "
                             "connexion de ta part). Réessaie demain, ou relance sans --rafraichir pour réutiliser les "
                             "opérations déjà enregistrées.")
        if r.status_code != 200:
            raise SystemExit(f"\nErreur {r.status_code} sur {methode} {chemin} :\n{r.text[:2000]}")
        return r.json()


def trouver_cle(argument: str | None) -> Path:
    if argument:
        return Path(argument)
    for dossier in (Path.cwd(), Path(__file__).resolve().parent):
        pems = sorted(dossier.glob("*.pem"))
        if len(pems) == 1:
            return pems[0]
        if len(pems) > 1:
            raise SystemExit(f"Plusieurs fichiers .pem dans {dossier} : indique le bon avec --cle.")
    raise SystemExit("Aucun fichier .pem trouvé : pose la clé téléchargée à la création de l'application à côté du "
                     "script, ou indique-la avec --cle.")


def choisir_banque(api: Api, nom: str | None) -> str:
    banques = api.appel("GET", "/aspsps", params={"country": "FR"}).get("aspsps", [])
    if nom:
        return nom
    caisses = [b for b in banques if "CAISSE D" in plier(b.get("name", ""))] or banques
    for i, b in enumerate(caisses, start=1):
        print(f"  {i:>3}. {b.get('name')}")
    while True:
        choix = input("Numéro de ta banque : ").strip()
        if choix.isdigit() and 1 <= int(choix) <= len(caisses):
            return caisses[int(choix) - 1]["name"]


def ouvrir_session(api: Api, banque: str, redirection: str | None) -> dict:
    application = api.appel("GET", "/application")
    redirections = application.get("redirect_urls") or []
    url_retour = redirection or (redirections[0] if redirections else None)
    if not url_retour:
        raise SystemExit("L'application n'a aucune URL de redirection : ajoute-en une dans le panneau Enable Banking.")
    corps = {"access": {"valid_until": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
             "aspsp": {"name": banque, "country": "FR"}, "state": str(uuid.uuid4()),
             "redirect_url": url_retour, "psu_type": "personal"}
    url = api.appel("POST", "/auth", json=corps)["url"]
    print("\nLa page de connexion de la banque va s'ouvrir dans le navigateur.")
    print("Connecte-toi et valide (Sécur'Pass). Le navigateur arrive ensuite sur une page qui ne s'affiche pas,")
    print("c'est normal : copie l'adresse complète de cette page (barre d'adresse) et colle-la ici.")
    print(f"(Si rien ne s'ouvre, copie ce lien dans le navigateur : {url})\n")
    webbrowser.open(url)
    while True:
        retour = input("Adresse de la page d'arrivée : ").strip()
        code = parse_qs(urlparse(retour).query).get("code", [""])[0]
        if code:
            break
        print("Cette adresse ne contient pas « code= » : recopie l'adresse complète de la page d'arrivée.")
    return api.appel("POST", "/sessions", json={"code": code})


def transactions(api: Api, uid: str, depuis: date) -> list[dict]:
    sortie, cle = [], None
    while True:
        params = {"date_from": depuis.isoformat()}
        if cle:
            params["continuation_key"] = cle
        page = api.appel("GET", f"/accounts/{uid}/transactions", params=params)
        sortie += page.get("transactions") or []
        cle = page.get("continuation_key")
        if not cle:
            return sortie


def masquer(iban: str) -> str:
    return f"{iban[:4]}…{iban[-4:]}" if len(iban) > 8 else "…"


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    p = argparse.ArgumentParser(description="Essai Enable Banking : opérations par l'API, comparées au relevé CSV.")
    p.add_argument("--cle", help="la clé privée .pem de l'application (par défaut : le seul .pem à côté)")
    p.add_argument("--app", help="l'identifiant de l'application (par défaut : le nom du fichier .pem)")
    p.add_argument("--banque", help="le nom exact de la banque chez Enable Banking (sinon : choix dans une liste)")
    p.add_argument("--redirection", help="l'URL de redirection à utiliser (par défaut : la 1re de l'application)")
    p.add_argument("--session", help="réutiliser une session déjà ouverte (son identifiant, dans session.txt)")
    p.add_argument("--jours", type=int, default=30, help="nombre de jours à récupérer (30 par défaut)")
    p.add_argument("--csv", action="append", default=[], help="un relevé CSV de la banque à comparer (répétable ; par défaut : tous les .csv du dossier courant)")
    p.add_argument("--base", help="la base de Pécule (par défaut : %%LOCALAPPDATA%%\\Pecule\\pecule.db)")
    p.add_argument("--rafraichir", action="store_true",
                   help="relire les opérations à la banque même si un essai précédent les a déjà enregistrées")
    p.add_argument("--sortie", default="essai_eb_sortie", help="dossier où écrire les résultats")
    a = p.parse_args(argv)

    if not a.csv:
        a.csv = [str(c) for c in sorted(Path.cwd().glob("*.csv"))]
        if a.csv:
            print(f"Relevés trouvés dans le dossier : {len(a.csv)}")
    lignes_csv, colonnes = [], Counter()
    for chemin in a.csv:
        if not Path(chemin).is_file():
            raise SystemExit(f"Fichier introuvable : {chemin}\nAstuce : tape --csv puis un espace, glisse le fichier "
                             "CSV depuis l'Explorateur dans la fenêtre PowerShell (son chemin s'écrit tout seul), "
                             "puis Entrée.")
        lues, cols = lire_releve(Path(chemin))
        lignes_csv += lues
        colonnes += cols
        print(f"Relevé {Path(chemin).name} : {len(lues)} opérations lues.")

    dossier = Path(a.sortie)
    dossier.mkdir(parents=True, exist_ok=True)
    depuis = date.today() - timedelta(days=a.jours)
    caches = sorted(dossier.glob("api_compte_*.json"), key=lambda f: int(re.findall(r"\d+", f.stem)[-1]))
    if caches and not a.rafraichir:
        print(f"Opérations reprises du dernier essai ({len(caches)} comptes), sans appeler la banque "
              "(--rafraichir pour les relire).")
        comptes = [{} for _ in caches]
        par_compte = {n: json.loads(f.read_text(encoding="utf-8")) for n, f in enumerate(caches, start=1)}
        soldes = {n: [] for n in par_compte}
        ops = [operation(n, t) for n, ts in par_compte.items() for t in ts]
    else:
        if api is None:
            cle = trouver_cle(a.cle)
            api = Api(cle.read_bytes(), a.app or cle.stem)

        fichier_session = dossier / "session.txt"
        if not a.session and fichier_session.is_file():
            a.session = fichier_session.read_text(encoding="utf-8").strip() or None
        session = None
        if a.session:
            try:
                session = api.appel("GET", f"/sessions/{a.session}")
                session["session_id"] = a.session
                if session.get("status") not in (None, "AUTHORIZED"):
                    print(f"Session précédente : statut {session.get('status')}, nouvelle connexion.")
                    session = None
                else:
                    print("Connexion précédente réutilisée (pas de Sécur'Pass à refaire).")
            except SystemExit:
                print("La connexion précédente a expiré : nouvelle connexion.")
                session = None
        if session is None:
            session = ouvrir_session(api, choisir_banque(api, a.banque), a.redirection)
            (dossier / "session.txt").write_text(session.get("session_id", ""), encoding="utf-8")
        comptes = [c if isinstance(c, dict) else {"uid": c} for c in session.get("accounts") or []]
        if not comptes:
            raise SystemExit("La banque n'a renvoyé aucun compte. En mode restreint, relie d'abord tes comptes dans le "
                             "panneau Enable Banking (« Link accounts »).")

        par_compte, soldes, ops = {}, {}, []
        for n, compte in enumerate(comptes, start=1):
            uid = compte.get("uid") or compte.get("account_uid")
            iban = ((compte.get("account_id") or {}).get("iban")) or ""
            print(f"Compte {n} ({compte.get('cash_account_type') or '?'} {masquer(iban)}) : lecture…", end=" ", flush=True)
            try:
                soldes[n] = sorted({s.get("balance_type", "?") for s in api.appel("GET", f"/accounts/{uid}/balances").get("balances", [])})
            except SystemExit as e:
                print(f"(soldes indisponibles : {str(e).strip().splitlines()[0]})", end=" ")
                soldes[n] = []
            par_compte[n] = transactions(api, uid, depuis)
            ecrire_operations(dossier, n, par_compte[n])
            ops += [operation(n, t) for t in par_compte[n]]
            print(f"{len(par_compte[n])} opérations.")

    classeur = None
    base = base_pecule(a.base)
    if base and base.is_file():
        try:
            classeur = Classeur(base)
            print(f"Règles Pécule lues ({len(classeur.regles)}).")
        except Exception as e:  # base verrouillée ou d'un autre format : le test est sauté
            print(f"Règles Pécule illisibles ({e}) : test du classement sauté.")
    paires = None
    if a.csv:
        paires = rapprocher(ops, [l for l in lignes_csv if l.date >= depuis - timedelta(days=ECART_JOURS)])
        ecrire_comparaison(dossier, paires, classeur)
    texte = rapport(a.jours, comptes, par_compte, soldes, paires, lignes_csv, colonnes, len(a.csv), classeur)
    (dossier / "rapport.txt").write_text(texte, encoding="utf-8")
    print(f"\nTerminé. Résultats dans {dossier.resolve()}")
    print("Ouvre comparaison.csv pour voir les libellés côte à côte. Seul rapport.txt est fait pour être partagé.\n")
    print(texte)
    return 0


if __name__ == "__main__":
    sys.exit(main())
