"""Les lecteurs des avis de taxe foncière et d'impôt, et de l'échéancier déchets (spec lot 8 § 6.2). PDF inventés."""
import pytest

from pecule.pdf import LECTEURS, compteurs, impots, reconnaitre, texte
from tests.pdf import fabrique as F


def _lire(lecteur, lignes):
    t = texte.extraire(F.pdf(lignes))
    assert lecteur.reconnait(t)
    return lecteur.lire(t)


def test_lire_un_avis_de_taxe_fonciere():
    r = _lire(impots.TAXE_FONCIERE, F.AVIS_TAXE_FONCIERE)
    [s] = r["saisies"]
    assert (s["page"], s["onglet"], s["manquants"]) == ("fiscalite", "taxe_fonciere", [])
    c = s["champs"]
    assert (c["annee"], c["base"], c["avis"]) == (2026, 312000, 151200)
    assert c["taux"]["teom"] is None
    assert {k: v for k, v in c["taux"].items() if v is not None} == pytest.approx(
        {"commune": 0.412, "interco": 0.0435, "tse": 0.00515, "gemapi": 0.00402})


def test_lire_un_avis_d_impot():
    r = _lire(impots.IMPOT, F.AVIS_IMPOT)
    [s] = r["saisies"]
    assert (s["page"], s["onglet"], s["manquants"]) == ("fiscalite", "impot", [])
    assert s["champs"] == {"annee": 2025, "avis_en": 2026, "salaires_1": 4125000, "salaires_2": 3684000,
                           "revenu_imposable": 7028100, "revenu_fiscal": 7443100, "bareme": 612000,
                           "impot_net": 612000, "retenue_source": 581000, "avance_reprise": 0, "solde": 31000,
                           "heures_sup_1": 215000, "heures_sup_2": 200000, "taux_marginal": pytest.approx(0.3)}


def test_un_avis_d_impot_rembourse_a_un_solde_negatif():
    lignes = [l.replace(":.................                      310", ":.................                -    250")
              for l in F.AVIS_IMPOT]
    assert _lire(impots.IMPOT, lignes)["saisies"][0]["champs"]["solde"] == -25000


def test_lire_un_echeancier_dechets():
    r = _lire(impots.DECHETS, F.ECHEANCIER_DECHETS)
    assert [(s["page"], s["onglet"]) for s in r["saisies"]] == [("fiscalite", "locale")] * 2
    annee, avant = (s["champs"] for s in r["saisies"])
    assert annee == {"annee": 2026, "tarif": 28700, "abonnement": 28700, "regularisation": 4050}
    assert avant == {"annee": 2025, "levees": 33}
    assert [s["manquants"] for s in r["saisies"]] == [[], []]


def test_levees_sans_detail_forfait_plus_supplementaires():
    lignes = [l for l in F.ECHEANCIER_DECHETS if "levées sur l'année" not in l and "Nombre de levées" not in l]
    assert _lire(impots.DECHETS, lignes)["saisies"][1]["champs"] == {"annee": 2025, "levees": 33}


@pytest.mark.parametrize("nom, attendu", [("FACTURE_EAU", "eau"), ("FACTURE_EAU_2026", "eau"),
                                          ("FACTURE_ELECTRICITE", "electricite"), ("AVOIR_ELECTRICITE", "electricite"),
                                          ("AVIS_TAXE_FONCIERE", "taxe_fonciere"), ("AVIS_IMPOT", "impot"),
                                          ("ECHEANCIER_DECHETS", "dechets")])
def test_un_seul_lecteur_par_document(nom, attendu):
    t = texte.extraire(F.pdf(getattr(F, nom)))
    assert [l.type for l in LECTEURS if l.reconnait(t)] == [attendu]
    assert reconnaitre(t).type == attendu


def test_document_inconnu():
    assert reconnaitre(texte.extraire(F.pdf(F.LETTRE_QUELCONQUE))) is None


def test_ordre_des_lecteurs():
    assert [l.type for l in LECTEURS] == ["eau", "echeancier_electricite", "electricite", "taxe_fonciere", "impot",
                                          "dechets"]
    assert LECTEURS[:3] == (compteurs.EAU, compteurs.ECHEANCIER_ELECTRICITE, compteurs.ELECTRICITE)
