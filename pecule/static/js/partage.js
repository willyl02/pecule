// Partager une opération entre plusieurs catégories (un passage au supermarché : courses, bricolage, vêtements), dans
// l'éditeur du Journal. La première part prend ce qui reste tant qu'on n'a pas saisi son montant.
import * as api from "./api.js";
import { echapper, euros, pourChamp, versCentimes } from "./format.js";
import { icone } from "./icones.js";

/** Remplit `zone` avec les parts de `op`. `choixCategorie(valeur, type)` rend le <select> des catégories,
 * `remplirSous(select, categorie, valeur)` ses sous-catégories ; `fini(message)` après un enregistrement. */
export async function monterPartage(zone, op, { choixCategorie, remplirSous, fini, echec }) {
  let parts;
  try {
    parts = (await api.get(`/api/operations/${op.id}/partage`)).parts;
  } catch (err) { echec(err); return; }
  const total = parts[0].montant_releve ?? parts[0].montant;
  const deja = Boolean(parts[0].partage);
  const vide = { categorie: "", sous_categorie: "", montant: null };
  if (!deja) parts.push(vide);

  const ligne = (p) => `<li class="pa-part">
      <label class="field"><span>Catégorie</span>${choixCategorie(p.categorie, op.type)}</label>
      <label class="field"><span>Sous-catégorie</span><select name="sous_categorie"></select></label>
      <label class="field pa-montant"><span>Montant (€)</span><input type="text" name="montant" inputmode="decimal" value="${pourChamp(p.montant)}" required></label>
      <button class="btn btn-ghost icon-btn" type="button" data-oter title="Retirer cette part" aria-label="Retirer cette part">${icone("trash")}</button></li>`;
  zone.innerHTML = `<form class="pa-form" aria-label="Partager l'opération">
      <p class="pa-titre"><b>${echapper(op.libelle)}</b> <span class="montant">${euros(total)}</span> à partager entre plusieurs catégories</p>
      <ul class="pa-parts"></ul>
      <p class="pa-reste" aria-live="polite"></p>
      <div class="inline-actions">
        <button class="btn btn-primary" type="submit">Enregistrer le partage</button>
        <button class="btn" type="button" data-ajouter>${icone("plus")}Ajouter une part</button>
        <button class="btn btn-ghost" type="button" data-fermer>Annuler</button>
        ${deja ? `<button class="btn btn-ghost btn-danger" type="button" data-reunir>Annuler le partage</button>` : ""}
      </div></form>`;
  const form = zone.querySelector("form");
  const liste = zone.querySelector(".pa-parts");
  const lignes = () => [...liste.children];
  const champ = (li, nom) => li.querySelector(`[name=${nom}]`);
  let premiereSaisie = false;

  const ajouter = (p) => {
    liste.insertAdjacentHTML("beforeend", ligne(p));
    const li = liste.lastElementChild;
    const categorie = champ(li, "categorie");
    if (!p.categorie) {
      categorie.insertAdjacentHTML("afterbegin", '<option value="" disabled selected>Choisir…</option>');
      categorie.value = "";
    }
    remplirSous(champ(li, "sous_categorie"), p.categorie, p.sous_categorie);
    categorie.addEventListener("change", () => remplirSous(champ(li, "sous_categorie"), categorie.value, ""));
    return li;
  };
  const compter = () => {
    const toutes = lignes();
    const montant = (li) => { const v = versCentimes(champ(li, "montant").value); return Number.isNaN(v) ? NaN : v ?? 0; };
    if (!premiereSaisie) {
      const autres = toutes.slice(1).reduce((s, li) => s + montant(li), 0);
      if (!Number.isNaN(autres)) champ(toutes[0], "montant").value = pourChamp(total - autres);
    }
    const reste = total - toutes.reduce((s, li) => s + montant(li), 0);
    const negatif = toutes.some((li) => montant(li) < 0);
    const manque = toutes.some((li) => montant(li) === 0);
    const boite = zone.querySelector(".pa-reste");
    const juste = reste === 0 && !negatif && !manque;
    boite.classList.toggle("pa-faux", !juste);
    boite.innerHTML = Number.isNaN(reste) ? "Un montant n'est pas lisible."
      : juste ? `${icone("check")}Le compte est bon : ${euros(total)}.`
        : negatif || reste < 0 ? `${icone("warning")}Les parts dépassent le montant de l'opération (${euros(total)}).`
          : reste > 0 ? `${icone("warning")}Reste ${euros(reste)} à répartir.`
            : "Donne un montant à chaque part : la première prend ce qui reste.";
    toutes.forEach((li) => { li.querySelector("[data-oter]").hidden = toutes.length <= 2; });
    return juste;
  };

  parts.forEach(ajouter);
  compter();
  champ(liste.lastElementChild, deja ? "montant" : "categorie").focus();

  form.addEventListener("input", (e) => {
    if (e.target.name === "montant" && e.target.closest("li") === liste.firstElementChild) premiereSaisie = true;
    if (e.target.name === "montant") compter();
  });
  form.addEventListener("click", async (e) => {
    const oter = e.target.closest("[data-oter]");
    if (oter) { oter.closest("li").remove(); compter(); }
    if (e.target.closest("[data-ajouter]")) { const li = ajouter(vide); compter(); champ(li, "categorie").focus(); }
    if (e.target.closest("[data-reunir]")) {
      try {
        await api.del(`/api/operations/${op.id}/partage`);
        fini("Partage annulé : l'opération est de nouveau entière.");
      } catch (err) { echec(err); }
    }
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!compter()) return;
    try {
      const envoi = lignes().map((li) => ({ categorie: champ(li, "categorie").value,
        sous_categorie: champ(li, "sous_categorie").value, montant: versCentimes(champ(li, "montant").value) }));
      await api.put(`/api/operations/${op.id}/partage`, { parts: envoi });
      fini("Opération partagée.");
    } catch (err) { echec(err); }
  });
}
