"""Taux de charges fixes : toutes les dépenses récurrentes ramenées au mois, face aux revenus récurrents ramenés au
mois (0.17.0). Données inventées."""
from datetime import date

from pecule import credits
from pecule.taux_charges import calculer

AUJOURDHUI = date(2026, 12, 18)


def _periodicites(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1),"
                 " ('Trimestriel', 4, 0), ('Annuel', 1, 0)")


def _charge(conn, libelle, montant, periodicite="Mensuel", categorie="", **champs):
    colonnes = {"libelle": libelle, "montant": montant, "periodicite": periodicite, "categorie": categorie} | champs
    conn.execute(f"INSERT INTO charges ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                 tuple(colonnes.values()))


def _revenu(conn, libelle, montant, periodicite="Mensuel"):
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite) VALUES (?, ?, ?)", (libelle, montant, periodicite))


def test_toutes_les_charges_ramenees_au_mois_face_aux_revenus(conn):
    _periodicites(conn)
    _revenu(conn, "Salaire Exemple", 250000)
    _revenu(conn, "Prime Exemple", 120000, "Annuel")                          # 10 000 par mois
    _charge(conn, "Loyer Exemple", 70000, categorie="Logement")
    _charge(conn, "Assurance Exemple", 120000, "Annuel", "Assurances")        # 10 000 par mois
    _charge(conn, "Abonnement Exemple", 3000, "Trimestriel", "Abonnements")   # 1 000 par mois
    _charge(conn, "En pause Exemple", 5000, suspendue_le="2026-10-01")        # ne compte pas
    conn.execute("INSERT INTO livrets (titulaire, categorie, sous_categorie) VALUES ('Personne A', 'Épargne', 'Livret')")
    _charge(conn, "Versement Exemple", 10000, categorie="Livret", livret_id=1)   # à part : de l'épargne
    conn.execute("INSERT INTO categories (nom, type, nature) VALUES ('Épargne', 'Dépense', 'Épargne')")
    _charge(conn, "Virement Exemple", 5000, categorie="Épargne")                   # sa catégorie est de l'épargne
    # Un crédit payé par une charge (comptée une fois, en « Crédits »), un autre sans charge (sa mensualité compte)
    credits.enregistrer(conn, None, nom="Prêt auto Exemple", famille="consommation", restant_du=200000,
                        restant_au="2026-12-01", mensualite=20000, taux=0.0, prochaine_date="2027-01-05",
                        libelle_bancaire="PRET AUTO EXEMPLE")
    _charge(conn, "Prêt auto", 20000, categorie="Transport", libelle_bancaire="PRET AUTO EXEMPLE")
    credits.enregistrer(conn, None, nom="Prêt travaux Exemple", famille="consommation", restant_du=150000,
                        restant_au="2026-12-01", mensualite=15000, taux=0.0, prochaine_date="2027-01-05")
    # Un paiement en trois fois dans les douze mois : 36 000 sur douze mois, 3 000 par mois
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 36000, 3, '2027-01-15', 'Maison')")

    t = calculer(conn, AUJOURDHUI, revenus="moyenne")
    assert (t["revenus"], t["charges"], t["reste"], t["epargne"]) == (260000, 119000, 141000, 15000)
    assert calculer(conn, AUJOURDHUI)["revenus"] == 250000      # le mois médian : sans la prime annuelle
    assert round(t["taux"], 4) == 0.4577 and t["niveau"] == "ok" and t["seuils"] == [0.5, 0.7]
    assert [(p["groupe"], p["mensuel"]) for p in t["postes"]] == [
        ("Logement", 70000), ("Crédits", 35000), ("Assurances", 10000), ("Paiements en plusieurs fois", 3000),
        ("Abonnements", 1000)]
    assert t["credits_sans_charge"] == ["Prêt travaux Exemple"] and t["sans_montant"] == []


def test_niveaux_et_cas_vides(conn):
    _periodicites(conn)
    assert calculer(conn, AUJOURDHUI)["taux"] is None                         # ni revenus ni charges
    _revenu(conn, "Salaire Exemple", 100000)
    _charge(conn, "Loyer Exemple", 60000)
    _charge(conn, "Sans montant Exemple", None)
    t = calculer(conn, AUJOURDHUI)
    assert (t["taux"], t["niveau"], t["sans_montant"]) == (0.6, "attention", ["Sans montant Exemple"])
    assert t["postes"] == [{"groupe": "Sans catégorie", "mensuel": 60000, "nombre": 1}]
    _charge(conn, "Assurance Exemple", 15000)
    assert calculer(conn, AUJOURDHUI)["niveau"] == "haut"


def test_revenus_irreguliers_le_mois_median_ecarte_les_pics(conn):
    """Un salaire irrégulier avec des pics en mai, novembre et décembre : la moyenne les étale sur l'année, le mois
    médian donne ce qui arrive un mois ordinaire."""
    _periodicites(conn)
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, variable) VALUES ('Salaire Exemple', 200000,"
                 " 'Mensuel', 1)")
    conn.executemany("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, ?, ?)",
                     [(5, 500000), (11, 400000), (12, 450000)])
    _charge(conn, "Loyer Exemple", 70000)
    moyenne = calculer(conn, AUJOURDHUI, revenus="moyenne")
    mediane = calculer(conn, AUJOURDHUI, revenus="mediane")
    assert (moyenne["revenus"], mediane["revenus"]) == (262500, 200000)        # 3 150 000 / 12 ; mois ordinaire
    assert mediane["revenus_mode"] == "mediane" and mediane["revenus_moyenne"] == 262500
    assert mediane["pics"] == [5, 11, 12] and round(mediane["taux"], 2) == 0.35
    assert calculer(conn, AUJOURDHUI)["revenus_mode"] == "mediane"            # par défaut, le mois médian


def test_taux_mois_par_mois_avec_les_paiements_annuels(conn):
    """Mois par mois, les charges qui tombent vraiment ce mois-là face aux revenus du mois : la taxe annuelle
    d'octobre y pèse de tout son poids, alors que le taux lissé n'en compte qu'un douzième."""
    _periodicites(conn)
    _revenu(conn, "Salaire Exemple", 200000)
    _charge(conn, "Loyer Exemple", 70000)
    _charge(conn, "Taxe Exemple", 120000, "Annuel", premier_mois=10)
    _charge(conn, "En pause Exemple", 5000, suspendue_le="2026-10-01")
    conn.execute("INSERT INTO categories (nom, type, nature) VALUES ('Épargne', 'Dépense', 'Épargne')")
    _charge(conn, "Virement Exemple", 5000, categorie="Épargne")
    credits.enregistrer(conn, None, nom="Prêt Exemple", famille="consommation", restant_du=150000,
                        restant_au="2026-12-01", mensualite=10000, taux=0.0, prochaine_date="2027-01-05")
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-03-15')")
    t = calculer(conn, AUJOURDHUI)
    mois = {m["mois"]: m for m in t["par_mois"]}
    assert len(t["par_mois"]) == 12 and all(m["revenus"] == 200000 for m in t["par_mois"])
    assert (mois[1]["charges"], mois[3]["charges"], mois[10]["charges"]) == (80000, 90000, 200000)
    assert (mois[1]["taux"], mois[3]["taux"], mois[10]["taux"]) == (0.4, 0.45, 1.0)
    assert t["mois_max"] == 10


def test_taux_des_mois_ordinaires_sans_les_mois_de_prime(conn):
    """Les mois de prime écartés, le taux réel des autres mois : ce qui y tombe vraiment (la taxe d'octobre comprise)
    face à ce qu'ils rapportent. Sans pic, pas de mois ordinaires à part."""
    _periodicites(conn)
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, variable) VALUES ('Salaire Exemple', 200000,"
                 " 'Mensuel', 1)")
    _charge(conn, "Loyer Exemple", 70000)
    _charge(conn, "Taxe Exemple", 120000, "Annuel", premier_mois=10)
    assert calculer(conn, AUJOURDHUI)["ordinaires"] is None
    conn.executemany("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, ?, ?)",
                     [(5, 500000), (11, 400000), (12, 450000)])
    t = calculer(conn, AUJOURDHUI)
    assert t["taux"] == 0.4                                         # 80 000 lissés sur 200 000
    o = t["ordinaires"]
    assert o["mois"] == [1, 2, 3, 4, 6, 7, 8, 9, 10]
    assert (o["charges"], o["revenus"]) == (83333, 200000)           # 750 000 et 1 800 000 sur neuf mois
    assert round(o["taux"], 4) == 0.4167 and o["niveau"] == "ok"
