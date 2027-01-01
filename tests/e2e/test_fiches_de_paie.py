"""Déposer ses fiches de paie, lire la page, et rendre une fiche à la bonne personne."""
import io
import zipfile

import pytest

from fausse_paie import pdf, texte
from pecule import paie
from pecule import pdf as pdf_lu


@pytest.fixture(autouse=True)
def sans_pdf(monkeypatch):
    monkeypatch.setattr(paie, "extraire", texte)
    monkeypatch.setattr(pdf_lu, "extraire", texte)


def _fichier(nom, contenu, genre="application/pdf"):
    return {"name": nom, "mimeType": genre, "buffer": contenu}


def _archive(prenom):
    octets = io.BytesIO()
    with zipfile.ZipFile(octets, "w") as z:
        for an in (2025, 2026):
            for m in range(1, 13):
                brut = [("PRIME D'EQUIPE", 9000), ("HEURES SUP 125%", 4000 * (m % 3))]
                divers = [("PRIME DE PANIER", 7000), ("IND. TRANSPORT", 2100)]
                if m == 5:
                    divers.append(("INTERESSEMENT NET", 260000 + (an - 2025) * 15000))
                if m == 6:
                    brut.append(("PRIME DE VACANCES", 60000))
                if m == 11:
                    brut.append(("PRIME DE FIN D'ANNEE", 190000))
                total = 200000 + (an - 2025) * 6000 + sum(x for _, x in brut)
                z.writestr(f"{an}-{m:02}.pdf", pdf(mois=f"{an}-{m:02}", prenom=prenom, base=200000 + (an - 2025) * 6000, brut=brut, divers=divers,
                                                   cotisations=total * 22 // 100, impot=total * 6 // 100))
        z.writestr("facture.pdf", b"%PDFFacture exemple")
    return octets.getvalue()


def test_deposer_et_lire_ses_fiches(ouvrir):
    page, erreurs, capturer = ouvrir("fiches-de-paie", "#fp-depot")
    noms = page.locator("#fp-personnes button").all_inner_texts()
    page.set_input_files("#fp-depot input", _fichier("coffre.zip", _archive(noms[0]), "application/zip"))
    page.wait_for_selector("#fp-tuiles")
    bilan = page.inner_text(".fp-bilan")
    assert f"24 fiches lues pour {noms[0]}, de janvier 2025 à décembre 2026" in bilan and "1 fichier non lu" in bilan
    assert page.locator("#fp-graphe canvas").count() == 1
    assert page.inner_text("#fp-primes tbody tr >> nth=0").startswith("INTERESSEMENT NET\tmai")
    assert "+3 %" in page.inner_text("#fp-hausse")
    capturer("paie")
    page.click("#fp-mois .fp-deplier:has-text('novembre')")
    ouvert = page.inner_text(".fp-detail:not([hidden])")
    assert "Face à la fiche d'avant" in ouvert and "PRIME DE FIN D'ANNEE +1" in ouvert.replace("\u202f", "").replace("\xa0", " ")
    capturer("paie-mois")
    page.set_viewport_size({"width": 390, "height": 844})                # au téléphone, le détail et ses montants tiennent en largeur
    assert page.evaluate("(() => { const d = document.querySelector('#fp-mois').parentElement; return d.scrollWidth - d.clientWidth; })()") <= 0
    page.set_viewport_size({"width": 1280, "height": 900})
    page.click("#fp-annee [data-annee='2025']")
    page.wait_for_selector("#fp-annee [data-annee='2025'][aria-pressed=true]")
    assert "face à" not in page.inner_text("#fp-tuiles")                # rien avant 2025
    page.click("#fp-mois .fp-deplier >> nth=0")
    page.click("[data-supprimer]:visible")
    page.wait_for_selector(".toast >> text=Fiche supprimée")
    page.wait_for_function("document.querySelectorAll('#fp-mois .fp-mois').length === 11")
    assert erreurs == []


def _glisser(page, nom, contenu, genre):
    page.evaluate("""([nom, contenu, genre]) => {
      const d = new DataTransfer(); d.items.add(new File([new Uint8Array(contenu)], nom, { type: genre }));
      document.querySelector(".tb-imports").dispatchEvent(new DragEvent("drop", { dataTransfer: d, bubbles: true, cancelable: true }));
    }""", [nom, list(contenu), genre])


def test_depuis_le_tableau_de_bord(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".tb-imports [data-import='paie']")
    page.wait_for_load_state("networkidle")
    noms = [p["nom"] for p in page.evaluate("fetch('/api/personnes').then((r) => r.json())")]
    with page.expect_file_chooser() as choix:
        page.click(".tb-imports [data-import='paie']")
    choix.value.set_files(_fichier("coffre.zip", _archive(noms[1]), "application/zip"))
    page.wait_for_selector(".fp-bilan")
    assert f"24 fiches lues pour {noms[1]}" in page.inner_text(".fp-bilan")
    assert page.inner_text("#fp-personnes [aria-pressed=true]") == noms[1]
    for nom, contenu, genre in (("coffre.zip", _archive(noms[0]), "application/zip"), ("mars.pdf", pdf(mois="2026-03", prenom=noms[0]), "application/pdf")):
        page.goto(f"{page.url.split('#')[0]}#/tableau-de-bord")
        page.wait_for_selector(".tb-imports")
        _glisser(page, nom, contenu, genre)                                # l'archive ou un seul PDF, glissés sur la barre
        page.wait_for_selector(f".fp-bilan >> text=pour {noms[0]}")
    assert not erreurs


def test_une_fiche_sans_prenom_demande_a_qui_elle_est(ouvrir):
    page, erreurs, _ = ouvrir("fiches-de-paie", "#fp-depot")
    noms = page.locator("#fp-personnes button").all_inner_texts()
    page.set_input_files("#fp-depot input", _fichier("a.pdf", pdf(mois="2026-02", prenom="Inconnu")))
    page.wait_for_selector("#fp-qui >> text=À qui est cette fiche ?")
    page.click(f"#fp-qui button:has-text('{noms[1]}')")
    page.wait_for_selector("#fp-tuiles")
    assert page.inner_text("#fp-personnes [aria-pressed=true]") == noms[1]
    assert "1 fiche lue" in page.inner_text(".fp-bilan")
    page.click("#fp-personnes button >> nth=0")
    page.wait_for_selector(".head-sub >> text=Aucune fiche")
    assert erreurs == []
