from datetime import datetime

import openpyxl

from pecule import fiscalite
from pecule.demo.classeur import fabriquer
from pecule.demo.foyer import FoyerFictif
from pecule.demo.maison import MAISON
from pecule.reprise import maison
from pecule.reprise.classeur import lire


def _lire(tmp_path, retouche=None, foyer=None):
    """Le classeur inventé, éventuellement retouché (comme une saisie faite à la main dans Excel), relu."""
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, foyer or FoyerFictif())
    if retouche:
        wb = openpyxl.load_workbook(chemin)
        retouche(wb)
        wb.save(chemin)
    return lire(chemin)


def _factures(d, compteur):
    return [f for f in d.factures if f["compteur"] == compteur]


def test_annee_texte_ou_nombre():
    assert maison.annee(2024) == 2024 and maison.annee(2024.0) == 2024
    assert maison.annee("2024") == 2024 and maison.annee(" 2024 ") == 2024
    assert maison.annee(2024.5) is None and maison.annee("24") is None and maison.annee("Total") is None
    assert maison.annee(None) is None and maison.annee(True) is None and maison.annee("") is None


def test_lire_factures_eau(tmp_path):
    def projection(wb):   # une ligne projetée (sans montant) n'est pas une facture
        ws = wb["Eau"]
        n = 14 + len(MAISON["factures_eau"])
        ws[f"A{n}"], ws[f"C{n}"], ws[f"F{n}"] = datetime(2027, 6, 5), datetime(2027, 5, 31), 1515
        ws[f"N{n}"] = 190.0
    d = _lire(tmp_path, projection)
    eau = _factures(d, "eau")
    assert eau == [{"compteur": "eau", **f} for f in MAISON["factures_eau"]]
    assert eau[0]["debut"] is not None and eau[0]["index_depart"] == 1200
    assert all(f["debut"] is None and f["index_depart"] is None for f in eau[1:])
    assert d.anomalies == []


def test_debut_vide_signale(tmp_path):
    foyer = FoyerFictif()
    foyer.maison["factures_eau"][0].update(debut=None, index_depart=None)
    d = _lire(tmp_path, foyer=foyer)
    premiere = _factures(d, "eau")[0]
    assert premiere["debut"] is None and premiere["index_depart"] is None
    assert "Eau, ligne 14 : début de période vide : à compléter dans Pécule." in d.anomalies
    assert "Eau, ligne 14 : index de début vide : à compléter dans Pécule." in d.anomalies


def test_facture_sans_fin_ecartee(tmp_path):
    def sans_fin(wb):
        wb["Eau"]["C16"] = None
    d = _lire(tmp_path, sans_fin)
    assert len(_factures(d, "eau")) == len(MAISON["factures_eau"]) - 1
    assert "Eau, ligne 16 : facture sans fin de période ou sans index de fin : non reprise." in d.anomalies


def test_lire_factures_electricite_second_cadran(tmp_path):
    d = _lire(tmp_path)
    elec = _factures(d, "electricite")
    assert elec == [{"compteur": "electricite", **f} for f in MAISON["factures_electricite"]]
    assert [f["index_fin_2"] is not None for f in elec] == [False, False, True, True, True]
    assert all(f["index_depart_2"] is None for f in elec) and elec[0]["index_depart"] == 15000


def test_reglages_et_rattachement(tmp_path):
    d = _lire(tmp_path)
    assert d.compteurs == MAISON["compteurs"]
    assert d.compteurs["eau"]["mensualite"] is None and d.compteurs["electricite"]["mensualite"] == 9600
    assert d.compteurs["eau"]["categorie"] == "Logement" and d.compteurs["electricite"]["sous_categorie"] == "Électricité"


def test_sans_sous_categorie_eau_non_rattache(tmp_path):
    def renommer(wb):
        ws = wb["Paramètres"]
        for n in range(5, 200):
            if ws[f"E{n}"].value == "Eau":
                ws[f"E{n}"] = "Eau de ville"
    d = _lire(tmp_path, renommer)
    assert d.compteurs["eau"]["categorie"] is None and d.compteurs["eau"]["sous_categorie"] is None
    assert "Eau, ligne 10 : aucune sous-catégorie « Eau » dans Paramètres : compteur non rattaché." in d.anomalies
    assert d.compteurs["electricite"]["sous_categorie"] == "Électricité"


def test_taxe_fonciere_valeurs_seulement(tmp_path):
    assert _lire(tmp_path).taxe_fonciere == MAISON["taxe_fonciere"]

    def projection(wb):   # la base de la dernière année devient une formule de projection
        wb["Taxe foncière"][f"B{4 + len(MAISON['taxe_fonciere'])}"] = "=B8*1.02"
    d = _lire(tmp_path, projection)
    assert [t["annee"] for t in d.taxe_fonciere] == [t["annee"] for t in MAISON["taxe_fonciere"][:-1]]


def test_dechets_une_ligne_par_annee(tmp_path):
    d = _lire(tmp_path)
    assert d.dechets == MAISON["dechets"]
    assert len({x["annee"] for x in d.dechets}) == len(d.dechets)


def test_cout_sans_facture_repris_et_signale(tmp_path):
    def cout_2023(wb):
        ws = wb["Fiscalité locale"]
        assert ws["A7"].value == "2023" and ws["C6"].value == 0
        ws["C7"] = 150
    d = _lire(tmp_path, cout_2023)
    assert d.dechets[0] == {"annee": 2023, "tarif": None, "abonnement": 15000, "regularisation": None, "levees": None}
    assert d.dechets[1:] == MAISON["dechets"]
    assert "Fiscalité locale, ligne 7 : coût du service 2023 sans facture : repris comme abonnement." in d.anomalies
    assert not any("2022" in a for a in d.anomalies)


def test_dechets_discordants_signales(tmp_path):
    def discordants(wb):
        ws = wb["Fiscalité locale"]
        assert ws["A9"].value == "2025" and ws["A64"].value == "2024"
        ws["C9"], ws["F64"] = 999, 1
    d = _lire(tmp_path, discordants)
    assert d.dechets == MAISON["dechets"]
    assert ("Fiscalité locale, ligne 9 : coût du service 2025 (999,00\u00a0€) différent de la facture (197,00\u00a0€) :"
            " la facture l'emporte.") in d.anomalies
    assert ("Fiscalité locale, ligne 64 : abonnement des levées 2024 (1,00\u00a0€) différent de la facture (185,00\u00a0€) :"
            " la facture l'emporte.") in d.anomalies


def test_references_des_factures_jamais_lues(tmp_path):
    def references(wb):
        ws = wb["Fiscalité locale"]
        ws["G36"], ws["G37"] = "REFERENCE-INVENTEE-QZ", 987654.32
    d = _lire(tmp_path, references)
    assert "REFERENCE-INVENTEE-QZ" not in repr(d) and "987654" not in repr(d)


def test_hypotheses_simulation(tmp_path):
    d = _lire(tmp_path)
    simulation = [h for h in d.hypotheses if h["cle"] in fiscalite.HYPOTHESES_DECHETS]
    assert simulation == MAISON["simulation"]
    assert [h["libelle"] for h in simulation] == list(fiscalite.HYPOTHESES_DECHETS.values())
    assert all(h["commentaire"] == "repris du classeur" for h in simulation)


def test_lire_impot_blocs_alignes(tmp_path):
    assert _lire(tmp_path).impot_revenu == MAISON["impot"]

    def premiere_annee_vide(wb):   # la première année sans revenu imposable : les blocs restent alignés
        wb["Impôt sur le revenu"]["G6"] = None
    d = _lire(tmp_path, premiere_annee_vide)
    assert d.impot_revenu == MAISON["impot"][1:]
