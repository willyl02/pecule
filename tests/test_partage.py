"""Partager une opération entre plusieurs catégories, sans que la banque (doublons, charges, pointage) n'y voie rien."""
from datetime import date

import pytest

from pecule import classement, journal, recurrences, surveillance
from pecule.imports.dedoublonnage import Deduplicateur
from pecule.imports.releves import LigneBanque
from test_a_venir import COMPTE, _loyer, _loyers_passes, _releve, qui  # noqa: F401


@pytest.fixture
def achat(conn, qui):
    _releve(conn, "2026-12-20")
    lot = conn.execute("SELECT max(id) FROM imports").fetchone()[0]
    return conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte,"
                        " reference, import_id, commentaire) VALUES ('2026-12-10', 'Dépense', 'Courses', '',"
                        " 'SUPERMARCHE EXEMPLE', 10000, ?, 'REF1', ?, 'note')", (COMPTE, lot)).lastrowid


PARTS = [{"categorie": "Courses", "montant": 6500}, {"categorie": "Logement", "sous_categorie": "Bricolage", "montant": 2500},
         {"categorie": "Sorties", "montant": 1000}]


def _tous(conn):
    return [(r["categorie"], r["montant"]) for r in conn.execute("SELECT * FROM operations ORDER BY id")]


def test_partager(conn, qui, achat):
    parts = journal.partager(conn, qui, achat, PARTS)
    assert [(p["categorie"], p["montant"], p["montant_releve"]) for p in parts] == [
        ("Courses", 6500, 10000), ("Logement", 2500, 10000), ("Sorties", 1000, 10000)]
    assert parts[0]["id"] == achat and {p["partage"] for p in parts} == {achat}
    assert all(p["date"] == "2026-12-10" and p["compte"] == COMPTE and not p["saisie"] and p["classee_main"]
               and p["commentaire"] == "note" for p in parts)
    r = journal.lister(conn, journal.Filtre(annee=2026))
    assert (r["total"], r["depenses"]) == (3, 10000)
    assert [tuple(x) for x in conn.execute("SELECT id, montant FROM releve")] == [(achat, 10000)]
    assert journal.lister(conn, journal.Filtre(texte="100,00"))["total"] == 3      # cherchée à son montant du relevé


def test_repartager_puis_annuler(conn, qui, achat):
    parts = journal.partager(conn, qui, achat, PARTS)
    journal.partager(conn, qui, parts[2]["id"], [{"categorie": "Sorties", "montant": 4000},   # depuis n'importe quelle part
                                                 {"categorie": "Courses", "montant": 6000}])
    assert _tous(conn) == [("Sorties", 4000), ("Courses", 6000)]
    seule = journal.annuler_partage(conn, qui, journal.parts(conn, achat)[1]["id"])
    assert (seule["id"], seule["montant"], seule["partage"], seule["montant_releve"]) == (achat, 10000, None, None)
    assert _tous(conn) == [("Sorties", 10000)]
    assert journal.parts(conn, achat) == [seule]


@pytest.mark.parametrize("parts, message", [
    ([{"categorie": "Courses", "montant": 10000}], "au moins deux"),
    ([{"categorie": "Courses", "montant": 6000}, {"categorie": "Sorties", "montant": 3000}], "10,00\u00a0€ restent"),
    ([{"categorie": "Courses", "montant": 9000}, {"categorie": "Sorties", "montant": 3000}], "20,00\u00a0€ de trop"),
    ([{"categorie": "Courses", "montant": 10000}, {"categorie": "Sorties", "montant": 0}], "supérieur à zéro"),
    ([{"categorie": "", "montant": 5000}, {"categorie": "Sorties", "montant": 5000}], "catégorie"),
])
def test_refus(conn, qui, achat, parts, message):
    with pytest.raises(ValueError, match=message):
        journal.partager(conn, qui, achat, parts)
    assert _tous(conn) == [("Courses", 10000)]


def test_une_part_ne_se_supprime_ni_ne_change_de_montant(conn, qui, achat):
    conn.execute("UPDATE operations SET import_id = NULL")                      # même saisie à la main
    parts = journal.partager(conn, qui, achat, PARTS)
    for id in (achat, parts[1]["id"]):
        with pytest.raises(ValueError, match="annule d'abord le partage"):
            journal.supprimer(conn, qui, id)
        with pytest.raises(ValueError, match="annule d'abord le partage"):
            journal.modifier(conn, qui, id, {"montant": 1})
    assert journal.modifier(conn, qui, parts[1]["id"], {"categorie": "Sorties"})["categorie"] == "Sorties"


def test_hors_budget_refuse(conn, qui, achat):
    conn.execute("UPDATE operations SET budget = 0")
    with pytest.raises(ValueError, match="hors budget"):
        journal.partager(conn, qui, achat, PARTS)


def test_pointer_une_part_pointe_tout(conn, qui, achat):
    parts = journal.partager(conn, qui, achat, PARTS)
    assert journal.pointer(conn, qui, [parts[1]["id"]], True) == 3
    assert conn.execute("SELECT count(*) FROM operations WHERE pointee = 1").fetchone()[0] == 3


def test_reimport_sans_doublon(conn, qui, achat):
    conn.execute("UPDATE operations SET reference = ''")
    journal.partager(conn, qui, achat, PARTS)
    jour = date(2026, 12, 10)
    ligne = LigneBanque(numero_ligne=1, date=jour, date_valeur=None, libelle="SUPERMARCHE EXEMPLE", montant=-10000, reference="",
                        cat_banque="", sc_banque="")
    dedup = Deduplicateur(conn, COMPTE, date(2026, 12, 1), date(2026, 12, 20))
    assert dedup.connue(ligne) == "denombrement" and dedup.connue(ligne) is None


def test_une_charge_partagee_reste_un_prelevement(conn, qui):
    charge = _loyer(conn, 5)
    _loyers_passes(conn)
    op = conn.execute("SELECT max(id) FROM operations").fetchone()[0]
    journal.partager(conn, qui, op, [{"categorie": "Logement", "montant": 70000}, {"categorie": "Courses", "montant": 10000}])
    siens = surveillance.rattacher(conn)[charge]
    assert [p["montant"] for p in siens] == [80000] * 3
    assert all(g.dernier_montant == 80000 for g in recurrences.detecter(conn) if hasattr(g, "dernier_montant"))


def test_le_reclassement_par_libelle_respecte_le_partage(conn, qui, achat):
    journal.partager(conn, qui, achat, PARTS)
    assert classement.apercu_reclassement(conn, mode="libelle", texte="SUPERMARCHE")["lignes"] == 0
