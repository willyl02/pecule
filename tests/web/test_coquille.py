import re
from pathlib import Path

from fastapi.testclient import TestClient

from pecule.web import navigation
from pecule.web.app import create_app
from pecule.web.navigation import MENU

ECRIRE = {"X-Pecule": "1"}


def test_le_menu_par_themes():
    assert [(g["id"], g["groupe"], [p["titre"] for p in g["pages"]]) for g in MENU] == [
        ("haut", "", ["Tableau de bord", "Rappels"]),
        ("quotidien", "Au quotidien", ["Importer", "À classer", "À vérifier", "Journal"]),
        ("comptes", "Mes comptes", ["Comptes", "Cartes & PayPal", "Épargne", "Patrimoine"]),
        ("budget", "Mon budget", ["Revenus", "Fiches de paie", "Charges", "Budget", "Prévision"]),
        ("credits", "Crédits", ["Vue d'ensemble", "Immobilier", "Conso banque", "Organismes et cartes", "En plusieurs fois"]),
        ("comprendre", "Comprendre", ["Bilan", "Comparer", "Graphiques", "Tendances", "Analyse", "Explorateur"]),
        ("maison", "Maison et impôts", ["Eau", "Électricité", "Impôts"]),
        ("bas", "", ["Réglages", "Aide"])]


def test_les_icones_et_les_couleurs_du_menu_existent():
    """Un nom d'icône inconnu s'affiche comme un « i » ; une couleur absente, comme du texte noir."""
    static = Path(navigation.__file__).parents[1] / "static"
    icones = set(re.findall(r'^  "?([a-z-]+)"?: \'', (static / "js" / "icones.js").read_text(encoding="utf-8"), re.M))
    css = (static / "css" / "app.css").read_text(encoding="utf-8")
    for g in MENU:
        assert {p["icone"] for p in g["pages"]} | ({g["icone"]} if g["groupe"] else set()) <= icones, g["id"]
        assert not g["groupe"] or css.count(f"--th-{g['id']}: #") == 3, g["id"]      # clair, sombre du système, sombre choisi


def test_une_page_renommee_garde_son_adresse_et_son_ancien_nom():
    pages = {p["id"]: p for g in MENU for p in g["pages"]}
    assert [(pages[i]["titre"], pages[i]["avant"]) for i in ("surveillance", "fiscalite", "credits")] == [
        ("À vérifier", "Surveillance"), ("Impôts", "Fiscalité"), ("Vue d'ensemble", "Synthèse")]
    assert pages["credits"]["complet"] == "Vue d'ensemble des crédits"       # sans son thème à côté, le titre ne dit rien
    assert pages["journal"]["complet"] == "Journal" and pages["journal"]["avant"] == ""


def test_chaque_page_a_un_identifiant_unique_et_un_lot():
    pages = [p for g in MENU for p in g["pages"]]
    assert len({p["id"] for p in pages}) == len(pages)
    assert {p["lot"] for p in pages} == {1, 2, 3, 4, 5, 6, 7}
    assert {p["id"] for p in pages if p["lot"] == 1} == {"journal", "classer", "importer", "rappels", "comparer", "patrimoine",
                                                            "reglages", "aide"}


def test_page_servie(client):
    r = client.get("/")
    assert r.status_code == 200 and "Pécule" in r.text
    assert client.get("/static/css/app.css").status_code == 200


def test_api_refuse_identite_inconnue(client, deux_personnes):
    entete = {"Tailscale-User-Login": "inconnu@x"}
    r = client.get("/api/moi", headers=entete)
    assert r.status_code == 403
    page = client.get("/", headers=entete)
    assert page.status_code == 403 and "inconnu@x" in page.text and "Tailscale" in page.text


def test_explication_echappe_l_identite(client, deux_personnes):
    page = client.get("/", headers={"Tailscale-User-Login": "<b>x</b>@y"})
    assert "<b>x</b>" not in page.text and "&lt;b&gt;" in page.text


def test_api_moi(client, deux_personnes):
    moi = client.get("/api/moi").json()
    assert moi["nom"] == "Personne A" and moi["id"] == deux_personnes["a"] and moi["installation"] is False
    autre = client.get("/api/moi", headers={"Tailscale-User-Login": "B@exemple.fr"}).json()
    assert autre["nom"] == "Personne B"


def test_api_moi_en_installation(client):
    assert client.get("/api/moi").json()["installation"] is True


def test_api_navigation(client, deux_personnes):
    attendu = [{**g, "pages": [{**p, "pret": p["lot"] <= 6} for p in g["pages"]]} for g in MENU]
    assert client.get("/api/navigation").json() == attendu


def test_menu_complet(client, deux_personnes):
    """Toutes les pages du menu sont prêtes, sauf les fiches de paie, marquées « bientôt »."""
    pages = {p["id"]: p for g in client.get("/api/navigation").json() for p in g["pages"]}
    assert [i for i, p in pages.items() if not p["pret"]] == ["fiches-de-paie"]
    assert {"eau", "electricite", "fiscalite"} <= set(pages)


def test_installation_cree_les_personnes(chemin, client):
    distant = TestClient(create_app(chemin), base_url="http://127.0.0.1:8771", client=("100.64.0.9", 4000))
    r = distant.post("/api/personnes", json={"nom": "Personne A", "logins": [], "ce_pc": True}, headers=ECRIRE)
    assert r.status_code == 403
    r = client.post("/api/personnes", json={"nom": "Personne A", "logins": ["a@exemple.fr"], "ce_pc": True},
                    headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/moi").json()["nom"] == "Personne A"


def test_installation_ne_donne_pas_acces_au_reste(client):
    assert client.get("/api/personnes").status_code == 403
    assert client.get("/api/actions").status_code == 403


def test_modification_sans_entete_x_pecule_refusee(client, deux_personnes):
    r = client.post("/api/personnes", json={"nom": "Personne C", "logins": [], "ce_pc": False})
    assert r.status_code == 403


def test_hote_refuse(client, deux_personnes, base):
    assert client.get("/api/moi", headers={"Host": "exemple.com:8771"}).status_code == 400
    assert client.get("/api/moi", headers={"Host": "localhost:8771"}).status_code == 200
    tailscale = {"Host": "pc.exemple.ts.net", "Tailscale-User-Login": "b@exemple.fr"}
    assert client.get("/api/moi", headers=tailscale).status_code == 400
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', 'PC.exemple.ts.net')")
    assert client.get("/api/moi", headers=tailscale).json()["nom"] == "Personne B"


def test_par_le_relais_tailscale_sans_identite_refuse(client, deux_personnes, base):
    """Derrière « tailscale serve », la requête vient aussi de 127.0.0.1 : c'est le nom d'hôte qui la trahit."""
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', 'pc.exemple.ts.net')")
    assert client.get("/api/moi", headers={"Host": "pc.exemple.ts.net"}).status_code == 403


def test_personnes_et_actions(client, deux_personnes):
    r = client.post("/api/personnes", json={"id": deux_personnes["b"], "nom": "Personne B", "logins": ["b@exemple.fr",
                    "b2@exemple.fr"], "ce_pc": False}, headers=ECRIRE)
    assert r.status_code == 200
    assert [p["logins"] for p in client.get("/api/personnes").json()] == [["a@exemple.fr"],
                                                                         ["b2@exemple.fr", "b@exemple.fr"]]
    assert client.get("/api/actions").json()[0]["personne"] == "Personne A"
    r = client.post("/api/personnes", json={"nom": "personne a", "logins": [], "ce_pc": False}, headers=ECRIRE)
    assert r.status_code == 400 and "existe déjà" in r.json()["detail"]
    assert client.delete(f"/api/personnes/{deux_personnes['a']}", headers=ECRIRE).status_code == 400
    assert client.delete(f"/api/personnes/{deux_personnes['b']}", headers=ECRIRE).status_code == 200


def test_preferences_par_personne(client, deux_personnes):
    assert client.post("/api/preferences", json={"cle": "theme", "valeur": "sombre"}, headers=ECRIRE).status_code == 200
    assert client.get("/api/moi").json()["preferences"]["theme"] == "sombre"
    b = {"Tailscale-User-Login": "b@exemple.fr"}
    assert "theme" not in client.get("/api/moi", headers=b).json()["preferences"]
    r = client.post("/api/preferences", json={"cle": "inconnue", "valeur": "x"}, headers=ECRIRE)
    assert r.status_code == 400


def test_cache_des_reponses(client, deux_personnes):
    """Après une mise à jour, le navigateur revalide l'interface (pas de vieux scripts) ; l'API n'est jamais gardée."""
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/static/js/app.js").headers["cache-control"] == "no-cache"
    assert client.get("/static/css/app.css").headers["cache-control"] == "no-cache"
    assert client.get("/api/moi").headers["cache-control"] == "no-store"
    assert client.get("/api/personnes").headers["cache-control"] == "no-store"


def test_palette_et_accent_en_preference(client, deux_personnes):
    for cle, valeur in (("palette", "ocean"), ("accent", "rose")):
        assert client.post("/api/preferences", json={"cle": cle, "valeur": valeur}, headers=ECRIRE).status_code == 200
    prefs = client.get("/api/moi").json()["preferences"]
    assert (prefs["palette"], prefs["accent"]) == ("ocean", "rose")
    r = client.post("/api/preferences", json={"cle": "palette", "valeur": "fluo"}, headers=ECRIRE)
    assert r.status_code == 400


def test_palette_par_personne(client, deux_personnes):
    client.post("/api/preferences", json={"cle": "palette", "valeur": "foret"}, headers=ECRIRE)
    b = {"Tailscale-User-Login": "b@exemple.fr"}
    assert "palette" not in client.get("/api/moi", headers=b).json()["preferences"]


def test_vue_par_personne(client, deux_personnes):
    import json

    from pecule import tuiles
    vue = {"version": 2, "tuiles": [{"id": "a1b2c3d4", "type": "rythme", "w": 6, "h": 2, "titre": "Mon rythme"},
                                    {"id": "a1b2c3d5", "type": "reste-a-vivre", "w": 12, "h": 0}]}
    r = client.post("/api/preferences", json={"cle": "tableau_de_bord", "valeur": json.dumps(vue)}, headers=ECRIRE)
    assert r.status_code == 200
    cartes = client.get("/api/tableau-de-bord/cartes").json()
    assert [(t["id"], t["type"], t["w"], t["h"], t["titre"]) for t in cartes["vue"]["tuiles"]] == [
        ("a1b2c3d4", "rythme", 6, 2, "Mon rythme"), ("a1b2c3d5", "reste-a-vivre", 12, 0, "")]
    assert cartes["origine"] == tuiles.origine() and cartes["types"] == tuiles.catalogue()
    b = {"Tailscale-User-Login": "b@exemple.fr"}
    assert client.get("/api/tableau-de-bord/cartes", headers=b).json()["vue"] == tuiles.origine()


def test_vue_ancienne_forme_acceptee(client, deux_personnes):
    r = client.post("/api/preferences", json={"cle": "tableau_de_bord", "valeur": '["rythme","rythme"]'}, headers=ECRIRE)
    assert r.status_code == 200
    vue = client.get("/api/tableau-de-bord/cartes").json()["vue"]
    assert [t["type"] for t in vue["tuiles"]] == ["rythme", "rythme"]


def test_vue_refusee_400(client, deux_personnes):
    for valeur in ('["inconnue"]', "pas du json", '"rythme"',
                   '{"version":2,"tuiles":[{"type":"rythme","w":5,"h":0}]}'):
        r = client.post("/api/preferences", json={"cle": "tableau_de_bord", "valeur": valeur}, headers=ECRIRE)
        assert r.status_code == 400, valeur
    r = client.post("/api/preferences", json={"cle": "tableau_de_bord",
                                              "valeur": '{"version":2,"tuiles":[{"type":"rythme","w":5,"h":0}]}'},
                    headers=ECRIRE)
    assert "Largeur refusée : 5" in r.text


def test_vue_effacee(client, deux_personnes):
    client.post("/api/preferences", json={"cle": "tableau_de_bord", "valeur": '["rythme"]'}, headers=ECRIRE)
    assert client.post("/api/preferences", json={"cle": "tableau_de_bord", "valeur": None}, headers=ECRIRE).status_code == 200
    from pecule import tuiles
    assert client.get("/api/tableau-de-bord/cartes").json()["vue"] == tuiles.origine()


def test_styles_dans_moi(client, deux_personnes):
    from pecule import apparence
    assert client.get("/api/moi").json()["styles"] == apparence.catalogue()


def test_apparence_enregistree(client, deux_personnes):
    import json
    valeur = {"clair": "sable", "sombre": "perso",
              "perso_sombre": {"page": "#101418", "surface": "#1A1F26", "ink": "#EEF0F2", "accent": "#5B9BF0"}}
    r = client.post("/api/preferences", json={"cle": "apparence", "valeur": json.dumps(valeur)}, headers=ECRIRE)
    assert r.status_code == 200, r.text
    lue = json.loads(client.get("/api/moi").json()["preferences"]["apparence"])
    assert lue["clair"] == "sable" and lue["perso_sombre"]["surface"] == "#1a1f26"
    assert client.post("/api/preferences", json={"cle": "apparence", "valeur": None}, headers=ECRIRE).status_code == 200
    assert "apparence" not in client.get("/api/moi").json()["preferences"]


def test_apparence_illisible_refusee(client, deux_personnes):
    import json
    valeur = {"clair": "perso", "perso_clair": {"page": "#ffffff", "surface": "#ffffff", "ink": "#dddddd",
                                                "accent": "#b8860b"}}
    r = client.post("/api/preferences", json={"cle": "apparence", "valeur": json.dumps(valeur)}, headers=ECRIRE)
    assert r.status_code == 400 and "Le texte est trop pâle sur les cartes" in r.text
    r = client.post("/api/preferences", json={"cle": "apparence", "valeur": "pas du json"}, headers=ECRIRE)
    assert r.status_code == 400


def test_verifier(client, deux_personnes):
    base = {"page": "#f4f3ef", "surface": "#fdfcfa", "ink": "#1d1b16", "accent": "#b8860b"}
    r = client.post("/api/apparence/verifier", json={"base": base, "mode": "clair"}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["problemes"] == []
    assert r.json()["jetons"]["--surface"] == "#fdfcfa"
    pale = {**base, "ink": "#eeeeee"}
    r = client.post("/api/apparence/verifier", json={"base": pale, "mode": "clair"}, headers=ECRIRE)
    assert r.json()["problemes"][0].startswith("Le texte est trop pâle sur les cartes")
    r = client.post("/api/apparence/verifier", json={"base": {**base, "ink": "rouge"}, "mode": "clair"}, headers=ECRIRE)
    assert r.status_code == 400


def test_vue_d_une_section(client, deux_personnes):
    """Les sections ont leurs tuiles comme le Tableau de bord : par personne, vérifiées, effaçables."""
    import json

    from pecule import tuiles
    assert client.get("/api/vues/graphiques").json() == {"types": tuiles.catalogue(), "vue": tuiles.origine("graphiques"),
                                                         "origine": tuiles.origine("graphiques")}
    vue = {"version": 2, "tuiles": [{"id": "a1b2c3d4", "type": "fixe-variable", "w": 12, "h": 3, "titre": "Mon socle"}]}
    r = client.post("/api/preferences", json={"cle": "vue_graphiques", "valeur": json.dumps(vue)}, headers=ECRIRE)
    assert r.status_code == 200
    lue = client.get("/api/vues/graphiques").json()["vue"]
    assert [(t["type"], t["w"], t["h"], t["titre"]) for t in lue["tuiles"]] == [("fixe-variable", 12, 3, "Mon socle")]
    b = {"Tailscale-User-Login": "b@exemple.fr"}
    assert client.get("/api/vues/graphiques", headers=b).json()["vue"] == tuiles.origine("graphiques")
    r = client.post("/api/preferences", json={"cle": "vue_graphiques", "valeur": '{"version":2,"tuiles":[{"type":"rythme","w":5,"h":0}]}'},
                    headers=ECRIRE)
    assert r.status_code == 400 and "Largeur refusée : 5" in r.text
    client.post("/api/preferences", json={"cle": "vue_graphiques", "valeur": None}, headers=ECRIRE)
    assert client.get("/api/vues/graphiques").json()["vue"] == tuiles.origine("graphiques")
    assert client.get("/api/vues/nulle-part").status_code == 400
    assert client.post("/api/preferences", json={"cle": "vue_nulle-part", "valeur": "[]"}, headers=ECRIRE).status_code == 400
