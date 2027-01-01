"""Les pages du lot 2 dans un vrai navigateur, sur la base de démonstration : tout s'affiche, les saisies sont
enregistrées puis relues, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px). Les captures
(clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

from outils import attendre as _attendre, dessine as _dessine


def test_tableau_de_bord_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".tb-tuiles .tb-tuile")

    # Les indicateurs de l'année
    tuiles = page.locator(".tb-tuiles .tb-tuile")
    assert tuiles.count() == 9
    # Les douze mois et leur total, d'accord avec la tuile des revenus (deux calculs différents)
    assert page.locator("#tb-mois tbody tr").count() == 12
    total = page.inner_text("#tb-mois tfoot td[data-col=revenus]")
    assert total.strip() and total.strip() == page.inner_text(".tb-tuile[data-indicateur=revenus] .tb-valeur").strip()
    # Les trois graphiques et la projection, dessinés
    for graphique in ("#tb-g-flux", "#tb-g-solde", "#tb-g-socle", "#tb-g-projection"):
        _attendre(lambda: _dessine(page, graphique))
    assert "Point bas" in page.inner_text("#tb-projection")
    # « À venir » : replié d'origine, sa liste n'est écrite qu'à l'ouverture, et le choix se retient
    assert page.locator("#tb-volet-a-venir").count() == 1 and page.locator("#tb-a-venir").count() == 0
    page.click("#tb-volet-a-venir summary")
    _attendre(lambda: page.locator("#tb-a-venir li").count() >= 1)
    # La liste garde sa grille et ses libellés reviennent à la ligne (une autre classe du même nom les en empêchait)
    assert page.evaluate("getComputedStyle(document.querySelector('#tb-a-venir')).display") == "grid"
    assert page.evaluate("getComputedStyle(document.querySelector('#tb-a-venir .tb-lib')).whiteSpace") == "normal"

    # Rapprochement : un relevé décalé de 10 € donne un écart rouge, relu après rechargement
    rapprochement = page.locator("#tb-rapprochement")
    assert "tb-ecart-nul" in rapprochement.locator(".tb-ecart").get_attribute("class")
    releve = page.input_value("#tb-rapprochement [name=solde_releve]")
    page.fill("#tb-rapprochement [name=solde_releve]", "")
    page.type("#tb-rapprochement [name=solde_releve]", "10,00")
    page.click("#tb-rapprochement [type=submit]")
    _attendre(lambda: "tb-ecart-faux" in (rapprochement.locator(".tb-ecart").get_attribute("class") or ""))
    page.reload()
    page.wait_for_selector("#tb-rapprochement [name=solde_releve]")
    page.wait_for_selector("#tb-volet-a-venir[open] #tb-a-venir li")
    assert page.input_value("#tb-rapprochement [name=solde_releve]") == "10,00"
    assert releve != "10,00"
    # « Valider » : le solde théorique devient, en un clic, celui du relevé
    page.click("#tb-rapprochement [data-valider]")
    _attendre(lambda: "tb-ecart-nul" in (rapprochement.locator(".tb-ecart").get_attribute("class") or ""))
    assert page.input_value("#tb-rapprochement [name=solde_releve]") == releve
    assert page.inner_text("#tb-rapprochement [data-valider]").strip() == "Validé"
    assert page.is_disabled("#tb-rapprochement [data-valider]")
    lien = page.get_attribute("#tb-rapprochement a.tb-non-pointees", "href")
    assert re.fullmatch(r"#/journal\?compte=[^&]+&pointee=false&annee=toutes", lien)

    # Les encarts « Comment lire » sont repliés
    assert page.locator("details.tb-lire").count() >= 3
    assert page.locator("details.tb-lire[open]").count() == 0

    capturer("tableau-de-bord")
    assert erreurs == []


def test_prevision_saisie_et_mode(ouvrir):
    page, erreurs, capturer = ouvrir("prevision", "#pv-table")
    messages = []
    page.on("dialog", lambda d: messages.append(d.message))

    def prevision():
        return page.evaluate("async () => (await fetch('/api/prevision?annee=2026')).json()")

    def ligne(donnees, categorie):
        return next(x for x in donnees["lignes"] if x["categorie"] == categorie)

    # Synthèse, graphique et contrôle des mois réels
    assert page.locator(".tb-tuiles .tb-tuile").count() == 5
    _attendre(lambda: _dessine(page, "#pv-g"))
    assert page.locator("#pv-table select[data-mode]").count() == 12

    # Décembre en Simulation : les saisies du mois sont effacées après confirmation
    avant = prevision()
    page.evaluate("document.querySelector('#pv-table').dataset.ancien = '1'")
    page.select_option("#pv-table select[data-mode='12']", "Simulation")
    _attendre(lambda: prevision()["mois"][11]["mode"] == "Simulation")
    assert any("seront effacées" in m for m in messages), messages
    page.wait_for_selector("#pv-table:not([data-ancien]) select[data-mode='12']")     # la page s'est redessinée
    base = ligne(prevision(), "Sorties")
    assert not base["saisies"][11]

    # Une saisie par-dessus dans la case de décembre des Sorties, visible dans le total de la ligne
    page.click("#pv-table [data-case][data-categorie='Sorties'][data-mois='12']")
    page.fill("#pv-table input[data-saisie]", "999,00")
    page.press("#pv-table input[data-saisie]", "Enter")
    _attendre(lambda: ligne(prevision(), "Sorties")["saisies"][11])
    apres = ligne(prevision(), "Sorties")
    assert apres["total"] == base["total"] - base["valeurs"][11] + 99900
    total = page.locator("#pv-table tr[data-categorie='Sorties'] td[data-total]")
    _attendre(lambda: total.get_attribute("data-valeur") == str(apres["total"]))
    assert page.locator("#pv-table [data-case][data-categorie='Sorties'][data-mois='12'].pv-saisie").count() == 1

    # Retour en Réel : la saisie est effacée, après confirmation
    messages.clear()
    page.select_option("#pv-table select[data-mode='12']", "Réel")
    _attendre(lambda: prevision()["mois"][11]["mode"] == "Réel")
    assert messages == ["La saisie de ce mois sera effacée."]
    assert not ligne(prevision(), "Sorties")["saisies"][11]
    assert avant["mois"][11]["mode"] == "Auto"

    capturer("prevision")
    assert erreurs == []


def _api(page, chemin):
    return page.evaluate("async (c) => (await fetch(c)).json()", chemin)


def _ligne(page, libelle):
    return page.locator("#rc-table tbody tr[data-id]", has_text=libelle).first


def test_charges_edition_doublon_et_recurrences(ouvrir):
    page, erreurs, capturer = ouvrir("charges", "#rc-table tbody tr[data-id]")
    charges = _api(page, "/api/charges")
    assert page.locator("#rc-table tbody tr[data-id]").count() == len(charges)
    _attendre(lambda: _dessine(page, "#rc-anneau"))
    _attendre(lambda: page.locator("#rc-lourdes li").count() > 0)   # la zone lit sa vue avant de dessiner
    assert page.locator("#rc-lourdes li").count() == min(12, len(charges) + 2)   # + les deux échelonnés de l'année
    assert page.locator("#rc-table .tag.rc-sans-jour").count() == 1              # l'entretien de la chaudière

    # Tri par coût annuel (croissant puis décroissant), filtre par texte
    page.click("#rc-table th [data-tri=cout_annuel]")
    valeurs = [int(v or 0) for v in page.eval_on_selector_all("#rc-table tbody tr[data-id]", "l => l.map(x => x.dataset.annuel)")]
    assert valeurs == sorted(valeurs)
    page.click("#rc-table th [data-tri=cout_annuel]")
    valeurs = [int(v or 0) for v in page.eval_on_selector_all("#rc-table tbody tr[data-id]", "l => l.map(x => x.dataset.annuel)")]
    assert valeurs == sorted(valeurs, reverse=True)
    page.fill("#rc-filtres [name=texte]", "box")
    _attendre(lambda: page.locator("#rc-table tbody tr[data-id]").count() == 2)
    page.fill("#rc-filtres [name=texte]", "")

    # Modifier un montant sur place
    _ligne(page, "Électricité").click()
    page.fill("#rc-table form.rc-form [name=montant]", "101,50")
    page.click("#rc-table form.rc-form [type=submit]")
    _attendre(lambda: next(c for c in _api(page, "/api/charges") if c["libelle"] == "Électricité")["montant"] == 10150)
    _attendre(lambda: "101,50" in _ligne(page, "Électricité").inner_text())

    # Doublon : « C'est voulu » écarte l'alerte de la paire, « Réafficher » la remet
    box = _ligne(page, "Box internet (ancien contrat)")
    assert "Très probable" in box.inner_text()
    box.locator("[data-voulu]").click()
    _attendre(lambda: page.locator("#rc-table .rc-alerte").count() == 0)
    page.click("#rc-reafficher")
    _attendre(lambda: page.locator("#rc-table .rc-alerte").count() >= 2)

    # Récurrences détectées : le plan, un choix par ligne, puis « Valider mes choix »
    plan = _api(page, "/api/charges/recurrences")
    page.click("#rc-recurrences")
    page.wait_for_selector("#rc-plan [data-choix]")
    a_creer = [i for i in plan["a_creer"] if not i["groupe"]["hors_budget"]]
    assert len(a_creer) < len(plan["a_creer"])          # les règlements de carte de la démo : proposés, sur « Pas maintenant »
    cochees = len(plan["a_mettre_a_jour"]) + len(a_creer) + len(plan["a_jour"])
    assert page.locator("#rc-plan [data-choix=appliquer][aria-pressed=true]").count() == cochees
    assert page.locator("#rc-plan .rc-hors-budget").count() == len(plan["a_creer"]) - len(a_creer)
    assert page.locator("#rc-plan .rc-laisse").count() == len(plan["laisses"])
    assert "→" in page.inner_text("#rc-plan .rc-maj")
    refusee, a_creer = a_creer[0]["groupe"]["libelle"], a_creer[1:]
    page.click(f"#rc-plan [data-libelle='{refusee}'] [data-choix=ignorer]")
    page.click("#rc-appliquer")
    _attendre(lambda: len(_api(page, "/api/charges")) == len(charges) + len(a_creer))
    eau = next(c for c in _api(page, "/api/charges") if c["libelle"] == "Eau")
    assert eau["montant"] == next(i for i in plan["a_mettre_a_jour"] if i["charge_libelle"] == "Eau")["changements"]["montant"][1]
    page.wait_for_selector("#rc-plan", state="hidden")
    page.click("#rc-recurrences")
    page.click("#rc-plan .rc-ignores summary")
    page.click(f"#rc-plan [data-reproposer='{refusee}']")
    page.wait_for_selector(f"#rc-plan [data-libelle='{refusee}'] [data-choix=appliquer][aria-pressed=true]")
    _attendre(lambda: page.locator("#rc-table tbody tr[data-id]").count() == len(charges) + len(a_creer))

    capturer("charges")                                 # le plan ouvert : il tient aussi sur le téléphone
    assert erreurs == []


def test_revenus_ajout(ouvrir):
    page, erreurs, capturer = ouvrir("revenus", "#rc-table tbody tr[data-id]")
    avant = _api(page, "/api/revenus")
    page.click("#rc-ajouter")
    formulaire = "#rc-nouveau form.rc-form"
    page.fill(f"{formulaire} [name=libelle]", "Prime Exemple")
    page.select_option(f"{formulaire} [name=categorie]", "Salaires")
    page.fill(f"{formulaire} [name=montant]", "150,00")
    page.select_option(f"{formulaire} [name=periodicite]", "Annuel")
    page.fill(f"{formulaire} [name=jour]", "15")
    page.click(f"{formulaire} [type=submit]")
    _attendre(lambda: len(_api(page, "/api/revenus")) == len(avant) + 1)
    prime = next(r for r in _api(page, "/api/revenus") if r["libelle"] == "Prime Exemple")
    assert (prime["montant"], prime["cout_annuel"], prime["jour"], prime["projection"]) == (15000, 15000, 15, True)
    _attendre(lambda: _ligne(page, "Prime Exemple").count() == 1)
    total = sum(r["cout_annuel"] or 0 for r in _api(page, "/api/revenus"))
    assert page.get_attribute("#rc-table tfoot [data-total]", "data-valeur") == str(total)
    assert page.locator("#rc-table th [data-tri=prevision]").count() == 0       # pas de colonne propre aux charges

    capturer("revenus")
    assert erreurs == []


def test_echelonnes_ajout_et_apercu(ouvrir, demo):
    from datetime import date
    from pecule.echeancier import plus_mois

    page, erreurs, capturer = ouvrir("echelonnes", "#ec-formulaire")
    avant = _api(page, "/api/echelonnes")
    _attendre(lambda: page.locator(".ec-plan").count() == len(avant["plans"]))
    controle = "#ec-formulaire .ec-controle"
    ajouter = "#ec-formulaire [type=submit]"

    # Le premier contrôle qui échoue, dans l'ordre de la feuille ; le bouton attend qu'ils passent tous
    assert page.inner_text(controle).strip() == "Indique le marchand."
    assert page.is_disabled(ajouter)
    page.fill("#ec-formulaire [name=marchand]", "Magasin Test Exemple")
    _attendre(lambda: page.inner_text(controle).strip() == "Le montant total doit être positif.")
    page.fill("#ec-formulaire [name=montant_total]", "100,00")
    page.fill("#ec-formulaire [name=echeances]", "3")
    aujourd_hui = date.today()      # la 1re échéance tombe ce mois-ci : la projection du mois la montre
    page.fill("#ec-formulaire [name=premiere_echeance]", aujourd_hui.isoformat())
    _attendre(lambda: page.inner_text(controle).strip() == "Choisis une catégorie.")
    # L'aperçu en direct : 33,33 € par échéance, la dernière deux mois plus tard
    _attendre(lambda: "33,33" in page.inner_text("#ec-apercu"))
    assert plus_mois(aujourd_hui, 2).strftime("%d/%m/%Y") in page.inner_text("#ec-apercu")
    page.select_option("#ec-formulaire [name=categorie]", "Shopping")
    page.select_option("#ec-formulaire [name=paye_via]", "Compte courant")
    _attendre(lambda: not page.is_disabled(ajouter))
    page.click(ajouter)

    _attendre(lambda: len(_api(page, "/api/echelonnes")["plans"]) == len(avant["plans"]) + 1)
    plan = next(p for p in _api(page, "/api/echelonnes")["plans"] if p["marchand"] == "Magasin Test Exemple")
    assert (plan["montant_echeance"], plan["echeances"], plan["paye_via"]) == (3333, 3, "Compte courant")
    carte = page.locator(".ec-plan", has_text="Magasin Test Exemple")
    _attendre(lambda: carte.count() == 1)
    assert "1 / 3" in carte.inner_text() or "0 / 3" in carte.inner_text()
    assert page.get_attribute("#ec-totaux [data-indicateur=total]", "data-valeur") == str(avant["totaux"]["total"] + 10000)
    capturer("echelonnes")

    # Il entre dans la projection du mois en cours, à sa date
    page.goto(f"{demo}/#/tableau-de-bord")
    page.click("#tb-volet-a-venir summary")
    page.wait_for_selector("#tb-a-venir")
    assert "Magasin Test Exemple" in page.inner_text("#tb-projection")
    assert erreurs == []
