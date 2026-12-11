"""Extraire le texte d'un PDF (pypdf, en mémoire) et y lire des libellés et des nombres au format français.

pypdf espace les mots autrement selon le document (des espaces doublés sur l'un, des mots collés sur un autre) : les
libellés se reconnaissent donc sans tenir compte des espaces (`motif`).
"""
from __future__ import annotations

import io
import logging
import re
import unicodedata
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

# un nombre français : milliers séparés par UNE espace (deux espaces séparent des colonnes), décimales après
# la virgule
NOMBRE = r"-?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:,\d+)?"
POURCENT = r"\d+(?:,\d+)?\s*%"
# une date écrite en toutes lettres (le jour parfois collé au mois) ou en chiffres
DATE_LIBRE = r"\d{1,2}(?:er)?\s*[^\s\d/]+?\.?\s*\d{4}|\d{1,2}/\d{1,2}/\d{2,4}"
DATE = r"\d{1,2}/\d{1,2}/\d{2,4}"
_ESPACES = re.compile(r"[\s  ]+")
_MOIS = {"janv": 1, "fevr": 2, "fev": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "aout": 8, "sept": 9,
         "oct": 10, "nov": 11, "dec": 12}


class PdfProtege(ValueError):
    def __init__(self):
        super().__init__("Ce PDF est protégé : ouvre-le et enregistre-le sans mot de passe.")


class PdfSansTexte(ValueError):
    def __init__(self):
        super().__init__("Ce PDF ne contient pas de texte (une image scannée ?) : saisis-le à la main.")


class PdfIllisible(ValueError):
    def __init__(self):
        super().__init__("Ce PDF n'a pas pu être lu.")


def extraire(contenu: bytes) -> str:
    """Le texte des pages, mise en page gardée, séparées par un saut de page (\\f)."""
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)   # « texte en biais » : sans conséquence pour la lecture
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            lecteur = PdfReader(io.BytesIO(contenu))
            if lecteur.is_encrypted:
                try:
                    if not lecteur.decrypt(""):
                        raise PdfProtege
                except PdfProtege:
                    raise
                except Exception:  # noqa: BLE001 — pypdf lève des erreurs de tous types sur un chiffrement inconnu
                    raise PdfProtege from None
            pages = [p.extract_text(extraction_mode="layout") or "" for p in lecteur.pages]
    except PdfProtege:
        raise
    except Exception:  # noqa: BLE001 — un fichier abîmé peut faire lever n'importe quoi à pypdf
        raise PdfIllisible from None
    texte = "\f".join(pages)
    if len(_ESPACES.sub("", texte)) < 20:
        raise PdfSansTexte
    return texte


def motif(libelle: str) -> str:
    """L'expression qui trouve `libelle` sans tenir compte des espaces (ni de l'apostrophe droite ou courbe)."""
    morceaux = []
    for car in _ESPACES.sub("", libelle):
        morceaux.append("['’]" if car in "'’" else re.escape(car))
    return r"[\s  ]*".join(morceaux)


def contient(texte: str, *libelles: str) -> bool:
    return all(re.search(motif(x), texte, re.IGNORECASE) for x in libelles)


def apres(texte: str, libelle: str, motif_valeur: str) -> str | None:
    """La première valeur (`motif_valeur`) qui suit `libelle` sur la même ligne."""
    trouve = re.search(motif(libelle), texte, re.IGNORECASE)
    if not trouve:
        return None
    fin_ligne = texte.find("\n", trouve.end())
    reste = texte[trouve.end(): fin_ligne if fin_ligne >= 0 else len(texte)]
    valeur = re.search(motif_valeur, reste, re.IGNORECASE)
    return valeur.group(0).strip() if valeur else None


def montant(s: str | None) -> int | None:
    """« 1 234,56 », « -64,21 », « 287,00€ », « 3 407 » → centimes."""
    if not s:
        return None
    propre = _ESPACES.sub("", str(s)).replace("€", "").replace("EUR", "")
    if not re.fullmatch(r"[+-]?\d+(?:,\d{1,2})?", propre):
        return None
    try:
        return int((Decimal(propre.replace(",", ".")) * 100).to_integral_value())
    except InvalidOperation:
        return None


def taux(s: str | None) -> float | None:
    """« 7,16% » → 0.0716."""
    if not s:
        return None
    propre = _ESPACES.sub("", str(s)).replace("%", "")
    if not re.fullmatch(r"\d+(?:,\d+)?", propre):
        return None
    return float(Decimal(propre.replace(",", ".")) / 100)


def entier(s: str | None) -> int | None:
    propre = _ESPACES.sub("", str(s or ""))
    return int(propre) if propre.isdigit() else None


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def date_fr(s: str | None) -> str | None:
    """« 09/12/2025 », « 09/12/25 », « 9 décembre 2025 », « 02 DÉC. 2026 », « 1er mars 2026 » → ISO."""
    if not s:
        return None
    s = s.strip()
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})", s):
        j, mo, a = int(m[1]), int(m[2]), int(m[3])
        a += 2000 if a < 100 else 0
    elif m := re.fullmatch(r"(\d{1,2})(?:er)?\s*([^\s\d]+?)\.?\s*(\d{4})", s, re.IGNORECASE):
        nom = _sans_accents(m[2]).rstrip(".")
        mo = next((n for prefixe, n in _MOIS.items() if nom.startswith(prefixe)), None)
        if mo is None:
            return None
        j, a = int(m[1]), int(m[3])
    else:
        return None
    try:
        return date(a, mo, j).isoformat()
    except ValueError:
        return None


NOMS_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
             "novembre", "décembre")


def jour_lisible(iso: str | None) -> str:
    """« 2025-12-09 » → « 9 décembre 2025 »."""
    if not iso:
        return ""
    a, m, j = iso.split("-")
    return f"{'1er' if j == '01' else int(j)} {NOMS_MOIS[int(m) - 1]} {a}"


def euros_lisibles(centimes: int) -> str:
    return f"{centimes / 100:,.2f} €".replace(",", "\u202f").replace(".", ",")


@dataclass(frozen=True)
class Lecteur:
    """Un type de document : le reconnaître, en donner un titre, en tirer des saisies."""
    type: str
    reconnait: Callable[[str], bool]
    titre: Callable[[str], str]
    lire: Callable[[str], dict]


def saisie(page: str, champs: dict, attendus: tuple[str, ...], *, onglet: str | None = None,
           montants_attendus: tuple[str, ...] = ()) -> dict:
    """Une saisie : les champs trouvés (les vides retirés) et la liste de ceux qui manquent."""
    propres = {k: v for k, v in champs.items() if v is not None and v != {}}
    manquants = [k for k in attendus if champs.get(k) is None]
    manquants += [f"montants.{k}" for k in montants_attendus if (champs.get("montants") or {}).get(k) is None]
    return {"page": page, "onglet": onglet, "champs": propres, "manquants": manquants}
