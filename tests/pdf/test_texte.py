"""Extraire le texte d'un PDF et lire les nombres français (spec lot 8 § 5). PDF inventés."""
import re

import pytest

from pecule.pdf import texte as T
from tests.pdf.fabrique import pdf


def test_extraire_un_pdf_invente():
    t = T.extraire(pdf(["FACTURE du 9 decembre 2025", "Total TTC        1 234,56 EUR", "\f", "Page deux exemple"]))
    assert "FACTURE du 9" in t and "1 234,56" in t and "Page deux exemple" in t and "\f" in t


def test_pdf_sans_texte():
    with pytest.raises(T.PdfSansTexte, match="ne contient pas de texte"):
        T.extraire(pdf([], image_seule=True))


def test_pdf_protege():
    with pytest.raises(T.PdfProtege, match="protégé"):
        T.extraire(pdf(["Un document secret exemple, assez long pour compter."], chiffre="mot-de-passe"))


def test_pdf_illisible():
    with pytest.raises(T.PdfIllisible, match="n'a pas pu être lu"):
        T.extraire(b"ceci n'est pas un pdf")


@pytest.mark.parametrize("texte", ["Total DISTRIBUTIONDEL'EAU  212,34", "Total  DISTRIBUTION  DE  L'EAU  212,34",
                                   "total distribution de l’eau 212,34"])
def test_motif_sans_espaces(texte):
    assert re.search(T.motif("Total DISTRIBUTION DE L'EAU"), texte, re.IGNORECASE)
    assert T.contient(texte, "Total DISTRIBUTION DE L'EAU", "212")
    assert T.apres(texte, "Total DISTRIBUTION DE L'EAU", T.NOMBRE) == "212,34"


def test_apres_absent():
    assert T.apres("rien ici", "Total TTC", T.NOMBRE) is None
    assert not T.contient("Total TTC", "Total TTC", "Index début")


@pytest.mark.parametrize("brut, centimes", [("1 234,56", 123456), ("1234,56 €", 123456), ("-64,21", -6421),
                                            ("287,00€", 28700), ("3 407", 340700), ("0,5", 50), ("1 234,56", 123456),
                                            ("abc", None), ("", None), (None, None)])
def test_montant(brut, centimes):
    assert T.montant(brut) == centimes


@pytest.mark.parametrize("brut, valeur", [("7,16%", 0.0716), ("30,00 %", 0.3), ("3,61 %", 0.0361), ("x", None)])
def test_taux(brut, valeur):
    assert T.taux(brut) == pytest.approx(valeur) if valeur is not None else T.taux(brut) is None


@pytest.mark.parametrize("brut, iso", [("09/12/2025", "2025-12-09"), ("09/12/25", "2025-12-09"),
                                       ("9 décembre 2025", "2025-12-09"), ("02 DÉC. 2026", "2026-12-02"),
                                       ("1er mars 2026", "2026-03-01"), ("06 OCT. 2026", "2026-10-06"),
                                       ("31/02/2026", None), ("hier", None)])
def test_date_fr(brut, iso):
    assert T.date_fr(brut) == iso


def test_entier():
    assert (T.entier("61 852"), T.entier("4213"), T.entier("abc")) == (61852, 4213, None)
