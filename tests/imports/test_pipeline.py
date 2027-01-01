import calendar
from datetime import date

import pytest

from pecule import sauvegardes
from pecule.demo.releves import csv_carte, csv_compte, csv_paypal
from pecule.imports import pipeline
from pecule.imports.pipeline import executer, preparer
from pecule.sauvegardes import SauvegardeImpossible

from fabrique import banque, paypal

NUMERO = "00000000001"
MARS = (date(2026, 3, 1), date(2026, 3, 31))


def compter_operations(conn) -> int:
    return conn.execute("SELECT count(*) FROM operations").fetchone()[0]


def dix_lignes() -> list:
    """Six lignes avec référence, quatre sans (dont deux cafés identiques le même jour)."""
    return [banque(date(2026, 3, 2), "VIR SALAIRE EXEMPLE SA", 241837, "EXA1"),
            banque(date(2026, 3, 5), "PRLV CREDIT IMMO EXEMPLE", -84512, "EXA2"),
            banque(date(2026, 3, 6), "PRLV ASSURANCE EXEMPLE", -3845, "EXA3"),
            banque(date(2026, 3, 8), "PRLV ABONNEMENT BOX EXEMPLE", -2999, "EXA4"),
            banque(date(2026, 3, 12), "PRLV ABONNEMENT MOBILE EXEMPLE", -1299, "EXA5"),
            banque(date(2026, 3, 12), "PRLV ABONNEMENT MOBILE EXEMPLE", -1299, "EXA6"),
            banque(date(2026, 3, 14), "CB CAFE DU PORT", -240),
            banque(date(2026, 3, 14), "CB CAFE DU PORT", -240),
            banque(date(2026, 3, 21), "CB MARCHE EXEMPLE", -5230, cat="Alimentation"),
            banque(date(2026, 3, 30), "CB INCONNU EXEMPLE", -1500)]


def lever(exc):
    def f(*a, **k):
        raise exc
    return f


def test_meme_fichier_deux_fois_dans_le_meme_lot(conn, foyer, qui):
    fichier = csv_compte(NUMERO, *MARS, dix_lignes())
    apercu = preparer(conn, [fichier, fichier])
    assert [(f.statut, f.nouvelles, f.connues) for f in apercu.fichiers] == [("PREMIER", 10, 0), ("RECOUVREMENT", 0, 10)]
    assert apercu.fichiers[1].connues_par_reference == 6
    executer(conn, qui, apercu.id)
    assert compter_operations(conn) == 10
    apercu2 = preparer(conn, [fichier])
    assert apercu2.fichiers[0].nouvelles == 0 and apercu2.fichiers[0].connues == 10


def test_apercu_n_ecrit_rien(conn, foyer):
    apercu = preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes()), csv_carte("9999", *MARS, [])])
    f = apercu.fichiers[0]
    assert (f.genre, f.source, f.compte, f.debut, f.fin) == ("compte", f"Compte {NUMERO}", "Compte courant", *MARS)
    assert (f.nouvelles, f.a_classer, f.montant) == (10, 1, sum(abs(l.montant) for l in dix_lignes()))
    assert compter_operations(conn) == 0
    assert conn.execute("SELECT count(*) FROM imports").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM comptes WHERE nom = 'Carte 9999'").fetchone()[0] == 0


def test_import_refuse_sans_sauvegarde(conn, foyer, qui, monkeypatch):
    monkeypatch.setattr(sauvegardes, "sauvegarder", lever(SauvegardeImpossible("dossier introuvable")))
    with pytest.raises(SauvegardeImpossible):
        executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())]).id)
    assert compter_operations(conn) == 0


def test_sauvegarde_avant_import(conn, foyer, qui):
    r = executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())]).id)
    assert "avant-import" in r["sauvegarde"]
    import sqlite3
    assert sqlite3.connect(r["sauvegarde"]).execute("SELECT count(*) FROM operations").fetchone()[0] == 0


def test_trou_signale_dans_l_apercu(conn, foyer, qui):
    executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())]).id)
    f = preparer(conn, [csv_compte(NUMERO, date(2026, 4, 5), date(2026, 4, 30), [])]).fichiers[0]
    assert (f.statut, f.jours) == ("TROU", 4)
    f = preparer(conn, [csv_compte(NUMERO, date(2026, 3, 15), date(2026, 4, 30), [])]).fichiers[0]
    assert (f.statut, f.jours) == ("RECOUVREMENT", 17)


def test_import_ecrit_le_journal_des_imports(conn, foyer, qui):
    fichier = csv_compte(NUMERO, *MARS, dix_lignes())
    executer(conn, qui, preparer(conn, [fichier]).id)
    # un recouvrement : six lignes déjà là (deux par référence, quatre par décompte), une nouvelle
    lignes = dix_lignes()[4:] + [banque(date(2026, 3, 31), "CB BOULANGERIE DU COIN", -320)]
    r = executer(conn, qui, preparer(conn, [csv_compte(NUMERO, date(2026, 3, 12), date(2026, 4, 15), lignes)]).id)
    assert r["fichiers"][0]["nouvelles"] == 1
    imports = [dict(x) for x in conn.execute("SELECT * FROM imports ORDER BY id")]
    assert [(i["source"], i["debut"], i["fin"], i["lignes"], i["montant"]) for i in imports] == [
        (f"Compte {NUMERO}", "2026-03-01", "2026-03-31", 10, sum(abs(l.montant) for l in dix_lignes())),
        (f"Compte {NUMERO}", "2026-03-12", "2026-04-15", 1, 320)]
    assert imports[0]["remarque"] == "" and imports[0]["fichier"] == fichier[0]
    assert imports[1]["remarque"] == "6 lignes déjà présentes ignorées, dont 2 par référence"
    assert imports[1]["personne_id"] == qui
    op = conn.execute("SELECT import_id, cree_par, pointee, recurrente, budget FROM operations"
                      " WHERE libelle = 'CB BOULANGERIE DU COIN'").fetchone()
    assert tuple(op) == (imports[1]["id"], qui, 0, 0, 1)


def test_apercu_expire(conn, foyer, qui, monkeypatch):
    apercu = preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())])
    plus_tard = pipeline._horloge() + 31 * 60
    monkeypatch.setattr(pipeline, "_horloge", lambda: plus_tard)
    with pytest.raises(ValueError, match="expiré"):
        executer(conn, qui, apercu.id)
    assert compter_operations(conn) == 0


def test_apercu_ne_sert_qu_une_fois(conn, foyer, qui):
    apercu = preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())])
    executer(conn, qui, apercu.id)
    with pytest.raises(ValueError):
        executer(conn, qui, apercu.id)


def test_erreurs_dans_l_apercu_et_import_refuse(conn, qui):
    apercu = preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes()), ("notes.txt", b"rien")])
    assert NUMERO in apercu.fichiers[0].question              # aucun compte déclaré : il faut dire où il va
    assert "pas un relevé reconnu" in apercu.fichiers[1].erreur
    with pytest.raises(ValueError, match="erreur"):
        executer(conn, qui, apercu.id)
    with pytest.raises(ValueError, match="Choisis d'abord le compte"):
        executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, dix_lignes())]).id)
    assert compter_operations(conn) == 0


def test_ordre_compte_cartes_paypal(conn, foyer):
    fichiers = [csv_paypal([paypal(date(2026, 3, 10), "10:00:00", "Boutique Exemple", "Paiement express", -2500, "A")]),
                csv_carte("2222", *MARS, []), csv_compte(NUMERO, date(2026, 4, 1), date(2026, 4, 30), []),
                csv_carte("1111", *MARS, []), csv_compte(NUMERO, *MARS, [])]
    apercu = preparer(conn, fichiers)
    assert [(f.source, f.debut.month) for f in apercu.fichiers] == [
        (f"Compte {NUMERO}", 3), (f"Compte {NUMERO}", 4), ("Carte 1111", 3), ("Carte 2222", 3), ("PayPal", 3)]
    assert apercu.fichiers[1].statut == "CONTIGU"   # le fichier de mars, juste avant dans le lot, l'a avancé
    assert apercu.fichiers[4].montant == 2500


def test_le_foyer_importe_mois_par_mois_retrouve_son_journal(conn, foyer, qui):
    neutralises = 0
    for mois in range(1, 12):
        debut, fin = date(2026, mois, 1), date(2026, mois, calendar.monthrange(2026, mois)[1])
        apercu = preparer(conn, foyer.releves(debut, fin))
        assert all(f.erreur is None for f in apercu.fichiers)
        assert all(f.statut == ("PREMIER" if mois == 1 else "CONTIGU") for f in apercu.fichiers if f.genre != "paypal")
        r = executer(conn, qui, apercu.id)
        neutralises += r["neutralises"]
        assert r["ecarts"] == []
    champs = ("date", "type", "categorie", "sous_categorie", "libelle", "montant", "compte", "commentaire", "budget",
              "date_reglement", "reference")
    obtenues = sorted(tuple(r) for r in conn.execute(f"SELECT {', '.join(champs)} FROM operations"))
    attendues = sorted(tuple(o[c] for c in champs) for o in foyer.operations)
    assert obtenues == attendues
    assert neutralises == sum(1 for o in foyer.operations if "DEBIT DIFFERE" in o["libelle"])
    champs = ("date", "heure", "marchand", "nature", "type_paypal", "etat", "montant", "numero", "categorie",
              "sous_categorie", "correspondance_date", "ecart_jours")
    obtenues = sorted(tuple(r) for r in conn.execute(f"SELECT {', '.join(champs)} FROM paypal"))
    assert obtenues == sorted(tuple(p[c] for c in champs) for p in foyer.paypal)
    assert conn.execute("SELECT count(*) FROM imports").fetchone()[0] == len(foyer.imports)


def test_import_retrouve_un_remboursement_anticipe_surveille(conn, foyer, qui):
    from pecule import credits
    i = credits.enregistrer(conn, None, nom="Prêt Exemple", famille="consommation", restant_du=500000,
                            restant_au="2026-02-01", mensualite=20000, prochaine_date="2026-02-10",
                            libelle_bancaire="PRET EXEMPLE")
    a = credits.ajouter_anticipe(conn, None, i, date="2026-03-15", montant=150000, effet="duree", surveiller=True)
    lignes = dix_lignes() + [banque(date(2026, 3, 17), "REMB ANTICIPE PRET EXEMPLE", -150000)]
    r = executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, lignes)]).id)
    assert [(x["anticipe_id"], x["credit"], x["montant"]) for x in r["anticipes"]] == [(a, "Prêt Exemple", 150000)]


def _deux_abonnements(conn):
    """Une box à 40,00 € et un forfait à 10,00 € chez le même opérateur ; la banque simplifie parfois l'un en l'autre."""
    conn.executemany("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, sous_categorie, libelle_bancaire)"
                     " VALUES (?, ?, 'Mensuelle', 5, ?, ?, ?)",
                     [("Box", 4000, "Télécom", "Internet", "TELEBOX"), ("Forfait", 1000, "Télécom", "Mobile", "TELE MOBILE")])


def _importer_prelevement(conn, qui, montant, complet, reference="EXB1", simplifie="TELEBOX"):
    from dataclasses import replace
    ligne = replace(banque(date(2026, 3, 8), simplifie, montant, reference), libelle_complet=complet)
    r = executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, [ligne])]).id)
    return r["fichiers"][0]["nouvelles"], [tuple(x) for x in conn.execute("SELECT libelle, sous_categorie FROM operations")]


@pytest.mark.parametrize("reference", ["EXB1", ""])
def test_le_libelle_complet_corrige_la_banque(conn, foyer, qui, reference):
    _deux_abonnements(conn)
    assert _importer_prelevement(conn, qui, -1000, "PRLV Tele Mobile", reference) == (1, [("TELE MOBILE", "Mobile")])
    # le même relevé une seconde fois : rien de neuf
    assert _importer_prelevement(conn, qui, -1000, "PRLV Tele Mobile", reference) == (0, [("TELE MOBILE", "Mobile")])


@pytest.mark.parametrize("montant, complet", [
    (-4000, "PRLV Tele Mobile"),        # le montant de la box : la banque a raison
    (-1000, "PRLV Autre Exemple"),      # le libellé complet ne dit aucune charge
    (-1000, "PRLV Telebox Tele Mobile"),  # le libellé simplifié y est aussi : rien à corriger
    (-7000, "PRLV Tele Mobile"),        # aucun montant ne colle
    (1000, "VIR Tele Mobile"),          # un remboursement
    (-1000, "")])
def test_sinon_le_libelle_simplifie_reste(conn, foyer, qui, montant, complet):
    _deux_abonnements(conn)
    assert _importer_prelevement(conn, qui, montant, complet)[1][0][0] == "TELEBOX"


@pytest.mark.parametrize("a_la_main", [0, 1])
def test_redeposer_le_releve_corrige_une_ligne_deja_importee(conn, foyer, qui, a_la_main):
    assert _importer_prelevement(conn, qui, -1000, "PRLV Tele Mobile")[1][0][0] == "TELEBOX"     # charges pas encore déclarées
    conn.execute("UPDATE operations SET categorie = 'Divers', sous_categorie = 'Choix', classee_main = ?", (a_la_main,))
    _deux_abonnements(conn)
    n, ops = _importer_prelevement(conn, qui, -1000, "PRLV Tele Mobile")
    assert (n, ops) == (0, [("TELE MOBILE", "Choix" if a_la_main else "Mobile")])


def test_l_import_valide_un_virement_attendu(conn, foyer, qui):
    from pecule import epargne, virements
    compte = conn.execute("SELECT id FROM comptes WHERE nom = 'Compte courant'").fetchone()[0]
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne", sous_categorie="Livret")
    virements.ajouter(conn, None, de=f"livret:{livret}", vers=f"compte:{compte}", montant=20000, date="2026-03-09")
    r = executer(conn, qui, preparer(conn, [csv_compte(NUMERO, *MARS, [banque(date(2026, 3, 10), "VIR EXEMPLE", 20000, "EXV1")])]).id)
    assert [(v["de"], v["vers"], v["date"]) for v in r["virements"]] == [("Personne A", "Compte courant", "2026-03-10")]
