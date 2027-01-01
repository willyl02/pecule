from pathlib import Path

import pytest

from pecule import classement, config, db, referentiels
from pecule.demo.foyer import FoyerFictif


@pytest.fixture(autouse=True)
def maison_temporaire(tmp_path, monkeypatch):
    """Le dossier personnel est un dossier temporaire : aucune sauvegarde ne part dans de vrais Documents."""
    maison = tmp_path / "maison"
    for variable in ("PECULE_DATA", "PECULE_DEMO"):   # « pecule --demo » les pose : rendues à la fin, quel que soit l'essai suivant
        monkeypatch.setenv(variable, "x")
        monkeypatch.delenv(variable)
    monkeypatch.setenv("HOME", str(maison))
    monkeypatch.setenv("USERPROFILE", str(maison))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: maison))
    return maison


@pytest.fixture
def conn(tmp_path, monkeypatch):
    """Base migrée dans un dossier temporaire ; PECULE_DATA pointe dessus."""
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    connexion = db.connecter(config.chemin_base())
    db.migrer(connexion)
    yield connexion
    connexion.close()


@pytest.fixture
def foyer(conn) -> FoyerFictif:
    """Le foyer fictif, dont les référentiels (catégories, comptes, périodicités, hypothèses, règles,
    correspondances) sont écrits dans `conn` ; le journal reste vide."""
    f = FoyerFictif()
    for c in f.categories:
        cat = referentiels.enregistrer_categorie(conn, None, id=None, nom=c["nom"], type=c["type"], nature=c["nature"],
                                                 budget_variable=c["budget_variable"])
        for nom in c["sous_categories"]:
            referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    for c in f.comptes:
        referentiels.enregistrer_compte(conn, None, id=None, **c)
    for p in f.periodicites:
        referentiels.enregistrer_periodicite(conn, None, id=None, **p)
    for h in f.hypotheses:
        referentiels.enregistrer_hypothese(conn, None, **h)
    for mot_cle, categorie, sous_categorie in f.regles:
        classement.enregistrer_regle(conn, None, id=None, mot_cle=mot_cle, categorie=categorie, sous_categorie=sous_categorie)
    for cat_banque, sc_banque, categorie, sous_categorie in f.correspondances:
        classement.enregistrer_correspondance(conn, None, id=None, cat_banque=cat_banque, sc_banque=sc_banque,
                                              categorie=categorie, sous_categorie=sous_categorie)
    return f
