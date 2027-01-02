"""La banque d'abord : ses soldes font foi, ses opérations comptent en attendant leur relevé, et rien ne compte deux fois."""
from datetime import date, datetime, timedelta

import pytest

from fausse_banque import APPLICATION, BANQUE, il_y_a, installer, op, pem
from pecule import (
    a_venir, banque, banque_api, banque_journal, epargne, journal, mes_comptes, patrimoine, projection, qui_achete, rappel_import, virements,
)
from pecule.demo.releves import csv_compte
from pecule.imports import pipeline
from pecule.imports.releves import LigneBanque
from pecule.tableau_de_bord import enregistrer_rapprochement, rapprochement, solde_au

COURANT = "Compte courant"


@pytest.fixture
def service(monkeypatch, conn, foyer):
    banque._ATTENTES.clear()
    faux = installer(monkeypatch)
    banque_api.enregistrer_cle(f"{APPLICATION}.pem", pem())
    banque.commencer(conn, None, BANQUE, None)
    faux.id = banque.terminer(conn, code="abc", jeton=faux.dernier["state"])
    return faux


def _lire(conn, service, *operations, solde=None):
    service.operations["courant"] = list(operations)
    if solde is not None:
        service.soldes["courant"] = solde
    banque.lire(conn, service.id)


def _releve(conn, *lignes, compte=COURANT, debut=40, fin=0, avec_import=True):
    """Ce qu'un relevé importé écrit : ses lignes, puis le rapprochement."""
    nature = conn.execute("SELECT id, nature, numero_carte FROM comptes WHERE nom = ?", (compte,)).fetchone()
    source = f"Carte {nature['numero_carte']}" if nature["nature"] == "carte" else "Compte"
    id = conn.execute("INSERT INTO imports (date_import, source, debut, fin, fichier, compte_id) VALUES ('2026-01-01', ?, ?, ?, 'x.csv', ?)",
                      (source, il_y_a(debut).isoformat(), il_y_a(fin).isoformat(), nature["id"])).lastrowid if avec_import else None
    for jours, montant, libelle, *reste in lignes:
        categorie, sous_categorie = reste or ("À classer", "À classer")
        conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, import_id, categorie, sous_categorie, reference)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (il_y_a(jours).isoformat(), "Dépense" if montant < 0 else "Revenu", libelle,
                                                             abs(montant), compte, id, categorie, sous_categorie, f"REF{libelle}{jours}"))
    banque_journal.reporter(conn)


def _ligne_csv(jour, libelle, montant, reference):
    return LigneBanque(numero_ligne=2, date=jour, libelle=libelle, montant=montant, reference=reference, cat_banque="", sc_banque="",
                       date_valeur=None)


def _journal(conn):
    return [(r["libelle"], r["montant"], r["compte"], r["banque"] is not None) for r in conn.execute(
        "SELECT * FROM operations ORDER BY date, id")]


def _carte(conn, n=0):
    return conn.execute("SELECT nom FROM comptes WHERE nature = 'carte' ORDER BY id").fetchall()[n]["nom"]


def _solde(conn):
    return solde_au(conn, COURANT, date.max)


# ---------------------------------------------------------------------- soldes
def test_le_solde_est_celui_de_la_banque(conn, service):
    _releve(conn, (30, -1000, "ACHAT EXEMPLE"), (20, 5000, "VIR EXEMPLE"), fin=10)
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 100000)", (COURANT,))
    assert _solde(conn) == 104000
    _lire(conn, service, op(il_y_a(2), -900, "PRLV ASSURANCE EXEMPLE"), solde=99000)
    assert _solde(conn) == 99000 and solde_au(conn, COURANT, il_y_a(2)) == 99900       # l'historique mène au solde de la banque
    fiche = mes_comptes.vue(conn, date.today())["comptes"][0]
    assert fiche["solde"] == 99000 and fiche["lu"] and not fiche["reglable"] and fiche["au"] == date.today().isoformat()
    assert patrimoine.calculer(conn)["actuel"]["comptes"] == 99000
    _releve(conn, (1, -50, "OUBLI EXEMPLE"))                                          # un relevé importé après : même solde
    assert _solde(conn) == 99000
    banque_journal.regler(conn, None, mode="releves")
    assert _solde(conn) == 103950 and all(not prov for *_, prov in _journal(conn))    # comme avant, sans ligne provisoire
    banque_journal.regler(conn, None, mode="banque")
    assert _solde(conn) == 99000


def test_une_operation_de_demain_deja_passee_est_dans_le_solde(conn, service):
    """Des frais passés ce soir par la banque, mais datés de demain : son solde les compte déjà."""
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 100000)", (COURANT,))
    _releve(conn, (30, -1000, "ACHAT EXEMPLE"), fin=10)
    demain, compte = il_y_a(-1), conn.execute("SELECT id FROM comptes WHERE nom = ?", (COURANT,)).fetchone()["id"]

    def verifier():
        for le in (date.today(), demain):                                             # le lendemain, sans nouvelle lecture : pareil
            vue = mes_comptes.vue(conn, le)
            assert (vue["comptes"][0]["solde"], vue["comptes"][0]["annonce"], vue["total"]) == (98750, 0, 98750)
        assert _solde(conn) == 98750 and patrimoine.calculer(conn)["actuel"]["comptes"] == 98750
        verifie = rapprochement(conn, COURANT)["banque"]
        assert (verifie["solde"], verifie["journal"], verifie["ecart"], verifie["depart"]) == (98750, 98750, 0, 100000)
        assert banque.apercu(conn)["soldes"][compte]["ecart"] == 0

    _lire(conn, service, op(demain, -250, "FRAIS EXEMPLE"), solde=98750)
    verifier()
    _releve(conn, (-1, -250, "FRAIS DU RELEVE"), debut=5)                             # le relevé l'apporte, sans nouvelle lecture
    assert not any(provisoire for *_, provisoire in _journal(conn))
    verifier()
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES (?, 'Dépense', 'LOYER SAISI', 4000, ?)",
                 (demain.isoformat(), COURANT))                                       # une ligne saisie en avance, elle, n'y est pas
    fiche = mes_comptes.vue(conn, date.today())["comptes"][0]
    assert (fiche["solde"], fiche["annonce"]) == (98750, -4000) and rapprochement(conn, COURANT)["banque"]["ecart"] == 0


def test_une_operation_datee_de_demain_compte_dans_la_projection(conn, service):
    _releve(conn, (30, -1000, "ACHAT EXEMPLE"), fin=10)
    demain = il_y_a(-1)
    _lire(conn, service, solde=99000)
    avant = projection.projeter(conn, COURANT, date.today(), (demain.year, demain.month))
    _lire(conn, service, op(demain, -250, "FRAIS EXEMPLE"), solde=98750)
    apres = projection.projeter(conn, COURANT, date.today(), (demain.year, demain.month))
    assert apres["fin_de_mois"] == avant["fin_de_mois"] - 250
    assert [(x["date"], x["montant"]) for x in apres["a_venir"] if x["libelle"] == "FRAIS EXEMPLE"] == [(demain.isoformat(), 250)]


def test_la_verification_remplace_la_validation(conn, service):
    assert rapprochement(conn, COURANT)["banque"] is None                             # pas encore de solde lu
    _releve(conn, (30, -1000, "ACHAT EXEMPLE"), fin=10)
    _lire(conn, service, solde=50000)
    verifie = rapprochement(conn, COURANT)["banque"]
    assert verifie["journal"] is None and verifie["ecart"] is None and verifie["depart"] == 51000
    enregistrer_rapprochement(conn, None, COURANT, 60000, None)
    assert rapprochement(conn, COURANT)["banque"]["ecart"] == 9000
    enregistrer_rapprochement(conn, None, COURANT, verifie["depart"], None)           # « Caler sur la banque »
    assert rapprochement(conn, COURANT)["banque"]["ecart"] == 0
    _lire(conn, service, op(il_y_a(2), -700, "PRLV EXEMPLE"), solde=49300)            # pas pointée : elle compte quand même
    assert rapprochement(conn, COURANT)["banque"]["ecart"] == 0
    _lire(conn, service, op(il_y_a(2), -700, "PRLV EXEMPLE"), op(il_y_a(1), -300, "CB MAGASIN EXEMPLE"), solde=49300)
    verifie = rapprochement(conn, COURANT)["banque"]
    assert verifie["cartes_en_attente"] and verifie["ecart"] is None                  # l'achat attend le relevé de sa carte
    banque_journal.regler(conn, None, mode="releves")
    assert rapprochement(conn, COURANT)["banque"] is None


def test_le_pointage_ne_sert_que_sans_la_banque(conn, service):
    pointage = lambda: journal.lister(conn, journal.Filtre())["pointage"]
    assert pointage()
    _lire(conn, service, solde=50000)
    assert not pointage()
    enregistrer_rapprochement(conn, None, COURANT, 0, 50000)
    assert not pointage()                                                             # un ancien solde de relevé n'y change rien
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    enregistrer_rapprochement(conn, None, "Compte Exemple", 0, 1000)
    assert pointage()                                                                 # ce compte-là se vérifie encore à la main
    conn.execute("DELETE FROM rapprochements WHERE compte = 'Compte Exemple'")
    banque_journal.regler(conn, None, mode="releves")
    assert pointage()


def test_sans_solde_de_depart_la_banque_suffit(conn, service):
    assert mes_comptes.vue(conn, date.today())["total"] is None
    _lire(conn, service, solde=4200)
    assert mes_comptes.vue(conn, date.today())["total"] == 4200
    assert patrimoine.calculer(conn)["comptes_sans_depart"] == []
    banque.deconnecter(conn, None, service.id)
    assert mes_comptes.vue(conn, date.today())["total"] is None


def test_le_solde_d_un_livret_vient_de_la_banque(conn, service):
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne", sous_categorie="Vacances",
                                   nouvelle_sous_categorie=True)
    conn.execute("UPDATE banque_comptes SET compte_id = NULL, livret_id = ?", (l,))
    vus = lambda: [tuple(r) for r in conn.execute("SELECT date, solde FROM livrets_soldes_dates ORDER BY date")]
    aujourdhui = date.today().isoformat()
    _lire(conn, service, solde=70000)
    _lire(conn, service, solde=71000)
    assert vus() == [(aujourdhui, 71000)]
    epargne.regler_solde_a_date(conn, None, l, date=aujourdhui, solde=71500)          # saisi à la main : il l'emporte
    _lire(conn, service, solde=71000)
    assert vus() == [(aujourdhui, 71500)]
    epargne.regler_solde_a_date(conn, None, l, date=aujourdhui, solde=None)
    _lire(conn, service, solde=71000)
    assert epargne.calculer(conn, date.today().year)["livrets"][0]["solde_estime"] == 71000
    banque_journal.regler(conn, None, mode="releves")
    assert vus() == []
    conn.execute("INSERT INTO livrets_soldes_dates (livret_id, date, solde, banque) VALUES (?, '2026-01-02', 1, 1), (?, '2026-01-09', 2, 1)", (l, l))
    conn.execute("UPDATE banque_comptes SET lu_le = '2026-01-20T08:00:00'")
    banque_journal.regler(conn, None, mode="banque")
    assert [d for d, _ in vus()] == ["2026-01-02", "2026-01-20"]                      # le premier de janvier reste


# --------------------------------------------------- en attendant, puis le relevé
def test_la_banque_compte_en_attendant_puis_le_releve_complete(conn, service):
    _releve(conn, (30, -1000, "ACHAT EXEMPLE"), fin=5)
    _lire(conn, service, op(il_y_a(3), -900, "PRLV ASSURANCE EXEMPLE REF 123"), op(il_y_a(2), -5000, "MAGASIN EXEMPLE", statut="OTHR"))
    assert _journal(conn)[1:] == [("PRLV ASSURANCE EXEMPLE REF 123", 900, COURANT, True)]       # l'achat annoncé n'est pas débité
    id = conn.execute("SELECT id FROM operations WHERE banque IS NOT NULL").fetchone()[0]
    journal.modifier(conn, None, id, {"categorie": "Assurances", "sous_categorie": "Habitation", "commentaire": "vu"})
    _lire(conn, service, op(il_y_a(3), -900, "PRLV ASSURANCE EXEMPLE REF 123"))
    assert len(_journal(conn)) == 2                                                   # relue : toujours une seule fois
    _releve(conn, (4, -900, "ASSURANCE EXEMPLE", "Logement", "Divers"), debut=5)
    ligne = journal.lire(conn, id)
    assert (ligne["libelle"], ligne["date"], ligne["reference"]) == ("ASSURANCE EXEMPLE", il_y_a(4).isoformat(), "REFASSURANCE EXEMPLE4")
    assert (ligne["categorie"], ligne["commentaire"], ligne["banque"], ligne["saisie"]) == ("Assurances", "vu", False, False)
    assert len(_journal(conn)) == 2 and banque.en_attente(conn) == []


def test_sans_classement_a_la_main_celui_du_releve_l_emporte(conn, service):
    _lire(conn, service, op(il_y_a(1), -900, "QUELQUE CHOSE EXEMPLE"))
    _releve(conn, (1, -900, "ASSURANCE EXEMPLE", "Logement", "Divers"))
    assert [tuple(r) for r in conn.execute("SELECT categorie, sous_categorie FROM operations")] == [("Logement", "Divers")]


def test_une_operation_partagee_le_reste(conn, service):
    _lire(conn, service, op(il_y_a(1), -1000, "MARCHE EXEMPLE"))
    id = conn.execute("SELECT id FROM operations").fetchone()[0]
    journal.partager(conn, None, id, [{"categorie": "A", "sous_categorie": "", "montant": 700}, {"categorie": "B", "sous_categorie": "", "montant": 300}])
    _lire(conn, service, op(il_y_a(1), -1000, "MARCHE EXEMPLE"))
    assert [(m, prov) for _, m, _, prov in _journal(conn)] == [(700, True), (300, True)]
    _releve(conn, (1, -1000, "MARCHE DU CENTRE"))
    assert _journal(conn) == [("MARCHE DU CENTRE", 700, COURANT, False), ("MARCHE DU CENTRE", 300, COURANT, False)]


def test_le_releve_de_la_carte_dit_qui_a_achete(conn, service):
    carte = _carte(conn)
    a = conn.execute("INSERT INTO personnes (nom) VALUES ('Personne C')").lastrowid
    qui_achete.attribuer(conn, None, conn.execute("SELECT id FROM comptes WHERE nom = ?", (carte,)).fetchone()[0], a)
    _lire(conn, service, op(il_y_a(1), -2500, f"CB BOULANGERIE EXEMPLE {il_y_a(1):%d%m%y}"), op(il_y_a(1), -2500, "PRLV CLUB EXEMPLE"))
    mois = il_y_a(1).isoformat()[:7]
    total = lambda qui: next(g["total"] for g in qui_achete.calculer(conn, date.today(), mois=mois)["groupes"] if g["id"] == qui)
    assert (total(a), total(qui_achete.COMMUN)) == (0, 5000)
    _releve(conn, (1, -2500, "BOULANGERIE EXEMPLE"), compte=carte)
    assert (total(a), total(qui_achete.COMMUN)) == (2500, 2500) and len(_journal(conn)) == 2


def test_la_carte_se_reconnait_si_la_banque_donne_son_numero(conn, service):
    carte = _carte(conn)
    numero = conn.execute("SELECT numero_carte FROM comptes WHERE nom = ?", (carte,)).fetchone()[0]
    _lire(conn, service, op(il_y_a(1), -2500, f"CB BOULANGERIE EXEMPLE CARTE XXXX{numero}"), op(il_y_a(1), -700, "CB MAGASIN EXEMPLE 9999"))
    assert {(m, c) for _, m, c, _ in _journal(conn)} == {(2500, carte), (700, COURANT)}


def test_le_debit_groupe_d_une_carte_ne_compte_pas_deux_fois(conn, service):
    carte = _carte(conn)
    for montant in (3000, 4500):
        conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, date_reglement) VALUES (?, 'Dépense', 'ACHAT', ?, ?, ?)",
                     (il_y_a(20).isoformat(), montant, carte, il_y_a(2).isoformat()))
    _lire(conn, service, op(il_y_a(1), -7500, "FACTURES EXEMPLE"), op(il_y_a(1), -7600, "AUTRE EXEMPLE"), op(il_y_a(1), -10, "DEBIT DIFFERE 1111"))
    assert dict(conn.execute("SELECT libelle, budget FROM operations WHERE banque IS NOT NULL").fetchall()) == {
        "FACTURES EXEMPLE": 0, "AUTRE EXEMPLE": 1, "DEBIT DIFFERE 1111": 0}


# ------------------------------------------------------------------ les limites
def test_ce_que_le_releve_couvre_deja_n_entre_pas(conn, service):
    _releve(conn, (30, -1, "ACHAT"), fin=2)
    _lire(conn, service, op(il_y_a(10), -900, "ABSENTE DU RELEVE EXEMPLE"), op(il_y_a(3), -800, "RECENTE EXEMPLE"))
    assert [l for l, *_, prov in _journal(conn) if prov] == ["RECENTE EXEMPLE"]
    _releve(conn, debut=5, fin=-5)                                                    # un relevé va bien plus loin et ne l'a pas
    assert not any(prov for *_, prov in _journal(conn))


def test_une_operation_retiree_ou_supprimee(conn, service):
    un, deux = op(il_y_a(2), -900, "PREMIERE EXEMPLE"), op(il_y_a(2), -800, "SECONDE EXEMPLE")
    _lire(conn, service, un, deux)
    _lire(conn, service, deux)                                                        # la banque l'a retirée
    assert [l for l, *_ in _journal(conn)] == ["SECONDE EXEMPLE"]
    journal.supprimer(conn, None, conn.execute("SELECT id FROM operations").fetchone()[0])
    _lire(conn, service, deux)                                                        # supprimée à la main : elle ne revient pas
    assert _journal(conn) == []


def test_un_compte_sans_releve_garde_ses_vieilles_lignes(conn, service):
    _lire(conn, service, op(il_y_a(30), -900, "ANCIENNE EXEMPLE"), op(il_y_a(1), -800, "RECENTE EXEMPLE"))
    conn.execute("UPDATE operations SET date = '2025-01-15' WHERE montant = 900")     # sortie depuis longtemps de ce que la banque montre
    _lire(conn, service, op(il_y_a(1), -800, "RECENTE EXEMPLE"))
    assert len(_journal(conn)) == 2


def test_une_operation_saisie_a_la_main_l_emporte(conn, service):
    _lire(conn, service, op(il_y_a(1), -900, "PRLV EXEMPLE"))
    journal.ajouter(conn, None, {"date": il_y_a(1).isoformat(), "type": "Dépense", "libelle": "À la main", "montant": 900, "compte": COURANT})
    banque_journal.reporter(conn)
    assert _journal(conn) == [("À la main", 900, COURANT, False)]


def test_le_libelle_du_releve_s_apprend(conn, service):
    _lire(conn, service, op(il_y_a(20), -900, f"PRLV SEPA FOURNISSEUR EXEMPLE SA MANDAT 777 {il_y_a(20):%d%m}"))
    _releve(conn, (20, -900, "FOURNISSEUR EXEMPLE", "Logement", "Énergie"), fin=10)
    _lire(conn, service, op(il_y_a(1), -950, "PRLV SEPA FOURNISSEUR EXEMPLE SA MANDAT 888"), op(il_y_a(1), -400, "VIR SEPA"))
    nouvelles = [tuple(r) for r in conn.execute("SELECT libelle, categorie, sous_categorie FROM operations WHERE banque IS NOT NULL ORDER BY montant")]
    assert nouvelles == [("VIR SEPA", "À classer", "À classer"), ("FOURNISSEUR EXEMPLE", "Logement", "Énergie")]


def test_le_journal_est_a_jour_du_jour_de_la_lecture(conn, service):
    _releve(conn, (30, -1, "ACHAT"), fin=20)
    assert journal.derniere_date(conn) == il_y_a(20).isoformat()
    assert rappel_import.etat(conn, date.today())["montrer"]
    _lire(conn, service)
    assert journal.derniere_date(conn) == journal.derniere_date_du_compte(conn, COURANT) == date.today().isoformat()
    assert journal.fin_des_releves(conn) == journal.derniere_date_du_compte(conn, _carte(conn)) == il_y_a(20).isoformat()
    assert a_venir.a_venir_du(conn, COURANT).borne == date.today()
    assert not rappel_import.etat(conn, date.today())["montrer"]                      # le compte n'a plus besoin de son relevé
    _releve(conn, (25, -5, "ACHAT CARTE"), compte=_carte(conn), fin=20)
    assert [r["compte"] for r in rappel_import.etat(conn, date.today())["en_retard"]] == [_carte(conn)]      # la carte, si
    assert journal.date_complete(conn) == il_y_a(20).isoformat()


def test_un_virement_et_son_releve(conn, service):
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne", sous_categorie="Vacances",
                                   nouvelle_sous_categorie=True)
    compte = conn.execute("SELECT id FROM comptes WHERE nom = ?", (COURANT,)).fetchone()[0]
    virements.ajouter(conn, None, de=f"compte:{compte}", vers=f"livret:{l}", montant=20000, date=il_y_a(2).isoformat())
    _lire(conn, service, op(il_y_a(1), -20000, "VIR VERS EPARGNE EXEMPLE"))
    v = virements.lister(conn)[0]
    assert v["statut"] == "retrouvé" and v["cotes"][0]["operation"]["banque"]
    _releve(conn, (1, -20000, "VIREMENT EPARGNE"))
    v = virements.lister(conn)[0]
    assert v["statut"] == "retrouvé" and v["cotes"][0]["operation"]["libelle"] == "VIREMENT EPARGNE" and not v["cotes"][0]["operation"]["banque"]
    assert conn.execute("SELECT sous_categorie FROM operations").fetchall()[0][0] == "Vacances"


def test_les_reglages(conn, service, monkeypatch):
    assert banque_journal.reglages(conn) == {"mode": "banque", "rythme": 3, "heures": ["07:00", "13:00", "19:00"]}
    for faux in ({"mode": "autre"}, {"rythme": 9}, {"heures": ["08:00"]}, {"heures": ["08:00", "12:00", "25:00"]}, {"heures": ["08:00", "08:30", "12:00"]}):
        with pytest.raises(ValueError):
            banque_journal.regler(conn, None, **faux)
    assert banque_journal.regler(conn, None, heures=["20:15", "06:30", "12:00"])["heures"] == ["06:30", "12:00", "20:15"]
    assert banque_journal.regler(conn, None, rythme=2)["heures"] == ["08:00", "18:00"]                # un autre nombre : celles d'origine
    assert banque_journal.regler(conn, None, rythme=1, heures=["21:00"])["heures"] == ["21:00"]
    assert banque_journal.regler(conn, None, rythme=0)["heures"] == []


def test_les_lectures_aux_heures_choisies(conn, service, monkeypatch):
    maintenant = [datetime(2026, 3, 10, 22, 0)]
    monkeypatch.setattr(banque, "_maintenant", lambda: maintenant[0])
    conn.execute("DELETE FROM banque_lectures")

    def journee(jour, de=0, a=24):
        """Les heures des lectures faites toutes seules, l'application ouverte de `de` à `a`."""
        lues = []
        for n in range(de * 12, a * 12):
            maintenant[0] = datetime(2026, 3, jour) + timedelta(minutes=5 * n)
            if banque.lire_si_besoin(conn):
                lues.append(f"{maintenant[0]:%H:%M}")
        return lues

    banque.lire(conn, service.id)                                                     # à la main, la veille au soir
    banque_journal.regler(conn, None, rythme=2)
    assert journee(11) == ["08:00", "18:00"]                                          # jamais la nuit
    banque_journal.regler(conn, None, heures=["09:30", "20:00"])
    assert journee(12) == ["09:30", "20:00"]
    assert journee(13, 11, 15) == ["11:00"]                                           # fermé à 9 h 30 : à l'ouverture
    banque_journal.regler(conn, None, rythme=1)
    maintenant[0] = datetime(2026, 3, 14, 7, 40)
    banque.lire(conn, service.id)
    assert journee(14, 8) == []                                                       # lue juste avant l'heure
    banque_journal.regler(conn, None, rythme=3)
    assert journee(15, 11) == ["11:00", "13:00", "19:00"]                             # en retard un jour…
    assert journee(16) == ["07:00", "13:00", "19:00"]                                 # … à l'heure le lendemain
    banque_journal.regler(conn, None, rythme=0)
    assert journee(17) == []


def test_un_vrai_import_complete_la_banque(conn, service):
    """Par la page Importer : l'aperçu n'écrit rien, l'import remplace."""
    _lire(conn, service, op(il_y_a(2), -900, "PRLV SEPA FOURNISSEUR EXEMPLE"), op(il_y_a(1), -240, "CB CAFE"), solde=50000)
    fichier = csv_compte("00000000001", il_y_a(10), il_y_a(0), [_ligne_csv(il_y_a(2), "FOURNISSEUR EXEMPLE", -900, "EXA1"),
                                                               _ligne_csv(il_y_a(5), "ABONNEMENT EXEMPLE", -700, "EXA2")])
    apercu = pipeline.preparer(conn, [fichier])
    assert apercu.fichiers[0].nouvelles == 2 and [l for l, *_ in _journal(conn)] == ["PRLV SEPA FOURNISSEUR EXEMPLE", "CB CAFE"]
    pipeline.executer(conn, None, apercu.id)
    assert _journal(conn) == [("ABONNEMENT EXEMPLE", 700, COURANT, False), ("FOURNISSEUR EXEMPLE", 900, COURANT, False), ("CB CAFE", 240, COURANT, True)]
    assert _solde(conn) == 50000
    assert pipeline.preparer(conn, [fichier]).fichiers[0].connues == 2
