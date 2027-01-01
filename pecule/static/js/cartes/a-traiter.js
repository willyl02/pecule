// « À traiter » : ce qui attend un geste, chaque ligne avec son écran. La page Rappels, la cloche du haut et la tuile du
// Tableau de bord montrent la même liste.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

let abonnes = [];   // la cloche : prévenue de chaque nouveau total
export const quandCaChange = (f) => { abonnes.push(f); };
const annoncer = (d) => { abonnes.forEach((f) => f(d.total)); return d; };
export const charger = async () => annoncer(await api.get("/api/a-traiter"));

const ligne = (l) => `<li class="at-ligne${l.presse ? " at-presse" : ""}">${icone(l.icone)}
    <span class="at-texte"><b>${echapper(l.titre)}</b><small>${echapper(l.detail)}</small></span>
    <span class="at-gestes">${l.rappel_id ? `<button type="button" class="btn" data-fait="${l.rappel_id}">${icone("check")}Fait</button>`
  : `<a class="btn" href="${echapper(l.lien)}">${echapper(l.action)}</a>`}
      <button type="button" class="btn btn-ghost" data-tard="${echapper(l.cle)}" title="La cacher pendant une semaine">Plus tard</button>
      <button type="button" class="btn btn-ghost icon-btn" data-ignorer="${echapper(l.cle)}" title="Ne plus la montrer">${icone("close", "Ne plus la montrer")}</button></span></li>`;

/** Dessine la liste dans `corps` et branche ses gestes ; `apres` : après un rappel fait, redessiner le reste de la page. */
export async function peindreATraiter(corps, { apres = null, donnees = null } = {}) {
  const d = donnees || await charger();
  corps.innerHTML = (d.lignes.length ? `<ul class="at-liste">${d.lignes.map(ligne).join("")}</ul>`
    : `<p class="su-rien">${icone("check")}Rien à traiter.</p>`)
    + (d.caches ? `<button type="button" class="btn btn-ghost at-caches">Remontrer ${d.caches > 1 ? `les ${d.caches} lignes cachées` : "la ligne cachée"}</button>` : "");
  const faire = (action) => async () => {
    try { await action(); } catch (err) { api.toast(err.message, "erreur"); }
  };
  const redessiner = (suite) => peindreATraiter(corps, { apres, donnees: annoncer(suite) });
  corps.querySelectorAll("[data-tard]").forEach((b) => b.addEventListener("click", faire(async () => {
    await redessiner(await api.post("/api/a-traiter/plus-tard", { cle: b.dataset.tard }));
    api.toast("Cachée pendant une semaine.");
  })));
  corps.querySelectorAll("[data-ignorer]").forEach((b) => b.addEventListener("click", faire(async () => {
    await redessiner(await api.post("/api/a-traiter/plus-tard", { cle: b.dataset.ignorer, pour_de_bon: true }));
    api.toast("Tu ne la verras plus, sauf si la situation change.");
  })));
  corps.querySelectorAll("[data-fait]").forEach((b) => b.addEventListener("click", faire(async () => {
    await marquerFait(Number(b.dataset.fait), apres || (() => peindreATraiter(corps)));
  })));
  corps.querySelector(".at-caches")?.addEventListener("click", faire(async () => redessiner(await api.post("/api/a-traiter/remontrer"))));
}

/** « Fait », avec de quoi revenir en arrière. */
export async function marquerFait(id, apres) {
  await api.post(`/api/rappels/${id}/fait`, { fait: true });
  await apres();
  api.toast("C'est fait.", "ok", { texte: "Annuler", faire: async () => {
    await api.post(`/api/rappels/${id}/fait`, { fait: false });
    await apres();
  } });
}

enregistrer({
  id: "a-traiter", titre: "À traiter", page: "rappels", largeur: "moitie",
  async afficher(corps) { await peindreATraiter(corps); },
});
