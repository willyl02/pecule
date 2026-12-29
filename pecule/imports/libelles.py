"""Le libellé simplifié de la banque se trompe parfois d'enseigne (deux abonnements d'un même groupe, par exemple). Le
libellé complet, lui, dit qui prélève : il l'emporte quand il désigne une charge du foyer, à son montant, que le libellé
simplifié ne désigne pas (docs/reference/formats.md)."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from ..surveillance import _cle_charge
from .releves import LigneBanque

_PREFIXE = re.compile(r"^(?:PRLV|PRELEVEMENT)(?:\s+SEPA)?\s+")
ECART_MAX = 0.2             # une hausse de tarif reste la même charge ; au-delà, on laisse le libellé de la banque
CLE_MIN = 4


@dataclass(frozen=True)
class Correction:
    libelle: str
    categorie: str
    sous_categorie: str


class Correcteur:
    """Construit une fois, sert pour tout un import."""

    def __init__(self, conn: sqlite3.Connection):
        self.charges = [(cle, c) for c in conn.execute(
            "SELECT libelle, montant, libelle_bancaire, categorie, sous_categorie FROM charges"
            " WHERE suspendue_le IS NULL AND montant > 0 ORDER BY ordre, id") if len(cle := _cle_charge(c)) >= CLE_MIN]

    def corriger(self, ligne: LigneBanque) -> Correction | None:
        """La correction d'un prélèvement mal nommé ; None : le libellé simplifié convient."""
        simplifie, complet = ligne.libelle.strip().upper(), ligne.libelle_complet.strip().upper()
        if ligne.montant >= 0 or not _PREFIXE.match(complet):
            return None
        complet = " ".join(_PREFIXE.sub("", complet).split())
        if simplifie in complet:
            return None
        def ecart(c) -> float:
            return abs(-ligne.montant - c["montant"]) / c["montant"]
        deja = min((ecart(c) for cle, c in self.charges if cle in simplifie), default=None)
        trouvees = [c for cle, c in self.charges if cle in complet and cle not in simplifie]
        charge = min(trouvees, key=ecart, default=None)
        if charge is None or ecart(charge) > ECART_MAX or (deja is not None and deja <= ecart(charge)):
            return None
        return Correction(complet, charge["categorie"], charge["sous_categorie"])
