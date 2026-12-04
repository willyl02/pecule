import pytest

from pecule import actions, classement, journal as J, personnes
from pecule.journal import Filtre


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


@pytest.fixture
def autre(conn, qui):
    return personnes.enregistrer(conn, id=None, nom="Personne B", logins=[], ce_pc=False)


def _imp(conn):
    return conn.execute("INSERT INTO imports (date_import, source) VALUES ('2026-03-01', 'essai')").lastrowid


def _op(conn, date, libelle, montant, type="Dépense", categorie="À classer", sous_categorie="À classer", compte="Compte",
        importee=False, **autres):
    champs = {"date": date, "libelle": libelle, "montant": montant, "type": type, "categorie": categorie,
              "sous_categorie": sous_categorie, "compte": compte, **autres}
    if importee:
        champs["import_id"] = _imp(conn)
    noms = ", ".join(champs)
    return conn.execute(f"INSERT INTO operations ({noms}) VALUES ({', '.join('?' * len(champs))})",
                        tuple(champs.values())).lastrowid


def _libelles(resultat):
    return [l["libelle"] for l in resultat["lignes"]]


def test_recherche_insensible_casse_et_accents(conn):
    _op(conn, "2026-01-03", "CB CAFÉ DU PORT", 380)
    _op(conn, "2026-01-04", "CB BOULANGERIE", 120, commentaire="Pause café")
    _op(conn, "2026-01-05", "PRLV ABONNEMENT", 1999)
    assert _libelles(J.lister(conn, Filtre(texte="cafe"))) == ["CB BOULANGERIE", "CB CAFÉ DU PORT"]
    assert _libelles(J.lister(conn, Filtre(texte="  Café du  "))) == ["CB CAFÉ DU PORT"]


def test_recherche_d_un_montant(conn):
    _op(conn, "2026-01-03", "CB CAFE", 380)
    _op(conn, "2026-01-04", "CB AUTRE", 3800)
    assert _libelles(J.lister(conn, Filtre(texte="3,80"))) == ["CB CAFE"]
    assert _libelles(J.lister(conn, Filtre(texte="38"))) == ["CB AUTRE"]


def test_filtres_combines(conn):
    _op(conn, "2026-01-03", "A", 100, categorie="Courses", sous_categorie="Épicerie", pointee=1)
    _op(conn, "2026-02-03", "B", 100, categorie="Courses", sous_categorie="Épicerie")
    _op(conn, "2026-02-04", "C", 100, categorie="Courses", sous_categorie="Pain", compte="Carte")
    _op(conn, "2026-02-05", "D", 900, type="Revenu", categorie="Salaires", sous_categorie="", budget=0)
    _op(conn, "2025-02-05", "E", 100, categorie="Courses", sous_categorie="Épicerie")
    _op(conn, "2026-02-06", "F", 100)
    _op(conn, "2026-02-07", "G", 100, categorie="Divers", sous_categorie="Non catégorisé")
    assert _libelles(J.lister(conn, Filtre(annee=2026, categorie="Courses"))) == ["C", "B", "A"]
    assert _libelles(J.lister(conn, Filtre(annee=2026, mois=2, categorie="Courses", sous_categorie="Épicerie"))) == ["B"]
    assert _libelles(J.lister(conn, Filtre(compte="Carte"))) == ["C"]
    assert _libelles(J.lister(conn, Filtre(type="Revenu"))) == ["D"]
    assert _libelles(J.lister(conn, Filtre(budget=False))) == ["D"]
    assert _libelles(J.lister(conn, Filtre(pointee=True))) == ["A"]
    assert _libelles(J.lister(conn, Filtre(annee=2026, pointee=False, type="Dépense", mois=2))) == ["G", "F", "C", "B"]
    assert _libelles(J.lister(conn, Filtre(a_classer=True))) == ["G", "F"]


def test_tri_et_pagination(conn):
    for i in range(1, 8):
        _op(conn, f"2026-01-0{i}", f"L{i}", i * 100)
    page2 = J.lister(conn, Filtre(), page=2, par_page=3)
    assert _libelles(page2) == ["L4", "L3", "L2"] and page2["total"] == 7
    assert _libelles(J.lister(conn, Filtre(), par_page=2, tri="montant_asc")) == ["L1", "L2"]
    assert _libelles(J.lister(conn, Filtre(), par_page=2, tri="date_asc")) == ["L1", "L2"]
    with pytest.raises(ValueError):
        J.lister(conn, Filtre(), tri="n_importe_quoi")


def test_sommes_de_la_selection(conn):
    _op(conn, "2026-01-03", "CB CAFE 1", 380)
    _op(conn, "2026-01-04", "CB CAFE 2", 420)
    _op(conn, "2026-01-05", "VIR CAFE REMBOURSE", 1000, type="Revenu")
    _op(conn, "2026-01-06", "AUTRE", 5000)
    r = J.lister(conn, Filtre(texte="cafe"), par_page=1)
    assert (r["total"], r["revenus"], r["depenses"]) == (3, 1000, 800)
    assert len(r["lignes"]) == 1


def test_modifier_classement_marque_classee_main(conn, qui):
    op = _op(conn, "2026-01-03", "CB CAFE", 380, importee=True)
    ligne = J.modifier(conn, qui, op, {"categorie": "Sorties", "sous_categorie": "Café"})
    assert (ligne["categorie"], ligne["sous_categorie"], ligne["classee_main"]) == ("Sorties", "Café", True)
    ligne = J.modifier(conn, qui, op, {"commentaire": " avec B ", "budget": False, "recurrente": True})
    assert (ligne["commentaire"], ligne["budget"], ligne["recurrente"]) == ("avec B", False, True)
    with pytest.raises(ValueError, match="pointee"):
        J.modifier(conn, qui, op, {"pointee": True})


def test_operation_importee_montant_non_modifiable(conn, qui):
    importee = _op(conn, "2026-01-03", "CB CAFE", 380, importee=True)
    saisie = _op(conn, "2026-01-03", "ESPECES MARCHE", 1500)
    for champ, valeur in [("montant", 400), ("date", "2026-01-04"), ("libelle", "X"), ("type", "Revenu"), ("compte", "Y")]:
        with pytest.raises(ValueError, match="importée"):
            J.modifier(conn, qui, importee, {champ: valeur})
    ligne = J.modifier(conn, qui, saisie, {"montant": 1650, "date": "2026-01-05", "libelle": "ESPECES MARCHE DU PORT"})
    assert (ligne["montant"], ligne["date"], ligne["libelle"]) == (1650, "2026-01-05", "ESPECES MARCHE DU PORT")
    with pytest.raises(ValueError):
        J.modifier(conn, qui, saisie, {"montant": -5})
    with pytest.raises(ValueError):
        J.modifier(conn, qui, saisie, {"date": "05/01/2026"})
    with pytest.raises(ValueError, match="n'existe plus"):
        J.modifier(conn, qui, 9999, {"commentaire": "x"})


def test_pointer_plusieurs(conn, qui):
    a, b, c = (_op(conn, f"2026-01-0{i}", f"L{i}", 100) for i in (1, 2, 3))
    assert J.pointer(conn, qui, [a, b], True) == 2
    assert J.pointer(conn, qui, [a, b, c], True) == 1
    assert [l["pointee"] for l in J.lister(conn, Filtre(), tri="date_asc")["lignes"]] == [True, True, True]
    assert J.pointer(conn, qui, [b], False) == 1
    assert J.pointer(conn, qui, [], True) == 0
    assert actions.lister(conn, limite=1)[0]["quoi"] == "opérations dépointées"


def test_auteur_et_date_enregistres(conn, qui, autre):
    op = J.ajouter(conn, qui, {"date": "2026-01-03", "type": "Dépense", "libelle": "ESPECES MARCHE", "montant": 1500,
                               "categorie": "Courses", "sous_categorie": "Marché", "compte": "Espèces"})
    J.modifier(conn, autre, op, {"commentaire": "fruits"})
    ligne = J.lister(conn, Filtre())["lignes"][0]
    assert (ligne["cree_par"], ligne["modifie_par"]) == ("Personne A", "Personne B")
    assert ligne["cree_le"] and ligne["modifie_le"] and ligne["saisie"] is True
    assert ligne["classee_main"] is True
    assert [a["quoi"] for a in actions.lister(conn, limite=2)] == ["opération modifiée", "opération ajoutée"]


def test_ajouter_sans_categorie_applique_les_regles(conn, qui):
    classement.enregistrer_regle(conn, qui, id=None, mot_cle="MARCHE", categorie="Courses", sous_categorie="Marché")
    op = J.ajouter(conn, qui, {"date": "2026-01-03", "type": "Dépense", "libelle": "Especes marche", "montant": 1500})
    ligne = J.lister(conn, Filtre())["lignes"][0]
    assert (ligne["id"], ligne["categorie"], ligne["sous_categorie"], ligne["classee_main"]) == (
        op, "Courses", "Marché", False)
    for manque in ("date", "type", "libelle", "montant"):
        donnees = {"date": "2026-01-03", "type": "Dépense", "libelle": "X", "montant": 1}
        del donnees[manque]
        with pytest.raises(ValueError):
            J.ajouter(conn, qui, donnees)


def test_supprimer(conn, qui):
    op = _op(conn, "2026-01-03", "CB CAFE", 380, importee=True)
    J.supprimer(conn, qui, op)
    assert J.lister(conn, Filtre())["total"] == 0
    assert actions.lister(conn, limite=1)[0]["quoi"] == "opération supprimée"
    J.supprimer(conn, qui, op)  # déjà partie : rien à faire


def test_derniere_date(conn):
    assert J.derniere_date(conn) is None
    _op(conn, "2026-02-03", "A", 1)
    _op(conn, "2026-03-09", "B", 1)
    _op(conn, "2026-01-01", "C", 1)
    assert J.derniere_date(conn) == "2026-03-09"


def test_derniere_date_suit_les_releves_importes(conn):
    """Un relevé couvre jusqu'à sa fin même sans opération ce jour-là ; une saisie à la main au-delà ne rend
    pas le journal « à jour »."""
    _op(conn, "2026-03-09", "B", 1)
    _op(conn, "2026-04-02", "SAISIE", 1)
    conn.execute("INSERT INTO imports (date_import, source, debut, fin) VALUES ('2026-04-01', 'Compte 1', '2026-03-01', '2026-03-31')")
    conn.execute("INSERT INTO imports (date_import, source, debut, fin) VALUES ('2026-04-01', 'Carte 1111', '2026-02-01', '2026-02-28')")
    assert J.derniere_date(conn) == "2026-03-31"


def test_annees_de_la_premiere_a_l_an_prochain(conn):
    from datetime import date
    cette_annee = date.today().year
    assert J.annees(conn) == [cette_annee, cette_annee + 1]
    _op(conn, f"{cette_annee - 2}-05-01", "A", 1)
    assert J.annees(conn) == [cette_annee - 2, cette_annee - 1, cette_annee, cette_annee + 1]


@pytest.mark.parametrize("texte", ["nan", "inf", "info"])
def test_recherche_d_un_mot_qui_ressemble_a_un_nombre(conn, texte):
    _op(conn, "2026-01-03", "VIR INFO NANTES", 100)
    assert J.lister(conn, Filtre(texte=texte))["total"] == 1


def test_filtre_du_au(conn):
    for jour in ("2026-01-31", "2026-02-01", "2026-02-28", "2026-03-01"):
        _op(conn, jour, f"OP {jour}", 100)
    assert _libelles(J.lister(conn, Filtre(du="2026-02-01", au="2026-02-28"))) == ["OP 2026-02-28", "OP 2026-02-01"]
    assert _libelles(J.lister(conn, Filtre(du="2026-02-28"))) == ["OP 2026-03-01", "OP 2026-02-28"]
    assert _libelles(J.lister(conn, Filtre(au="2026-01-31"))) == ["OP 2026-01-31"]
    with pytest.raises(ValueError, match="AAAA-MM-JJ"):
        J.lister(conn, Filtre(du="01/02/2026"))
