"""Lire un PDF (spec lot 8) : extraire son texte, reconnaître le document, en tirer les champs d'un formulaire."""
from __future__ import annotations

from .compteurs import EAU, ELECTRICITE
from .impots import DECHETS, IMPOT, TAXE_FONCIERE
from .texte import Lecteur

LECTEURS: tuple[Lecteur, ...] = (EAU, ELECTRICITE, TAXE_FONCIERE, IMPOT, DECHETS)


def reconnaitre(texte: str) -> Lecteur | None:
    """Le premier lecteur qui reconnaît le document ; None pour un document inconnu."""
    return next((lecteur for lecteur in LECTEURS if lecteur.reconnait(texte)), None)
