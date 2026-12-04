"""Cartes à débit différé : synthèse, rapprochement des règlements, répartitions (docs/reference/cartes-paypal.md § 1).
Données inventées : deux cartes, 1111 et 2222."""
import pytest

from pecule import cartes

C1, C2 = "Carte 1111 (Personne A)", "Carte 2222 (Personne B)"


@pytest.fixture
def jeu(conn):
    conn.execute("INSERT INTO comptes (nom, nature, numero_carte, ordre) VALUES ('Compte courant', 'courant', NULL, 0),"
                 f" ('{C1}', 'carte', '1111', 1), ('{C2}', 'carte', '2222', 2)")
    for i, (nom, type_) in enumerate((("Courses", "Dépense"), ("Loisirs", "Dépense"), ("Santé", "Dépense"),
                                      ("Salaires", "Revenu"))):
        conn.execute("INSERT INTO categories (nom, type, ordre) VALUES (?, ?, ?)", (nom, type_, i))
    _op(conn, "2026-03-05", "Dépense", 1000, C1, "Courses", "Supermarché", "2026-04-03")
    _op(conn, "2026-03-12", "Dépense", 2000, C1, "Loisirs", "Livres", "2026-04-03")
    _op(conn, "2026-03-20", "Dépense", 3000, C1, "Courses", "Supermarché", "2026-04-03")
    _reglement(conn, "2026-04-03", "DEBIT DIFFERE CARTE 1111", 6000)
    _op(conn, "2026-06-10", "Dépense", 5000, C2, "Santé", "Pharmacie", "2026-07-03")
    _op(conn, "2026-06-15", "Revenu", 2000, C2, "Santé", "Pharmacie", "2026-07-03")   # un remboursement
    _reglement(conn, "2026-07-03", "DEBIT DIFFERE CARTE 2222", 3000)
    return conn


def _op(conn, jour, type_, montant, compte, categorie, sous_categorie, reglement):
    conn.execute("INSERT INTO operations (date, type, montant, compte, categorie, sous_categorie, libelle,"
                 " date_reglement) VALUES (?, ?, ?, ?, ?, ?, 'ACHAT EXEMPLE', ?)",
                 (jour, type_, montant, compte, categorie, sous_categorie, reglement))


def _reglement(conn, jour, libelle, montant):
    conn.execute("INSERT INTO operations (date, type, montant, compte, categorie, libelle, budget, date_reglement)"
                 " VALUES (?, 'Dépense', ?, 'Compte courant', 'Courses', ?, 0, ?)", (jour, montant, libelle, jour))


def _ligne(vue, compte):
    return next(l for l in vue["synthese"]["lignes"] if l["compte"] == compte)


def test_est_reglement():
    assert cartes.est_reglement("DEBIT DIFFERE CARTE 1111") == "1111"
    assert cartes.est_reglement("debit differe xx 2222  ") == "2222"
    assert cartes.est_reglement("CB CAFE EXEMPLE") is None


def test_lister_cartes(jeu):
    assert cartes.lister_cartes(jeu) == [{"compte": C1, "numero": "1111"}, {"compte": C2, "numero": "2222"}]


def test_synthese_exemple(jeu):
    v = cartes.vue(jeu, 2026)
    assert v["cartes"] == [C1, C2]
    assert _ligne(v, C1) == {"compte": C1, "numero": "1111", "achats": 3, "total": 6000, "panier": 2000,
                             "premier": "2026-03-05", "dernier": "2026-03-20", "preleve": 6000, "ecart": 0,
                             "detail": "Complet"}
    assert v["synthese"]["totaux"] == {"achats": 4, "total": 9000, "preleve": 9000, "ecart": 0}


def test_remboursement_retranche(jeu):
    l = _ligne(cartes.vue(jeu, 2026), C2)
    assert (l["achats"], l["total"], l["panier"], l["ecart"], l["detail"]) == (1, 3000, 3000, 0, "Complet")
    # Le classeur additionne le remboursement aux achats : la comparaison passe l'option
    l = _ligne(cartes.vue(jeu, 2026, comme_le_classeur=True), C2)
    assert (l["achats"], l["total"], l["preleve"], l["ecart"], l["detail"]) == (2, 7000, 3000, 4000, "Partiel")


def test_carte_sans_achat_aucun(jeu):
    jeu.execute("INSERT INTO comptes (nom, nature, numero_carte, ordre) VALUES ('Carte 3333', 'carte', '3333', 3)")
    l = _ligne(cartes.vue(jeu, 2026), "Carte 3333")
    assert (l["achats"], l["total"], l["panier"], l["premier"], l["dernier"], l["preleve"], l["ecart"],
            l["detail"]) == (0, 0, None, None, None, 0, 0, "Aucun")


def test_rapprochement_exemple(jeu):
    r = cartes.vue(jeu, 2026)["rapprochement"]
    assert [m["mois"] for m in r["mois"]] == list(range(1, 13))
    avril, juillet = r["mois"][3], r["mois"][6]
    assert avril["par_carte"][C1] == {"preleve": 6000, "detaille": 6000}
    assert avril["par_carte"][C2] == {"preleve": 0, "detaille": 0}
    assert (avril["preleve"], avril["detaille"], avril["ecart"]) == (6000, 6000, 0)
    assert (juillet["preleve"], juillet["detaille"], juillet["ecart"]) == (3000, 3000, 0)
    assert r["totaux"] == {"preleve": 9000, "detaille": 9000, "ecart": 0}


def test_rapprochement_sur_la_date_de_reglement(jeu):
    _op(jeu, "2025-12-20", "Dépense", 1500, C1, "Loisirs", "Livres", "2026-01-03")
    _reglement(jeu, "2026-01-03", "DEBIT DIFFERE CARTE 1111", 1500)
    v = cartes.vue(jeu, 2026)
    janvier = v["rapprochement"]["mois"][0]
    assert (janvier["preleve"], janvier["detaille"], janvier["ecart"]) == (1500, 1500, 0)
    l = _ligne(v, C1)   # la synthèse lit l'année sur la date de la ligne : l'achat de décembre 2025 n'y est pas
    assert (l["achats"], l["total"], l["preleve"], l["ecart"], l["detail"]) == (3, 6000, 7500, -1500, "Partiel")


def test_par_categorie_toutes_les_categories(jeu):
    p = cartes.vue(jeu, 2026)["par_categorie"]
    assert [l["categorie"] for l in p["lignes"]] == ["Courses", "Loisirs", "Santé", "Salaires"]
    courses, _loisirs, sante, salaires = p["lignes"]
    assert courses == {"categorie": "Courses", "par_carte": {C1: 4000, C2: 0}, "total": 4000,
                       "part": pytest.approx(4 / 9), "moyenne": 333}
    assert (sante["par_carte"], sante["total"]) == ({C1: 0, C2: 3000}, 3000)
    assert (salaires["total"], salaires["part"]) == (0, 0)
    assert p["total"] == 9000


def test_par_categorie_hors_referentiel_a_la_fin(jeu):
    _op(jeu, "2026-05-02", "Dépense", 700, C1, "Ancienne catégorie", "", "2026-06-03")
    p = cartes.vue(jeu, 2026)["par_categorie"]
    assert p["lignes"][-1]["categorie"] == "Ancienne catégorie" and p["lignes"][-1]["total"] == 700


def test_par_mois_et_sous_categorie(jeu):
    v = cartes.vue(jeu, 2026)
    assert [m["mois"] for m in v["par_mois"]] == list(range(1, 13))
    assert v["par_mois"][2] == {"mois": 3, "par_carte": {C1: 6000, C2: 0}, "total": 6000}
    assert v["par_mois"][5]["total"] == 3000
    s = v["par_sous_categorie"]
    assert [(l["categorie"], l["sous_categorie"], l["total"]) for l in s["lignes"]] == [
        ("Courses", "Supermarché", 4000), ("Santé", "Pharmacie", 3000), ("Loisirs", "Livres", 2000)]
    assert s["lignes"][0]["par_carte"] == {C1: 4000, C2: 0}
    assert s["lignes"][0]["part"] == pytest.approx(4 / 9) and s["total"] == 9000


def test_repartition_sur_les_cartes_demandees(jeu):
    v = cartes.vue(jeu, 2026, cartes_repartition=[C1])
    assert [l["compte"] for l in v["synthese"]["lignes"]] == [C1, C2]
    assert v["par_categorie"]["lignes"][0]["par_carte"] == {C1: 4000}
    assert v["par_categorie"]["total"] == 6000
    assert v["par_mois"][5] == {"mois": 6, "par_carte": {C1: 0}, "total": 0}
    assert [l["sous_categorie"] for l in v["par_sous_categorie"]["lignes"]] == ["Supermarché", "Livres"]


def test_cartes_demandees_par_nom(jeu):
    v = cartes.vue(jeu, 2026, cartes=[C2])
    assert v["cartes"] == [C2] and [l["compte"] for l in v["synthese"]["lignes"]] == [C2]
    assert v["rapprochement"]["totaux"] == {"preleve": 3000, "detaille": 3000, "ecart": 0}


def test_cartes_annee_vide(jeu):
    v = cartes.vue(jeu, 2027)
    assert all(l["detail"] == "Aucun" and l["panier"] is None for l in v["synthese"]["lignes"])
    assert v["synthese"]["totaux"] == {"achats": 0, "total": 0, "preleve": 0, "ecart": 0}
    assert all(l["part"] is None for l in v["par_categorie"]["lignes"])
    assert v["par_sous_categorie"] == {"lignes": [], "total": 0}
    assert v["rapprochement"]["totaux"] == {"preleve": 0, "detaille": 0, "ecart": 0}


def test_sans_carte(conn):
    v = cartes.vue(conn, 2026)
    assert v["cartes"] == [] and v["synthese"]["lignes"] == [] and v["par_mois"][0] == {"mois": 1, "par_carte": {},
                                                                                         "total": 0}
