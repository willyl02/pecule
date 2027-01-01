// Le résumé du dernier import : ce que les relevés ont apporté, les prélèvements qui ont bougé, ce qui manque, ce qui
// reste à classer. Affiché par la page Importer.
import * as api from "./api.js";
import { MOIS, dateCourte, echapper, euros } from "./format.js";
import { icone } from "./icones.js";

const pluriel = (n, mot, pl = `${mot}s`) => `${n.toLocaleString("fr-FR")} ${n > 1 ? pl : mot}`;
const montant = (c, options) => `<span class="montant">${euros(c, options)}</span>`;
const lien = (o) => `#/journal?annee=toutes&texte=${encodeURIComponent(o.libelle)}`;

function point(nom, titre, corps, classe = "") {
  return corps ? `<section class="ri-point ${classe}"><h3>${icone(nom)}${titre}</h3>${corps}</section>` : "";
}

export function dessinerResume(r) {
  if (!r) return "";
  const sources = r.sources.map((s) => `${echapper(s.source)}${s.fin ? ` jusqu'au ${dateCourte(s.fin)}` : ""}`).join(", ");
  const aDire = r.mouvements.length + r.manquants.length + r.budgets.length + r.a_classer;
  return `<section class="card ri-resume" id="ri-resume"><h2>Dernier import : ce qui a changé</h2>
    <p class="head-sub">Le ${dateCourte(r.quand)}${r.personne ? `, par ${echapper(r.personne)}` : ""} · ${sources}</p>
    <div class="tb-tuiles">
      <div class="tb-tuile"><span class="tb-titre">Opérations</span><b class="tb-valeur">${r.lignes.toLocaleString("fr-FR")}</b><small>ajoutées au journal</small></div>
      <div class="tb-tuile"><span class="tb-titre">Dépenses</span><b class="tb-valeur">${montant(r.depenses)}</b></div>
      <div class="tb-tuile"><span class="tb-titre">Revenus</span><b class="tb-valeur">${montant(r.revenus)}</b></div>
      <div class="tb-tuile"><span class="tb-titre">À classer</span><b class="tb-valeur">${r.a_classer.toLocaleString("fr-FR")}</b>
        <small>${r.a_classer ? '<a href="#/journal?a_classer=true&annee=toutes">Les classer</a>' : "tout est rangé"}</small></div></div>
    ${aDire ? "" : `<p class="ri-calme">${icone("check")}Rien d'anormal : aucun prélèvement n'a bougé et aucun ne manque.</p>`}
    <div class="ri-points">
    ${point("trend", "Prélèvements qui ont bougé", r.mouvements.length ? `<ul>${r.mouvements.map((m) => `<li><b>${echapper(m.libelle)}</b> :
      ${montant(m.avant)} → ${montant(m.apres)} <span class="${m.ecart > 0 ? "ri-hausse" : "ri-baisse"}">${montant(m.ecart, { signe: true })}</span>
      ${m.a_jour ? "" : `<button type="button" class="btn-lien" data-charge="${m.charge_id}" data-montant="${m.apres}">Mettre la charge à ${euros(m.apres)}</button>`}</li>`).join("")}</ul>` : "", "ri-attention")}
    ${point("clock", "Attendus, pas encore vus", r.manquants.length ? `<ul>${r.manquants.map((m) => `<li><b>${echapper(m.libelle)}</b> : ${montant(m.montant)}, le ${m.jour} du mois d'habitude
      (dernier le ${dateCourte(m.dernier)})</li>`).join("")}</ul><p><a href="#/surveillance">Voir ce qui est à vérifier</a></p>` : "", "ri-attention")}
    ${point("pie", `Budgets de ${MOIS[Number(r.budgets_mois.slice(5)) - 1]}`, r.budgets.length ? `<ul>${r.budgets.map((b) => `<li><b>${echapper(b.categorie)}</b> :
      ${montant(b.depense)} sur ${montant(b.budget)}, ${b.etat === "depasse" ? "dépassé" : "ça part vite"}</li>`).join("")}</ul><p><a href="#/budget">Voir les budgets</a></p>` : "", "ri-attention")}
    ${point("store", "Vus pour la première fois", r.nouveaux.length ? `<ul>${r.nouveaux.map((o) => `<li><a href="${lien(o)}">${echapper(o.libelle)}</a> : ${montant(o.type === "Dépense" ? -o.montant : o.montant, { signe: true })}</li>`).join("")}</ul>` : "")}
    ${point("receipt", "Plus grosses dépenses hors charges", r.plus_grosses.length ? `<ul>${r.plus_grosses.map((o) => `<li><a href="${lien(o)}">${echapper(o.libelle)}</a> : ${montant(o.montant)}
      <small>${echapper(o.categorie || "sans catégorie")}, ${dateCourte(o.date)}</small></li>`).join("")}</ul>` : "")}</div></section>`;
}

/** Lit et affiche le résumé dans `zone` (vide si rien n'a été importé). */
export async function montrerResume(zone) {
  const { resume } = await api.get("/api/imports/dernier");
  zone.innerHTML = dessinerResume(resume);
  zone.onclick = async (ev) => {
    const b = ev.target.closest("[data-charge]");
    if (!b) return;
    b.disabled = true;
    try {
      await api.put(`/api/charges/${b.dataset.charge}`, { montant: Number(b.dataset.montant) });
      api.toast("Charge mise à jour.", "ok");
      await montrerResume(zone);
    } catch (err) { b.disabled = false; api.toast(err.message, "erreur"); }
  };
}
