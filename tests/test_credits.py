"""Les crédits (0.11.0). Données inventées."""
from datetime import date

import pytest

from pecule import credits

AUJOURDHUI = date(2026, 12, 18)


def _credit(conn, nom="Prêt Exemple", **champs):
    reglages = {"famille": "immobilier", "restant_du": 120000, "restant_au": "2026-12-01", "mensualite": 10000,
                "taux": 0.0, "prochaine_date": "2027-01-05"} | champs
    return credits.enregistrer(conn, None, nom=nom, **reglages)


def _un(conn, nom="Prêt Exemple"):
    d = credits.calculer(conn, AUJOURDHUI)
    return next(c for c in d["credits"] if c["nom"] == nom)


def _operation(conn, jour, libelle, montant):
    conn.execute("INSERT INTO operations (date, type, montant, libelle, compte) VALUES (?, 'Dépense', ?, ?, 'Compte A')",
                 (jour, montant, libelle))


def test_pret_sans_interets_se_solde_a_la_derniere_echeance(conn):
    _credit(conn)
    c = _un(conn)["calcul"]
    assert (c["restant_estime"], c["mois_restants"], c["fin_estimee"], c["interets_restants"]) == (120000, 12, "2027-12", 0)
    assert c["projection"][0] == {"mois": "2026-12", "restant": 120000, "capital": 0, "interets": 0}
    assert c["projection"][-1]["restant"] == 0 and len(c["projection"]) == 13


def test_amortissement_avec_taux(conn):
    _credit(conn, restant_du=1000000, mensualite=10000, taux=0.012)
    e = credits.echeancier(conn.execute("SELECT * FROM credits").fetchone(), AUJOURDHUI)
    assert e["lignes"][0]["interets"] == 1000                      # 10 000 € × 1,2 % / 12
    assert sum(l["capital"] for l in e["lignes"]) == 1000000
    assert e["lignes"][-1]["restant"] == 0 and e["lignes"][-1]["paiement"] <= 10000
    assert all(l["paiement"] == 10000 for l in e["lignes"][:-1])
    assert e["interets_restants"] == sum(l["interets"] for l in e["lignes"]) > 0


def test_restant_estime_aujourd_hui_et_progression(conn):
    _credit(conn, restant_au="2026-10-20", prochaine_date="2026-11-05", capital_emprunte=240000)
    c = _un(conn)["calcul"]
    assert c["restant_estime"] == 100000                         # novembre et décembre passés
    assert (c["rembourse"], c["progression"]) == (140000, round(1 - 100000 / 240000, 4))


def test_jour_de_prelevement_sans_prochaine_date(conn):
    _credit(conn, prochaine_date=None, jour=5, restant_au="2026-12-10")
    assert _un(conn)["calcul"]["projection"][1]["mois"] == "2027-01"


def test_sans_taux_et_mensualite_trop_faible(conn):
    _credit(conn, taux=None)
    assert _un(conn)["calcul"]["sans_taux"]
    _credit(conn, "Renouvelable Exemple", famille="renouvelable", taux=None, taeg=0.24, restant_du=100000,
            mensualite=1000)
    c = _un(conn, "Renouvelable Exemple")["calcul"]
    assert c["bloque"] and c["fin_estimee"] is None and not c["sans_taux"]


def test_utilisations_sans_double_compte(conn):
    parent = _credit(conn, "Renouvelable Exemple", famille="renouvelable", restant_du=60000, mensualite=0,
                     plafond=300000, taux=None, taeg=0.2)
    _credit(conn, "Achat en 6 fois Exemple", famille="renouvelable", parent_id=parent, restant_du=60000,
            mensualite=10000, taux=0.0)
    _credit(conn)
    d = credits.calculer(conn, AUJOURDHUI)
    r = _un(conn, "Renouvelable Exemple")
    assert r["calcul"]["par_utilisations"] and r["calcul"]["mensualite_effective"] == 10000
    assert (r["calcul"]["restant_estime"], r["calcul"]["disponible"], r["calcul"]["fin_estimee"]) == (60000, 240000, "2027-06")
    assert [u["nom"] for u in r["utilisations"]] == ["Achat en 6 fois Exemple"]
    assert d["totaux"]["restant"] == 180000 and d["totaux"]["mensualites"] == 20000
    assert [s["nom"] for s in d["projection"]["series"]] == ["Renouvelable Exemple", "Prêt Exemple"]
    assert d["projection"]["mois"][0] == "2026-12" and d["projection"]["mois"][-1] == "2027-12"
    assert d["parents"] == [{"id": parent, "nom": "Renouvelable Exemple", "rubrique": "organisme"}]


def test_raccord_au_journal(conn):
    _credit(conn, libelle_bancaire="pret 999", jour=5, prochaine_date=None, restant_au="2026-12-10")
    _operation(conn, "2026-11-05", "ECH PRET 999 EXEMPLE", 10000)
    j = _un(conn)["journal"]
    assert j["statut"] == "à importer" and j["nombre"] == 1 and j["dernier"] == "2026-11-05"
    _operation(conn, "2026-12-15", "MAGASIN EXEMPLE", 1000)       # le relevé de décembre est là, sans l'échéance
    assert _un(conn)["journal"]["statut"] == "pas vu"
    _operation(conn, "2026-12-05", "ECH PRET 999 EXEMPLE", 10000)
    j = _un(conn)["journal"]
    assert (j["statut"], j["total_annee"], j["echeances_annee"]) == ("prélevé", 20000, 2)


def test_statut_attendu_et_a_raccorder(conn):
    _credit(conn, jour=20, prochaine_date=None)
    assert _un(conn)["journal"]["statut"] == "à raccorder"
    credits.regler_libelle(conn, None, _un(conn)["id"], "PRET 999")
    assert _un(conn)["journal"]["statut"] == "attendu"


def test_suggestion_par_montant(conn):
    _credit(conn, reference="999", mensualite=12345)
    _operation(conn, "2026-12-05", "ECH PRET 999 CAP+INT", 12345)
    _operation(conn, "2026-11-30", "MAGASIN EXEMPLE", 500)
    s = _un(conn)["journal"]["suggestions"]
    assert [(x["mot"], x["montant"]) for x in s] == [("999", 12345)]
    _credit(conn, "Autre Exemple", mensualite=777, reference="")
    _operation(conn, "2026-12-07", "PRLV SEPA ORGANISME EXEMPLE 12345678", 777)
    assert _un(conn, "Autre Exemple")["journal"]["suggestions"][0]["mot"] == "PRLV SEPA ORGANISME"


@pytest.mark.parametrize("champs, message", [
    ({"famille": "voiture"}, "type de crédit"), ({"rubrique": "ailleurs"}, "rubrique"), ({"taux": 1.41}, "taux annuel"), ({"restant_du": -1}, "montant"),
    ({"debut": "05/10/2016"}, "AAAA-MM-JJ"), ({"jour": 0}, "jour de prélèvement"), ({"couleur": "rouge"}, "Champ inconnu"),
    ({"details": [["Type"]]}, "paire"), ({"nom": " "}, "nom"),
])
def test_saisies_refusees(conn, champs, message):
    with pytest.raises(ValueError, match=message):
        _credit(conn, **champs)


def test_utilisation_seulement_sur_un_renouvelable(conn):
    immo = _credit(conn)
    with pytest.raises(ValueError, match="renouvelable"):
        _credit(conn, "Achat Exemple", parent_id=immo)


def test_details_et_suppression_en_cascade(conn):
    parent = _credit(conn, "Carte Exemple", famille="carte", details=[["Type", "Carte"], ["Reports", 2]])
    _credit(conn, "Achat Exemple", famille="carte", parent_id=parent)
    assert _un(conn, "Carte Exemple")["details"] == [["Type", "Carte"], ["Reports", "2"]]
    credits.supprimer(conn, None, parent)
    assert conn.execute("SELECT count(*) FROM credits").fetchone()[0] == 0


def test_importer_puis_reimporter_sans_doublon(conn):
    fichier = {"credits": [
        {"nom": "Prêt Exemple", "famille": "immobilier", "reference": "111", "restant_du": 50000, "mensualite": 5000},
        {"nom": "Renouvelable Exemple", "famille": "renouvelable", "plafond": 100000, "restant_du": 30000,
         "utilisations": [{"nom": "Achat Exemple", "restant_du": 30000, "mensualite": 5000}]},
    ]}
    assert credits.importer(conn, None, fichier) == {"crees": 3, "modifies": 0}
    fichier["credits"][0]["nom"] = "Prêt Exemple renommé"
    assert credits.importer(conn, None, fichier) == {"crees": 0, "modifies": 3}
    noms = [r[0] for r in conn.execute("SELECT nom FROM credits ORDER BY id")]
    assert noms == ["Prêt Exemple renommé", "Renouvelable Exemple", "Achat Exemple"]
    achat = conn.execute("SELECT famille, parent_id FROM credits WHERE nom = 'Achat Exemple'").fetchone()
    assert tuple(achat) == ("renouvelable", 2)


def test_import_tout_ou_rien(conn):
    with pytest.raises(ValueError, match="Crédit 2"):
        credits.importer(conn, None, {"credits": [{"nom": "Bon Exemple", "famille": "immobilier"},
                                                  {"nom": "Mauvais Exemple", "famille": "?"}]})
    assert conn.execute("SELECT count(*) FROM credits").fetchone()[0] == 0
    with pytest.raises(ValueError, match="aucun crédit"):
        credits.importer(conn, None, {"credits": []})


def test_meme_libelle_chaque_prelevement_au_credit_du_montant_le_plus_proche(conn):
    """Deux crédits du même organisme (même libellé) : un prélèvement ne va qu'au crédit dont l'échéance attendue est
    la plus proche de son montant ; un renouvelable payé par ses achats en plusieurs fois reprend les leurs."""
    _credit(conn, "Réserve A", famille="renouvelable", plafond=100000, restant_du=50000, mensualite=2200,
            libelle_bancaire="ORGANISME EXEMPLE", prochaine_date=None, jour=5)
    parent = _credit(conn, "Réserve B", famille="renouvelable", plafond=300000, restant_du=90000, mensualite=0,
                     prochaine_date=None, jour=5)
    _credit(conn, "Achat B en 12 fois", famille="renouvelable", parent_id=parent, restant_du=90000, mensualite=16100,
            libelle_bancaire="ORGANISME EXEMPLE", prochaine_date=None, jour=5)
    for jour, montant in (("2026-12-07", 2200), ("2026-12-07", 16100), ("2026-11-06", 16100), ("2026-11-06", 2000)):
        _operation(conn, jour, "PRLV ORGANISME EXEMPLE", montant)
    a, b = _un(conn, "Réserve A"), _un(conn, "Réserve B")
    assert [p["montant"] for p in a["journal"]["paiements"]] == [2200, 2000]
    achat = b["utilisations"][0]
    assert [p["montant"] for p in achat["journal"]["paiements"]] == [16100, 16100]
    assert [p["montant"] for p in b["journal"]["paiements"]] == [16100, 16100]
    assert (a["journal"]["statut"], achat["journal"]["statut"], b["journal"]["statut"]) == ("prélevé",) * 3
    assert b["journal"]["total_annee"] == 32200


def test_rubriques_et_repartition(conn):
    _credit(conn, "Maison", preteur="Banque Exemple")
    _credit(conn, "Prêt banque", famille="auto", preteur="banque exemple", mensualite=5000)
    _credit(conn, "Réserve de la banque", famille="renouvelable", preteur="Banque Exemple", plafond=50000,
            restant_du=0, mensualite=0)
    _credit(conn, "Réserve", famille="renouvelable", libelle_bancaire="ORGANISME", plafond=100000, restant_du=30000,
            mensualite=3000)
    _credit(conn, "Carte magasin", famille="carte", plafond=100000, restant_du=0, mensualite=0)
    _credit(conn, "Prêt choisi", famille="consommation", rubrique="organisme", mensualite=4000)
    d = credits.calculer(conn, AUJOURDHUI)
    assert {c["nom"]: c["rubrique"] for c in d["credits"]} == {
        "Maison": "immobilier", "Prêt banque": "banque", "Réserve de la banque": "banque", "Réserve": "organisme",
        "Carte magasin": "organisme", "Prêt choisi": "organisme"}
    r = {x["rubrique"]: x["totaux"] for x in d["rubriques"]}
    assert (r["immobilier"]["restant"], r["banque"]["restant"], r["organisme"]["restant"]) == (120000, 120000, 150000)
    assert r["organisme"]["nombre"] == 3 and r["banque"]["nombre"] == 2 and r["organisme"]["en_cours"] == 2 and r["organisme"]["mensualites"] == 7000
    assert [(x["famille"], x["restant"], x["mensualites"]) for x in d["repartition"]] == [
        ("immobilier", 120000, 10000), ("consommation", 120000, 4000), ("auto", 120000, 5000),
        ("renouvelable", 30000, 3000)]
    # une utilisation suit la rubrique de son crédit, y compris quand il en change
    parent = _un(conn, "Réserve")["id"]
    _credit(conn, "Achat", famille="renouvelable", parent_id=parent, rubrique="banque")
    assert _un(conn, "Réserve")["utilisations"][0]["rubrique"] == "organisme"
    c = _un(conn, "Réserve")
    credits.enregistrer(conn, None, id=parent, nom="Réserve", famille="renouvelable", rubrique="banque",
                        libelle_bancaire="ORGANISME")
    assert _un(conn, "Réserve")["utilisations"][0]["rubrique"] == "banque" and c


def test_charges_reliees_a_leur_credit(conn):
    """Une charge est reliée au crédit qu'elle paie : par les prélèvements du journal qu'ils retrouvent tous les deux,
    au montant le plus proche quand deux crédits ont le même libellé ; sinon par le libellé ou la référence."""
    def charge(libelle, libelle_bancaire, montant):
        return conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant) VALUES (?, ?, ?)",
                            (libelle, libelle_bancaire, montant)).lastrowid
    immo = _credit(conn, "Maison", libelle_bancaire="PRET MAISON", mensualite=80000)
    a = _credit(conn, "Réserve A", famille="renouvelable", mensualite=2200, libelle_bancaire="ORGANISME EXEMPLE")
    b = _credit(conn, "Réserve B", famille="renouvelable", mensualite=0, prochaine_date=None)
    achat = _credit(conn, "Achat B", famille="renouvelable", parent_id=b, mensualite=16100,
                    libelle_bancaire="ORGANISME EXEMPLE")
    sans = _credit(conn, "Prêt sans libellé", famille="auto", reference="REF-7788", mensualite=9000)
    for jour, libelle, montant in (("2026-12-05", "ECH PRET MAISON", 80000), ("2026-12-07", "PRLV ORGANISME EXEMPLE", 2200),
                                   ("2026-12-07", "PRLV ORGANISME EXEMPLE", 16100),
                                   ("2026-11-07", "PRLV ORGANISME EXEMPLE", 16100)):
        _operation(conn, jour, libelle, montant)
    c_immo = charge("Crédit maison", "ECH PRET", 80000)
    c_a = charge("Réserve A", "ORGANISME", 2200)
    c_b = charge("Achat B", "ORGANISME", 16100)
    c_ref = charge("Prêt auto", "PRLV REF-7788", 9000)
    c_rien = charge("Électricité", "FOURNISSEUR", 9000)
    liens = credits.charges_liees(conn, AUJOURDHUI)
    assert {k: v["id"] for k, v in liens.items()} == {c_immo: immo, c_a: a, c_b: achat, c_ref: sans}
    assert liens[c_b] == {"id": achat, "nom": "Achat B", "credit_id": b, "rubrique": "organisme", "echeances": 8,
                          "derniere": "2027-08-05", "termine": False, "mensualite": 16100} and c_rien not in liens
    assert (liens[c_immo]["echeances"], liens[c_immo]["termine"]) == (2, False)
    assert _un(conn, "Maison")["charges"] == [{"id": c_immo, "libelle": "Crédit maison"}]
    assert _un(conn, "Réserve B")["utilisations"][0]["charges"] == [{"id": c_b, "libelle": "Achat B"}]


# ---------------------------------------------------------------------------------------------- remboursements anticipés

def _anticipe(conn, credit, jour, montant, effet="duree", surveiller=True):
    return credits.ajouter_anticipe(conn, None, credit, date=jour, montant=montant, effet=effet, surveiller=surveiller)


def test_anticipe_reduit_la_duree(conn):
    """1 200 € à 100 € par mois sans intérêts, 300 € remboursés en anticipé en mars : 9 échéances au lieu de 12."""
    i = _credit(conn)
    _anticipe(conn, i, "2027-03-10", 30000)
    k = _un(conn)["calcul"]
    assert (k["restant_estime"], k["mois_restants"], k["fin_estimee"]) == (120000, 9, "2027-09")
    points = {p["mois"]: p for p in k["projection"]}
    assert points["2027-03"]["restant"] == 60000                      # 900 € après l'échéance, 600 € après l'anticipé
    assert (points["2027-03"]["capital"], points["2027-03"]["interets"]) == (10000, 0)   # l'anticipé n'est pas une échéance


def test_anticipe_reduit_la_mensualite_meme_fin(conn):
    i = _credit(conn)
    _anticipe(conn, i, "2027-03-10", 30000, effet="mensualite")
    e = credits.echeancier(conn.execute("SELECT * FROM credits").fetchone(), AUJOURDHUI,
                           credits.les_anticipes(conn).get(i, []))
    echeances = [l for l in e["lignes"] if not l["anticipe"]]
    assert [l["paiement"] for l in echeances[:4]] == [10000, 10000, 10000, 6667]   # 600 € sur les 9 mois qui restent
    assert (e["mois_restants"], e["fin_estimee"], echeances[-1]["restant"]) == (12, "2027-12", 0)
    assert e["mensualite_actuelle"] == 10000                          # aujourd'hui, la mensualité n'a pas encore changé
    plus_tard = credits.echeancier(conn.execute("SELECT * FROM credits").fetchone(), date(2027, 3, 20),
                                   credits.les_anticipes(conn).get(i, []))
    assert (plus_tard["restant_estime"], plus_tard["mensualite_actuelle"]) == (60000, 6667)


def test_anticipe_avant_le_restant_du_est_deja_compte(conn):
    """Un anticipé daté avant « restant dû au » est déjà dans le chiffre de la banque : il ne change rien."""
    i = _credit(conn)
    _anticipe(conn, i, "2026-11-20", 30000)
    assert _un(conn)["calcul"]["mois_restants"] == 12


def test_anticipe_plus_grand_que_le_restant_solde_le_credit(conn):
    i = _credit(conn)
    _anticipe(conn, i, "2027-02-01", 500000)
    k = _un(conn)["calcul"]
    assert (k["mois_restants"], k["fin_estimee"], k["projection"][-1]["restant"]) == (1, "2027-02", 0)


def test_mensualites_par_mois_dans_la_projection(conn):
    _credit(conn, "Court", restant_du=30000)                     # 3 × 100 € : janvier, février, mars
    _credit(conn, "Long", famille="consommation", restant_du=50000, mensualite=5000)   # 10 × 50 €
    p = credits.calculer(conn, AUJOURDHUI)["projection"]
    par_nom = {s["nom"]: dict(zip(p["mois"], s["mensualites"])) for s in p["series"]}
    assert par_nom["Court"]["2027-01"] == 10000 and par_nom["Court"]["2027-04"] == 0
    assert par_nom["Long"]["2027-10"] == 5000 and par_nom["Long"]["2026-12"] == 5000
    assert p["mois"][-1] == "2027-10"


def test_mensualites_du_mois_en_cours_quand_l_echeance_est_avant_le_restant_du(conn):
    """La banque donne le restant dû après l'échéance du mois : le mois en cours coûte quand même sa mensualité,
    sauf pour un crédit qui commence ce mois-ci."""
    _credit(conn, "Ancien", restant_au="2026-12-15", mensualite=8000, restant_du=80000)
    _credit(conn, "Nouveau", famille="consommation", restant_au="2026-12-10", debut="2026-12-10", restant_du=40000)
    p = credits.calculer(conn, AUJOURDHUI)["projection"]
    par_nom = {s["nom"]: dict(zip(p["mois"], s["mensualites"])) for s in p["series"]}
    assert par_nom["Ancien"]["2026-12"] == 8000 and par_nom["Ancien"]["2027-01"] == 8000
    assert par_nom["Nouveau"]["2026-12"] == 0 and par_nom["Nouveau"]["2027-01"] == 10000


def test_anticipe_surveille_retrouve_au_journal(conn):
    i = _credit(conn, libelle_bancaire="PRET EXEMPLE")
    a = _anticipe(conn, i, "2027-03-10", 30000)
    b = _anticipe(conn, i, "2027-05-10", 20000, surveiller=False)
    _operation(conn, "2027-01-05", "ECH PRET EXEMPLE", 10000)
    assert credits.rapprocher_anticipes(conn) == []
    anticipes = {x["id"]: x for x in _un(conn)["anticipes"]}
    assert anticipes[a]["statut"] == "attendu" and anticipes[b]["statut"] is None
    _operation(conn, "2027-03-12", "VIR AUTRE", 30000 * 2)            # pas le bon montant
    _operation(conn, "2027-03-13", "REMB ANTICIPE PRET EXEMPLE", 30900)   # avec 3 % d'indemnités
    _operation(conn, "2027-05-11", "REMB PRET EXEMPLE", 20000)         # pas surveillé : on ne le cherche pas
    trouves = credits.rapprocher_anticipes(conn)
    assert [(t["anticipe_id"], t["montant"], t["libelle"]) for t in trouves] == [(a, 30900, "REMB ANTICIPE PRET EXEMPLE")]
    assert credits.rapprocher_anticipes(conn) == []        # déjà rapproché : rien de neuf
    d = credits.calculer(conn, date(2027, 3, 20))
    c = next(x for x in d["credits"] if x["id"] == i)
    vu = next(x for x in c["anticipes"] if x["id"] == a)
    assert (vu["statut"], vu["operation"]["date"]) == ("retrouvé", "2027-03-13")
    # le remboursement anticipé n'est pas une échéance du mois
    assert all(p["montant"] != 30900 for p in c["journal"]["paiements"])


def test_anticipe_pas_retrouve_apres_deux_mois(conn):
    i = _credit(conn, libelle_bancaire="PRET EXEMPLE")
    a = _anticipe(conn, i, "2027-03-10", 30000)
    _operation(conn, "2027-06-01", "AUTRE CHOSE", 1000)               # le journal va au-delà
    d = credits.calculer(conn, date(2027, 6, 2))
    assert next(x for x in d["credits"][0]["anticipes"] if x["id"] == a)["statut"] == "pas retrouvé"


@pytest.mark.parametrize("champs, message", [
    ({"montant": 0}, "montant"), ({"date": "demain"}, "date"), ({"effet": "magie"}, "effet"),
])
def test_anticipe_refuse_les_saisies_impossibles(conn, champs, message):
    i = _credit(conn)
    base = {"date": "2027-03-10", "montant": 30000, "effet": "duree", "surveiller": True} | champs
    with pytest.raises(ValueError, match=message):
        credits.ajouter_anticipe(conn, None, i, **base)


def test_supprimer_un_anticipe_et_son_credit(conn):
    i = _credit(conn)
    a = _anticipe(conn, i, "2027-03-10", 30000)
    credits.supprimer_anticipe(conn, None, a)
    assert credits.les_anticipes(conn) == {}
    _anticipe(conn, i, "2027-03-10", 30000)
    credits.supprimer(conn, None, i)
    assert conn.execute("SELECT count(*) FROM credits_anticipes").fetchone()[0] == 0
    with pytest.raises(ValueError, match="n'existe plus"):
        credits.ajouter_anticipe(conn, None, 999, date="2027-03-10", montant=1, effet="duree", surveiller=True)


def test_lecture_seule_ne_tente_pas_d_ecrire(conn):
    """Le connecteur Claude lit la base en lecture seule : ni le rapprochement des anticipés, ni le retrait des charges
    d'un crédit soldé ne doivent y écrire."""
    from pecule import config, db, recurrent
    i = _credit(conn, libelle_bancaire="PRET EXEMPLE", restant_du=0)
    _anticipe(conn, i, "2026-12-10", 30000)
    _operation(conn, "2026-12-12", "REMB PRET EXEMPLE", 30000)
    conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant, fin_avec_credit) VALUES"
                 " ('Prêt', 'PRET EXEMPLE', 10000, 1)")
    conn.commit()
    lecture = db.connecter_lecture(config.chemin_base())
    try:
        assert credits.calculer(lecture, AUJOURDHUI)["credits"][0]["anticipes"][0]["statut"] == "attendu"
        assert recurrent.lister(lecture, "charges")[0]["suspendue_le"] is None
    finally:
        lecture.close()
    assert credits.calculer(conn, AUJOURDHUI)["credits"][0]["anticipes"][0]["statut"] == "retrouvé"


# ---------------------------------------------------------------------------------------------- 0.16.0

def test_simuler_un_remboursement_anticipe_duree_ou_mensualite(conn):
    """1 200 € à 100 €/mois sans intérêts : 300 € en avance en mars font gagner 3 mois, ou baissent la mensualité."""
    i = _credit(conn)
    s = credits.simuler_anticipe(conn, i, montant=30000, date="2027-03-10", aujourdhui=AUJOURDHUI)
    assert (s["avant"]["fin"], s["avant"]["mois_restants"], s["avant"]["mensualite"]) == ("2027-12", 12, 10000)
    assert (s["duree"]["fin"], s["duree"]["mois_restants"], s["duree"]["mois_gagnes"]) == ("2027-09", 9, 3)
    assert (s["mensualite"]["fin"], s["mensualite"]["mensualite"], s["mensualite"]["baisse"]) == ("2027-12", 6667, 3333)
    assert s["duree"]["economie_interets"] == 0 and actions_vides(conn)


def actions_vides(conn):
    return not conn.execute("SELECT 1 FROM credits_anticipes").fetchone()      # une simulation n'enregistre rien


def test_simuler_avec_interets_economise_des_interets(conn):
    i = _credit(conn, restant_du=1000000, mensualite=20000, taux=0.06)
    s = credits.simuler_anticipe(conn, i, montant=200000, date="2027-01-01", aujourdhui=AUJOURDHUI)
    assert s["duree"]["economie_interets"] > 0 and s["duree"]["mois_gagnes"] > 0
    assert 0 < s["mensualite"]["economie_interets"] < s["duree"]["economie_interets"]   # raccourcir économise plus
    assert s["mensualite"]["mensualite"] < 20000


@pytest.mark.parametrize("champs, message", [
    ({"montant": 0}, "montant"), ({"date": "2026-11-01"}, "passé"), ({"date": "2026-13-01"}, "date"),
])
def test_simulation_refusee(conn, champs, message):
    i = _credit(conn)
    with pytest.raises(ValueError, match=message):
        credits.simuler_anticipe(conn, i, **({"montant": 30000, "date": "2027-03-10"} | champs), aujourdhui=AUJOURDHUI)


def test_fins_de_credit_et_argent_libere(conn):
    _credit(conn)                                                               # fin 2027-12, 100 €
    _credit(conn, nom="Auto Exemple", famille="auto", restant_du=30000, mensualite=15000)   # fin 2027-02, 150 €
    _credit(conn, nom="Soldé Exemple", restant_du=0)
    lib = credits.calculer(conn, AUJOURDHUI)["liberations"]
    assert [(x["mois"], x["montant"], x["cumul"], [c["nom"] for c in x["credits"]]) for x in lib] == [
        ("2027-02", 15000, 15000, ["Auto Exemple"]), ("2027-12", 10000, 25000, ["Prêt Exemple"])]


def test_taux_d_endettement_sur_les_revenus_recurrents(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour) VALUES ('Salaire Exemple', 200000, 'Mensuel', 28)")
    _credit(conn)
    _credit(conn, nom="Auto Exemple", famille="auto", restant_du=30000, mensualite=15000)
    e = credits.calculer(conn, AUJOURDHUI)["endettement"]
    assert (e["mensualites"], e["revenus"], e["taux"], e["seuil"], e["source"]) == (25000, 200000, 0.125, 0.35, "revenus")


def test_taux_d_endettement_sans_revenus_recurrents_prend_le_journal(conn):
    _credit(conn)
    for m in range(1, 13):
        conn.execute("INSERT INTO operations (date, type, montant, libelle, compte) VALUES (?, 'Revenu', 100000, 'X', 'A')",
                     (f"2026-{m:02d}-02" if m < 12 else "2025-12-02",))
    e = credits.calculer(conn, AUJOURDHUI)["endettement"]
    assert (e["revenus"], e["taux"], e["source"]) == (100000, 0.1, "journal")


def test_interets_payes_estimes(conn):
    """Emprunté 2 400 € il y a 10 mois à 100 €/mois avec intérêts : 1 000 € versés, 900 € de capital remboursé."""
    _credit(conn, capital_emprunte=240000, restant_du=150000, restant_au="2026-12-18", debut="2026-02-05",
            mensualite=10000, prochaine_date="2027-01-05")
    c = _un(conn)["calcul"]
    assert c["interets_payes"] == 10 * 10000 - 90000


def test_reserve_disponible_faible(conn):
    _credit(conn, nom="Réserve Exemple", famille="renouvelable", plafond=300000, restant_du=270000, mensualite=0,
            prochaine_date=None)
    c = _un(conn, "Réserve Exemple")["calcul"]
    assert (c["disponible"], c["part_disponible"], c["alerte_disponible"]) == (30000, 0.1, True)


# ---------------------------------------------------------------------------------- un crédit soldé par anticipation

def _reserve_et_achat(conn):
    """Une réserve payée seulement par un achat en plusieurs fois (le cas où l'anticipé était oublié)."""
    r = _credit(conn, "Réserve Exemple", famille="renouvelable", plafond=300000, restant_du=90000, mensualite=0,
                prochaine_date=None, taux=None, taeg=0.2)
    u = _credit(conn, "Achat Exemple", famille="renouvelable", parent_id=r, restant_du=90000, mensualite=15000)
    return r, u


def test_anticipe_note_sur_une_reserve_va_a_ses_achats(conn):
    r, _ = _reserve_et_achat(conn)
    _anticipe(conn, r, "2026-12-15", 76000)
    c = _un(conn, "Réserve Exemple")
    assert c["calcul"]["restant_estime"] == c["utilisations"][0]["calcul"]["restant_estime"] == 14000
    assert c["calcul"]["mois_restants"] == 1 and c["calcul"]["fin_estimee"] == "2027-01"
    assert len(c["anticipes"]) == 1 and c["utilisations"][0]["anticipes"] == []          # noté une fois, montré une fois


def test_anticipe_d_une_reserve_partage_entre_plusieurs_achats(conn):
    r, _ = _reserve_et_achat(conn)
    _credit(conn, "Achat Exemple 2", famille="renouvelable", parent_id=r, restant_du=50000, mensualite=5000)
    _anticipe(conn, r, "2026-12-15", 100000)
    c = _un(conn, "Réserve Exemple")
    assert [u["calcul"]["restant_estime"] for u in c["utilisations"]] == [0, 40000]
    _anticipe(conn, r, "2026-12-16", 41000, effet="solde")
    assert _un(conn, "Réserve Exemple")["calcul"]["restant_estime"] == 0


def test_anticipe_d_une_reserve_compte_pour_sa_charge_et_la_simulation(conn):
    r, u = _reserve_et_achat(conn)
    conn.execute("UPDATE credits SET libelle_bancaire = 'ORGANISME EXEMPLE' WHERE id = ?", (u,))
    ch = conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant) VALUES"
                      " ('Organisme Exemple', 'ORGANISME EXEMPLE', 15000)").lastrowid
    _anticipe(conn, r, "2026-12-15", 76000)
    lien = credits.charges_liees(conn, AUJOURDHUI)[ch]
    assert (lien["echeances"], lien["derniere"], lien["termine"]) == (1, "2027-01-05", False)
    assert credits.simuler_anticipe(conn, u, montant=1000, date="2026-12-20",
                                    aujourdhui=AUJOURDHUI)["avant"]["mois_restants"] == 1


def test_solder_avec_ou_sans_dernier_prelevement(conn):
    i = _credit(conn, "Réserve Exemple", famille="renouvelable", plafond=100000, restant_du=48000, mensualite=2000,
                taux=None, taeg=0.2)
    a = _anticipe(conn, i, "2026-12-15", 48300)
    c = _un(conn, "Réserve Exemple")
    assert c["calcul"]["restant_estime"] == 0 and c["calcul"]["solde_le"] == "2026-12-15"
    assert c["journal"]["statut"] == "soldé" and c["anticipes"][0]["a_confirmer"]
    credits.regler_effet_anticipe(conn, None, a, "solde_apres")
    c = _un(conn, "Réserve Exemple")
    assert c["calcul"]["restant_estime"] == 2000 and c["calcul"]["solde_le"] is None
    assert c["calcul"]["dernier_prelevement"] == {"date": "2027-01-05", "montant": 2000}
    assert not c["anticipes"][0]["a_confirmer"]
    apres = credits.calculer(conn, date(2027, 1, 6))["credits"][0]
    assert apres["calcul"]["restant_estime"] == 0 and apres["calcul"]["solde_le"] == "2027-01-05"
    credits.regler_effet_anticipe(conn, None, a, "solde")
    assert _un(conn, "Réserve Exemple")["calcul"]["restant_estime"] == 0
    with pytest.raises(ValueError, match="effet"):
        credits.regler_effet_anticipe(conn, None, a, "autre")
    with pytest.raises(ValueError, match="n'existe plus"):
        credits.regler_effet_anticipe(conn, None, 999, "solde")


def test_solde_annonce_par_l_organisme_fait_foi(conn):
    """Le montant annoncé solde le crédit même s'il est un peu sous le restant calculé."""
    i = _credit(conn)
    _anticipe(conn, i, "2026-12-15", 108000, effet="solde_apres")
    c = _un(conn)["calcul"]
    assert (c["restant_estime"], c["mois_restants"]) == (10000, 1)


def test_un_petit_anticipe_ne_demande_rien(conn):
    i = _credit(conn)
    _anticipe(conn, i, "2026-12-15", 30000)
    assert not _un(conn)["anticipes"][0]["a_confirmer"]


def test_premier_prelevement_vu_au_journal(conn):
    _credit(conn, libelle_bancaire="PRET EXEMPLE")
    for jour in ("2026-08-05", "2026-09-05", "2026-10-05"):
        _operation(conn, jour, "PRLV PRET EXEMPLE", 10000)
    assert _un(conn)["journal"]["premier"] == "2026-08-05"


def test_credits_a_suivre_sur_la_page_charges(conn):
    """Un crédit soldé, presque soldé ou sans charge se voit sur la page Charges ; un crédit en cours avec sa charge, non."""
    _credit(conn, "Prêt suivi", libelle_bancaire="PRET SUIVI")
    conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant) VALUES ('Prêt suivi', 'PRET SUIVI', 10000)")
    _credit(conn, "Prêt sans charge")
    solde, dernier = _credit(conn, "Prêt soldé"), _credit(conn, "Prêt presque soldé", libelle_bancaire="PRESQUE")
    ch = conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant, suspendue_le) VALUES"
                      " ('Presque', 'PRESQUE', 10000, '2026-12-16')").lastrowid
    _credit(conn, "Carte jamais utilisée", famille="carte", restant_du=0, mensualite=0, plafond=100000)
    _anticipe(conn, solde, "2026-12-15", 120000, effet="solde")
    _anticipe(conn, dernier, "2026-12-15", 110000, effet="solde_apres")
    suivi = {x["nom"]: x for x in credits.a_suivre(conn, AUJOURDHUI)}
    assert {n: x["etat"] for n, x in suivi.items()} == {"Prêt sans charge": "en cours", "Prêt soldé": "soldé",
                                                        "Prêt presque soldé": "dernier"}
    assert suivi["Prêt presque soldé"]["charges"] == [{"id": ch, "libelle": "Presque", "en_pause": True}]
    assert suivi["Prêt soldé"]["solde_le"] == "2026-12-15" and suivi["Prêt soldé"]["charges"] == []
    assert "Prêt soldé" not in {x["nom"] for x in credits.a_suivre(conn, date(2027, 9, 1))}      # six mois, pas plus


def test_charge_partie_avec_le_credit_revient_si_le_credit_repart(conn):
    """Un anticipé supprimé ou corrigé : le crédit n'est plus soldé, la charge que Rubaro avait retirée revient."""
    from pecule import recurrent
    i = _credit(conn, restant_au="2026-12-01", libelle_bancaire="PRET EXEMPLE")
    ch = conn.execute("INSERT INTO charges (libelle, libelle_bancaire, montant, fin_avec_credit) VALUES"
                      " ('Prêt', 'PRET EXEMPLE', 10000, 1)").lastrowid
    etat = lambda: tuple(conn.execute("SELECT suspendue_le, suspendue_motif FROM charges WHERE id = ?", (ch,)).fetchone())
    passer = lambda: recurrent.retirer_credits_termines(conn, credits.charges_liees(conn, AUJOURDHUI), aujourdhui=AUJOURDHUI)
    a = _anticipe(conn, i, "2026-12-15", 120000, effet="solde")
    assert passer() == 1 and etat() == ("2026-12-18", "credit")
    credits.regler_effet_anticipe(conn, None, a, "solde_apres")
    assert passer() == 1 and etat() == (None, "")
    conn.execute("UPDATE charges SET suspendue_le = '2026-12-18' WHERE id = ?", (ch,))       # en pause à la main
    assert passer() == 0 and etat()[0] == "2026-12-18"
