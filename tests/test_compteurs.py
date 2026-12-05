"""Les compteurs d'eau et d'électricité : réglages, saisie des factures, chaîne des index, projections, synthèses
(docs/reference/compteurs.md). Données inventées."""
from datetime import date

import pytest

from pecule import classement, compteurs, referentiels
from pecule.referentiels import EnUsage


@pytest.fixture
def base(conn):
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Logement", type="Dépense", nature="Besoin",
                                             budget_variable=False)
    for nom in ("Eau", "Électricité"):
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    return conn


EAU_1 = {"date_facture": "2025-09-15", "debut": "2025-03-01", "fin": "2025-08-31", "index_depart": 1200, "index_fin": 1260,
             "montants": {"eau": 12000, "assainissement": 9000, "organismes": 2500}, "total_facture": 23500,
             "mensualite": 4000}


def _eau(conn, id=None, **champs):
    return compteurs.enregistrer_facture(conn, None, "eau", id=id, **{**EAU_1, **champs})


def _actions(conn):
    return [r[0] for r in conn.execute("SELECT quoi FROM actions ORDER BY id")]


# ------------------------------------------------------------------ tâche 1 : réglages et saisie
def test_deux_compteurs_crees_par_la_migration(base):
    assert [r[0] for r in base.execute("SELECT id FROM compteurs ORDER BY id")] == ["eau", "electricite"]
    eau = compteurs.lire_compteur(base, "eau")
    assert (eau["derive_prix"], eau["derive_volume"], eau["categorie"]) == (0, 0, None)
    assert eau["reglage"].factures_par_an == 2 and compteurs.REGLAGES["electricite"].cadrans == 2
    assert list(compteurs.REGLAGES["eau"].blocs) == ["eau", "assainissement", "organismes", "regularisation"]
    assert list(compteurs.REGLAGES["electricite"].blocs) == ["abonnement", "consommation", "services", "taxes", "tva"]


def test_enregistrer_facture_eau(base):
    id = _eau(base)
    [f] = compteurs.lister_factures(base, "eau")
    assert f["id"] == id and f["index_fin"] == 1260 and f["eau"] == 12000 and f["regularisation"] is None
    assert f["total_facture"] == 23500 and f["exceptionnelle"] == 0
    assert _actions(base)[-1] == "facture d'eau"
    assert base.execute("SELECT detail FROM actions ORDER BY id DESC").fetchone()[0] == "du 15/09/2025"


def test_modifier_facture(base):
    id = _eau(base)
    assert _eau(base, id=id, total_facture=23400) == id
    [f] = compteurs.lister_factures(base, "eau")
    assert f["total_facture"] == 23400


def test_aucun_montant_refuse(base):
    with pytest.raises(ValueError, match="au moins un montant"):
        _eau(base, montants={"eau": None})


def test_fin_en_double_refusee(base):
    _eau(base)
    with pytest.raises(ValueError, match="finit déjà le 31/08/2025"):
        _eau(base, date_facture="2025-10-01")


def test_fin_avant_debut_refusee(base):
    with pytest.raises(ValueError, match="doit suivre son début"):
        _eau(base, fin="2025-02-28")
    elec = {"date_facture": "2025-01-10", "debut": "2024-01-01", "fin": "2024-12-31", "index_depart": 10000, "index_fin": 13500,
                "montants": {"consommation": 80000}}
    compteurs.enregistrer_facture(base, None, "electricite", id=None, **elec)
    with pytest.raises(ValueError, match="doit suivre son début"):   # début = fin de la précédente + 1 jour
        compteurs.enregistrer_facture(base, None, "electricite", id=None, **{**elec, "debut": None,
                                      "index_depart": None, "fin": "2025-01-01", "index_fin": 13600})


def test_index_qui_recule_refuse(base):
    _eau(base)
    seconde = {"date_facture": "2026-03-15", "debut": None, "index_depart": None, "fin": "2026-02-28", "index_fin": 1250}
    with pytest.raises(ValueError, match="plus petit que l'index de début"):
        _eau(base, **seconde)
    _eau(base, **{**seconde, "index_depart": 0})   # nouveau compteur
    assert len(compteurs.lister_factures(base, "eau")) == 2


def test_modifier_qui_casse_la_suivante_refuse(base):
    id = _eau(base)
    _eau(base, date_facture="2026-03-15", debut=None, index_depart=None, fin="2026-02-28", index_fin=1300)
    with pytest.raises(ValueError, match="partirait d'un index plus grand"):
        _eau(base, id=id, index_fin=1310)


def test_cadran_2_refuse_pour_l_eau(base):
    with pytest.raises(ValueError, match="cadran"):
        _eau(base, index_fin_2=10)


def test_bloc_inconnu_refuse(base):
    with pytest.raises(ValueError, match="tva"):
        _eau(base, montants={"eau": 100, "tva": 20})


def test_compteur_inconnu_refuse(base):
    with pytest.raises(ValueError, match="Compteur inconnu"):
        compteurs.enregistrer_facture(base, None, "gaz", id=None, **EAU_1)


def test_supprimer_facture(base):
    id = _eau(base)
    compteurs.supprimer_facture(base, None, "eau", id)
    assert compteurs.lister_factures(base, "eau") == [] and _actions(base)[-1] == "facture d'eau supprimée"


def test_regler_compteur(base):
    compteurs.regler(base, None, "electricite", derive_prix=0.03, derive_volume=0.02, mensualite=8000,
                     categorie="Logement", sous_categorie="Électricité")
    e = compteurs.lire_compteur(base, "electricite")
    assert (e["derive_prix"], e["derive_volume"], e["mensualite"]) == (0.03, 0.02, 8000)
    assert (e["categorie"], e["sous_categorie"]) == ("Logement", "Électricité")
    assert _actions(base)[-1] == "réglages du compteur"
    with pytest.raises(ValueError, match="n'existe pas"):
        compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                         sous_categorie="Gaz")
    compteurs.regler(base, None, "electricite", derive_prix=0, derive_volume=0, mensualite=None, categorie=None,
                     sous_categorie=None)
    assert compteurs.lire_compteur(base, "electricite")["categorie"] is None


def test_renommer_suit_le_compteur(base):
    compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                     sous_categorie="Eau")
    sc = base.execute("SELECT id, categorie_id FROM sous_categories WHERE nom = 'Eau'").fetchone()
    referentiels.enregistrer_sous_categorie(base, None, id=sc[0], categorie_id=sc[1], nom="Eau potable")
    classement.renommer_categorie_partout(base, "Logement", "Maison")
    e = compteurs.lire_compteur(base, "eau")
    assert (e["categorie"], e["sous_categorie"]) == ("Maison", "Eau potable")


def test_supprimer_sous_categorie_d_un_compteur_refusee(base):
    compteurs.regler(base, None, "eau", derive_prix=0, derive_volume=0, mensualite=None, categorie="Logement",
                     sous_categorie="Eau")
    sc = base.execute("SELECT id FROM sous_categories WHERE nom = 'Eau'").fetchone()[0]
    with pytest.raises(EnUsage, match="compteur"):
        referentiels.supprimer_sous_categorie(base, None, sc)


# ------------------------------------------------------------------ tâche 2 : chaîne, projections, synthèses
AUJOURD_HUI = date(2026, 6, 10)
FIN_2027 = date(2027, 12, 31)
# Cinq factures d'eau semestrielles inventées (index 1 000 → 1 280) ; régularisation de −10 € sur la quatrième.
EAUX = [
    ("2024-03-15", "2024-02-29", 1050, (10000, 8000, 2000, None), 20000, 3500),
    ("2024-09-15", "2024-08-31", 1110, (12000, 9000, 2500, None), 23500, 3600),
    ("2025-03-15", "2025-02-28", 1162, (10400, 8300, 2100, None), 20800, 3700),
    ("2025-09-15", "2025-08-31", 1225, (12600, 9400, 2600, -1000), 23600, 3800),
    ("2026-03-15", "2026-02-28", 1280, (11000, 8500, 2200, None), 21650, 3900),   # total imprimé : 50 c d'écart
]


def _eaux(conn, n=5, derives=(0.03, 0.02), exceptionnelles=()):
    ids = []
    for i, (jour, fin, index, (eau, ass, org, reg), total, mens) in enumerate(EAUX[:n]):
        premiere = {"debut": "2023-09-01", "index_depart": 1000} if i == 0 else {}
        ids.append(compteurs.enregistrer_facture(
            conn, None, "eau", id=None, date_facture=jour, fin=fin, index_fin=index, total_facture=total,
            mensualite=mens, exceptionnelle=i in exceptionnelles, **premiere,
            montants={"eau": eau, "assainissement": ass, "organismes": org, "regularisation": reg}))
    compteurs.regler(conn, None, "eau", derive_prix=derives[0], derive_volume=derives[1], mensualite=None,
                     categorie="Logement", sous_categorie="Eau")
    return ids


ELECS = [  # trois factures annuelles inventées ; le second cadran apparaît sur la deuxième
    ("2023-01-10", "2022-12-31", 13500, None, (15000, 70000, None, 8000, 9000), 102000, 96000),
    ("2024-01-10", "2023-12-31", 16000, 600, (15500, 65000, None, 7500, 8800), 96800, 98000),
    ("2025-01-10", "2024-12-31", 19300, 1300, (16000, 80000, None, 7900, 10400), 114350, 100000),
]


def _elecs(conn):
    for i, (jour, fin, index, index_2, blocs, total, reglees) in enumerate(ELECS):
        premiere = {"debut": "2022-01-01", "index_depart": 10000} if i == 0 else {}
        compteurs.enregistrer_facture(
            conn, None, "electricite", id=None, date_facture=jour, fin=fin, index_fin=index, index_fin_2=index_2,
            total_facture=total, reglees=reglees, **premiere,
            montants=dict(zip(("abonnement", "consommation", "services", "taxes", "tva"), blocs, strict=True)))
    compteurs.regler(conn, None, "electricite", derive_prix=0.03, derive_volume=0.02, mensualite=8500,
                     categorie="Logement", sous_categorie="Électricité")


def _operation(conn, jour, type_, montant, sous_categorie="Eau", categorie="Logement"):
    conn.execute("INSERT INTO operations (date, type, montant, categorie, sous_categorie, libelle)"
                 " VALUES (?, ?, ?, ?, ?, 'PRLV EXEMPLE')", (jour, type_, montant, categorie, sous_categorie))


def test_chaine_des_index(base):
    _eaux(base, 3)
    f = compteurs.factures(base, "eau")
    assert [x["index_debut"] for x in f] == [1000, 1050, 1110] and [x["volume"] for x in f] == [50, 60, 52]
    assert [x["debut"] for x in f] == ["2023-09-01", "2024-02-29", "2024-08-31"]
    assert f[1]["jours"] == (date(2024, 8, 31) - date(2024, 2, 29)).days
    assert all(x["statut"] == "réel" and not x["a_completer"] for x in f)


def test_exemple_eau_compteurs_md(base):
    _eau(base)
    [f] = compteurs.factures(base, "eau")
    assert (f["volume"], f["jours"], f["total_calcule"], f["ecart"]) == (60, 183, 23500, 0)
    assert f["prix_unitaire"] == pytest.approx(391.67, abs=0.01) and f["par_jour"] == pytest.approx(60 / 183)


def test_exemple_electricite_compteurs_md(base):
    compteurs.enregistrer_facture(base, None, "electricite", id=None, date_facture="2025-01-10", debut="2024-01-01",
                                  fin="2024-12-31", index_depart=10000, index_fin=13500, index_fin_2=600,
                                  montants={"abonnement": 15000, "consommation": 87500}, total_facture=102500,
                                  reglees=96000)
    [f] = compteurs.factures(base, "electricite")
    assert (f["volume"], f["total_calcule"], f["solde"], f["jours"]) == (4100, 102500, 6500, 366)
    assert f["prix_unitaire"] == pytest.approx(25.0)


def test_second_cadran_part_de_zero(base):
    _elecs(base)
    f = compteurs.factures(base, "electricite")
    assert [x["index_debut_2"] for x in f] == [None, 0, 600] and [x["volume"] for x in f] == [3500, 3100, 4000]
    assert [x["debut"] for x in f] == ["2022-01-01", "2023-01-01", "2024-01-01"]
    assert [x["solde"] for x in f] == [6000, -1200, 14350] and f[2]["ecart"] == -50


def test_nouveau_compteur_index_de_depart(base):
    _eaux(base, 2)
    compteurs.enregistrer_facture(base, None, "eau", id=None, date_facture="2025-03-15", fin="2025-02-28",
                                  index_depart=0, index_fin=52, montants={"eau": 10400})
    f = compteurs.factures(base, "eau")
    assert (f[2]["index_debut"], f[2]["volume"]) == (0, 52)


def test_supprimer_facture_du_milieu_rechaine(base):
    ids = _eaux(base, 3)
    compteurs.supprimer_facture(base, None, "eau", ids[1])
    f = compteurs.factures(base, "eau")
    assert (f[1]["index_debut"], f[1]["volume"], f[1]["debut"]) == (1050, 112, "2024-02-29")


def test_supprimer_la_facture_d_un_nouveau_compteur_refuse(base):
    _eaux(base, 2)
    id = compteurs.enregistrer_facture(base, None, "eau", id=None, date_facture="2025-03-15", fin="2025-02-28",
                                       index_depart=0, index_fin=52, montants={"eau": 10400})
    compteurs.enregistrer_facture(base, None, "eau", id=None, date_facture="2025-09-15", fin="2025-08-31",
                                  index_fin=110, montants={"eau": 12000})
    with pytest.raises(ValueError, match="partirait d'un index plus grand"):
        compteurs.supprimer_facture(base, None, "eau", id)


def test_projection_meme_periode_annee_precedente(base):
    _eaux(base)
    f = compteurs.factures(base, "eau", jusqu_a=FIN_2027)
    assert [x["statut"] for x in f] == ["réel"] * 5 + ["projection"] * 3
    p6, p7, p8 = f[5:]
    assert (p6["date_facture"], p6["debut"], p6["fin"], p6["jours"]) == ("2026-09-15", "2026-02-28", "2026-08-31", 184)
    assert (p6["volume"], p6["total_calcule"]) == (64, 25845)     # 63 × 1,02 ; (23 600 + 1 000) × 1,03 × 1,02
    assert (p7["volume"], p7["total_calcule"]) == (56, 22798)     # 55 × 1,02 ; 21 700 × 1,03 × 1,02
    assert (p8["date_facture"], p8["volume"], p8["total_calcule"]) == ("2027-09-15", 65, 27153)
    assert p6["index_fin"] is None and p6["total_facture"] is None and p6["ecart"] is None
    assert all(v is None for v in p6["montants"].values())


def test_projection_eau_comme_le_classeur(base):
    _eaux(base)
    p6 = compteurs.factures(base, "eau", jusqu_a=FIN_2027, comme_le_classeur=True)[5]
    assert (p6["volume"], p6["total_calcule"]) == (64, 25338)     # sans la dérive du volume sur le coût


def test_projection_electricite(base):
    _elecs(base)
    p = compteurs.factures(base, "electricite", jusqu_a=date(2026, 12, 31), comme_le_classeur=True)[3]
    assert (p["date_facture"], p["debut"], p["fin"], p["jours"]) == ("2026-01-10", "2025-01-01", "2025-12-31", 365)
    assert (p["volume"], p["total_calcule"]) == (4080, 120084)    # 114 300 × 1,03 × 1,02, aussi pour le classeur


def test_exceptionnelle_sautee_comme_reference(base):
    _eaux(base, exceptionnelles=(3,))
    p6 = compteurs.factures(base, "eau", jusqu_a=FIN_2027)[5]
    assert p6["date_facture"] == "2026-09-15"                      # les dates suivent la même période
    assert (p6["volume"], p6["total_calcule"]) == (61, 24689)     # mais les montants viennent de septembre 2024


def test_exceptionnelle_seule_reference_gardee(base):
    _eaux(base, 2, exceptionnelles=(0,))
    p3 = compteurs.factures(base, "eau", jusqu_a=FIN_2027)[2]
    assert p3["volume"] == 51                                       # 50 × 1,02


def test_horizon_en_lignes(base):
    _eaux(base)
    f = compteurs.factures(base, "eau", lignes=29)
    assert len(f) == 29 and f[-1]["statut"] == "projection"
    assert compteurs.factures(base, "eau")[-1]["statut"] == "réel"   # sans horizon : rien de projeté


def test_moins_d_un_an_pas_de_projection(base):
    _eaux(base, 1)
    v = compteurs.vue(base, "eau", AUJOURD_HUI)
    assert [x["statut"] for x in v["factures"]] == ["réel"]
    assert v["prochaine"] == {"date_facture": None, "debut": "2024-02-29", "fin": "2024-08-29"}
    assert v["en_ce_moment"]["volume"] is None and v["hypotheses"]["consommation_reference"] is None


def test_sans_facture_vue_vide(base):
    v = compteurs.vue(base, "electricite", AUJOURD_HUI)
    assert v["factures"] == [] and v["par_annee"]["lignes"] == [] and v["prochaine"] is None
    assert v["en_ce_moment"]["reelles"] == 0 and v["en_ce_moment"]["cout"] is None
    assert v["en_ce_moment"]["dernier_releve"] is None and v["composition"] == [] and v["rythme"] == []
    assert v["compteur"]["unite"] == "kWh" and v["compteur"]["blocs"][0]["cle"] == "abonnement"


def test_en_ce_moment_eau(base):
    _eaux(base)
    _operation(base, "2026-04-16", "Dépense", 9000)
    m = compteurs.vue(base, "eau", AUJOURD_HUI)["en_ce_moment"]
    assert (m["reelles"], m["volume"], m["cout"], m["cout_par_mois"]) == (5, 118, 45250, 3771)
    assert (m["mensualite"], m["paye"], m["annee"], m["dernier_releve"], m["dernier_index"]) == (
        3900, 9000, 2026, "2026-02-28", 1280)
    assert m["prix_moyen"] == pytest.approx(45250 / 118)
    assert compteurs.vue(base, "eau", AUJOURD_HUI, comme_le_classeur=True)["en_ce_moment"]["cout"] == 45300


def test_en_ce_moment_electricite(base):
    _elecs(base)
    v = compteurs.vue(base, "electricite", AUJOURD_HUI)
    m, h = v["en_ce_moment"], v["hypotheses"]
    assert (m["volume"], m["cout"], m["mensualite"], m["dernier_index"]) == (4000, 114350, 8500, 19300)
    assert (h["consommation_reference"], h["derive_prix"], h["mensualite"]) == (3533, 0.03, 8500)
    assert h["prix_reference"] == pytest.approx((102000 + 96800 + 114350) / 10600)


def test_reference_absente_trop_peu_de_factures(base):
    _eaux(base, 3)
    h = compteurs.vue(base, "eau", AUJOURD_HUI)["hypotheses"]
    assert h["consommation_reference"] is None and h["prix_reference"] is None


def test_reference_eau(base):
    _eaux(base)
    h = compteurs.vue(base, "eau", AUJOURD_HUI)["hypotheses"]
    assert h["consommation_reference"] == 115                     # (60 + 52 + 63 + 55) / 2
    assert h["prix_reference"] == pytest.approx((23500 + 20800 + 23600 + 21650) / 230)


def test_reference_saute_exceptionnelle(base):
    _eaux(base, exceptionnelles=(3,))
    assert compteurs.vue(base, "eau", AUJOURD_HUI)["hypotheses"]["consommation_reference"] == 109   # 217 / 2
    assert compteurs.vue(base, "eau", AUJOURD_HUI, comme_le_classeur=True)["hypotheses"][
        "consommation_reference"] == 115


def test_paye_par_couple_rembourse_deduit(base):
    _eaux(base, 1)
    _operation(base, "2026-04-16", "Dépense", 9000)
    _operation(base, "2026-05-02", "Revenu", 1000)
    _operation(base, "2025-12-30", "Dépense", 7000)
    assert compteurs.paye(base, "eau", 2026) == 8000
    assert compteurs.paye(base, "eau", 2026, comme_le_classeur=True) == 10000


def test_paye_sans_rattachement_none(base):
    _operation(base, "2026-04-16", "Dépense", 9000)
    assert compteurs.paye(base, "eau", 2026) is None
    assert compteurs.paye(base, "eau", 2026, comme_le_classeur=True) == 9000


def test_par_annee(base):
    _eaux(base)
    _operation(base, "2025-04-16", "Dépense", 40000)
    _operation(base, "2026-04-16", "Dépense", 8000)
    pa = compteurs.vue(base, "eau", AUJOURD_HUI, jusqu_a=FIN_2027)["par_annee"]
    lignes = {x["annee"]: x for x in pa["lignes"]}
    assert list(lignes) == [2024, 2025, 2026, 2027]
    assert (lignes[2024]["volume"], lignes[2024]["facture"], lignes[2024]["preleve"], lignes[2024]["ecart"],
            lignes[2024]["statut"]) == (110, 43500, None, None, "réel")
    assert (lignes[2025]["facture"], lignes[2025]["preleve"], lignes[2025]["ecart"]) == (44400, 40000, 4400)
    assert lignes[2025]["evolution"] == pytest.approx(44400 / 43500 - 1) and lignes[2025]["cout_par_mois"] == 3700
    assert (lignes[2026]["statut"], lignes[2026]["volume"], lignes[2026]["facture"], lignes[2026]["ecart"]) == (
        "projection", 119, 47545, None)
    assert (lignes[2027]["volume"], lignes[2027]["facture"]) == (121, 49951)
    assert pa["reel"] == {"volume": 225, "facture": 87900, "preleve": 40000}
    assert pa["projection"] == {"volume": 240, "facture": 97496, "preleve": 8000}


def test_composition_factures_recues_seulement(base):
    _eaux(base)
    v = compteurs.vue(base, "eau", AUJOURD_HUI, jusqu_a=FIN_2027)
    assert [c["annee"] for c in v["composition"]] == [2024, 2025, 2026]
    assert v["composition"][1]["montants"] == {"eau": 23000, "assainissement": 17700, "organismes": 4700,
                                               "regularisation": -1000}
    assert v["composition"][2]["montants"]["eau"] == 11000
    assert len(v["rythme"]) == 8 and v["rythme"][-1]["statut"] == "projection"
    assert v["prochaine"] == {"date_facture": "2026-09-15", "debut": "2026-02-28", "fin": "2026-08-31"}
    assert v["totaux_reels"]["volume"] == 280 and v["totaux_reels"]["ecart"] == 50
