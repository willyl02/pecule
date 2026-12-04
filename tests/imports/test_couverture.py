from datetime import date

from pecule.imports import couverture as C

from fabrique import un_import


def test_couverture_cinq_statuts(conn):
    assert C.fin_precedente(conn, "Compte 00000000001") is None
    un_import(conn, "Compte 00000000001", "2026-02-01", "2026-02-28")
    un_import(conn, "Compte 00000000001", "2026-03-01", "2026-03-31")
    un_import(conn, "Carte 1111", "2026-04-01", "2026-05-31")
    fin = C.fin_precedente(conn, "compte 00000000001")
    assert fin == date(2026, 3, 31)
    assert C.statut(None, date(2026, 4, 1)) == ("PREMIER", 0)
    assert C.statut(fin, date(2026, 4, 1)) == ("CONTIGU", 0)
    assert C.statut(fin, date(2026, 3, 31)) == ("JOINTIF", 0)
    assert C.statut(fin, date(2026, 3, 15)) == ("RECOUVREMENT", 17)
    assert C.statut(fin, date(2026, 4, 5)) == ("TROU", 4)


def test_source_comparee_exactement(conn):
    un_import(conn, "Carte 1111", "2026-04-01", "2026-05-31")
    assert C.fin_precedente(conn, "Carte 11") is None
    assert C.fin_precedente(conn, "CARTE 1111") == date(2026, 5, 31)
