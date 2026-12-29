import pytest

from pecule import actions, personnes
from pecule.personnes import Personne


def _deux(conn):
    a = personnes.enregistrer(conn, id=None, nom="Personne A", logins=["a@exemple.fr"], ce_pc=True)
    b = personnes.enregistrer(conn, id=None, nom="Personne B", logins=["b@exemple.fr", "b@autre"], ce_pc=False)
    return a, b


def test_entete_tailscale_connu_donne_la_personne(conn):
    a, b = _deux(conn)
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale="b@exemple.fr") == Personne(b, "Personne B")


def test_login_insensible_a_la_casse(conn):
    a, b = _deux(conn)
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale=" B@Exemple.FR ") == Personne(b, "Personne B")


def test_entete_tailscale_inconnu_refuse(conn):
    _deux(conn)
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale="inconnu@x") is None


def test_acces_local_sans_entete_donne_ce_pc(conn):
    a, b = _deux(conn)
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale=None) == Personne(a, "Personne A")
    assert personnes.identifier(conn, hote="::1", login_tailscale="") == Personne(a, "Personne A")


def test_acces_distant_sans_entete_refuse(conn):
    _deux(conn)
    assert personnes.identifier(conn, hote="100.64.0.3", login_tailscale=None) is None
    assert personnes.identifier(conn, hote="pc.exemple.ts.net", login_tailscale=None) is None


def test_premier_lancement_mode_installation(conn):
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale=None) == "installation"
    assert personnes.identifier(conn, hote="100.64.0.3", login_tailscale=None) is None
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale="a@exemple.fr") is None


def test_un_seul_ce_pc(conn):
    a, b = _deux(conn)
    personnes.enregistrer(conn, id=b, nom="Personne B", logins=["b@exemple.fr"], ce_pc=True)
    assert [(p["nom"], p["ce_pc"]) for p in personnes.lister(conn)] == [("Personne A", False), ("Personne B", True)]


def test_il_faut_toujours_une_personne_ce_pc(conn):
    with pytest.raises(ValueError, match="ce PC"):
        personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=False)
    a, b = _deux(conn)
    with pytest.raises(ValueError, match="ce PC"):
        personnes.enregistrer(conn, id=a, nom="Personne A", logins=[], ce_pc=False)
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale=None) == Personne(a, "Personne A")


def test_modifier_remplace_les_logins(conn):
    a, b = _deux(conn)
    personnes.enregistrer(conn, id=b, nom="Personne B bis", logins=["B@Nouveau.fr"], ce_pc=False)
    assert personnes.lister(conn)[1] == {"id": b, "nom": "Personne B bis", "ce_pc": False, "logins": ["b@nouveau.fr"]}
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale="b@exemple.fr") is None


def test_login_deja_pris_et_nom_en_double_refuses(conn):
    a, b = _deux(conn)
    with pytest.raises(ValueError, match="Personne A"):
        personnes.enregistrer(conn, id=b, nom="Personne B", logins=["a@exemple.fr"], ce_pc=False)
    with pytest.raises(ValueError, match="existe déjà"):
        personnes.enregistrer(conn, id=None, nom="personne a", logins=[], ce_pc=False)
    with pytest.raises(ValueError, match="nom"):
        personnes.enregistrer(conn, id=None, nom="  ", logins=[], ce_pc=False)
    assert personnes.lister(conn)[1]["logins"] == ["b@autre", "b@exemple.fr"]


def test_supprimer_une_personne(conn):
    a, b = _deux(conn)
    with pytest.raises(ValueError, match="ce PC"):
        personnes.supprimer(conn, a)
    personnes.supprimer(conn, b)
    assert [p["id"] for p in personnes.lister(conn)] == [a]
    assert personnes.identifier(conn, hote="127.0.0.1", login_tailscale="b@exemple.fr") is None


def test_preferences_par_personne(conn):
    a, b = _deux(conn)
    assert personnes.preference(conn, a, "theme", "auto") == "auto"
    personnes.definir_preference(conn, a, "theme", "sombre")
    personnes.definir_preference(conn, a, "theme", "clair")
    assert personnes.preference(conn, a, "theme") == "clair"
    assert personnes.preference(conn, b, "theme") is None
    assert personnes.preferences(conn, a) == {"theme": "clair"}


def test_journal_des_actions(conn):
    a, b = _deux(conn)
    actions.noter(conn, a, "import", "2 fichiers")
    actions.noter(conn, None, "reprise du classeur")
    dernieres = actions.lister(conn)
    assert [(x["quoi"], x["personne"]) for x in dernieres] == [("reprise du classeur", None), ("import", "Personne A")]
    assert dernieres[1]["detail"] == "2 fichiers"
    assert actions.lister(conn, limite=1)[0]["quoi"] == "reprise du classeur"
    assert [x["quoi"] for x in actions.depuis(conn, "2000-01-01")] == ["import", "reprise du classeur"]
    assert actions.depuis(conn, "2999-01-01") == []


def test_adresse_de_la_banque():
    assert personnes.adresse_web(" www.banque-exemple.test/espace ") == "https://www.banque-exemple.test/espace"
    assert personnes.adresse_web("https://banque-exemple.test/a?b=1") == "https://banque-exemple.test/a?b=1"
    for fausse in ("http://banque-exemple.test", "javascript:alert(1)", "https://", "https://moi:code@banque-exemple.test",
                   "ma banque", "https://banque-exemple.test/" + "a" * 500, "https://[banque"):
        with pytest.raises(ValueError, match="adresse"):
            personnes.adresse_web(fausse)
