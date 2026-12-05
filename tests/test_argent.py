from decimal import Decimal

import pytest

from pecule.argent import diviser, en_centimes, en_euros


@pytest.mark.parametrize("texte, attendu", [
    ("1 234,56", 123456), ("-12.5", -1250), ("1.234,56", 123456), ("1,234.56", 123456),
    ("12 €", 1200), ("\xa03,10", 310), ('"-0,99"', -99), (12.345, 1235), (0.1 + 0.2, 30), ("", None)])
def test_en_centimes(texte, attendu):
    assert en_centimes(texte) == attendu


@pytest.mark.parametrize("valeur, attendu", [
    (None, None), ("   ", None), (12, 1200), (Decimal("-0.005"), -1), ("0,005", 1), ("+7", 700),
    ("1 000,00", 100000)])
def test_en_centimes_autres_entrees(valeur, attendu):
    assert en_centimes(valeur) == attendu


def test_en_centimes_refuse_un_texte_qui_n_est_pas_un_nombre():
    with pytest.raises(ValueError):
        en_centimes("douze")


def test_en_euros():
    assert en_euros(123456) == "1\xa0234,56\xa0€" and en_euros(-5) == "-0,05\xa0€"


def test_en_euros_avec_signe():
    assert en_euros(1200, signe=True) == "+12,00\xa0€"
    assert en_euros(-123456789, signe=True) == "-1\xa0234\xa0567,89\xa0€"
    assert en_euros(0, signe=True) == "0,00\xa0€"


@pytest.mark.parametrize("texte", ["nan", "NaN", "inf", "-Infinity", "sNaN"])
def test_pas_de_montant_infini_ni_nan(texte):
    with pytest.raises(ValueError):
        en_centimes(texte)


def test_diviser_arrondit_comme_excel():
    """ARRONDI(total / n ; 2) : au centime, la moitié s'éloigne de zéro."""
    assert diviser(10000, 3) == 3333
    assert diviser(1000, 8) == 125
    assert diviser(5, 2) == 3
    assert diviser(-5, 2) == -3
    assert diviser(-10000, 3) == -3333
    assert diviser(0, 12) == 0


def test_arrondir_au_pas():
    from pecule.argent import arrondir
    assert arrondir(Decimal("2.5")) == 3 and arrondir(Decimal("-2.5")) == -3 and arrondir(Decimal("2.49")) == 2
    assert arrondir(Decimal(12350), 100) == 12400 and arrondir(Decimal(12349), 100) == 12300
    assert arrondir(Decimal(-12350), 100) == -12400


def test_produit():
    from pecule.argent import produit
    assert produit(200000, 0.2, pas=100) == 40000
    assert produit(23500, 1.03) == 24205
    assert produit(1000, 1.05, 1.1) == 1155
    assert produit(333, 0.5) == 167   # 166,5 → 167 : la moitié s'éloigne de zéro
