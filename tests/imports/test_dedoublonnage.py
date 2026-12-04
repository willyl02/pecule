from datetime import date

from pecule.imports.dedoublonnage import Deduplicateur

from fabrique import COURANT, banque, operation


def test_reference_connue_ignoree_sur_tout_le_journal(conn):
    operation(conn, "2025-06-01", "VIR ANCIEN", 1000, reference="ex123")           # bien avant toute fenêtre
    operation(conn, "2026-03-02", "VIREMENT LIVRET", -500, compte="Livret A", reference="EXAUTRE")
    d = Deduplicateur(conn, COURANT, date(2026, 4, 1), None)
    assert d.connue(banque(date(2026, 4, 3), "VIR NOUVEAU", 1000, " EX123 ")) == "reference"
    assert d.connue(banque(date(2026, 4, 3), "VIREMENT LIVRET", -500, "EXAUTRE")) is None  # autre compte
    nouvelle = banque(date(2026, 4, 4), "PRLV EXEMPLE", -100, "EX9")
    assert d.connue(nouvelle) is None
    d.ajouter(nouvelle)
    assert d.connue(banque(date(2026, 4, 20), "PRLV AUTRE", -300, "ex9")) == "reference"  # plus loin dans l'import


def test_denombrement_quatre_cafes_plus_un(conn):
    for _ in range(4):
        operation(conn, "2026-03-14", "CB CAFE DU PORT", -240)
    d = Deduplicateur(conn, COURANT, date(2026, 3, 1), date(2026, 3, 31))
    verdicts = [d.connue(banque(date(2026, 3, 14), " cb cafe du port ", -240)) for _ in range(5)]
    assert verdicts == ["denombrement"] * 4 + [None]


def test_denombrement_seulement_dans_le_recouvrement(conn):
    operation(conn, "2026-03-31", "CB BOULANGERIE", -110)
    operation(conn, "2026-04-01", "CB BOULANGERIE", -110)   # saisie à la main après la fin du dernier import
    operation(conn, "2026-03-10", "CB BOULANGERIE", -110)   # avant le début du fichier
    operation(conn, "2026-03-31", "CB REMBOURSEMENT", 110)
    d = Deduplicateur(conn, COURANT, date(2026, 3, 31), date(2026, 3, 31))
    assert d.connue(banque(date(2026, 3, 31), "CB BOULANGERIE", -110)) == "denombrement"
    assert d.connue(banque(date(2026, 3, 31), "CB BOULANGERIE", -110)) is None   # le 10/03 est hors fenêtre
    assert d.connue(banque(date(2026, 4, 1), "CB BOULANGERIE", -110)) is None    # au-delà de la fin précédente
    assert d.connue(banque(date(2026, 3, 31), "CB REMBOURSEMENT", -110)) is None  # le signe compte


def test_premier_ou_trou_aucune_fenetre(conn):
    operation(conn, "2026-03-31", "CB BOULANGERIE", -110)
    for fin in (None, date(2026, 3, 20)):
        d = Deduplicateur(conn, COURANT, date(2026, 3, 25), fin)
        assert d.connue(banque(date(2026, 3, 31), "CB BOULANGERIE", -110)) is None
