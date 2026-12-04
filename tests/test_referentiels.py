import pytest

from pecule import actions, personnes, referentiels as R


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, categorie="Courses", sous_categorie="Épicerie", compte="Compte courant"):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte)"
                 " VALUES ('2026-01-05', 'Dépense', ?, ?, 'X', 100, ?)", (categorie, sous_categorie, compte))


def test_categorie_creee_et_listee_avec_ses_sous_categories(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature="Besoin", budget_variable=True)
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Épicerie")
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Boulangerie")
    s = R.enregistrer_categorie(conn, qui, id=None, nom="Salaires", type="Revenu", nature=None, budget_variable=False)
    cats = R.lister_categories(conn)
    assert [(x["nom"], x["type"], x["nature"], x["budget_variable"]) for x in cats] == [
        ("Courses", "Dépense", "Besoin", True), ("Salaires", "Revenu", None, False)]
    assert [x["nom"] for x in cats[0]["sous_categories"]] == ["Épicerie", "Boulangerie"]
    assert cats[1]["id"] == s and cats[1]["sous_categories"] == []


def test_categorie_mixte_revenu_et_depense(conn, qui):
    """Comme dans le classeur : virements internes, à classer… reçoivent des revenus et des dépenses."""
    R.enregistrer_categorie(conn, qui, id=None, nom="Virements internes", type="Revenu / Dépense", nature=None,
                            budget_variable=False)
    assert R.lister_categories(conn)[0]["type"] == "Revenu / Dépense"


def test_nom_de_categorie_unique(conn, qui):
    R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    with pytest.raises(ValueError, match="existe déjà"):
        R.enregistrer_categorie(conn, qui, id=None, nom=" courses ", type="Dépense", nature=None, budget_variable=False)
    with pytest.raises(ValueError, match="type"):
        R.enregistrer_categorie(conn, qui, id=None, nom="Autre", type="Virement", nature=None, budget_variable=False)
    with pytest.raises(ValueError, match="nature"):
        R.enregistrer_categorie(conn, qui, id=None, nom="Autre", type="Dépense", nature="Plaisir", budget_variable=False)


def test_sous_categorie_unique_dans_sa_categorie(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    d = R.enregistrer_categorie(conn, qui, id=None, nom="Loisirs", type="Dépense", nature=None, budget_variable=False)
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Divers")
    R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=d, nom="Divers")
    with pytest.raises(ValueError, match="existe déjà"):
        R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="divers")


def test_renommer_se_propage_aux_operations(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    sc = R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Épicerie")
    _op(conn)
    conn.execute("INSERT INTO regles (mot_cle, categorie, sous_categorie) VALUES ('MARCHE', 'Courses', 'Épicerie')")
    R.enregistrer_categorie(conn, qui, id=c, nom="Alimentation", type="Dépense", nature=None, budget_variable=False)
    R.enregistrer_sous_categorie(conn, qui, id=sc, categorie_id=c, nom="Primeur")
    assert tuple(conn.execute("SELECT categorie, sous_categorie FROM operations").fetchone()) == ("Alimentation", "Primeur")
    assert tuple(conn.execute("SELECT categorie, sous_categorie FROM regles").fetchone()) == ("Alimentation", "Primeur")


def test_suppression_refusee_si_utilisee(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    sc = R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Épicerie")
    libre = R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Libre")
    _op(conn)
    _op(conn)
    with pytest.raises(R.EnUsage) as e:
        R.supprimer_categorie(conn, qui, c)
    assert e.value.n == 2 and "utilisée par 2 opérations" in str(e.value)
    with pytest.raises(R.EnUsage):
        R.supprimer_sous_categorie(conn, qui, sc)
    R.supprimer_sous_categorie(conn, qui, libre)
    assert [x["nom"] for x in R.lister_categories(conn)[0]["sous_categories"]] == ["Épicerie"]
    conn.execute("DELETE FROM operations")
    R.supprimer_categorie(conn, qui, c)
    assert R.lister_categories(conn) == []


def test_compte_pour_carte(conn, qui):
    R.enregistrer_compte(conn, qui, id=None, nom="Compte courant", nature="courant", numero_compte="12345",
                         numero_carte=None, decouvert=50000)
    R.enregistrer_compte(conn, qui, id=None, nom="Carte 1234", nature="carte", numero_compte=None,
                         numero_carte="1234", decouvert=0)
    assert R.compte_pour_carte(conn, "1234") == "Carte 1234"
    assert R.compte_pour_carte(conn, "9999") is None
    with pytest.raises(ValueError, match="4 chiffres"):
        R.enregistrer_compte(conn, qui, id=None, nom="Carte X", nature="carte", numero_compte=None,
                             numero_carte="12a4", decouvert=0)
    with pytest.raises(ValueError, match="Carte 1234"):
        R.enregistrer_compte(conn, qui, id=None, nom="Autre carte", nature="carte", numero_compte=None,
                             numero_carte="1234", decouvert=0)
    assert R.lister_comptes(conn)[0]["decouvert"] == 50000


def test_compte_courant_unique_par_defaut(conn, qui):
    assert R.compte_courant(conn) is None
    R.enregistrer_compte(conn, qui, id=None, nom="Compte courant", nature="courant", numero_compte="FR76 0000 1111",
                         numero_carte=None, decouvert=0)
    R.enregistrer_compte(conn, qui, id=None, nom="Livret", nature="epargne", numero_compte="2222",
                         numero_carte=None, decouvert=0)
    assert R.compte_courant(conn) == "Compte courant"
    assert R.compte_courant(conn, "2222") == "Livret"
    assert R.compte_courant(conn, "fr7600001111") == "Compte courant"
    R.enregistrer_compte(conn, qui, id=None, nom="Compte joint", nature="courant", numero_compte="3333",
                         numero_carte=None, decouvert=0)
    assert R.compte_courant(conn) is None
    assert R.compte_courant(conn, "3333") == "Compte joint"
    assert R.compte_courant(conn, "4444") is None


def test_renommer_un_compte_et_suppression_refusee(conn, qui):
    c = R.enregistrer_compte(conn, qui, id=None, nom="Compte courant", nature="courant", numero_compte=None,
                             numero_carte=None, decouvert=0)
    _op(conn)
    R.enregistrer_compte(conn, qui, id=c, nom="Compte principal", nature="courant", numero_compte=None,
                         numero_carte=None, decouvert=0)
    assert conn.execute("SELECT compte FROM operations").fetchone()[0] == "Compte principal"
    with pytest.raises(R.EnUsage, match="utilisé par 1 opération"):
        R.supprimer_compte(conn, qui, c)


def test_periodicite_mois_consecutifs(conn, qui):
    m = R.enregistrer_periodicite(conn, qui, id=None, nom="Mensuel (10 mois)", occurrences=10, premier_mois=9,
                                  mois_consecutifs=True)
    R.enregistrer_periodicite(conn, qui, id=None, nom="Trimestriel", occurrences=4, premier_mois=None,
                              mois_consecutifs=False)
    assert [(p["nom"], p["occurrences"], p["premier_mois"], p["mois_consecutifs"]) for p in R.lister_periodicites(conn)] == [
        ("Mensuel (10 mois)", 10, 9, True), ("Trimestriel", 4, None, False)]
    with pytest.raises(ValueError, match="mois"):
        R.enregistrer_periodicite(conn, qui, id=m, nom="Mensuel (10 mois)", occurrences=10, premier_mois=13,
                                  mois_consecutifs=True)
    with pytest.raises(ValueError, match="échéances"):
        R.enregistrer_periodicite(conn, qui, id=None, nom="Jamais", occurrences=0, premier_mois=None,
                                  mois_consecutifs=False)
    R.supprimer_periodicite(conn, qui, m)
    assert [p["nom"] for p in R.lister_periodicites(conn)] == ["Trimestriel"]


def test_hypotheses(conn, qui):
    R.enregistrer_hypothese(conn, qui, cle="taux_livret_a", libelle="Taux du Livret A", valeur=0.03, commentaire="exemple")
    R.enregistrer_hypothese(conn, qui, cle="taux_livret_a", libelle="Taux du Livret A", valeur=0.025, commentaire="")
    assert R.lister_hypotheses(conn) == [{"cle": "taux_livret_a", "libelle": "Taux du Livret A", "valeur": 0.025,
                                          "commentaire": ""}]
    with pytest.raises(ValueError, match="clé"):
        R.enregistrer_hypothese(conn, qui, cle="Taux Livret", libelle="x", valeur=1, commentaire="")
    R.supprimer_hypothese(conn, qui, "taux_livret_a")
    assert R.lister_hypotheses(conn) == []


def test_auteur_note_dans_les_actions(conn, qui):
    R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    derniere = actions.lister(conn, limite=1)[0]
    assert derniere["personne"] == "Personne A" and "Courses" in derniere["detail"]
    assert "catégorie" in derniere["quoi"]


def _recurrent(conn, *, categorie="Courses", sous_categorie="Épicerie", periodicite="Mensuel",
               compte="Compte courant"):
    conn.execute("INSERT INTO charges (libelle, categorie, sous_categorie, montant, periodicite) VALUES"
                 " ('Panier', ?, ?, 1000, ?)", (categorie, sous_categorie, periodicite))
    conn.execute("INSERT INTO revenus (libelle, categorie, sous_categorie, montant, periodicite) VALUES"
                 " ('Remboursement', ?, ?, 500, ?)", (categorie, sous_categorie, periodicite))
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie,"
                 " sous_categorie, paye_via) VALUES ('Magasin', 30000, 3, '2026-01-10', ?, ?, ?)",
                 (categorie, sous_categorie, compte))
    conn.execute("INSERT INTO prevision_reglages (annee, poste, categorie, valeur) VALUES (2026, 'budget', ?, 40000)",
                 (categorie,))
    conn.execute("INSERT INTO prevision_saisies (annee, poste, categorie, mois, valeur) VALUES"
                 " (2026, 'budget', ?, 12, 50000)", (categorie,))
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES (?, 1000)", (compte,))
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('compte_rapproche', ?)", (compte,))


def test_renommages_suivis_par_le_recurrent(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=True)
    sc = R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Épicerie")
    compte = R.enregistrer_compte(conn, qui, id=None, nom="Compte courant", nature="courant", numero_compte=None,
                                  numero_carte=None, decouvert=0)
    p = R.enregistrer_periodicite(conn, qui, id=None, nom="Mensuel", occurrences=12, premier_mois=None,
                                  mois_consecutifs=True)
    _recurrent(conn)
    R.enregistrer_categorie(conn, qui, id=c, nom="Alimentation", type="Dépense", nature=None, budget_variable=True)
    R.enregistrer_sous_categorie(conn, qui, id=sc, categorie_id=c, nom="Primeur")
    R.enregistrer_compte(conn, qui, id=compte, nom="Compte principal", nature="courant", numero_compte=None,
                         numero_carte=None, decouvert=0)
    R.enregistrer_periodicite(conn, qui, id=p, nom="Tous les mois", occurrences=12, premier_mois=None,
                              mois_consecutifs=True)
    for table in ("charges", "revenus"):
        assert tuple(conn.execute(f"SELECT categorie, sous_categorie, periodicite FROM {table}").fetchone()) == (
            "Alimentation", "Primeur", "Tous les mois")
    assert tuple(conn.execute("SELECT categorie, sous_categorie, paye_via FROM echelonnes").fetchone()) == (
        "Alimentation", "Primeur", "Compte principal")
    assert conn.execute("SELECT categorie FROM prevision_reglages").fetchone()[0] == "Alimentation"
    assert conn.execute("SELECT categorie FROM prevision_saisies").fetchone()[0] == "Alimentation"
    assert conn.execute("SELECT compte FROM rapprochements").fetchone()[0] == "Compte principal"
    assert conn.execute("SELECT valeur FROM meta WHERE cle = 'compte_rapproche'").fetchone()[0] == "Compte principal"


def test_reclassement_en_masse_suit_dans_le_recurrent(conn, qui):
    from pecule import classement
    R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=True)
    _recurrent(conn)
    classement.reclasser(conn, qui, mode="categorie", texte="Courses", nouveau_nom="Alimentation")
    for table in ("charges", "revenus", "echelonnes", "prevision_reglages", "prevision_saisies"):
        assert conn.execute(f"SELECT categorie FROM {table}").fetchone()[0] == "Alimentation", table


def test_suppressions_refusees_si_utilise(conn, qui):
    c = R.enregistrer_categorie(conn, qui, id=None, nom="Courses", type="Dépense", nature=None, budget_variable=False)
    sc = R.enregistrer_sous_categorie(conn, qui, id=None, categorie_id=c, nom="Épicerie")
    compte = R.enregistrer_compte(conn, qui, id=None, nom="Compte courant", nature="courant", numero_compte=None,
                                  numero_carte=None, decouvert=0)
    p = R.enregistrer_periodicite(conn, qui, id=None, nom="Mensuel", occurrences=12, premier_mois=None,
                                  mois_consecutifs=True)
    _recurrent(conn)
    with pytest.raises(R.EnUsage, match="1 charge, 1 revenu et 1 paiement échelonné"):
        R.supprimer_categorie(conn, qui, c)
    with pytest.raises(R.EnUsage, match="1 charge"):
        R.supprimer_sous_categorie(conn, qui, sc)
    with pytest.raises(R.EnUsage, match="1 paiement échelonné et le rapprochement"):
        R.supprimer_compte(conn, qui, compte)
    with pytest.raises(R.EnUsage, match="1 charge et 1 revenu"):
        R.supprimer_periodicite(conn, qui, p)
