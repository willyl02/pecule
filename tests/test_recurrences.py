"""Récurrences détectées : repérer les dépenses qui reviennent et les reporter dans les charges
(docs/reference/recurrent.md § 4)."""
from datetime import date

import pytest

from pecule import personnes, recurrences, recurrent


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, 1, 0)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, jour, libelle, montant, *, categorie="Loisirs", sous_categorie="Abonnements", type="Dépense",
        recurrente=0, budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, recurrente,"
                 " budget) VALUES (?, ?, ?, ?, ?, ?, 'Compte courant', ?, ?)",
                 (jour, type, categorie, sous_categorie, libelle, montant, recurrente, budget))


def _abonnement(conn):
    for jour in ("2026-01-05", "2026-02-04", "2026-03-05", "2026-04-06"):
        _op(conn, jour, "ABONNEMENT EXEMPLE", 999)


def test_exemple_abonnement(conn, qui):
    _abonnement(conn)
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.nombre, g.montant, g.jour, g.periodicite, g.categorie, g.premier_mois) == (
        "ABONNEMENT EXEMPLE", 4, 999, 5, "Mensuel", "Loisirs", 4)
    assert len(g.operations) == 4


def test_moins_de_trois_lignes_ignore(conn, qui):
    _op(conn, "2026-01-05", "ABONNEMENT EXEMPLE", 999)
    _op(conn, "2026-02-05", "ABONNEMENT EXEMPLE", 999)
    assert recurrences.detecter(conn) == []


def test_ecart_irregulier_ignore(conn, qui):
    for jour in ("2026-01-05", "2026-01-20", "2026-03-30", "2026-04-02"):
        _op(conn, jour, "CB MAGASIN EXEMPLE", 2000)
    assert recurrences.detecter(conn) == []


def test_revenus_ignores_et_trimestriel(conn, qui):
    for jour in ("2026-01-12", "2026-04-11", "2026-07-12", "2026-10-13"):
        _op(conn, jour, " assurance exemple ", 9000)
        _op(conn, jour, "VIR REMBOURSEMENT", 9000, type="Revenu")
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.periodicite, g.jour, g.premier_mois) == ("ASSURANCE EXEMPLE", "Trimestriel", 12, 10)


def test_mediane_paire_et_jour_le_plus_petit_a_egalite(conn, qui):
    for jour, montant in (("2026-01-03", 1000), ("2026-02-03", 1100), ("2026-03-08", 1201), ("2026-04-08", 1300)):
        _op(conn, jour, "CANTINE EXEMPLE", montant)
    [g] = recurrences.detecter(conn)
    assert g.montant == 1151 and g.jour == 3   # (1100 + 1201) / 2 arrondi ; jours 3 et 8 à égalité


def test_marquees_recurrentes_sans_periodicite_reguliere(conn, qui):
    _op(conn, "2026-03-15", "PRLV ASSOCIATION EXEMPLE", 3000, recurrente=1)
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.periodicite, g.nombre) == ("PRLV ASSOCIATION EXEMPLE", "Mensuel", 1)


def test_fenetre_de_douze_mois(conn, qui):
    for jour in ("2025-01-05", "2025-02-05", "2025-03-05"):
        _op(conn, jour, "ANCIEN ABONNEMENT", 500)
    _abonnement(conn)
    assert [g.libelle for g in recurrences.detecter(conn)] == ["ABONNEMENT EXEMPLE"]


def _charge(conn, qui, libelle, libelle_bancaire="", montant=999, commentaire="", jour=5):
    return recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": libelle, "categorie": "Loisirs", "montant": montant, "periodicite": "Mensuel", "jour": jour,
        "libelle_bancaire": libelle_bancaire, "commentaire": commentaire})


def test_reconnait_par_libelle_bancaire(conn, qui):
    _abonnement(conn)
    i = _charge(conn, qui, "Mon abonnement", "abonnement ex", montant=899, jour=4)
    p = recurrences.plan(conn)
    [m] = p["a_mettre_a_jour"]
    assert m["charge_id"] == i and m["charge_libelle"] == "Mon abonnement"
    assert m["changements"] == {"montant": [899, 999], "jour": [4, 5]}
    assert p["a_creer"] == [] and p["laisses"] == [] and p["a_jour"] == []


def test_deja_a_jour(conn, qui):
    _abonnement(conn)
    _charge(conn, qui, "Mon abonnement", "ABONNEMENT EXEMPLE")
    assert [x["groupe"]["libelle"] for x in recurrences.plan(conn)["a_jour"]] == ["ABONNEMENT EXEMPLE"]


def test_libelle_bancaire_partage_laisse_de_cote(conn, qui):
    _abonnement(conn)
    _charge(conn, qui, "Contrat 1", "ABONNEMENT")
    _charge(conn, qui, "Contrat 2", "EXEMPLE")
    [l] = recurrences.plan(conn)["laisses"]
    assert l["groupe"]["libelle"] == "ABONNEMENT EXEMPLE" and "plusieurs charges" in l["raison"]


def test_echelonne_laisse_de_cote(conn, qui):
    for jour in ("2026-01-10", "2026-02-10", "2026-03-10"):
        _op(conn, jour, "PAIEMENT 3X MAGASIN EXEMPLE", 10000)
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance) VALUES"
                 " ('Magasin exemple', 30000, 3, '2026-01-10')")
    [l] = recurrences.plan(conn)["laisses"]
    assert "échelonné" in l["raison"]


def test_repli_sur_nom_ou_commentaire(conn, qui):
    _abonnement(conn)
    i = _charge(conn, qui, "abonnement exemple", montant=500)
    assert recurrences.plan(conn)["a_mettre_a_jour"][0]["charge_id"] == i
    conn.execute("DELETE FROM charges")
    j = _charge(conn, qui, "Streaming", commentaire="prélevé sous Abonnement exemple", montant=500)
    assert recurrences.plan(conn)["a_mettre_a_jour"][0]["charge_id"] == j


def test_a_creer(conn, qui):
    _abonnement(conn)
    [c] = recurrences.plan(conn)["a_creer"]
    assert c["charge"] == {"libelle": "Abonnement Exemple", "categorie": "Loisirs", "sous_categorie": "Abonnements",
                           "montant": 999, "periodicite": "Mensuel", "jour": 5, "projection": True,
                           "prevision": True, "libelle_bancaire": "ABONNEMENT EXEMPLE", "premier_mois": None,
                           "commentaire": f"Créée depuis le journal le {date.today():%d/%m/%Y}"}


def test_appliquer_seulement_les_choisis(conn, qui):
    _abonnement(conn)
    for jour in ("2026-01-08", "2026-02-08", "2026-03-08", "2026-04-08"):
        _op(conn, jour, "BOX EXEMPLE", 2999)
    assert recurrences.appliquer(conn, qui, ["BOX EXEMPLE"]) == {"mis_a_jour": 0, "crees": 1, "ignorees": 0}
    assert [c["libelle"] for c in recurrent.lister(conn, "charges")] == ["Box Exemple"]
    marquees = conn.execute("SELECT libelle, recurrente FROM operations GROUP BY libelle, recurrente").fetchall()
    assert sorted(tuple(r) for r in marquees) == [("ABONNEMENT EXEMPLE", 0), ("BOX EXEMPLE", 1)]
    _charge(conn, qui, "Abonnement", "ABONNEMENT EXEMPLE", montant=100)
    assert recurrences.appliquer(conn, qui, ["ABONNEMENT EXEMPLE"]) == {"mis_a_jour": 1, "crees": 0, "ignorees": 0}
    assert next(c for c in recurrent.lister(conn, "charges") if c["libelle"] == "Abonnement")["montant"] == 999


def test_appliquer_cree_la_periodicite_manquante(conn, qui):
    for jour in ("2026-01-20", "2026-07-20", "2027-01-20"):
        _op(conn, jour, "COTISATION EXEMPLE", 4000)
    recurrences.appliquer(conn, qui, ["COTISATION EXEMPLE"])
    p = conn.execute("SELECT occurrences, mois_consecutifs FROM periodicites WHERE nom = 'Semestriel'").fetchone()
    assert tuple(p) == (2, 0)
    c = recurrent.lister(conn, "charges")[0]
    assert (c["periodicite"], c["premier_mois"], c["cout_annuel"]) == ("Semestriel", 1, 8000)


def test_groupe_hors_budget_signale(conn, qui):
    """Un règlement de carte (hors budget) revient tous les mois : proposé, mais signalé « hors budget » — ses achats
    sont déjà comptés un par un, en faire une charge les compterait deux fois."""
    for jour in ("2026-01-03", "2026-02-03", "2026-03-03"):
        _op(conn, jour, "DEBIT DIFFERE CARTE EXEMPLE", 21000, categorie="Banque", sous_categorie="", budget=0)
    _abonnement(conn)
    groupes = {g["groupe"]["libelle"]: g["groupe"] for g in recurrences.plan(conn)["a_creer"]}
    assert groupes["DEBIT DIFFERE CARTE EXEMPLE"]["hors_budget"] is True
    assert groupes["ABONNEMENT EXEMPLE"]["hors_budget"] is False


def test_meme_rythme_garde_la_periodicite(conn, qui):
    """Le journal ne mesure que l'écart entre deux lignes : il ne distingue pas « Mensuel (10 mois) » de « Mensuel »."""
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel (10 mois)', 10, 1, 1)")
    for mois in range(1, 11):
        _op(conn, f"2026-{mois:02d}-15", "PRLV TAXE EXEMPLE", 8150, categorie="Impôts", sous_categorie="")
    i = recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": "Taxe exemple", "categorie": "Impôts", "montant": 8000, "periodicite": "Mensuel (10 mois)",
        "jour": 15, "libelle_bancaire": "PRLV TAXE EXEMPLE"})
    [m] = recurrences.plan(conn)["a_mettre_a_jour"]
    assert m["charge_id"] == i and m["changements"] == {"montant": [8000, 8150]}
    recurrences.appliquer(conn, qui, ["PRLV TAXE EXEMPLE"])
    assert conn.execute("SELECT periodicite FROM charges WHERE id = ?", (i,)).fetchone()[0] == "Mensuel (10 mois)"


def test_autre_rythme_change_la_periodicite(conn, qui):
    _abonnement(conn)
    conn.execute("UPDATE periodicites SET premier_mois = 1 WHERE nom = 'Trimestriel'")
    i = recurrent.enregistrer(conn, qui, "charges", id=None, champs={
        "libelle": "Mon abonnement", "categorie": "Loisirs", "montant": 999, "periodicite": "Trimestriel", "jour": 5,
        "libelle_bancaire": "ABONNEMENT EXEMPLE"})
    [m] = recurrences.plan(conn)["a_mettre_a_jour"]
    assert m["charge_id"] == i and m["changements"] == {"periodicite": ["Trimestriel", "Mensuel"]}


# --- les charges annuelles et semestrielles -------------------------------------------------------------------------

def test_charge_annuelle_vue_deux_fois(conn, qui):
    _op(conn, "2025-03-10", "PRLV ASSUREUR EXEMPLE", 20000)
    _op(conn, "2026-03-12", "PRLV ASSUREUR EXEMPLE", 21000)
    _op(conn, "2026-12-20", "AUTRE CHOSE", 100)
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.nombre, g.periodicite, g.montant, g.jour, g.premier_mois) == (
        "PRLV ASSUREUR EXEMPLE", 2, "Annuel", 21000, 12, 3)            # le dernier montant, pas la médiane
    recurrences.appliquer(conn, qui, ["PRLV ASSUREUR EXEMPLE"])
    [c] = conn.execute("SELECT montant, periodicite, premier_mois, jour FROM charges").fetchall()
    assert tuple(c) == (21000, "Annuel", 3, 12)
    assert [x["charge_libelle"] for x in recurrences.plan(conn)["a_jour"]] == ["Prlv Assureur Exemple"]


def test_charge_semestrielle_dont_la_reference_change(conn, qui):
    for jour, ref in (("2025-06-15", "REF 884512"), ("2025-12-15", "REF 991207"), ("2026-06-16", "REF 103355")):
        _op(conn, jour, f"PRLV SEPA {ref} EAU EXEMPLE 15/06/26", 9000)
    _op(conn, "2026-10-01", "AUTRE CHOSE", 100)
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.nombre, g.periodicite, g.premier_mois) == ("EAU EXEMPLE", 3, "Semestriel", 6)


def test_deux_achats_a_un_an_d_ecart_ne_font_pas_une_charge(conn, qui):
    _op(conn, "2025-03-10", "CB MAGASIN EXEMPLE", 2000)
    _op(conn, "2026-03-12", "CB MAGASIN EXEMPLE", 9000)                  # pas le même montant
    for jour in ("2025-04-01", "2025-07-01", "2026-04-02"):              # d'autres achats entre les deux
        _op(conn, jour, "CB BOUTIQUE EXEMPLE", 3000)
    _op(conn, "2023-12-30", "PRLV CLUB EXEMPLE", 8000)                   # arrêtée : rien depuis deux ans
    _op(conn, "2024-12-30", "PRLV CLUB EXEMPLE", 8000)
    _op(conn, "2026-12-20", "AUTRE CHOSE", 100)
    assert recurrences.detecter(conn) == []


def test_une_reference_seule_ne_regroupe_rien(conn, qui):
    _op(conn, "2025-03-10", "PRLV SEPA 123456", 2000)
    _op(conn, "2026-03-12", "PRLV SEPA 654321", 2000)
    assert recurrences.detecter(conn) == []


def test_charge_mensuelle_dont_la_reference_change(conn, qui):
    for m in range(1, 7):
        _op(conn, f"2026-{m:02d}-08", f"PRLV SEPA BOX EXEMPLE REF{m * 7919}", 3000)
        _op(conn, f"2026-{m:02d}-{m * 4:02d}", f"CB MARCHE EXEMPLE {m * 7919}", 1000 * m)      # montants et dates au hasard
    [g] = recurrences.detecter(conn)
    assert (g.libelle, g.nombre, g.periodicite, g.montant, g.jour) == ("BOX EXEMPLE", 6, "Mensuel", 3000, 8)


def test_ne_plus_proposer(conn, qui):
    _abonnement(conn)
    assert recurrences.appliquer(conn, qui, [], ignorer=["Abonnement Exemple"]) == {"mis_a_jour": 0, "crees": 0, "ignorees": 1}
    p = recurrences.plan(conn)
    assert p["a_creer"] == [] and [x["groupe"]["libelle"] for x in p["ignores"]] == ["ABONNEMENT EXEMPLE"]
    assert recurrences.appliquer(conn, qui, ["ABONNEMENT EXEMPLE"])["crees"] == 0
    recurrences.appliquer(conn, qui, [], reproposer=["ABONNEMENT EXEMPLE"])
    p = recurrences.plan(conn)
    assert p["ignores"] == [] and len(p["a_creer"]) == 1
