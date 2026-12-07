"""Charges et revenus récurrents (docs/reference/recurrent.md § 1 et 2)."""
import pytest

from pecule import actions, personnes, recurrent


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, 1, 0), ('Annuel', 1, NULL, 0)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _charge(conn, qui, **champs):
    base = {"libelle": "Abonnement exemple", "categorie": "Loisirs", "sous_categorie": "", "montant": 1500,
            "periodicite": "Mensuel", "jour": 5}
    return recurrent.enregistrer(conn, qui, "charges", id=None, champs={**base, **champs})


def test_cout_annuel_et_mensualise(conn, qui):
    _charge(conn, qui)
    _charge(conn, qui, libelle="Assurance exemple", montant=9000, periodicite="Trimestriel")
    lignes = {l["libelle"]: l for l in recurrent.lister(conn, "charges")}
    assert (lignes["Abonnement exemple"]["occurrences"], lignes["Abonnement exemple"]["cout_annuel"],
            lignes["Abonnement exemple"]["cout_mensuel"]) == (12, 18000, 1500)
    assert (lignes["Assurance exemple"]["cout_annuel"], lignes["Assurance exemple"]["cout_mensuel"]) == (36000, 3000)
    assert lignes["Abonnement exemple"]["cree_par_nom"] == "Personne A"


def test_periodicite_inconnue_cout_vide_compte_zero(conn, qui):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite) VALUES ('Reprise hors liste', 1000, 'Bizarre')")
    _charge(conn, qui, montant=None)
    lignes = {l["libelle"]: l for l in recurrent.lister(conn, "charges")}
    assert lignes["Reprise hors liste"]["occurrences"] is None and lignes["Reprise hors liste"]["cout_annuel"] is None
    assert lignes["Abonnement exemple"]["cout_annuel"] is None
    assert recurrent.charges_fixes_annuelles(conn, 2026) == 0


@pytest.mark.parametrize("champs, message", [
    ({"jour": 32}, "jour"), ({"premier_mois": 13}, "1er mois"), ({"montant": -5}, "montant"),
    ({"libelle": "  "}, "libellé"), ({"periodicite": "Tous les 3 jours"}, "Périodicité inconnue"),
    ({"projection": "peut-être"}, "Projection"),
])
def test_enregistrer_valide_les_champs(conn, qui, champs, message):
    with pytest.raises(ValueError, match=message):
        _charge(conn, qui, **champs)


def test_champs_vides_acceptes(conn, qui):
    i = _charge(conn, qui, montant=None, jour=None, periodicite="", premier_mois=None)
    ligne = recurrent.lister(conn, "charges")[0]
    assert ligne["id"] == i and ligne["montant"] is None and ligne["jour"] is None and ligne["periodicite"] == ""


def test_modifier_garde_doublon_verifie(conn, qui):
    i = _charge(conn, qui)
    conn.execute("UPDATE charges SET doublon_verifie = 1 WHERE id = ?", (i,))
    recurrent.enregistrer(conn, qui, "charges", id=i, champs={"libelle": "Abonnement renommé", "montant": 1600,
                                                             "doublon_verifie": 0})
    ligne = recurrent.lister(conn, "charges")[0]
    assert (ligne["libelle"], ligne["montant"], ligne["doublon_verifie"], ligne["modifie_par_nom"]) == (
        "Abonnement renommé", 1600, 1, "Personne A")
    assert ligne["periodicite"] == "Mensuel"   # une modification ne touche que les champs donnés


def test_revenu_sans_champs_de_charge(conn, qui):
    i = recurrent.enregistrer(conn, qui, "revenus", id=None, champs={"libelle": "Salaire", "categorie": "Salaires",
                                                                     "montant": 245000, "periodicite": "Mensuel",
                                                                     "jour": 28})
    assert recurrent.lister(conn, "revenus")[0]["cout_annuel"] == 2940000
    assert recurrent.total_revenus_annuel(conn) == 2940000
    with pytest.raises(ValueError, match="libelle_bancaire"):
        recurrent.enregistrer(conn, qui, "revenus", id=i, champs={"libelle_bancaire": "X"})
    with pytest.raises(ValueError, match="quoi"):
        recurrent.lister(conn, "budgets")


def test_supprimer_et_actions(conn, qui):
    i = _charge(conn, qui)
    recurrent.supprimer(conn, qui, "charges", i)
    assert recurrent.lister(conn, "charges") == []
    assert [a["quoi"] for a in actions.lister(conn)][:2] == ["charge supprimée", "charge créée"]


def test_synthese_par_categorie_et_plus_lourdes(conn, qui):
    _charge(conn, qui)                                                          # Loisirs 180 €
    _charge(conn, qui, libelle="Loyer exemple", categorie="Logement", montant=70000)   # Logement 8 400 €
    _charge(conn, qui, libelle="Taxe exemple", categorie="Logement", montant=50000, periodicite="Annuel")
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-11-20', 'Équipement')")   # 2 échéances en 2026
    s = recurrent.synthese(conn, 2026)
    assert s["total_annuel"] == 18000 + 840000 + 50000 + 20000
    assert s["total_mensuel"] == round((18000 + 840000 + 50000 + 20000) / 12)
    assert s["par_categorie"] == [{"categorie": "Logement", "annuel": 890000},
                                  {"categorie": "Équipement", "annuel": 20000},
                                  {"categorie": "Loisirs", "annuel": 18000}]
    assert [(x["libelle"], x["annuel"], x["origine"]) for x in s["plus_lourdes"]] == [
        ("Loyer exemple", 840000, "charge"), ("Taxe exemple", 50000, "charge"),
        ("Échelonné : Magasin Exemple (3 fois)", 20000, "echelonne"), ("Abonnement exemple", 18000, "charge")]
    assert {"categorie": "Équipement", "annuel": 10000} in recurrent.synthese(conn, 2027)["par_categorie"]
    assert recurrent.charges_fixes_annuelles(conn, 2026) == s["total_annuel"]


def test_charge_alimente_un_livret(conn, qui):
    from pecule import epargne, referentiels
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom="Épargne", type="Revenu / Dépense",
                                             nature="Épargne", budget_variable=False)
    referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom="Livret Exemple")
    livret = epargne.enregistrer_livret(conn, None, id=None, titulaire="Enfant Exemple", categorie="Épargne",
                                        sous_categorie="Livret Exemple")
    id = _charge(conn, qui, livret_id=livret)
    assert recurrent.lister(conn, "charges")[0]["livret_id"] == livret
    recurrent.enregistrer(conn, qui, "charges", id=id, champs={"livret_id": None})
    assert recurrent.lister(conn, "charges")[0]["livret_id"] is None
    with pytest.raises(ValueError, match="Ce livret n'existe plus"):
        _charge(conn, qui, livret_id=999)
    with pytest.raises(ValueError, match="Champ inconnu"):
        recurrent.enregistrer(conn, qui, "revenus", id=None, champs={"libelle": "Salaire exemple", "livret_id": livret})
    recurrent.enregistrer(conn, qui, "charges", id=id, champs={"livret_id": livret})
    epargne.supprimer_livret(conn, None, livret)
    assert recurrent.lister(conn, "charges")[0]["livret_id"] is None    # le livret parti, la charge reste
