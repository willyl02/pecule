"""Les lecteurs de factures d'eau et d'électricité (spec lot 8 § 6.2). PDF inventés."""
from pecule.pdf import compteurs, texte
from tests.pdf import fabrique as F


def _lire(lecteur, lignes):
    t = texte.extraire(F.pdf(lignes))
    assert lecteur.reconnait(t)
    return lecteur.lire(t)


def test_lire_une_facture_d_eau():
    r = _lire(compteurs.EAU, F.FACTURE_EAU)
    [s] = r["saisies"]
    assert (s["page"], s["onglet"]) == ("eau", None)
    assert s["champs"] == {"date_facture": "2025-12-09", "debut": "2025-06-20", "fin": "2025-11-22",
                           "index_depart": 900, "index_fin": 960,
                           "montants": {"eau": 15000, "assainissement": 21000, "organismes": 3500},
                           "total_facture": 39500, "mensualite": 8000}
    assert (r["controles"], r["rien"], s["manquants"]) == ([], None, [])


def test_lire_une_facture_d_eau_2026():
    r = _lire(compteurs.EAU, F.FACTURE_EAU_2026)
    [s] = r["saisies"]
    assert s["champs"] == {"date_facture": "2026-07-08", "fin": "2026-05-18", "index_depart": 960, "index_fin": 1010,
                           "montants": {"eau": 15000, "assainissement": 24000, "organismes": 4000,
                                        "regularisation": 2000},
                           "total_facture": 45000, "mensualite": 10000}
    assert s["manquants"] == ["debut"] and r["controles"] == []


def test_lire_l_echeancier_d_une_facture_d_eau():
    lignes = [l.replace("{a}", "2027") for l in F.FACTURE_EAU_ECHEANCIER]
    r = _lire(compteurs.EAU, lignes)
    e = r["saisies"][0]["champs"]["echeancier"]
    assert e[0] == {"date": "2027-01-11", "montant": 20000, "solde": True}
    assert e[1] == {"date": "2027-02-02", "montant": 5000, "solde": False}
    assert e[-1] == {"date": "2027-09-09", "montant": 4996, "solde": False} and len(e) == 9 and r["controles"] == []
    en_cours = _lire(compteurs.EAU, [l.replace("Votre  nouvel  échéancier*", "Echéancier  en  cours") for l in lignes])
    assert en_cours["saisies"][0]["champs"]["echeancier"] == e
    faux = _lire(compteurs.EAU, [l.replace("prélever : 399,96", "prélever : 450,00") for l in lignes])
    assert "échéancier" in faux["controles"][0]


def test_lire_une_facture_d_electricite():
    r = _lire(compteurs.ELECTRICITE, F.FACTURE_ELECTRICITE)
    [s] = r["saisies"]
    assert s["page"] == "electricite"
    assert s["champs"] == {"date_facture": "2026-12-02", "debut": "2025-11-14", "fin": "2026-11-13",
                           "index_depart": 20000, "index_fin": 23000, "index_depart_2": 1000, "index_fin_2": 2600,
                           "montants": {"abonnement": 15000, "consommation": 70000, "services": 0, "taxes": 15000,
                                        "tva": 20000},
                           "total_facture": 120000, "reglees": 110000}
    assert r["controles"] == [] and r["rien"] is None


def test_compteur_base_puis_heures_pleines_creuses():
    """Le cadran principal continue l'index « Base » ; les heures pleines apparaissent en cours d'année."""
    lignes = list(F.FACTURE_ELECTRICITE)
    i = lignes.index("  Heures  Pleines  1000  1500  500  500  0,1400  70,00  €")
    lignes[i:i + 2] = ["  Base  -  Compteur  N°00000000000001  18000  20000  2000  2000  0,1800  360,00  €"]
    s = _lire(compteurs.ELECTRICITE, lignes)["saisies"][0]["champs"]
    assert (s["index_depart"], s["index_fin"], s["index_depart_2"], s["index_fin_2"]) == (18000, 23000, 1500, 2600)


def test_avoir_rien_a_enregistrer():
    r = _lire(compteurs.ELECTRICITE, F.AVOIR_ELECTRICITE)
    assert r["saisies"] == [] and "rien à enregistrer" in r["rien"]


def test_eau_total_incoherent_signale():
    lignes = [l.replace("370,00  395,00", "370,00  400,00") for l in F.FACTURE_EAU]
    r = _lire(compteurs.EAU, lignes)
    assert len(r["controles"]) == 1 and "395,00" in r["controles"][0] and "400,00" in r["controles"][0]


def test_champs_manquants_listes():
    lignes = [l for l in F.FACTURE_EAU if "mensualit" not in l]
    s = _lire(compteurs.EAU, lignes)["saisies"][0]
    assert "mensualite" not in s["champs"] and s["manquants"] == ["mensualite"]


def test_espaces_doubles_ou_colles():
    espaces = [l.replace("DISTRIBUTIONDEL'EAU", "DISTRIBUTION  DE  L'EAU").replace("Totalgénéral", "Total  général")
               for l in F.FACTURE_EAU]
    assert _lire(compteurs.EAU, espaces)["saisies"][0]["champs"] == _lire(compteurs.EAU, F.FACTURE_EAU)["saisies"][0]["champs"]


def test_l_eau_n_est_pas_l_electricite():
    t_eau = texte.extraire(F.pdf(F.FACTURE_EAU))
    t_elec = texte.extraire(F.pdf(F.FACTURE_ELECTRICITE))
    assert not compteurs.ELECTRICITE.reconnait(t_eau) and not compteurs.EAU.reconnait(t_elec)


def test_lire_un_echeancier_d_electricite():
    lignes = [l.replace("{a}", "2027") for l in F.ECHEANCIER_ELECTRICITE]
    r = _lire(compteurs.ECHEANCIER_ELECTRICITE, lignes)
    [s] = r["saisies"]
    e = s["champs"]["echeancier"]
    assert (s["page"], s["onglet"], s["manquants"]) == ("electricite", "echeancier", [])
    assert [x["date"] for x in e] == [f"2027-{m:02d}-08" for m in range(1, 12)]
    assert [x["montant"] for x in e] == [7000] * 10 + [6550] and not any(x["solde"] for x in e)
    t = texte.extraire(F.pdf(lignes))
    assert compteurs.ECHEANCIER_ELECTRICITE.titre(t) == "Échéancier d'électricité du 2 décembre 2026"
    assert not compteurs.ELECTRICITE.reconnait(t) and not compteurs.EAU.reconnait(t)
    assert not compteurs.ECHEANCIER_ELECTRICITE.reconnait(texte.extraire(F.pdf(F.FACTURE_ELECTRICITE)))
    vide = _lire(compteurs.ECHEANCIER_ELECTRICITE, [l for l in lignes if "€" not in l])
    assert vide["saisies"] == [] and "saisis-les" in vide["rien"]
