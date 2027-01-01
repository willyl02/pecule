"""Les relevés de la banque pour les livrets : leurs mouvements remplacent ceux du journal, le solde vu à la banque fait
foi (docs/reference/epargne.md). Données inventées."""
from datetime import date

import pytest

from pecule import epargne, referentiels, releves_livrets
from pecule.imports import pipeline

CAT = "Épargne & placements"
ENTETE = ("Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;Type operation;"
          "Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation\n")
JOUR = date(2027, 1, 1)


def _csv(*lignes):
    return (ENTETE + "".join(f"{j};{lib};{lib};;;Virement;X;Y;{m if m.startswith('-') else ''};{'' if m.startswith('-') else m};"
                             f"{j};{j};0\n" for j, lib, m in lignes)).encode()


ANNEE = "operations_00000000042_01012026_01012027.csv"
MOUVEMENTS = _csv(("18/12/2026", "VIR SEPA EXEMPLE", "+15,00"), ("09/09/2026", "VIREMENT INTERNE", "-200,00"),
                  ("13/04/2026", "VIR. DE LIVRET EXEMPLE", "+60,00"), ("18/03/2026", "VIR SEPA EXEMPLE", "+15,00"))


@pytest.fixture
def base(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(releves_livrets.sauvegardes, "sauvegarder", lambda *a: tmp_path / "copie.db")
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom=CAT, type="Revenu / Dépense", nature="Épargne",
                                             budget_variable=False)
    for nom in ("Livret A", "Livret B"):
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    referentiels.enregistrer_hypothese(conn, None, cle="taux_livret_a", libelle="Taux du livret", valeur=0.02, commentaire="")
    return conn


def _livret(conn, sous_categorie="Livret A"):
    return epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie=CAT, sous_categorie=sous_categorie)


def _journal(conn, jour, montant, sous_categorie="Livret A"):
    conn.execute("INSERT INTO operations (date, type, montant, categorie, sous_categorie, libelle) VALUES (?, 'Dépense', ?, ?, ?,"
                 " 'VIR LIVRET')", (jour, montant, CAT, sous_categorie))


def _importer(conn, livret, contenu=MOUVEMENTS, nom=ANNEE, **solde):
    lu = releves_livrets.preparer(conn, [(nom, contenu)])
    return releves_livrets.executer(conn, None, lu["id"], [{"livret_id": livret, **solde}], JOUR)


def _un(conn, annee=2026):
    return epargne.calculer(conn, annee)["livrets"][0]


def test_la_banque_remplace_le_journal_et_le_solde_vu_donne_les_interets(base):
    l = _livret(base)
    _journal(base, "2026-03-17", 1500)                 # le même virement, vu du compte courant
    _journal(base, "2026-12-18", 1500)
    epargne.regler_solde_a_date(base, None, l, date="2026-12-11", solde=5100)
    assert _un(base)["solde_debut"] == 3600            # il manque 60 € reçus et 200 € partis : 1er janvier faux
    assert _importer(base, l, solde=6740, date="2027-01-01") == [{"livret_id": l, "nouvelles": 4, "connues": 0}]
    x = _un(base)
    assert (x["solde_debut"], x["versements"], x["retraits"], x["solde_estime"]) == (17600, 9000, 20000, 6600)
    assert (x["interets"], x["interets_reels"], x["solde_fin"]) == (140, True, 6740)
    assert (x["solde_releve"], x["origine_releve"], x["ecart"]) == (6740, "vu le 01/01", 0)
    assert x["releve_jusqu_au"] == "2027-01-01"
    y = _un(base, 2027)
    assert (y["solde_debut"], y["solde_estime"], y["origine_debut"]) == (6740, 6740, "déduit du 01/01")
    livret = epargne.livrets_avec_flux(base)[0]
    assert epargne.solde_livret_au(base, livret, date(2026, 12, 31), 0.02) == 6740
    t = epargne.tableau_livret(base, l, 2026, aujourdhui=JOUR)
    assert [(m["date"], m["type"], m["montant"]) for m in t["mouvements"]] == [
        ("2026-12-18", "Dépense", 1500), ("2026-09-09", "Revenu", 20000), ("2026-04-13", "Dépense", 6000),
        ("2026-03-18", "Dépense", 1500)]


def test_relire_le_meme_releve_ne_double_rien(base):
    l = _livret(base)
    _importer(base, l)
    assert _importer(base, l) == [{"livret_id": l, "nouvelles": 0, "connues": 4}]
    assert base.execute("SELECT count(*) FROM livrets_mouvements").fetchone()[0] == 4
    assert base.execute("SELECT count(*) FROM livrets_releves").fetchone()[0] == 1
    # une ligne disparue du relevé de la banque disparaît aussi
    _importer(base, l, _csv(("18/12/2026", "VIR SEPA EXEMPLE", "+15,00")))
    assert _un(base)["versements"] == 1500


def test_le_journal_reprend_apres_le_releve(base):
    l = _livret(base)
    _importer(base, l)
    _journal(base, "2027-01-20", 1500)
    assert _un(base, 2027)["versements"] == 1500


def test_un_releve_vide_est_une_bonne_nouvelle(base):
    l = _livret(base)
    _journal(base, "2026-06-12", 99900)
    lu = releves_livrets.preparer(base, [(ANNEE, ENTETE.encode())])
    assert lu["fichiers"][0]["mouvements"] == 0 and lu["fichiers"][0]["erreur"] is None
    _importer(base, l, ENTETE.encode(), solde=510, date="2027-01-01")
    x = _un(base)
    assert (x["versements"], x["solde_fin"], x["origine_debut"]) == (0, 510, "déduit du 31/12")
    assert x["solde_debut"] == 500                     # 5,00 € à 2 % font 5,10 €


def test_interets_credites_par_la_banque(base):
    l = _livret(base)
    _importer(base, l, _csv(("02/01/2027", "INTERETS 2026", "+2,50"), ("12/06/2026", "VIR SEPA EXEMPLE", "+50,00")),
              "operations_00000000042_01012026_05012027.csv", solde=15250, date="2027-01-05")
    x = _un(base)
    assert (x["versements"], x["interets"], x["interets_reels"]) == (5000, 250, True)
    assert _un(base, 2027)["solde_debut"] == 15250 and _un(base, 2027)["versements"] == 0


def test_le_solde_releve_ouvre_l_annee_suivante(base):
    l = _livret(base)
    epargne.regler_soldes(base, None, l, 2026, solde_debut=100000, solde_releve=103500)
    assert (_un(base, 2027)["solde_debut"], _un(base, 2027)["origine_debut"]) == (103500, "relevé au 31/12")
    epargne.regler_solde_a_date(base, None, l, date="2026-12-10", solde=100000)
    assert _un(base, 2027)["solde_debut"] == 103500
    epargne.regler_solde_a_date(base, None, l, date="2027-02-10", solde=90000)
    assert _un(base, 2027)["solde_debut"] == 90000


def test_controle_d_attribution_ne_double_pas_la_banque(base):
    l, b = _livret(base), _livret(base, "Livret B")
    _journal(base, "2026-03-17", 1500, sous_categorie="")      # au journal sans sous-catégorie, mais connu de la banque
    _importer(base, l)
    r = epargne.calculer(base, 2026)
    assert (r["a_reclasser"], r["attribue"]) == (1500, 0)
    assert r["estime_aujourd_hui"] == r["totaux"]["solde_estime"] + 1500       # le livret B n'a pas de relevé
    _importer(base, b, ENTETE.encode(), "operations_00000000043_01012026_01012027.csv")
    r = epargne.calculer(base, 2026)
    assert r["estime_aujourd_hui"] == r["totaux"]["solde_estime"]


def test_reconnu_au_releve_suivant_et_oubliable(base):
    l, b = _livret(base), _livret(base, "Livret B")
    _importer(base, b)
    assert releves_livrets.preparer(base, [(ANNEE, MOUVEMENTS)])["fichiers"][0]["livret_id"] == b
    _importer(base, l)                                          # finalement c'était l'autre : le numéro change de livret
    assert releves_livrets.preparer(base, [(ANNEE, MOUVEMENTS)])["fichiers"][0]["livret_id"] == l
    releves_livrets.oublier(base, None, b)
    assert epargne.calculer(base, 2026)["livrets"][1]["versements"] == 0
    assert releves_livrets.livret_du_numero(base, "42")["id"] == l


def test_refus(base):
    l = _livret(base)
    with pytest.raises(ValueError, match="au moins un"):
        _importer(base, None)
    with pytest.raises(ValueError, match="expiré"):
        releves_livrets.executer(base, None, "inconnu", [], JOUR)
    lu = releves_livrets.preparer(base, [(ANNEE, MOUVEMENTS), (ANNEE.replace("42", "43"), MOUVEMENTS)])
    with pytest.raises(ValueError, match="même livret"):
        releves_livrets.executer(base, None, lu["id"], [{"livret_id": l}] * 2, JOUR)
    assert "illisible" in releves_livrets.preparer(base, [(ANNEE, _csv(("18/12/2026", "X", "+1a,00")))])["fichiers"][0]["erreur"]
    base.execute("INSERT INTO comptes (nom, nature, numero_compte) VALUES ('Compte Exemple', 'courant', '42')")
    assert "Compte Exemple" in releves_livrets.preparer(base, [(ANNEE, MOUVEMENTS)])["fichiers"][0]["erreur"]


def test_page_importer_un_livret_ne_va_jamais_au_journal(base, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline.sauvegardes, "sauvegarder", lambda *a: tmp_path / "copie.db")
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant')")
    compte = pipeline.preparer(base, [("operations_00000000001_01012026_01012027.csv", MOUVEMENTS)])
    pipeline.executer(base, None, compte.id)
    n = base.execute("SELECT count(*) FROM operations").fetchone()[0]
    inconnu = pipeline.preparer(base, [(ANNEE, MOUVEMENTS)])                    # un numéro jamais vu : pas le compte
    assert inconnu.fichiers[0].question and inconnu.fichiers[0].destination is None
    l = _livret(base)
    _importer(base, l)
    lu = pipeline.preparer(base, [(ANNEE, MOUVEMENTS)])
    assert (lu.fichiers[0].genre, lu.fichiers[0].compte, lu.fichiers[0].connues) == ("livret", "Personne A", 4)
    pipeline.executer(base, None, lu.id)
    assert base.execute("SELECT count(*) FROM operations").fetchone()[0] == n
    assert base.execute("SELECT count(*) FROM imports").fetchone()[0] == 1
