"""La connexion à la banque : la clé, l'accord, la lecture, et ce qui attend son relevé."""
import json
import sys
import time
from datetime import date, datetime, timedelta

import pytest

from fausse_banque import APPLICATION, BANQUE, RETOUR, il_y_a, installer, op, pem
from pecule import a_traiter, banque, banque_api, banque_journal, config, epargne, mes_comptes, personnes, referentiels, surveillance, virements

COURANT = "Compte courant"


@pytest.fixture(autouse=True)
def sans_attente():
    banque._ATTENTES.clear()


@pytest.fixture
def service(monkeypatch, conn, foyer):
    faux = installer(monkeypatch)
    banque_api.enregistrer_cle(f"{APPLICATION}.pem", pem())
    return faux


def _connecter(conn, service, **options):
    banque.commencer(conn, None, BANQUE, None, **options)
    return banque.terminer(conn, code="abc", jeton=service.dernier["state"])


@pytest.fixture
def reliee(conn, service):
    return _connecter(conn, service)


def _ligne(conn, jour, montant, compte=COURANT):
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES (?, ?, 'LIGNE EXEMPLE', ?, ?)",
                 (jour.isoformat(), "Dépense" if montant < 0 else "Revenu", abs(montant), compte))


def _releves_d_abord(conn):
    """La banque est seulement montrée à côté."""
    banque_journal.regler(conn, None, mode="releves")


def _carte(conn, n=0):
    return conn.execute("SELECT nom FROM comptes WHERE nature = 'carte' ORDER BY id").fetchall()[n]["nom"]


# --------------------------------------------------------------------------- clé
def test_la_cle_se_range_hors_de_la_base(conn, service, tmp_path):
    fichier = config.dossier_donnees() / banque_api.FICHIER
    etat = banque_api.etat()
    assert etat["configuree"] and etat["active"] and etat["nom"] == "Rubaro" and "PRIVATE" not in json.dumps(etat)
    assert banque_api._sortir(json.loads(fichier.read_text(encoding="utf-8"))).decode().strip() == pem().strip()
    if sys.platform == "win32":                                          # chiffrée par la session Windows
        import base64
        assert b"PRIVATE" not in base64.b64decode(json.loads(fichier.read_text(encoding="utf-8"))["cle"])
    else:
        assert fichier.stat().st_mode & 0o077 == 0
    banque_api.oublier_cle()
    assert not fichier.exists() and not banque_api.etat()["configuree"]


@pytest.mark.parametrize("nom, contenu, message", [
    ("cle.pem", None, "nom du fichier"), (f"{APPLICATION}.pem", "bonjour", "pas une clé privée"),
    (f"{APPLICATION}.pem", "-----BEGIN PUBLIC KEY-----\nabcd\n-----END PUBLIC KEY-----", "pas une clé privée")])
def test_une_cle_illisible_n_est_pas_gardee(conn, monkeypatch, nom, contenu, message):
    installer(monkeypatch)
    with pytest.raises(ValueError, match=message):
        banque_api.enregistrer_cle(nom, contenu or pem())
    assert not banque_api.etat()["configuree"]


def test_un_fichier_telecharge_deux_fois_est_accepte(conn, monkeypatch):
    installer(monkeypatch)
    assert banque_api.enregistrer_cle(f"{APPLICATION.upper()} (1).pem", pem())["configuree"]


def test_l_appel_est_signe_et_les_erreurs_sont_claires(monkeypatch):
    import jwt
    import requests
    vus = []

    class Reponse:
        def __init__(self, statut, corps):
            self.status_code, self.ok, self.content, self._corps = statut, statut < 400, b"x", corps

        def json(self):
            return self._corps
    reponses = [Reponse(200, {"a": 1}), Reponse(429, {}), Reponse(401, {"error": "EXPIRED_SESSION"}), Reponse(401, {}),
                Reponse(500, {"error": "secret ! 12"}), requests.ConnectionError("adresse")]

    def request(methode, url, headers, timeout, **k):
        vus.append((methode, url, headers))
        r = reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(requests, "request", request)
    client = banque_api.Api(APPLICATION, pem().encode())
    assert client.appel("GET", "/application") == {"a": 1}
    jeton = vus[0][2]["Authorization"].removeprefix("Bearer ")
    assert jwt.get_unverified_header(jeton) == {"alg": "RS256", "kid": APPLICATION, "typ": "JWT"}
    genres = []
    for chemin in ("/accounts/x/balances", "/accounts/x/balances", "/application", "/aspsps", "/aspsps"):
        with pytest.raises(banque_api.ErreurBanque) as e:
            client.appel("GET", chemin)
        genres.append(e.value.genre)
        assert "secret" not in str(e.value) and "adresse" not in str(e.value)
    assert genres == ["limite", "fin", "cle", "autre", "autre"]


# ------------------------------------------------------------------------ accord
def test_l_accord_relie_le_compte_courant(conn, service):
    d = banque.commencer(conn, None, BANQUE, None)
    assert d == {"url": "https://banque.exemple/accord", "automatique": False}
    demande = service.dernier
    assert demande["redirect_url"] == RETOUR and demande["aspsp"] == {"name": BANQUE, "country": "FR"}
    duree = datetime.fromisoformat(demande["access"]["valid_until"]).date() - date.today()
    assert 88 <= duree.days <= 90                                         # ce que la banque permet, pas 180 jours
    banque.terminer(conn, code="abc", jeton=demande["state"])
    c, = banque.connexions(conn, date.today())
    compte = conn.execute("SELECT id FROM comptes WHERE nom = ?", (COURANT,)).fetchone()["id"]
    assert c["etat"] == "ouverte" and [(x["ref"], x["fin_iban"]) for x in c["comptes"]] == [(f"compte:{compte}", "1234")]
    assert "0000000001234" not in "".join(str(tuple(r)) for r in conn.execute("SELECT * FROM banque_comptes"))   # l'IBAN n'est pas gardé
    with pytest.raises(ValueError, match="déjà servi"):                   # un jeton ne sert qu'une fois
        banque.terminer(conn, code="abc", jeton=demande["state"])


@pytest.mark.parametrize("quoi, message", [({"code": None, "erreur": "access_denied"}, "pas donné son accord"),
                                           ({"code": "abc", "jeton": "inconnu"}, "recommence depuis Rubaro")])
def test_un_retour_sans_accord(conn, service, quoi, message):
    banque.commencer(conn, None, BANQUE, None)
    with pytest.raises(ValueError, match=message):
        banque.terminer(conn, **{"jeton": service.dernier["state"], **quoi})
    assert banque.connexions(conn, date.today()) == []


def test_un_accord_qui_a_trop_attendu(conn, service, monkeypatch):
    banque.commencer(conn, None, BANQUE, None)
    avant = time.monotonic()
    monkeypatch.setattr(banque.time, "monotonic", lambda: avant + banque.ATTENTE + 1)
    with pytest.raises(ValueError, match="trop attendu"):
        banque.terminer(conn, code="abc", jeton=service.dernier["state"])


def test_la_banque_se_choisit_dans_la_liste(conn, service):
    assert banque.banques() == ["Autre Banque Exemple", BANQUE]            # pas celles des professionnels
    with pytest.raises(ValueError, match="dans la liste"):
        banque.commencer(conn, None, "Inconnue", None)


def test_l_adresse_de_retour():
    reseau = "https://pc.exemple.ts.net/banque/retour"
    assert banque.adresse_de_retour([], None) == (RETOUR, False)
    assert banque.adresse_de_retour([], "pc.exemple.ts.net") == (reseau, True)
    assert banque.adresse_de_retour([RETOUR, reseau], "pc.exemple.ts.net") == (reseau, True)
    assert banque.adresse_de_retour(["https://localhost:8080/retour"], "pc.exemple.ts.net") == ("https://localhost:8080/retour", False)


def test_un_livret_est_reconnu_a_son_numero(conn, service):
    from pecule import epargne
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne", sous_categorie="Livret")
    conn.execute("UPDATE livrets SET numero = '9876' || '' WHERE id = ?", (l,))
    conn.execute("UPDATE livrets SET numero = '00009876' WHERE id = ?", (l,))
    service.soldes = {"courant": 1000, "livret": 5000}
    id = _connecter(conn, service)
    refs = [c["ref"] for c in banque.connexions(conn, date.today())[0]["comptes"]]
    assert refs[1] == ""                                                   # « 9876 » : trop court pour être sûr
    livret = banque.connexions(conn, date.today())[0]["comptes"][1]["id"]
    banque.rattacher(conn, None, livret, f"livret:{l}")
    banque.lire(conn, id)
    lu = banque.connexions(conn, date.today())[0]["comptes"][1]
    assert lu["solde"] == 5000 and not any(c.endswith("livret-1/transactions") for _, c in service.appels)


def test_rattacher_refuse_deux_fois_le_meme_compte(conn, service):
    service.soldes = {"courant": 1000, "autre": 5000}
    _connecter(conn, service)
    un, deux = banque.connexions(conn, date.today())[0]["comptes"]
    with pytest.raises(ValueError, match="déjà relié"):
        banque.rattacher(conn, None, deux["id"], un["ref"])
    with pytest.raises(ValueError, match="de la liste"):
        banque.rattacher(conn, None, deux["id"], "compte:9999")
    banque.rattacher(conn, None, un["id"], "")
    banque.rattacher(conn, None, deux["id"], un["ref"])


# ----------------------------------------------------------------------- lecture
def test_une_operation_de_la_banque():
    lire = lambda *a, **k: {c: v for c, v in banque.operation(op(*a, **k)).items() if c != "libelle"}
    # débité le 15, acheté le 6 : c'est le jour de l'achat qui compte
    assert lire("2026-03-15", -1250, "CB BOULANGERIE EXEMPLE FACT 060326") == {"date": "2026-03-06", "montant": -1250, "carte": 1, "passee": 1}
    assert lire("2026-01-04", -1250, "CB BOULANGERIE EXEMPLE 28/12")["date"] == "2025-12-28"
    assert lire("2026-03-15", -1250, "CB EXEMPLE 9999 010126")["date"] == "2026-03-15"     # trop loin du débit
    assert lire("2026-03-15", -1250, "BOULANGERIE EXEMPLE", statut="OTHR") == {"date": "2026-03-15", "montant": -1250, "carte": 1, "passee": 0}
    assert lire("2026-03-15", -900, "PRLV ASSURANCE EXEMPLE 010326") == {"date": "2026-03-15", "montant": -900, "carte": 0, "passee": 1}
    assert lire("2026-03-15", 5000, "VIR EMPLOYEUR EXEMPLE", statut="PDNG") == {"date": "2026-03-15", "montant": 5000, "carte": 0, "passee": 0}
    assert banque.operation({**op("2026-03-15", -900, "X"), "transaction_amount": {"amount": "9", "currency": "USD"}}) is None
    assert banque.operation({"transaction_amount": {"amount": "abc"}}) is None


def test_une_lecture_remplace_la_precedente(conn, service, reliee):
    _releves_d_abord(conn)
    achat = op(il_y_a(3), -1250, "BOULANGERIE EXEMPLE", statut="OTHR")
    service.operations["courant"] = [achat, op(il_y_a(2), -900, "PRLV ASSURANCE EXEMPLE"), op(il_y_a(1), 5000, "VIR EXEMPLE")]
    banque.lire(conn, reliee)
    assert [(o["montant"], o["passee"]) for o in banque.en_attente(conn)] == [(5000, True), (-900, True), (-1250, False)]
    # le même achat, maintenant débité : toujours un seul
    service.operations["courant"][0] = op(il_y_a(0), -1250, f"CB BOULANGERIE EXEMPLE {il_y_a(3):%d%m%y}")
    banque.lire(conn, reliee)
    attente = banque.en_attente(conn)
    assert len(attente) == 3 and attente[-1]["date"] == il_y_a(3).isoformat() and attente[-1]["passee"]
    assert conn.execute("SELECT count(*) FROM operations").fetchone()[0] == 0        # rien n'entre au journal


def test_ce_qui_est_sur_un_releve_n_attend_plus(conn, service, reliee):
    service.operations["courant"] = [
        op(il_y_a(5), -1250, "BOULANGERIE EXEMPLE", statut="OTHR"), op(il_y_a(5), -1250, "BOULANGERIE EXEMPLE", statut="OTHR"),
        op(il_y_a(4), -900, "PRLV ASSURANCE EXEMPLE"), op(il_y_a(9), -700, "PRLV AUTRE EXEMPLE")]
    banque.lire(conn, reliee)
    _ligne(conn, il_y_a(5), -1250, _carte(conn, 1))                     # le relevé d'une carte : un achat sur deux
    _ligne(conn, il_y_a(6), -900)
    _ligne(conn, il_y_a(9), -700, _carte(conn))                         # un prélèvement ne se cherche pas sur une carte
    assert [(o["montant"], o["carte"]) for o in banque.en_attente(conn)] == [(-1250, True), (-700, False)]
    _ligne(conn, il_y_a(5), 1250)                                       # le sens compte
    _ligne(conn, il_y_a(13), -700)                                      # quatre jours d'écart : une autre
    assert len(banque.en_attente(conn)) == 2


def test_le_solde_concorde_ou_pas(conn, service, reliee):
    compte = banque.connexions(conn, date.today())[0]["comptes"][0]["ref"].split(":")[1]
    service.operations["courant"] = [op(il_y_a(1), -900, "PRLV ASSURANCE EXEMPLE"), op(il_y_a(1), -5000, "MAGASIN EXEMPLE", statut="OTHR")]
    service.soldes["courant"] = 99100
    banque.lire(conn, reliee)
    solde = lambda: banque.apercu(conn)["soldes"][int(compte)]
    assert solde()["solde"] == 99100 and solde()["ecart"] is None       # pas de solde de départ : rien à comparer
    mes_comptes.regler_solde(conn, None, int(compte), date=il_y_a(10).isoformat(), solde=100000)
    assert solde()["ecart"] == 0                                        # l'achat annoncé n'est pas encore débité
    service.soldes["courant"] = 98000
    banque.lire(conn, reliee)
    assert solde()["ecart"] == -1100
    service.operations["courant"].append(op(il_y_a(1), -100, f"CB EXEMPLE {il_y_a(8):%d%m%y}"))
    banque.lire(conn, reliee)
    assert solde()["ecart"] is None                                     # débit différé : le débit groupé n'est pas là


def test_une_lecture_ratee_garde_la_precedente(conn, service, reliee):
    service.operations["courant"] = [op(il_y_a(1), -900, "PRLV ASSURANCE EXEMPLE")]
    banque.lire(conn, reliee)
    service.erreur = banque_api.ErreurBanque("Trop de lectures.", "limite")
    with pytest.raises(ValueError, match="Trop de lectures"):
        banque.lire(conn, reliee)
    vu = banque.apercu(conn)
    assert len(vu["attente"]) == 1 and vu["souci"] == "Trop de lectures." and vu["lue_le"]
    assert banque.connexions(conn, date.today())[0]["etat"] == "ouverte"


def test_les_lectures_toutes_seules(conn, service, reliee, monkeypatch):
    maintenant = [datetime(2026, 3, 10, 6, 30)]
    monkeypatch.setattr(banque, "_maintenant", lambda: maintenant[0])
    for _ in range(48):                                                 # une journée, toutes les demi-heures
        banque.lire_si_besoin(conn)
        maintenant[0] += timedelta(minutes=30)
    assert service.lectures() == 3
    service.erreur = banque_api.ErreurBanque("Trop de lectures.", "limite")
    avant = len(service.appels)
    for _ in range(4):
        banque.lire_si_besoin(conn)
        maintenant[0] += timedelta(minutes=30)
    assert len(service.appels) == avant + 1                             # un refus, puis six heures de calme


def test_le_decompte_des_lectures(conn, service, reliee, monkeypatch):
    maintenant = [datetime(2026, 3, 10, 8, 0)]
    monkeypatch.setattr(banque, "_maintenant", lambda: maintenant[0])
    reste = lambda: banque.lectures(conn, reliee)
    assert reste() == {"restantes": 4, "sur": 4, "prochaine": None, "rendue": None}
    for _ in range(3):
        banque.lire(conn, reliee)
        maintenant[0] += timedelta(hours=1)
    assert reste()["restantes"] == 1
    banque_journal.regler(conn, None, heures=["03:00", "13:00", "19:00"])
    maintenant[0] = datetime(2026, 3, 11, 3, 0)
    assert banque.lire_si_besoin(conn) == 0                             # la dernière reste pour le bouton
    maintenant[0] = datetime(2026, 3, 11, 7, 0)
    banque.lire(conn, reliee)
    assert reste() == {"restantes": 0, "sur": 4, "prochaine": "2026-03-11T08:00:00", "rendue": "2026-03-11T08:00:00"}
    maintenant[0] = datetime(2026, 3, 11, 8, 0)
    assert reste()["restantes"] == 1                                    # vingt-quatre heures après la première
    service.erreur = banque_api.ErreurBanque("Trop de lectures.", "limite")
    with pytest.raises(ValueError):
        banque.lire(conn, reliee)
    assert reste() == {"restantes": 0, "sur": 4, "prochaine": "2026-03-11T14:00:00", "rendue": "2026-03-11T09:00:00"}   # la banque a dit stop
    service.erreur = None
    banque.lire(conn, reliee)
    assert reste()["prochaine"] != "2026-03-11T14:00:00"                # elle répond de nouveau : le refus est oublié


def test_le_temoin(conn, service, reliee, monkeypatch):
    temoin = lambda le=date.today(): banque.temoin(conn, le)
    assert (temoin()["etat"], temoin()["raison"]) == ("attention", "pas encore lue")
    banque.lire(conn, reliee)
    assert temoin()["etat"] == "ok" and temoin()["lisible"] and temoin()["restantes"] == 3
    assert "l'accès finit dans" in temoin(date.today() + timedelta(days=80))["raison"]
    monkeypatch.setattr(banque, "_maintenant", lambda: datetime.now() + timedelta(hours=40))
    assert temoin()["raison"] == "pas lue depuis longtemps"
    service.erreur = banque_api.ErreurBanque("Finie.", "fin")
    with pytest.raises(ValueError):
        banque.lire(conn, reliee)
    assert temoin()["etat"] == "coupee" and not temoin()["lisible"]
    banque.deconnecter(conn, None, reliee)
    assert temoin() is None


def _compte_courant(conn):
    return f"compte:{conn.execute('SELECT compte_id FROM banque_comptes').fetchone()[0]}"


def _virement(conn, de, vers, montant, jour):
    return virements.ajouter(conn, None, de=de, vers=vers, montant=montant, date=jour.isoformat())


def _livret(conn):
    return epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", nom="Livret Vacances", categorie="Épargne",
                                      sous_categorie="Vacances", nouvelle_sous_categorie=True)


def test_un_virement_attendu_est_vu_a_la_banque_puis_au_releve(conn, service, reliee):
    _releves_d_abord(conn)
    _virement(conn, f"livret:{_livret(conn)}", _compte_courant(conn), 20000, il_y_a(1))
    un = lambda: virements.lister(conn)[0]
    fiche = lambda: mes_comptes.vue(conn, date.today())["comptes"][0]
    assert un()["statut"] == "attendu" and fiche()["attendu"] == 20000
    service.operations["courant"] = [op(il_y_a(0), 20000, "VIR INTERNE EXEMPLE")]
    banque.lire(conn, reliee)
    v = un()
    assert v["statut"] == "à la banque" and v["cotes"][0]["banque"]["libelle"] == "VIR INTERNE EXEMPLE"
    assert fiche()["attendu"] == 0 and surveillance.calculer(conn)["virements"] == []
    assert conn.execute("SELECT count(*) FROM operations").fetchone()[0] == 0          # rien au journal : le relevé l'écrira
    nom = conn.execute("SELECT nom FROM comptes WHERE id = ?", (v["vers_ref"].split(":")[1],)).fetchone()[0]
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, categorie, sous_categorie)"
                 " VALUES (?, 'Revenu', 'VIR INTERNE EXEMPLE', 20000, ?, 'À classer', 'À classer')", (il_y_a(0).isoformat(), nom))
    virements.rapprocher(conn)
    assert un()["statut"] == "retrouvé" and un()["cotes"][0]["banque"] is None and banque.en_attente(conn) == []


@pytest.mark.parametrize("libelle, montant, jours, vu", [
    ("ARGENT DE POCHE", -5000, 1, True), ("ARGENT DE POCHE", -5000, -9, False), ("VIR EXEMPLE", -5000, -9, True),
    ("PRLV ABONNEMENT EXEMPLE", -5000, 0, False), ("CB MAGASIN EXEMPLE", -5000, 0, False), ("PAYPAL EXEMPLE", -5000, 0, False),
    ("VIR EXEMPLE", 5000, 0, False), ("VIR EXEMPLE", -5001, 0, False)])
def test_quelle_operation_de_la_banque_est_le_virement(conn, service, reliee, libelle, montant, jours, vu):
    _releves_d_abord(conn)
    _virement(conn, _compte_courant(conn), f"livret:{_livret(conn)}", 5000, il_y_a(10))
    service.operations["courant"] = [op(il_y_a(10 + jours), montant, libelle)]
    banque.lire(conn, reliee)
    assert (virements.lister(conn)[0]["statut"] == "à la banque") is vu


def test_une_operation_ne_sert_qu_a_un_virement(conn, service, reliee):
    _releves_d_abord(conn)
    l = _livret(conn)
    for jours in (4, 2):
        _virement(conn, _compte_courant(conn), f"livret:{l}", 5000, il_y_a(jours))
    service.operations["courant"] = [op(il_y_a(2), -5000, "VIR EXEMPLE")]
    banque.lire(conn, reliee)
    assert [v["statut"] for v in sorted(virements.lister(conn), key=lambda v: v["date"])] == ["attendu", "à la banque"]


def test_la_fin_puis_le_renouvellement(conn, service, reliee):
    qui = personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)
    service.operations["courant"] = [op(il_y_a(1), -900, "PRLV ASSURANCE EXEMPLE")]
    banque.lire(conn, reliee)
    compte = banque.connexions(conn, date.today())[0]["comptes"][0]
    titres = lambda le=date.today(): [l["titre"] for l in a_traiter.lister(conn, le, qui)["lignes"]]
    assert not any("banque" in t for t in titres())
    assert "L'accès à ta banque finit bientôt" in titres(date.today() + timedelta(days=80))
    service.erreur = banque_api.ErreurBanque("Finie.", "fin")
    with pytest.raises(ValueError):
        banque.lire(conn, reliee)
    assert "L'accès à ta banque est fini" in titres() and banque.lire_si_besoin(conn) == 0
    service.erreur = None
    assert _connecter(conn, service, connexion_id=reliee) == reliee      # la même connexion, les mêmes comptes
    apres = banque.connexions(conn, date.today())[0]
    assert apres["etat"] == "ouverte" and apres["comptes"][0]["id"] == compte["id"] and apres["comptes"][0]["ref"] == compte["ref"]
    assert banque.lire_si_besoin(conn) == 1
    assert _connecter(conn, service) == reliee                            # relier de nouveau la même banque : pas de doublon


def test_oublier_la_cle_oublie_tout(conn, service, reliee):
    banque.lire(conn, reliee)
    banque.oublier_cle(conn, None)
    assert ("DELETE", "/sessions/session-1") in service.appels
    assert all(conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0 for t in ("banque_connexions", "banque_comptes", "banque_operations"))
    assert banque.apercu(conn)["connectee"] is False and not banque_api.etat()["configuree"]


def test_supprimer_un_compte_de_pecule_ne_casse_rien(conn, service, reliee):
    id = referentiels.enregistrer_compte(conn, None, id=None, nom="Autre Exemple", nature="courant", numero_compte=None, numero_carte=None, decouvert=0)
    b = banque.connexions(conn, date.today())[0]["comptes"][0]["id"]
    banque.rattacher(conn, None, b, f"compte:{id}")
    banque.lire(conn, reliee)
    conn.execute("DELETE FROM comptes WHERE id = ?", (id,))
    assert banque.apercu(conn)["soldes"] == {} and banque.connexions(conn, date.today())[0]["comptes"][0]["ref"] == ""
    with pytest.raises(ValueError, match="quels comptes"):
        banque.lire(conn, reliee)
