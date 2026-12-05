"""Le relevé PayPal affiché : lignes de l'année, filtre de nature, correspondances bancaires, synthèse
(docs/reference/cartes-paypal.md § 2). Données inventées."""
import pytest

from pecule import paypal


@pytest.fixture
def releve(conn):
    lignes = [
        ("2026-03-10", "09:00:00", "Boutique Exemple", "Achat", -2500, "A1", None, None),
        ("2026-03-10", "09:00:01", "Boutique Exemple", "Prélèvement bancaire", 2500, "A1", "2026-03-12", 2),
        ("2026-04-02", "18:30:00", "Librairie Exemple", "Prélèvement bancaire", 1200, "B2", None, None),
        ("2026-05-20", "11:15:00", "Boutique Exemple", "Remboursement", 1000, "C3", None, None),
        ("2025-12-28", "10:00:00", "Ancienne Exemple", "Achat", -900, "D4", None, None),
    ]
    for date, heure, marchand, nature, montant, numero, correspondance, ecart in lignes:
        conn.execute("INSERT INTO paypal (date, heure, marchand, nature, montant, numero, etat, categorie,"
                     " correspondance_date, ecart_jours) VALUES (?, ?, ?, ?, ?, ?, 'Terminé', 'Loisirs', ?, ?)",
                     (date, heure, marchand, nature, montant, numero, correspondance, ecart))
    return conn


def test_lister_exemple(releve):
    r = paypal.lister(releve, 2026)
    assert r["natures"] == list(paypal.NATURES)
    assert [(l["date"], l["nature"]) for l in r["lignes"]] == [
        ("2026-05-20", "Remboursement"), ("2026-04-02", "Prélèvement bancaire"),
        ("2026-03-10", "Prélèvement bancaire"), ("2026-03-10", "Achat")]
    apparie = r["lignes"][2]
    assert (apparie["marchand"], apparie["montant"], apparie["correspondance_date"], apparie["ecart_jours"],
            apparie["apparie"]) == ("Boutique Exemple", 2500, "2026-03-12", 2, True)
    assert r["lignes"][1]["apparie"] is False
    assert r["lignes"][0]["apparie"] is None and r["lignes"][3]["apparie"] is None
    assert set(r["lignes"][0]) == {"id", "date", "heure", "marchand", "nature", "etat", "montant", "categorie",
                                   "sous_categorie", "correspondance_date", "ecart_jours", "apparie"}
    assert r["synthese"] == {"achats": 1, "total_achats": 2500, "prelevements": 2, "apparies": 1,
                             "non_apparies": 1, "remboursements": 1000}


def test_filtre_de_nature_garde_la_synthese(releve):
    r = paypal.lister(releve, 2026, "Achat")
    assert [l["nature"] for l in r["lignes"]] == ["Achat"]
    assert r["synthese"]["prelevements"] == 2


def test_nature_inconnue_refusee(releve):
    with pytest.raises(ValueError, match="Nature"):
        paypal.lister(releve, 2026, "Cadeau")


def test_autre_annee_exclue(releve):
    r = paypal.lister(releve, 2025)
    assert [l["marchand"] for l in r["lignes"]] == ["Ancienne Exemple"]
    assert r["synthese"]["total_achats"] == 900


def test_paypal_vide(conn):
    assert paypal.lister(conn, 2026) == {"natures": list(paypal.NATURES), "lignes": [], "synthese": {
        "achats": 0, "total_achats": 0, "prelevements": 0, "apparies": 0, "non_apparies": 0, "remboursements": 0}}
