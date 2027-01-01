"""Importer le relevé d'une autre banque : choisir ou créer le compte, vérifier trois lignes, retourner les signes."""
from outils import attendre

CSV = ("Date;Libellé;Montant;Solde\n14/12/2026;MARCHE EXEMPLE;42,10;57,90\n15/12/2026;LIBRAIRIE EXEMPLE;8,00;49,90\n"
       "16/12/2026;VIR PERSONNE B;-100,00;149,90\n").encode()


def test_un_releve_d_une_autre_banque(ouvrir):
    page, erreurs, _ = ouvrir("importer", "#im-journal")
    page.set_input_files("#im-depot input", {"name": "export.csv", "mimeType": "text/csv", "buffer": CSV})
    page.wait_for_selector(".im-fichier.question")
    bouton = page.locator("#im-apercu [data-importer]")
    assert bouton.is_disabled() and "Choisis d'abord le compte" in bouton.inner_text()
    assert "MARCHE EXEMPLE" in page.inner_text(".im-exemples") and "49,90" in page.inner_text(".im-fichier")
    page.select_option("[data-ou]", "nouveau")
    page.fill(".im-nouveau [name=nom]", "Compte B")
    page.click(".im-nouveau button")
    page.wait_for_selector(".im-fichier:not(.question)")
    assert page.input_value("[data-ou]") == "nouveau:Compte B" and "Importer 3 lignes" in bouton.inner_text()
    page.click("[data-inverser]")                                         # deux achats lus comme des entrées
    attendre(lambda: "Montants retournés" in page.inner_text(".im-fichier"))
    assert "-42,10" in page.inner_text(".im-exemples").replace("\u2212", "-") and page.input_value("[data-ou]") == "nouveau:Compte B"
    bouton.click()
    page.wait_for_selector(".im-rapport")
    attendre(lambda: "Compte B" in page.inner_text("#im-journal"))
    suite = CSV.replace(b"12/2026", b"01/2027")                           # la fois d'après, rien à redire
    page.set_input_files("#im-depot input", {"name": "export (1).csv", "mimeType": "text/csv", "buffer": suite})
    page.wait_for_selector("#im-apercu .im-fichier")
    assert page.locator(".im-fichier.question").count() == 0
    assert page.eval_on_selector("[data-ou]", "s => s.selectedOptions[0].textContent") == "Compte B"
    assert "Montants retournés" in page.inner_text(".im-fichier")
    assert erreurs == []
