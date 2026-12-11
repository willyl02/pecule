"""API de lecture des PDF (spec lot 8 § 6.1) : lire sans rien écrire, signaler ce qui existe déjà, noter « lue dans un
PDF » à l'enregistrement. PDF inventés."""
from pecule import compteurs, fiscalite, impot
from tests.pdf import fabrique as F

ECRIRE = {"X-Pecule": "1"}


def _lire(client, *fichiers, headers=ECRIRE):
    envois = [("fichiers", (nom, contenu, "application/pdf")) for nom, contenu in fichiers]
    r = client.post("/api/documents/lire", files=envois, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["documents"]


def _compter(base):
    return tuple(base.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                 for t in ("factures", "impot_revenu", "taxe_fonciere", "dechets", "actions"))


def test_lire_plusieurs_documents(client, deux_personnes):
    eau, avis = _lire(client, ("eau.pdf", F.pdf(F.FACTURE_EAU)), ("avis.pdf", F.pdf(F.AVIS_IMPOT)))
    assert (eau["fichier"], eau["statut"], eau["type"]) == ("eau.pdf", "pret", "eau")
    assert eau["titre"] == "Facture d'eau du 9 décembre 2025"
    [s] = eau["saisies"]
    assert (s["page"], s["champs"]["index_fin"], s["champs"]["total_facture"], s["existant"]) == ("eau", 960, 39500, None)
    assert (avis["statut"], avis["type"], avis["titre"]) == ("pret", "impot", "Avis d'impôt 2026 sur les revenus 2025")
    assert avis["saisies"][0]["champs"]["revenu_fiscal"] == 7443100 and avis["controles"] == []


def test_lire_n_ecrit_rien(client, deux_personnes, base):
    avant = _compter(base)
    _lire(client, ("eau.pdf", F.pdf(F.FACTURE_EAU)), ("tf.pdf", F.pdf(F.AVIS_TAXE_FONCIERE)),
          ("dechets.pdf", F.pdf(F.ECHEANCIER_DECHETS)))
    assert _compter(base) == avant


def test_facture_deja_enregistree(client, deux_personnes, base):
    id = compteurs.enregistrer_facture(base, None, "eau", id=None, date_facture="2025-12-09", fin="2025-11-22",
                                       index_fin=960, index_depart=900, montants={"eau": 15000})
    [doc] = _lire(client, ("eau.pdf", F.pdf(F.FACTURE_EAU)))
    assert doc["saisies"][0]["existant"] == id and "Déjà enregistré" in doc["message"]


def test_avis_deja_enregistre(client, deux_personnes, base):
    impot.enregistrer_avis(base, None, annee=2025, revenu_imposable=100)
    fiscalite.enregistrer_dechets(base, None, annee=2025, tarif=None, abonnement=20000, regularisation=None,
                                  levees=None)
    avis, dechets = _lire(client, ("avis.pdf", F.pdf(F.AVIS_IMPOT)), ("d.pdf", F.pdf(F.ECHEANCIER_DECHETS)))
    assert avis["saisies"][0]["existant"] == 2025
    assert [s["existant"] for s in dechets["saisies"]] == [None, 2025]


def test_trop_gros_signale(client, deux_personnes):
    gros, eau = _lire(client, ("gros.pdf", b"%PDF-1.4" + b"0" * (10 * 1024 * 1024)), ("eau.pdf", F.pdf(F.FACTURE_EAU)))
    assert (gros["statut"], gros["message"], gros["saisies"]) == ("trop_gros", "« gros.pdf » dépasse 10 Mo.", [])
    assert eau["statut"] == "pret"


def test_inconnu_et_sans_texte(client, deux_personnes):
    inconnu, image, protege, abime, avoir = _lire(
        client, ("lettre.pdf", F.pdf(F.LETTRE_QUELCONQUE)), ("scan.pdf", F.pdf([], image_seule=True)),
        ("p.pdf", F.pdf(["Un document secret exemple, assez long pour compter."], chiffre="secret")),
        ("x.pdf", b"pas un pdf"), ("avoir.pdf", F.pdf(F.AVOIR_ELECTRICITE)))
    assert (inconnu["statut"], inconnu["message"]) == ("inconnu", "Ce document n'est pas reconnu : saisis-le à la main.")
    assert image["statut"] == "sans_texte" and "pas de texte" in image["message"]
    assert protege["statut"] == "protege" and "protégé" in protege["message"]
    assert abime["statut"] == "illisible"
    assert (avoir["statut"], avoir["type"], avoir["saisies"]) == ("rien", "electricite", [])
    assert "rien à enregistrer" in avoir["message"]


def test_enregistrer_depuis_pdf_note_l_action(client, deux_personnes, base):
    def derniere():
        return base.execute("SELECT detail FROM actions ORDER BY id DESC LIMIT 1").fetchone()[0]

    facture = {"date_facture": "2025-12-09", "fin": "2025-11-22", "index_fin": 960, "montants": {"eau": 15000}}
    assert client.post("/api/maison/eau/factures", json={**facture, "depuis_pdf": True}, headers=ECRIRE).status_code == 200
    assert derniere() == "du 09/12/2025 (lue dans un PDF)"
    assert client.put("/api/fiscalite/taxe-fonciere/2026", json={"base": 312000, "depuis_pdf": True},
                      headers=ECRIRE).status_code == 200
    assert derniere() == "2026 (lue dans un PDF)"
    assert client.put("/api/fiscalite/dechets/2025", json={"levees": 33, "depuis_pdf": True},
                      headers=ECRIRE).status_code == 200
    assert derniere() == "2025 (lue dans un PDF)"
    assert client.put("/api/fiscalite/impot/2025", json={"revenu_imposable": 100, "depuis_pdf": True},
                      headers=ECRIRE).status_code == 200
    assert derniere() == "2025 (lue dans un PDF)"
    assert client.put("/api/fiscalite/impot/2024", json={"revenu_imposable": 100}, headers=ECRIRE).status_code == 200
    assert derniere() == "2024"


def test_lire_depuis_le_telephone(client, deux_personnes, base):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', 'pc.exemple.ts.net')")
    telephone = {**ECRIRE, "Host": "pc.exemple.ts.net", "Tailscale-User-Login": "b@exemple.fr"}
    [doc] = _lire(client, ("eau.pdf", F.pdf(F.FACTURE_EAU)), headers=telephone)
    assert doc["statut"] == "pret"


def test_un_lecteur_qui_echoue_n_empeche_pas_les_autres(client, deux_personnes, monkeypatch):
    """Une mise en page inattendue fait échouer un lecteur : ce document est « illisible », les autres sont lus."""
    from pecule import pdf
    from pecule.pdf.texte import Lecteur

    def casse(texte):
        raise IndexError("mise en page inattendue")

    fragile = Lecteur(type="impot", reconnait=pdf.IMPOT.reconnait, titre=pdf.IMPOT.titre, lire=casse)
    monkeypatch.setattr(pdf, "LECTEURS", tuple(fragile if l.type == "impot" else l for l in pdf.LECTEURS))
    avis, eau = _lire(client, ("avis.pdf", F.pdf(F.AVIS_IMPOT)), ("eau.pdf", F.pdf(F.FACTURE_EAU)))
    assert (avis["statut"], avis["saisies"]) == ("illisible", [])
    assert "saisis-le à la main" in avis["message"]
    assert eau["statut"] == "pret"
