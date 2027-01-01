"""Les fiches de paie : la lecture, le rangement, et ce que la page en dit."""
import io
import zipfile

import pytest

from fausse_paie import fiche, pdf, texte, rubriques
from pecule import paie, personnes
from pecule.pdf import paie as lecture


@pytest.fixture(autouse=True)
def sans_pdf(monkeypatch):
    monkeypatch.setattr(paie, "extraire", texte)


@pytest.fixture
def deux(conn):
    return [personnes.enregistrer(conn, id=None, nom=f"Personne {x}", logins=[], ce_pc=x == "A") for x in "AB"]


def _archive(*pdfs, nom="fiches/{}.pdf"):
    octets = io.BytesIO()
    with zipfile.ZipFile(octets, "w") as z:
        for i, p in enumerate(pdfs):
            z.writestr(nom.format(i), p)
        z.writestr("lisez-moi.txt", "rien")
    return octets.getvalue()


# ----------------------------------------------------------------------- lecture
@pytest.mark.parametrize("nouveau", [True, False])
@pytest.mark.parametrize("deux_pages", [True, False])
def test_lire_une_fiche(nouveau, deux_pages):
    f = lecture.lire(fiche("2026-03", brut=[("PRIME  D'EQUIPE 125%", 5000), ("RAP PRIME  D'EQUIPE 125%", -200), ("ABSENCE  CONGE", -3000)],
                           divers=[("PRIME DE PANIER", 4000), ("REMBOURSEMENT  PRET", -5000)], saisie=1500, nouveau=nouveau, deux_pages=deux_pages))
    assert (f["debut"], f["fin"], f["verse_le"]) == ("2026-03-01", "2026-03-31", "2026-03-28")
    assert (f["brut"], f["cotisations"], f["net_avant_impot"], f["impot"], f["net_paye"]) == (201800, 40000, 160800, 5000, 154300)
    assert (f["base"], f["taux_horaire"], f["net_imposable"], f["cout_total"]) == (200000, 1300, 162800, 403600)
    assert f["net_social"] == (159800 if nouveau else None)
    assert [(l["partie"], l["libelle"], l["montant"]) for l in f["lignes"]] == [
        ("brut", "SALAIRE DE BASE", 200000), ("brut", "PRIME D'EQUIPE 125%", 5000), ("brut", "RAP PRIME D'EQUIPE 125%", -200),
        ("brut", "ABSENCE CONGE", -3000), ("divers", "PRIME DE PANIER", 4000), ("divers", "REMBOURSEMENT PRET", -5000),
        ("saisie", "SAISIE SUR SALAIRE", -1500)]                          # ni les compteurs, ni la part de l'employeur
    assert lecture.controler(f) == 0


def test_une_fiche_qui_ne_tombe_pas_juste_le_dit():
    f = lecture.lire(fiche(brut=[("PRIME", 5000)]))
    assert lecture.controler({**f, "lignes": f["lignes"][:1]}) == -5000
    assert lecture.controler({**f, "net_avant_impot": f["net_avant_impot"] + 300}) == -300
    assert lecture.controler({**f, "lignes": []}) == 0                     # pas de détail : rien à vérifier


def test_le_modele_d_un_autre_employeur():
    f = lecture.lire("Bulletin de salaire\nPériode du 01/04/2026 au 30/04/2026\nSalaire de base 151,67  13,20   2 002,04\nSalaire brut      2 100,00\nTotal des cotisations   450,00\n"
                     "Net à payer avant impôt sur le revenu     1 650,00\nMontant net imposable  1 700,50\nNet payé   1 600,00\n")
    assert (f["brut"], f["cotisations"], f["net_avant_impot"], f["impot"], f["net_paye"], f["net_imposable"], f["base"], f["lignes"]) == (
        210000, 45000, 165000, 5000, 160000, 170050, 200204, [])


@pytest.mark.parametrize("contenu, message", [("Facture\nTotal 12,00", "ne ressemble pas"), ("Net à payer 12,00", "période"),
                                              ("Période du 01/04/2026 au 30/04/2026\nNet à payer", "net versé")])
def test_ce_qui_n_est_pas_lisible(contenu, message):
    with pytest.raises(ValueError, match=message):
        lecture.lire(contenu)


# --------------------------------------------------------------------- rangement
def test_deposer_une_archive_et_des_pdf(conn, deux):
    r = paie.deposer(conn, deux[0], [("coffre.zip", _archive(pdf(mois="2026-01"), pdf(mois="2026-02"), b"%PDFFacture")),
                                     ("b.pdf", pdf(mois="2026-02", prenom="Personne B"))])
    assert (r["lues"], r["remplacees"], r["du"], r["au"], r["personnes"]) == (3, 0, "2026-01", "2026-02", deux)
    assert [e["fichier"] for e in r["erreurs"]] == ["2.pdf"] and "ne ressemble pas" in r["erreurs"][0]["message"]
    encore = paie.deposer(conn, deux[0], [("a.pdf", pdf(mois="2026-02", impot=6000))])
    assert encore["remplacees"] == 1
    vue = paie.vue(conn, deux[0], None)
    assert [(f["mois"], f["impot"]) for f in vue["fiches"]] == [("2026-01", 5000), ("2026-02", 6000)]
    assert [p["fiches"] for p in vue["personnes"]] == [2, 1]
    tout = " ".join(str(tuple(x)) for t in ("fiches_paie", "fiches_paie_lignes") for x in conn.execute(f"SELECT * FROM {t}"))
    assert "Exemple" not in tout and "EXEMPLE" not in tout.replace("MUTUELLE EXEMPLE", "")            # ni nom, ni employeur


def test_a_qui_est_la_fiche(conn, deux):
    inconnue = pdf(mois="2026-01", prenom="Quelqu'un")
    assert paie.deposer(conn, deux[0], [("x.pdf", inconnue)])["sans_nom"] == ["x.pdf"]
    assert paie.deposer(conn, deux[0], [("x.pdf", inconnue)], deux[1])["personnes"] == [deux[1]]
    assert paie.deposer(conn, deux[0], [("a.pdf", pdf())], deux[1])["personnes"] == [deux[0]]          # le prénom écrit l'emporte
    with pytest.raises(ValueError, match="n'existe plus"):
        paie.deposer(conn, deux[0], [("x.pdf", inconnue)], 999)


@pytest.mark.parametrize("contenu, message", [(b"PK\x03\x04abcdef", "ne s'ouvre pas"), (_archive(), "aucun PDF")])
def test_une_archive_inutilisable(conn, deux, contenu, message):
    r = paie.deposer(conn, deux[0], [("a.zip", contenu), ("a.pdf", pdf())])
    assert r["lues"] == 1 and message in r["erreurs"][0]["message"]


def test_une_archive_trop_grosse(conn, deux, monkeypatch):
    monkeypatch.setattr(paie, "TAILLE_PDF", 100)
    assert "trop gros" in paie.deposer(conn, deux[0], [("a.zip", _archive(pdf()))])["erreurs"][0]["message"]


# --------------------------------------------------------------------- analyse
def test_la_page(conn, deux):
    a = deux[0]
    equipe, panier = ("PRIME D'EQUIPE", 5000), ("PRIME DE PANIER", 4000)
    fiches = [pdf(mois=f"{an}-{m:02}", base=200000 + (an - 2025) * 10000, brut=[equipe, *extra], divers=[panier])
              for an in (2025, 2026) for m, extra in ((1, []), (2, [("HEURES SUP 125%", 3000)]), (3, [("RAP PRIME D'EQUIPE", 100)]))]
    fiches += [pdf(mois="2026-04", base=210000, brut=[equipe, ("PRIME DE VACANCES", 70000)], divers=[panier, ("INTERESSEMENT NET", 90000)], cotisations=50000),
               pdf(mois="2025-04", brut=[equipe, ("AVANCE PRIME ANCIENNETE", 9000)], divers=[panier]),
               pdf(mois="2025-05", brut=[equipe, ("REPRISE AVANCEPR. ANCIENNETE", -9000)], divers=[panier])]
    paie.deposer(conn, a, [(f"{i}.pdf", f) for i, f in enumerate(fiches)])
    v = paie.vue(conn, a, None)
    assert v["annees"] == [2025, 2026] and v["annee"] == 2026 and len(v["fiches"]) == 4
    f = {x["id"]: (x["montant"], x["avant"]) for x in v["familles"]}
    assert f == {"base": (840000, 800000), "heures": (3000, 3000), "primes": (20100, 20100), "ponctuelles": (70000, 9000),
                 "participation": (90000, 0), "frais": (16000, 16000)}
    assert v["ponctuelles"] == [{"nom": "INTERESSEMENT NET", "mois": ["2026-04"], "montant": 90000},
                                {"nom": "PRIME DE VACANCES", "mois": ["2026-04"], "montant": 70000}]
    avril = v["fiches"][-1]
    assert [(c["nom"], c["ecart"]) for c in avril["changements"]] == [
        ("INTERESSEMENT NET", 90000), ("PRIME DE VACANCES", 70000), ("Cotisations", -10000), ("Primes de tous les mois", -100)]
    assert v["total"]["brut"] == 840000 + 3000 + 20100 + 70000 and v["avant"]["net_paye"] < v["total"]["net_paye"]
    assert [(e["annee"], e["mois"], e["base"], e["ponctuelles"]) for e in v["evolution"]] == [(2025, 5, 200000, 0), (2026, 4, 210000, 160000)]
    assert paie.vue(conn, a, 2025)["avant"] is None and paie.vue(conn, a, 2025)["ponctuelles"] == []     # l'avance et sa reprise s'annulent
    assert paie.vue(conn, deux[1], None)["fiches"] == []


def test_le_virement_se_retrouve_au_journal(conn, foyer, deux):
    def ligne(jour, montant, type_="Revenu"):
        conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES (?, ?, 'VIR EXEMPLE', ?, 'Compte courant')", (jour, type_, montant))
    paie.deposer(conn, deux[0], [(f"{m}.pdf", pdf(mois=f"2026-{m:02}")) for m in (1, 2, 3, 4)])
    net = paie.vue(conn, deux[0], 2026)["fiches"][0]["net_paye"]
    ligne("2026-02-01", 100), ligne("2026-03-30", net), ligne("2026-04-01", net, "Dépense"), ligne("2026-04-28", 100)
    ligne("2026-03-02", 100)
    assert [f["virement"] for f in paie.vue(conn, deux[0], 2026)["fiches"]] == [None, False, "2026-03-30", None]


def test_supprimer(conn, deux):
    paie.deposer(conn, deux[0], [("a.pdf", pdf())])
    paie.supprimer(conn, deux[0], paie.vue(conn, deux[0], None)["fiches"][0]["id"])
    assert paie.vue(conn, deux[0], None)["annees"] == [] and conn.execute("SELECT count(*) FROM fiches_paie_lignes").fetchone()[0] == 0
    with pytest.raises(ValueError, match="n'existe plus"):
        paie.supprimer(conn, deux[0], 1)


# ------------------------------------------------------- l'autre présentation
def test_lire_une_fiche_en_rubriques():
    f = lecture.lire(rubriques())
    assert (f["debut"], f["fin"], f["verse_le"]) == ("2026-05-01", "2026-05-31", "2026-05-31")
    assert (f["brut"], f["cotisations"], f["employeur"], f["net_avant_impot"], f["impot"], f["net_paye"]) == (230000, 50000, 120000, 178000, 2000, 176000)
    assert (f["net_imposable"], f["net_social"], f["cout_total"], f["base"]) == (190000, 190000, 350000, 200000)
    assert [(l["libelle"], l["quantite"], l["montant"], l["partie"]) for l in f["lignes"]] == [
        ("Salaire base mensuel", 15167, 200000, "brut"), ("Prime 2,0%", None, 10000, "brut"), ("Prime dimanche", 1000, 7000, "brut"),
        ("Absence congés payés", 200, -30000, "brut"), ("Indemnité congés payés", 200, 33000, "brut"), ("Acpt. prime annuelle", 10000, 10000, "brut"),
        ("Retenue Chèques vacances", None, -2000, "divers")]
    assert lecture.controler(f) == 0


def test_deux_fiches_dans_un_mois(conn, foyer, deux):
    """Le salaire et un intéressement versé à part : un seul mois à l'écran, deux virements au journal."""
    pdfs = [b"%PDF" + rubriques(a_part=x).encode() for x in (True, False)]
    for _ in range(2):
        r = paie.deposer(conn, deux[0], [("coffre.zip", _archive(*pdfs))])
    assert (r["lues"], r["remplacees"], r["personnes"], r["sans_nom"], r["erreurs"]) == (2, 2, [deux[1]], [], [])
    for montant in (176000, 44500):
        conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES ('2026-06-01', 'Revenu', 'VIR', ?, 'Compte courant')", (montant,))
    v = paie.vue(conn, deux[1], 2026)
    [f] = v["fiches"]
    assert (f["net_paye"], f["impot"], f["brut"], f["ecart"], f["virement"]) == (220500, 2500, 230000, 0, "2026-06-01")
    assert next(x["montant"] for x in v["familles"] if x["id"] == "participation") == 50000
    assert [p["fiches"] for p in v["personnes"]] == [0, 1]
    conn.execute("DELETE FROM operations WHERE montant = 44500")
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-05-01', 'Revenu', 'X', 1), ('2026-06-20', 'Revenu', 'X', 1)")
    assert paie.vue(conn, deux[1], 2026)["fiches"][0]["virement"] is False
    paie.supprimer(conn, None, f["id"])
    assert conn.execute("SELECT count(*) FROM fiches_paie").fetchone()[0] == 0
