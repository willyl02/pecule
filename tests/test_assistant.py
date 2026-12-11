"""Claude dans Pécule : clé d'API, modèle, conversation, analyse programmée. Aucun appel réseau : un faux client rend
de vraies réponses du SDK (BetaMessage). Données inventées."""
import json
from datetime import date

import anthropic
import httpx2 as httpx
import pytest
from anthropic.types.beta import BetaMessage

from pecule import assistant, config

CLE = "sk-ant-api03-" + "x" * 40 + "WXYZ"


def reponse(*blocs, stop="end_turn", modele="claude-opus-5-5"):
    return BetaMessage.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": modele, "content": list(blocs),
        "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}})


def texte(t):
    return {"type": "text", "text": t}


def outil(nom, entree, ident="toolu_1"):
    return {"type": "tool_use", "id": ident, "name": nom, "input": entree}


class FauxClient:
    """Rend les réponses prévues une à une et garde chaque requête (une copie, l'historique change ensuite)."""

    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.requetes = []
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.requetes.append(json.loads(json.dumps(kw, default=str)))
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def sans_cle_ambiante(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def client(monkeypatch):
    faux = {"client": None}
    monkeypatch.setattr(assistant, "fabrique_client", lambda cle: faux["client"])
    assistant.enregistrer_cle(CLE)

    def poser(*reponses):
        faux["client"] = FauxClient(*reponses)
        return faux["client"]
    return poser


@pytest.fixture
def personne(conn):
    return conn.execute("INSERT INTO personnes (nom) VALUES ('Personne A')").lastrowid


def _op(conn, jour, montant, genre="Dépense", categorie="Courses"):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, 'À classer', 'X', ?, 'Compte', 1)", (jour, genre, categorie, montant))


# --- la clé ---------------------------------------------------------------------------------------------------------

def test_cle_rangee_hors_de_la_base(conn):
    assert assistant.etat_cle() == {"configuree": False, "fin": None, "source": None}
    assistant.enregistrer_cle(f"  {CLE}\n")
    assert assistant.cle_api() == CLE
    assert assistant.etat_cle() == {"configuree": True, "fin": "WXYZ", "source": "fichier"}
    fichier = config.dossier_donnees() / assistant.FICHIER_CLE
    assert json.loads(fichier.read_text(encoding="utf-8")) == {"cle": CLE}
    assert not any(CLE in str(v) for r in conn.execute("SELECT * FROM meta") for v in tuple(r))
    assistant.oublier_cle()
    assert not fichier.exists() and assistant.cle_api() is None


def test_cle_lue_dans_l_environnement(conn, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", CLE)
    assert assistant.etat_cle() == {"configuree": True, "fin": "WXYZ", "source": "environnement"}


@pytest.mark.parametrize("mauvaise", ["", "   ", "abc", "sk-ant-court", "sk-ant-api03-avec espace-" + "x" * 30, 42, None])
def test_cle_refusee(conn, mauvaise):
    with pytest.raises(ValueError):
        assistant.enregistrer_cle(mauvaise)
    assert assistant.cle_api() is None


def test_fichier_de_cle_illisible(conn):
    (config.dossier_donnees() / assistant.FICHIER_CLE).write_text("pas du json", encoding="utf-8")
    assert assistant.cle_api() is None


# --- les réglages ---------------------------------------------------------------------------------------------------

def test_reglages_par_defaut_et_modification(conn):
    assert assistant.reglages(conn) == {"modele": "claude-opus-5-5", "analyse": {"mode": "jamais", "jour": 5}}
    assistant.regler(conn, modele="claude-haiku-5-5", mode="mois", jour=12)
    assert assistant.reglages(conn) == {"modele": "claude-haiku-5-5", "analyse": {"mode": "mois", "jour": 12}}
    assistant.regler(conn, mode="import")
    assert assistant.reglages(conn)["analyse"] == {"mode": "import", "jour": 12}


@pytest.mark.parametrize("champs", [{"modele": "gpt"}, {"mode": "souvent"}, {"jour": 0}, {"jour": 29}, {"jour": "3"},
                                    {"jour": True}])
def test_reglages_refuses(conn, champs):
    with pytest.raises(ValueError):
        assistant.regler(conn, **champs)
    assert assistant.reglages(conn)["modele"] == "claude-opus-5-5"


def test_modele_inconnu_en_base_revient_au_defaut(conn):
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('assistant_modele', 'disparu')")
    assert assistant.reglages(conn)["modele"] == "claude-opus-5-5"


# --- la conversation ------------------------------------------------------------------------------------------------

def test_sans_cle_la_question_est_refusee(conn, personne):
    with pytest.raises(ValueError, match="clé"):
        assistant.demander(conn, config.chemin_base(), personne, "Combien ?")
    assert assistant.messages(conn, personne) == []


def test_question_simple(conn, personne, client):
    faux = client(reponse(texte("Vous avez dépensé **120 €**.")))
    nouveaux = assistant.demander(conn, config.chemin_base(), personne, "  Combien en courses ?  ")
    assert [(m["role"], m["texte"]) for m in nouveaux] == [
        ("user", "Combien en courses ?"), ("assistant", "Vous avez dépensé **120 €**.")]
    assert nouveaux[1]["modele"] == "claude-opus-5-5"
    req = faux.requetes[0]
    assert req["model"] == "claude-opus-5-5" and req["max_tokens"] == assistant.MAX_JETONS
    assert req["messages"] == [{"role": "user", "content": [{"type": "text", "text": "Combien en courses ?"}]}]
    assert req["cache_control"] == {"type": "ephemeral"}
    assert req["fallbacks"] == "default" and req["betas"] == ["server-side-fallback-2026-07-01"]
    assert "thinking" not in req and "tool_choice" not in req
    noms = {t["name"] for t in req["tools"]}
    assert {"bilan_du_mois", "operations", "enregistrer_analyse"} <= noms
    assert all(set(t) == {"name", "description", "input_schema"} for t in req["tools"])
    # le prompt stable d'abord, la date du jour après
    assert req["system"][0]["text"].startswith(assistant.mcp_serveur.INSTRUCTIONS)
    assert date.today().isoformat() in req["system"][-1]["text"]
    assert assistant.messages(conn, personne) == nouveaux


def test_haiku_sans_repli(conn, personne, client):
    assistant.regler(conn, modele="claude-haiku-5-5")
    faux = client(reponse(texte("Oui."), modele="claude-haiku-5-5"))
    assistant.demander(conn, config.chemin_base(), personne, "Ça va ?")
    assert "fallbacks" not in faux.requetes[0] and "betas" not in faux.requetes[0]
    assert faux.requetes[0]["model"] == "claude-haiku-5-5"


def test_outils_appeles_et_historique_rejoue(conn, personne, client):
    _op(conn, "2026-03-04", 12000)
    pensee = {"type": "thinking", "thinking": "", "signature": "sig-1"}
    faux = client(
        reponse(pensee, outil("statut", {}), stop="tool_use"),
        reponse(outil("inconnu", {}, "toolu_2"), stop="tool_use"),
        reponse(texte("Le journal va jusqu'au 4 mars 2026.")))
    nouveaux = assistant.demander(conn, config.chemin_base(), personne, "Jusqu'où va le journal ?")
    assert [m["texte"] for m in nouveaux] == ["Jusqu'où va le journal ?", "Le journal va jusqu'au 4 mars 2026."]
    deuxieme = faux.requetes[1]["messages"]
    assert deuxieme[1] == {"role": "assistant", "content": [pensee, outil("statut", {})]}   # rejoué à l'identique
    resultat = deuxieme[2]["content"][0]
    assert resultat["type"] == "tool_result" and resultat["tool_use_id"] == "toolu_1" and not resultat.get("is_error")
    assert json.loads(resultat["content"])["derniere_date"] == "2026-03-04"
    inconnu = faux.requetes[2]["messages"][4]["content"][0]
    assert inconnu["is_error"] is True and inconnu["tool_use_id"] == "toolu_2"
    # la question suivante rejoue toute la conversation, outils compris
    suite = client(reponse(texte("Rien d'autre.")))
    assistant.demander(conn, config.chemin_base(), personne, "Autre chose ?")
    rejoue = suite.requetes[0]["messages"]
    assert len(rejoue) == 7 and rejoue[:6] == faux.requetes[2]["messages"] + [
        {"role": "assistant", "content": [texte("Le journal va jusqu'au 4 mars 2026.")]}]
    assert rejoue[6] == {"role": "user", "content": [texte("Autre chose ?")]}
    assert len(assistant.messages(conn, personne)) == 4


def test_erreur_en_cours_de_route_ne_garde_rien(conn, personne, client):
    requete = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    client(reponse(outil("statut", {}), stop="tool_use"),
           anthropic.RateLimitError("trop", response=httpx.Response(429, request=requete), body=None))
    with pytest.raises(ValueError, match="trop de demandes"):
        assistant.demander(conn, config.chemin_base(), personne, "Combien ?")
    assert assistant.messages(conn, personne) == []
    assert conn.execute("SELECT count(*) FROM assistant_messages").fetchone()[0] == 0


@pytest.mark.parametrize("erreur, attendu", [
    (lambda r: anthropic.AuthenticationError("non", response=httpx.Response(401, request=r), body=None), "refusée"),
    (lambda r: anthropic.NotFoundError("non", response=httpx.Response(404, request=r), body=None), "modèle"),
    (lambda r: anthropic.APIConnectionError(request=r), "joindre Claude"),
    (lambda r: anthropic.InternalServerError("non", response=httpx.Response(529, request=r), body=None), "indisponible"),
    (lambda r: anthropic.BadRequestError("non", response=httpx.Response(400, request=r), body={
        "type": "error", "error": {"type": "invalid_request_error",
                                   "message": "Your credit balance is too low to access the API."}}), "crédit"),
])
def test_erreurs_en_francais(conn, personne, client, erreur, attendu):
    client(erreur(httpx.Request("POST", "https://api.anthropic.com/v1/messages")))
    with pytest.raises(ValueError, match=attendu):
        assistant.demander(conn, config.chemin_base(), personne, "Combien ?")


def test_refus_de_claude(conn, personne, client):
    client(reponse(texte(""), stop="refusal"))
    with pytest.raises(ValueError, match="pas voulu répondre"):
        assistant.demander(conn, config.chemin_base(), personne, "Combien ?")
    assert assistant.messages(conn, personne) == []


def test_trop_de_tours(conn, personne, client):
    client(*[reponse(outil("statut", {}, f"toolu_{i}"), stop="tool_use") for i in range(assistant.MAX_TOURS)])
    with pytest.raises(ValueError, match="trop de recherches"):
        assistant.demander(conn, config.chemin_base(), personne, "Combien ?")


def test_question_vide_ou_trop_longue(conn, personne, client):
    client()
    for mauvaise in ("", "   ", "x" * (assistant.QUESTION_MAX + 1)):
        with pytest.raises(ValueError):
            assistant.demander(conn, config.chemin_base(), personne, mauvaise)


def test_conversations_separees_et_effacees(conn, personne, client):
    autre = conn.execute("INSERT INTO personnes (nom) VALUES ('Personne B')").lastrowid
    client(reponse(texte("Un.")))
    assistant.demander(conn, config.chemin_base(), personne, "Q1")
    assert assistant.messages(conn, autre) == []
    assistant.effacer(conn, personne)
    assert assistant.messages(conn, personne) == []


# --- l'analyse du bilan ---------------------------------------------------------------------------------------------

def _mois_complet(conn):
    for jour in ("2026-02-01", "2026-02-28", "2026-03-31"):
        _op(conn, jour, 5000)


def test_analyser_enregistre_par_l_outil(conn, client):
    _mois_complet(conn)
    faux = client(
        reponse(outil("enregistrer_analyse", {"mois": "2026-03", "texte": "Un mois calme."}), stop="tool_use"),
        reponse(texte("C'est enregistré.")))
    assert assistant.analyser(conn, config.chemin_base()) == {"mois": "2026-03", "texte": "Un mois calme."}
    assert "2026-03" in faux.requetes[0]["messages"][0]["content"][0]["text"]
    assert conn.execute("SELECT texte FROM analyses WHERE mois = '2026-03'").fetchone()[0] == "Un mois calme."


def test_analyser_garde_la_reponse_si_l_outil_n_est_pas_appele(conn, client):
    _mois_complet(conn)
    client(reponse(texte("Voici l'analyse du mois.")))
    assert assistant.analyser(conn, config.chemin_base(), "2026-02")["texte"] == "Voici l'analyse du mois."


def test_analyser_sans_donnees(conn, client):
    client()
    with pytest.raises(ValueError, match="relevé"):
        assistant.analyser(conn, config.chemin_base())


@pytest.mark.parametrize("mode, jour, aujourdhui, attendu", [
    ("jamais", 5, date(2026, 4, 10), None),
    ("import", 5, date(2026, 4, 1), "2026-03"),
    ("mois", 5, date(2026, 4, 4), None),
    ("mois", 5, date(2026, 4, 5), "2026-03"),
    ("mois", 5, date(2026, 5, 20), "2026-03"),    # relevés en retard : le dernier mois complet quand même
    ("import", 5, date(2026, 3, 31), None),       # jamais le mois en cours
])
def test_analyse_due(conn, client, mode, jour, aujourdhui, attendu):
    _mois_complet(conn)
    assistant.regler(conn, mode=mode, jour=jour)
    assert assistant.analyse_due(conn, aujourdhui) == attendu


def test_analyse_due_deja_faite_ou_sans_cle(conn, client):
    _mois_complet(conn)
    assistant.regler(conn, mode="import")
    conn.execute("INSERT INTO analyses (mois, texte, ecrit_le) VALUES ('2026-03', 'Déjà.', '2026-04-01T08:00:00')")
    assert assistant.analyse_due(conn, date(2026, 4, 10)) is None
    conn.execute("DELETE FROM analyses")
    assistant.oublier_cle()
    assert assistant.analyse_due(conn, date(2026, 4, 10)) is None


def test_tache_programmee_note_l_echec_et_attend(conn, client):
    _mois_complet(conn)
    assistant.regler(conn, mode="import")
    requete = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    faux = client(anthropic.APIConnectionError(request=requete))
    assert assistant.analyse_programmee(conn, config.chemin_base(), date(2026, 4, 10)) is None
    etat = assistant.reglages(conn)["analyse"] | assistant.etat_analyse(conn)
    assert "joindre Claude" in etat["erreur"] and etat["essai_le"]
    # juste après un échec : pas de nouvel essai (ni de nouvel appel)
    assert assistant.analyse_programmee(conn, config.chemin_base(), date(2026, 4, 10)) is None
    assert len(faux.requetes) == 1


def test_tache_programmee_reussie(conn, client):
    _mois_complet(conn)
    assistant.regler(conn, mode="import")
    client(reponse(outil("enregistrer_analyse", {"mois": "2026-03", "texte": "Bien."}), stop="tool_use"),
           reponse(texte("Fait.")))
    assert assistant.analyse_programmee(conn, config.chemin_base(), date(2026, 4, 10)) == "2026-03"
    assert assistant.etat_analyse(conn)["erreur"] is None


def test_pas_d_analyse_programmee_en_demonstration(conn, client, monkeypatch):
    _mois_complet(conn)
    assistant.regler(conn, mode="import")
    monkeypatch.setenv("PECULE_DEMO", "1")
    assert assistant.analyse_due(conn, date(2026, 4, 10)) is None
