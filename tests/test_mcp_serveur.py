"""Le connecteur Claude : un serveur MCP en lecture seule sur la base de Pécule. Données inventées."""
import asyncio
import importlib.util
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import os
import sys
from pathlib import Path

import pytest

from pecule import db, mcp_serveur, rappels, referentiels

OUTILS = {"statut", "operations", "resume_periode", "tableau_de_bord", "prevision", "charges", "revenus", "echelonnes",
          "analyse", "detail_categorie", "tendances", "explorer", "budget", "categories", "cartes", "paypal",
          "surveillance", "epargne", "eau", "electricite", "fiscalite", "bilan_du_mois", "patrimoine", "projets_epargne",
          "credits", "bilan_de_l_annee", "budgets_du_mois", "cagnotte", "qui_achete_quoi", "comparer", "a_traiter",
          "rappels", "projection_patrimoine", "enregistrer_analyse", "enregistrer_credits"}
ECRITURES = {"enregistrer_analyse", "enregistrer_credits"}
RACINE = Path(__file__).resolve().parents[1]


def _executer(fonction, *arguments):
    """Dans un fil à part : les tests du navigateur (Playwright) gardent une boucle asyncio ouverte dans celui-ci."""
    with ThreadPoolExecutor(1) as fil:
        return fil.submit(fonction, *arguments).result()


def _async(coroutine):
    return _executer(asyncio.run, coroutine)


def _appeler(serveur, nom, **arguments):
    r = _async(serveur.call_tool(nom, arguments))
    assert not r.is_error, r.content
    return json.loads(r.content[0].text)


def _op(conn, jour, genre, categorie, montant, *, budget=1, sous_categorie="À classer", libelle="X"):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, ?, ?, ?, 'Compte', ?)", (jour, genre, categorie, sous_categorie, libelle, montant,
                                                            budget))


@pytest.fixture
def base(tmp_path):
    """Une base d'essai fermée (comme quand l'application ne tourne pas) ; rend son chemin."""
    chemin = tmp_path / "donnees" / "pecule.db"
    chemin.parent.mkdir()
    conn = db.connecter(chemin)
    db.migrer(conn)
    for nom, genre in (("Salaires", "Revenu"), ("Courses", "Dépense"), ("Sorties", "Dépense")):
        referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=None, budget_variable=True)
    _op(conn, "2026-01-27", "Revenu", "Salaires", 200000)
    _op(conn, "2026-01-05", "Dépense", "Courses", 30000, libelle="CB SUPERMARCHE EXEMPLE")
    _op(conn, "2026-01-19", "Dépense", "Courses", 12000, libelle="CB MARCHE EXEMPLE")
    _op(conn, "2026-02-05", "Dépense", "Sorties", 10000)
    _op(conn, "2026-01-08", "Dépense", "Sorties", 5000, budget=0)   # hors budget
    conn.close()
    return chemin


def test_outils_en_lecture_seule_sauf_l_analyse(base):
    outils = _async(mcp_serveur.creer(base).list_tools())
    assert {o.name for o in outils} == OUTILS and len(OUTILS) == 35
    for o in outils:
        assert o.annotations.read_only_hint is (o.name not in ECRITURES), o.name
        assert o.annotations.open_world_hint is False and o.description, o.name
    ecriture = next(o for o in outils if o.name == "enregistrer_analyse")
    assert ecriture.annotations.destructive_hint is False and ecriture.annotations.idempotent_hint is True


def test_anticiper_et_bilan_de_l_annee(base):
    serveur = mcp_serveur.creer(base)
    b = _appeler(serveur, "bilan_de_l_annee", annee=2026)
    assert (b["chiffres"]["revenus"], b["chiffres"]["depenses"], b["au"]) == (200000, 52000, "2026-02-05")
    assert _appeler(serveur, "bilan_de_l_annee", annee=2020)["mois"] == []
    m = _appeler(serveur, "budgets_du_mois", mois="2026-01")
    assert m["mois"] == "2026-01"
    assert "erreur" in _appeler(serveur, "budgets_du_mois", mois="janvier")
    assert "erreur" not in _appeler(serveur, "budgets_du_mois")
    assert "erreur" not in _appeler(serveur, "cagnotte")
    q = _appeler(serveur, "qui_achete_quoi", mois="2026-01")
    assert "erreur" not in q and "erreur" not in _appeler(serveur, "qui_achete_quoi", annee=2026)
    assert "erreur" in _appeler(serveur, "qui_achete_quoi", mois="janvier")


def test_comparer_et_ce_qui_vient(base):
    serveur = mcp_serveur.creer(base)
    c = _appeler(serveur, "comparer", du="2026-01-01", au="2026-01-31")
    assert (c["total"]["ici"], c["autre"]["nom"], c["categories"][0]["categorie"]) == (42000, "décembre 2025", "Courses")
    assert _appeler(serveur, "comparer", du="2026-01-01", au="2026-12-31", avec="moyenne-3") == {
        "montants": "centimes", "erreur": "La moyenne se compare à un mois."}
    assert "erreur" in _appeler(serveur, "comparer", du="janvier", au="2026-01-31")
    assert _appeler(serveur, "a_traiter")["lignes"] == [] and _appeler(serveur, "rappels")["dates"] == []
    conn = db.connecter(base)
    rappels.enregistrer(conn, None, id=None, titre="Contrôle technique", depart=date.today().isoformat(), rythme=24)
    conn.close()
    [l] = _appeler(serveur, "a_traiter")["lignes"]
    assert l["titre"] == "Contrôle technique" and set(l) == {"titre", "detail", "presse"}
    r = _appeler(serveur, "rappels")
    assert [d["titre"] for d in r["dates"]] == ["Contrôle technique"] and r["garanties"] == []
    p = _appeler(serveur, "projection_patrimoine", annees=3, mensuel=10000, ecart=5000)
    assert len(p["points"]) == 3 and "passe" not in p
    un_an = p["points"][0]
    assert (un_an["haut"] - un_an["milieu"], un_an["milieu"] - un_an["prudent"]) == (60000, 60000)
    assert un_an["milieu"] - p["depart"]["net"] == 120000
    assert "erreur" in _appeler(serveur, "projection_patrimoine", annees=4)


def test_operations_filtrees(base):
    serveur = mcp_serveur.creer(base)
    r = _appeler(serveur, "operations", du="2026-01-01", au="2026-01-31", categorie="Courses", limite=1)
    assert r["montants"] == "centimes" and r["total"] == 2 and r["tronque"] is True
    assert [(l["date"], l["montant"]) for l in r["lignes"]] == [("2026-01-19", 12000)]
    r = _appeler(serveur, "operations", texte="supermarche")
    assert [l["libelle"] for l in r["lignes"]] == ["CB SUPERMARCHE EXEMPLE"] and r["tronque"] is False
    # le journal montre aussi le hors budget
    assert _appeler(serveur, "operations", type="Dépense", du="2026-01-01", au="2026-01-31")["total"] == 3


def test_resume_periode_exemple(base):
    r = _appeler(mcp_serveur.creer(base), "resume_periode", du="2026-01-01", au="2026-01-31")
    assert (r["revenus"], r["depenses"], r["solde"]) == (200000, 42000, 158000)   # vision budget
    assert r["par_categorie"] == [
        {"categorie": "Salaires", "type": "Revenu", "montant": 200000, "nombre": 1},
        {"categorie": "Courses", "type": "Dépense", "montant": 42000, "nombre": 2},
    ]


def test_statut_base_absente(tmp_path):
    chemin = tmp_path / "rien" / "pecule.db"
    serveur = mcp_serveur.creer(chemin)
    for nom in ("statut", "categories"):
        assert _appeler(serveur, nom) == {"erreur": "Pécule n'a pas encore de base : ouvre Pécule une première fois."}
    assert not chemin.parent.exists()


def test_statut(base):
    r = _appeler(mcp_serveur.creer(base), "statut")
    assert (r["operations"], r["premiere_date"], r["derniere_date"], r["annees"]) == (5, "2026-01-05", "2026-02-05",
                                                                                     [2026])
    assert r["montants"] == "centimes"


def test_chaque_outil_repond_sur_la_demo(tmp_path, monkeypatch):
    """Sur la base de démonstration complète : aucun outil n'écrit (la connexion le refuserait) ni n'échoue."""
    from pecule import cli, config

    monkeypatch.setenv("PECULE_DATA", "")
    monkeypatch.setenv("PECULE_DEMO", "")
    cli.preparer_demo(tmp_path / "demo")
    serveur = mcp_serveur.creer(config.chemin_base())
    appels = {
        "statut": {}, "operations": {"du": "2026-03-01", "au": "2026-03-31"},
        "resume_periode": {"du": "2026-01-01", "au": "2026-12-31"}, "tableau_de_bord": {"annee": 2026},
        "prevision": {"annee": 2026}, "charges": {}, "revenus": {}, "echelonnes": {},
        "analyse": {"annee": 2026, "type": "Dépense"},
        "detail_categorie": {"annee": 2026, "type": "Dépense", "categorie": "Logement"},
        "tendances": {"annee": 2026}, "explorer": {"annee": 2026, "periode": "1er trimestre", "categorie": "Courses"},
        "budget": {"annee": 2026}, "categories": {}, "cartes": {"annee": 2026},
        "paypal": {"annee": 2026, "nature": "Achat"}, "surveillance": {}, "epargne": {"annee": 2026},
        "eau": {}, "electricite": {}, "fiscalite": {"onglet": "impot"}, "bilan_du_mois": {}, "patrimoine": {},
        "projets_epargne": {},
        "credits": {}, "bilan_de_l_annee": {"annee": 2026}, "budgets_du_mois": {}, "cagnotte": {},
        "qui_achete_quoi": {"annee": 2026}, "comparer": {"avec": "moyenne-3"}, "a_traiter": {}, "rappels": {},
        "projection_patrimoine": {"annees": 10},
    }
    assert set(appels) == OUTILS - ECRITURES
    for nom, arguments in appels.items():
        r = _appeler(serveur, nom, **arguments)
        assert r["montants"] == "centimes" and "erreur" not in r, nom


def test_surveillance_par_claude(base):
    """À la date de la dernière opération du journal, pas à celle du jour."""
    r = _appeler(mcp_serveur.creer(base), "surveillance")
    assert r["montants"] == "centimes" and r["au"] == "2026-02-05"
    assert r["attendues"] == [] and r["ecarts"] == []   # aucune charge déclarée
    assert "CB SUPERMARCHE EXEMPLE" in {l["libelle"] for l in r["nouveaux"]}


def test_epargne_par_claude(base):
    """Sans livret : une liste vide, et les mouvements d'épargne du journal (aucun ici)."""
    r = _appeler(mcp_serveur.creer(base), "epargne", annee=2026)
    assert r["montants"] == "centimes" and r["livrets"] == [] and r["mouvements"] == 0


def test_compteurs_par_claude(base):
    """Les factures reçues, puis celles que Pécule projette ; l'électricité sans facture répond aussi."""
    from pecule import compteurs

    conn = db.connecter(base)
    for date_facture, fin, index_fin, eau in (("2025-06-05", "2025-05-31", 1040, 15000), ("2025-12-05", "2025-11-30", 1085, 16000)):
        compteurs.enregistrer_facture(conn, None, "eau", id=None, date_facture=date_facture, fin=fin, index_fin=index_fin,
                                      debut="2024-11-30" if index_fin == 1040 else None,
                                      index_depart=1000 if index_fin == 1040 else None, montants={"eau": eau})
    conn.close()
    serveur = mcp_serveur.creer(base)
    r = _appeler(serveur, "eau")
    statuts = [f["statut"] for f in r["factures"]]
    assert r["montants"] == "centimes" and statuts[:2] == ["réel", "réel"] and set(statuts[2:]) == {"projection"}
    assert r["factures"][1]["volume"] == 45 and r["compteur"]["unite"] == "m³"
    e = _appeler(serveur, "electricite")
    assert e["factures"] == [] and e["compteur"]["unite"] == "kWh"


def test_fiscalite_par_claude(base):
    """Les trois onglets de la page Fiscalité ; un onglet inconnu est refusé."""
    from pecule import fiscalite, impot

    conn = db.connecter(base)
    fiscalite.enregistrer_taxe_fonciere(conn, None, annee=2025, base=200000, taux={"commune": 0.2, "interco": 0.05},
                                        avis=51500)
    impot.enregistrer_avis(conn, None, annee=2025, revenu_imposable=4000000, impot_net=240000, retenue_source=270000,
                           solde=-30000, bareme=240000)
    conn.close()
    serveur = mcp_serveur.creer(base)
    tf = _appeler(serveur, "fiscalite")
    assert tf["montants"] == "centimes" and tf["annees"][0]["annee"] == 2025 and tf["annees"][0]["avis"] == 51500
    locale = _appeler(serveur, "fiscalite", onglet="locale")
    assert {"annees", "factures", "levees", "simulation", "teom"} <= set(locale)
    ir = _appeler(serveur, "fiscalite", onglet="impot")
    assert ir["annees"][0]["statut"] == "remboursé" and ir["annees"][0]["source"]["controle"]["ok"] is True
    assert _appeler(serveur, "fiscalite", onglet="cadastre") == {"erreur": "onglet : taxe_fonciere, locale ou impot"}


def _mcp_check():
    spec = importlib.util.spec_from_file_location("mcp_check", RACINE / "packaging" / "mcp_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_serveur_mcp_par_stdio(base):
    env = {**os.environ, "PECULE_DATA": str(base.parent), "PECULE_DEMO": "", "PYTHONUTF8": "1"}
    r = _executer(_mcp_check().verifier, sys.executable, env)
    assert r["outils"] == len(OUTILS) and r["lecture_seule"] is True and r["ecritures"] == sorted(ECRITURES)
    assert r["statut"]["operations"] == 5


# --- lot 6 : le bilan du mois, le patrimoine et la seule écriture -------------------------------------------------

def test_bilan_par_claude(base):
    serveur = mcp_serveur.creer(base)
    r = _appeler(serveur, "bilan_du_mois")
    assert r["montants"] == "centimes" and r["mois"] == "2026-01"     # dernier relevé le 5 février : janvier complet
    assert {"chiffres", "habitude", "ecarts", "natures", "plus_grosses", "analyse"} <= set(r)
    assert _appeler(serveur, "bilan_du_mois", mois="2026-02")["chiffres"]["depenses"] == 10000
    assert "erreur" in _appeler(serveur, "bilan_du_mois", mois="2026-13")


def test_patrimoine_par_claude(base):
    r = _appeler(mcp_serveur.creer(base), "patrimoine")
    assert [m["mois"] for m in r["mois"]] == ["2026-01", "2026-02"] and r["elements"] == []


def test_enregistrer_analyse_par_claude(base):
    serveur = mcp_serveur.creer(base)
    r = _appeler(serveur, "enregistrer_analyse", mois="2026-01", texte="Un mois calme.\n\n- Une piste")
    assert r == {"ok": True, "mois": "2026-01", "caracteres": len("Un mois calme.\n\n- Une piste")}
    assert _appeler(serveur, "bilan_du_mois", mois="2026-01")["analyse"]["texte"] == "Un mois calme.\n\n- Une piste"
    conn = db.connecter(base)
    quoi, qui = conn.execute("SELECT quoi, personne_id FROM actions ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert (quoi, qui) == ("analyse du mois écrite par Claude", None)


def test_analyse_base_absente(tmp_path):
    chemin = tmp_path / "rien" / "pecule.db"
    r = _appeler(mcp_serveur.creer(chemin), "enregistrer_analyse", mois="2026-01", texte="X")
    assert r == {"erreur": mcp_serveur.BASE_ABSENTE} and not chemin.parent.exists()


def test_analyse_base_non_migree(base):
    conn = db.connecter(base)
    conn.execute("DROP TABLE analyses")
    conn.close()
    r = _appeler(mcp_serveur.creer(base), "enregistrer_analyse", mois="2026-01", texte="X")
    assert r == {"erreur": "Ouvre Pécule une fois après sa mise à jour, puis recommence."}


@pytest.mark.parametrize("mois, texte", [("2026-01", "   "), ("2026-01", "x" * 4001), ("2026-13", "X"),
                                         ("2026-07", "X")])
def test_analyse_refusee(base, mois, texte):
    r = _appeler(mcp_serveur.creer(base), "enregistrer_analyse", mois=mois, texte=texte)
    assert set(r) == {"erreur"}
    conn = db.connecter(base)
    assert conn.execute("SELECT count(*) FROM analyses").fetchone()[0] == 0
    conn.close()


def test_commande_bilan_du_mois(base):
    serveur = mcp_serveur.creer(base)
    [commande] = [p for p in _async(serveur.list_prompts()) if p.name == "bilan_du_mois"]
    assert commande.title == "Bilan du mois"
    r = _async(serveur.get_prompt("bilan_du_mois", {"mois": "2026-11"}))
    texte = r.messages[0].content.text
    assert "2026-11" in texte and "enregistrer_analyse" in texte and "bilan_du_mois" in texte
    sans = _async(serveur.get_prompt("bilan_du_mois", {}))
    assert "dernier mois complet" in sans.messages[0].content.text


# --- lot 10 : les projets d'épargne, et une base pas encore migrée ---------------------------------------------------

def test_projets_par_claude(base):
    from pecule import projets
    conn = db.connecter(base)
    projets.enregistrer(conn, None, id=None, nom="Voiture Exemple", cible=800000, mis_de_cote=200000)
    conn.close()
    r = _appeler(mcp_serveur.creer(base), "projets_epargne")
    assert [p["nom"] for p in r["projets"]] == ["Voiture Exemple"] and r["totaux"]["reste"] == 600000


def test_lecture_sur_base_non_migree(base):
    conn = db.connecter(base)
    conn.execute("DROP TABLE prevision_et_si")
    conn.close()
    r = _appeler(mcp_serveur.creer(base), "prevision", annee=2026)
    assert r == {"erreur": mcp_serveur.BASE_NON_MIGREE}


def test_credits_par_claude(base):
    """Claude enregistre des crédits (d'après des captures, par exemple), puis les relit ; une erreur n'enregistre rien."""
    serveur = mcp_serveur.creer(base)
    pret = {"nom": "Prêt Exemple", "famille": "auto", "reference": "X1", "restant_du": 500000, "mensualite": 25000,
            "taux": 0.03, "jour": 5, "restant_au": "2026-03-01"}
    r = _appeler(serveur, "enregistrer_credits", credits=[pret, {"nom": "Réserve Exemple", "famille": "renouvelable",
                                                                  "preteur": "Organisme Exemple", "plafond": 100000,
                                                                  "utilisations": [{"nom": "Achat Exemple",
                                                                                    "restant_du": 20000,
                                                                                    "mensualite": 5000}]}])
    assert r == {"ok": True, "crees": 3, "modifies": 0}
    assert _appeler(serveur, "enregistrer_credits", credits=[{**pret, "restant_du": 480000}]) == {
        "ok": True, "crees": 0, "modifies": 1}
    lu = _appeler(serveur, "credits")
    assert lu["montants"] == "centimes"
    assert {c["nom"]: (c["rubrique"], c["restant_du"]) for c in lu["credits"]} == {
        "Prêt Exemple": ("banque", 480000), "Réserve Exemple": ("organisme", 0)}
    r = _appeler(serveur, "enregistrer_credits", credits=[{"nom": "Autre", "famille": "auto"}, {"nom": "?", "famille": "x"}])
    assert "type de crédit" in r["erreur"] and len(_appeler(serveur, "credits")["credits"]) == 2
