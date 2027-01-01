"""Réglages → Comptes montre les mêmes livrets que la page Épargne : créer, modifier ou supprimer d'un côté vaut des deux."""
from outils import attendre


def test_les_livrets_sont_les_memes_des_deux_cotes(ouvrir):
    page, erreurs, capturer = ouvrir("epargne", "#ep-ajouter")
    aller = lambda route: page.goto(page.url.split("#")[0] + "#/" + route)
    n = page.locator("#ep-table tbody tr").count()

    def ajouter(formulaire, nom):
        page.fill(f"{formulaire} [name=nom]", nom)
        page.fill(f"{formulaire} [name=titulaire]", "Personne B")
        page.select_option(f"{formulaire} [name=couple]", index=page.locator(f"{formulaire} [name=couple] option").count() - 1)
        page.click(f"{formulaire} [type=submit]")

    # créé dans Épargne : il est dans les réglages
    ajouter("#ep-ajouter", "Livret Un")
    page.locator("#ep-table .ep-lien", has_text="Livret Un").wait_for()
    aller("reglages?section=comptes")
    fiches = page.locator("[data-livret]")
    attendre(lambda: fiches.count() == n + 1)
    un = page.locator("[data-livret]", has=page.locator(".ref-titre b", has_text="Livret Un"))

    # modifié dans les réglages, un second créé là : Épargne et le menu suivent
    un.locator("[name=nom]").fill("Livret Vacances")
    un.locator("[type=submit]").click()
    page.locator("[data-livret] .ref-titre b", has_text="Livret Vacances").wait_for()
    page.locator("#rail .nav-sous", has_text="Livret Vacances").wait_for(state="attached")   # replié
    ajouter("#st-livret-ajouter", "Livret Deux")
    page.locator("[data-livret] .ref-titre b", has_text="Livret Deux").wait_for()
    capturer("reglages_comptes_livrets")
    aller("epargne")
    page.locator("#ep-table .ep-lien", has_text="Livret Vacances").wait_for()
    page.locator("#ep-table .ep-lien", has_text="Livret Deux").wait_for()

    # supprimé dans les réglages : parti d'Épargne
    aller("reglages?section=comptes")
    page.once("dialog", lambda d: d.accept())
    page.locator("[data-livret]", has=page.locator(".ref-titre b", has_text="Livret Deux")).locator("[data-supprimer-livret]").click()
    attendre(lambda: fiches.count() == n + 1)
    aller("epargne")
    page.locator("#ep-table .ep-lien", has_text="Livret Vacances").wait_for()
    assert page.locator("#ep-table .ep-lien", has_text="Livret Deux").count() == 0
    assert erreurs == []


def test_un_compte_epargne_vide_renvoie_aux_livrets(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=comptes", "#st-livrets")
    vide = page.locator("form.ref-ligne", has=page.locator("[name=nature] option[value=epargne]"))
    assert vide.count() == page.locator(".ref-epargne-vide").count() == 1        # le « Livret A » de la démo
    page.once("dialog", lambda d: d.accept())
    vide.locator("[data-supprimer]").click()
    attendre(lambda: vide.count() == 0)
    page.click("[data-ajouter]")
    attendre(lambda: page.locator("form.ref-ligne[data-cle='']").count() == 1)
    assert page.locator("form.ref-ligne[data-cle=''] [name=nature] option[value=epargne]").count() == 0
    assert erreurs == []
