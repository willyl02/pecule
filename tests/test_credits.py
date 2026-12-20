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
    _credit(conn, "Réserve A", famille="renouvelable", plafond=100000, restant_du=50000, mensualite=2100,
            libelle_bancaire="ORGANISME EXEMPLE", prochaine_date=None, jour=5)
    parent = _credit(conn, "Réserve B", famille="renouvelable", plafond=300000, restant_du=90000, mensualite=0,
                     prochaine_date=None, jour=5)
    _credit(conn, "Achat B en 12 fois", famille="renouvelable", parent_id=parent, restant_du=90000, mensualite=15259,
            libelle_bancaire="ORGANISME EXEMPLE", prochaine_date=None, jour=5)
    for jour, montant in (("2026-12-07", 2100), ("2026-12-07", 15259), ("2026-11-06", 15259), ("2026-11-06", 2000)):
        _operation(conn, jour, "PRLV ORGANISME EXEMPLE", montant)
    a, b = _un(conn, "Réserve A"), _un(conn, "Réserve B")
    assert [p["montant"] for p in a["journal"]["paiements"]] == [2100, 2000]
    achat = b["utilisations"][0]
    assert [p["montant"] for p in achat["journal"]["paiements"]] == [15259, 15259]
    assert [p["montant"] for p in b["journal"]["paiements"]] == [15259, 15259]
    assert (a["journal"]["statut"], achat["journal"]["statut"], b["journal"]["statut"]) == ("prélevé",) * 3
    assert b["journal"]["total_annee"] == 30518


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
    a = _credit(conn, "Réserve A", famille="renouvelable", mensualite=2100, libelle_bancaire="ORGANISME EXEMPLE")
    b = _credit(conn, "Réserve B", famille="renouvelable", mensualite=0, prochaine_date=None)
    achat = _credit(conn, "Achat B", famille="renouvelable", parent_id=b, mensualite=15259,
                    libelle_bancaire="ORGANISME EXEMPLE")
    sans = _credit(conn, "Prêt sans libellé", famille="auto", reference="REF-7788", mensualite=9000)
    for jour, libelle, montant in (("2026-12-05", "ECH PRET MAISON", 80000), ("2026-12-07", "PRLV ORGANISME EXEMPLE", 2100),
                                   ("2026-12-07", "PRLV ORGANISME EXEMPLE", 15259),
                                   ("2026-11-07", "PRLV ORGANISME EXEMPLE", 15259)):
        _operation(conn, jour, libelle, montant)
    c_immo = charge("Crédit maison", "ECH PRET", 80000)
    c_a = charge("Réserve A", "ORGANISME", 2100)
    c_b = charge("Achat B", "ORGANISME", 15259)
    c_ref = charge("Prêt auto", "PRLV REF-7788", 9000)
    c_rien = charge("Électricité", "FOURNISSEUR", 9000)
    liens = credits.charges_liees(conn, AUJOURDHUI)
    assert {k: v["id"] for k, v in liens.items()} == {c_immo: immo, c_a: a, c_b: achat, c_ref: sans}
    assert liens[c_b] == {"id": achat, "nom": "Achat B", "credit_id": b, "rubrique": "organisme", "echeances": 8,
                          "derniere": "2027-08-05", "termine": False} and c_rien not in liens
    assert (liens[c_immo]["echeances"], liens[c_immo]["termine"]) == (2, False)
    assert _un(conn, "Maison")["charges"] == [{"id": c_immo, "libelle": "Crédit maison"}]
    assert _un(conn, "Réserve B")["utilisations"][0]["charges"] == [{"id": c_b, "libelle": "Achat B"}]
