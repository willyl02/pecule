from datetime import date

import pytest

from pecule.imports import lecture


def test_texte_utf8_avec_ou_sans_bom_sinon_windows_1252():
    assert lecture.texte("Opéré".encode("utf-8-sig")) == "Opéré"
    assert lecture.texte("Opéré".encode("utf-8")) == "Opéré"
    assert lecture.texte("Opéré €".encode("cp1252")) == "Opéré €"


@pytest.mark.parametrize("ligne, attendu", [
    ("a;b;c", ";"), ("a\tb\tc", "\t"), ("a,b,c", ","), ('"x;y",b,c', ","), ("a;b,c", ";"), ("abc", ";"), ("a\tb;c", ";")])
def test_separateur(ligne, attendu):
    assert lecture.separateur(ligne) == attendu


def test_decouper_avec_guillemets():
    assert lecture.decouper('a;"b;c";d', ";") == ["a", "b;c", "d"]
    assert lecture.decouper('"Boutique ""Exemple""",x', ",") == ['Boutique "Exemple"', "x"]
    assert lecture.decouper("a;;", ";") == ["a", "", ""]


@pytest.mark.parametrize("texte, attendu", [
    ("03/03/2026", date(2026, 3, 3)), ("3/3/2026", date(2026, 3, 3)), ("03/03/26", date(2026, 3, 3)),
    ("2026-03-03", date(2026, 3, 3)), ("03.03.2026", date(2026, 3, 3)), ("03-03-2026", date(2026, 3, 3)),
    ("2026-01-02 00:00:00", date(2026, 1, 2)), (" 05/01/2026 ", date(2026, 1, 5)),
    ("31/02/2026", None), ("", None), ("Date", None), ("2026/13/01", None), ("1/1/1", None)])
def test_date(texte, attendu):
    assert lecture.date(texte) == attendu
