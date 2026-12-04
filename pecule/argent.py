"""Montants : texte ou nombre -> centimes entiers, et centimes -> « 1 234,56 € »."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_A_RETIRER = re.compile(r"[\s\"'€]")
_INSECABLE = "\xa0"


def _texte_en_decimal(texte: str) -> Decimal | None:
    """Même nettoyage que ToNombre du classeur : espaces, insécables, €, guillemets ;
    le dernier de « , » et « . » est le séparateur décimal, les autres sont des milliers."""
    t = _A_RETIRER.sub("", texte).replace("−", "-")
    if not t:
        return None
    i = max(t.rfind(","), t.rfind("."))
    if i >= 0:
        t = t[:i].replace(",", "").replace(".", "") + "." + t[i + 1:]
    try:
        d = Decimal(t)
    except InvalidOperation:
        d = None
    if d is None or not d.is_finite():  # « nan », « inf » : Decimal les accepte, pas nous
        raise ValueError(f"« {texte} » n'est pas un montant")
    return d


def en_centimes(valeur: str | int | float | Decimal | None) -> int | None:
    """Centimes entiers, arrondis au plus proche (la moitié s'éloigne de zéro). None si vide."""
    if valeur is None:
        return None
    if isinstance(valeur, Decimal):
        d = valeur
    elif isinstance(valeur, int):
        d = Decimal(valeur)
    elif isinstance(valeur, float):
        d = Decimal(str(valeur))
    else:
        d = _texte_en_decimal(str(valeur))
        if d is None:
            return None
    return int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def en_euros(centimes: int, *, signe: bool = False) -> str:
    """« 1 234,56 € » avec espaces insécables ; signe=True ajoute « + » devant un montant positif."""
    entiers, cents = divmod(abs(centimes), 100)
    groupes = f"{entiers:,}".replace(",", _INSECABLE)
    prefixe = "-" if centimes < 0 else ("+" if signe and centimes > 0 else "")
    return f"{prefixe}{groupes},{cents:02d}{_INSECABLE}€"
