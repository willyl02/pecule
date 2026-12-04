import sys
from collections import Counter
from datetime import date
from pathlib import Path

from pecule.demo.foyer import FoyerFictif
from pecule.imports.releves import reconnaitre

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from verifier_donnees import _lire_mots, mots_interdits  # noqa: E402


def test_foyer_deterministe():
    assert FoyerFictif() == FoyerFictif(1)
    assert FoyerFictif(1).releves(date(2026, 3, 1), date(2026, 3, 31)) == FoyerFictif(1).releves(date(2026, 3, 1), date(2026, 3, 31))
    assert FoyerFictif(2).operations != FoyerFictif(1).operations


def test_foyer_sans_mot_interdit(tmp_path):
    foyer = FoyerFictif()
    texte = repr(vars(foyer)) + "".join(c.decode("utf-8-sig", errors="replace") if n == "Download.csv" else c.decode("cp1252")
                                        for n, c in foyer.releves(date(2026, 1, 1), date(2026, 11, 30)))
    fichier = tmp_path / "foyer.txt"
    fichier.write_text(texte, encoding="utf-8")
    assert mots_interdits([fichier], _lire_mots()) == []


def test_foyer_plausible():
    foyer = FoyerFictif()
    ops = foyer.operations
    assert {c["nature"] for c in foyer.comptes} >= {"courant", "carte", "epargne"}
    assert {c["numero_carte"] for c in foyer.comptes if c["nature"] == "carte"} == {"1111", "2222"}
    assert next(c for c in foyer.comptes if c["nature"] == "courant")["numero_compte"] == "00000000001"
    assert all(o["date"].startswith("2026-") for o in ops)
    assert any(o["libelle"].startswith("DEBIT DIFFERE CARTE 1111") and o["budget"] == 0 for o in ops)
    assert any(o["libelle"].startswith("PAYPAL") for o in ops) and foyer.paypal
    cafes = Counter((o["date"], o["libelle"], o["montant"]) for o in ops if "CAFE" in o["libelle"])
    assert max(cafes.values()) == 4
    assert any(o["categorie"] == "À classer" for o in ops)
    assert any(o["commentaire"].startswith("Achat carte 1111 - ") for o in ops)


def test_reglement_de_carte_egal_aux_achats():
    foyer = FoyerFictif()
    carte = next(c["nom"] for c in foyer.comptes if c["numero_carte"] == "1111")
    for reglement in (o for o in foyer.operations if o["libelle"] == "DEBIT DIFFERE CARTE 1111"):
        achats = sum(o["montant"] if o["type"] == "Dépense" else -o["montant"] for o in foyer.operations
                     if o["compte"] == carte and o["date_reglement"] == reglement["date"])
        assert achats == reglement["montant"]


def test_releves_relus_donnent_le_journal():
    foyer = FoyerFictif()
    fichiers = foyer.releves(date(2026, 3, 1), date(2026, 3, 31))
    releves = {r.source: r for r in (reconnaitre(n, c) for n, c in fichiers)}
    assert set(releves) == {"Compte 00000000001", "Carte 1111", "Carte 2222", "PayPal"}
    attendu = sum(1 for o in foyer.operations if o["date"].startswith("2026-03") and o["compte"] == "Compte courant")
    assert len(releves["Compte 00000000001"].lignes) == attendu
    assert all(date(2026, 3, 1) <= l.date <= date(2026, 3, 31) for r in releves.values() for l in r.lignes)


def test_fixture_foyer_ecrit_les_referentiels(conn, foyer):
    from pecule import classement, referentiels
    categories = referentiels.lister_categories(conn)
    assert [c["nom"] for c in categories] == [c["nom"] for c in foyer.categories]
    assert [s["nom"] for s in categories[0]["sous_categories"]] == foyer.categories[0]["sous_categories"]
    assert referentiels.compte_pour_carte(conn, "1111") == "Carte 1111 (Personne A)"
    assert referentiels.compte_courant(conn, "00000000001") == "Compte courant"
    assert len(referentiels.lister_periodicites(conn)) == len(foyer.periodicites)
    assert len(referentiels.lister_hypotheses(conn)) == len(foyer.hypotheses)
    assert len(classement.lister_regles(conn)) == len(foyer.regles)
    assert not any(r["hors_liste"] for r in classement.lister_regles(conn) + classement.lister_correspondances(conn))
    assert classement.charger_classeur(conn).classer("PHARMACIE EXEMPLE", "Sante", "Pharmacie") == ("Santé", "Pharmacie")
