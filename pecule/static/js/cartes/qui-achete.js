// La carte « Qui achète quoi » : les dépenses de chaque personne, d'après les cartes et les comptes qui sont à elle ; ce
// qui part du compte joint reste commun. L'attribution se règle ici.
import * as api from "../api.js";
import { echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { decalerMois, navMois, nomMois } from "./nav-mois.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const NATURES = { courant: "compte", carte: "carte", epargne: "épargne", autre: "autre" };
/** La couleur suit la personne, jamais son rang ; le commun reste neutre. */
const couleur = (g, i) => (g.id === 0 ? "var(--base)" : `var(--serie-${(i % 5) + 1})`);
const pourcent = (p) => `${Math.round((p || 0) * 100)} %`;

function lienJournal(d, extra) {
  const p = new URLSearchParams({ type: "Dépense", budget: "true", ...(d.mois ? { mois: String(Number(d.mois.slice(5))) } : {}), ...extra });
  return `#/journal?${p}`;
}

function attribution(d) {
  return `<details class="qa-qui"${d.attribue ? "" : " open"}><summary>À qui est chaque carte ?</summary>
    ${d.attribue ? "" : `<p class="tb-attention">${icone("info")}<span>Tout est commun pour l'instant : dis à qui est chaque carte pour voir les dépenses de chacun.</span></p>`}
    <ul>${d.comptes.filter((c) => c.nature !== "epargne").map((c) => `<li><label><span>${echapper(c.nom)} <small>${NATURES[c.nature] || ""}</small></span>
      <select data-compte="${c.id}">${d.groupes.map((g) => `<option value="${g.id}"${(c.titulaire_id || 0) === g.id ? " selected" : ""}>${echapper(g.nom)}</option>`).join("")}</select></label></li>`).join("")}</ul></details>`;
}

function dessin(d) {
  const groupes = d.groupes.map((g, i) => ({ ...g, couleur: couleur(g, i) }));
  const cle = d.mois ? navMois(nomMois(d.mois)) : navMois(String(d.annee), "", "Année");
  const max = Math.max(...d.lignes.map((l) => l.total), 1);
  return `<div class="bd-haut">${cle}<span class="qa-periode" role="group" aria-label="Période">
      <button type="button" class="btn btn-ghost" data-periode="mois" aria-pressed="${Boolean(d.mois)}">Mois</button>
      <button type="button" class="btn btn-ghost" data-periode="annee" aria-pressed="${!d.mois}">Année</button></span></div>
    <div class="tb-tuiles">${groupes.map((g) => `<div class="tb-tuile"><span class="tb-titre"><i class="qa-pastille" style="background:${g.couleur}"></i>${echapper(g.nom)}</span>
      <b class="tb-valeur"><span class="montant">${euros(g.total)}</span></b>
      <small>${pourcent(g.part)} des dépenses · ${g.nombre} opération${g.nombre > 1 ? "s" : ""}</small></div>`).join("")}</div>
    ${d.lignes.length ? `<div class="table-defile"><table class="table qa-table"><thead><tr><th scope="col">Catégorie</th><th scope="col" class="qa-barres"><span class="sr-only">Répartition</span></th>
      ${groupes.map((g) => `<th scope="col" class="num">${echapper(g.nom)}</th>`).join("")}<th scope="col" class="num">Total</th></tr></thead>
      <tbody>${d.lignes.map((l) => `<tr><th scope="row"><a href="${lienJournal(d, l.categorie ? { categorie: l.categorie } : {})}">${echapper(l.categorie || "Sans catégorie")}</a></th>
        <td class="qa-barres"><span class="qa-barre" style="width:${Math.max(2, Math.round((l.total / max) * 100))}%">${groupes.filter((g) => l.montants[g.id]).map((g) =>
    `<i style="flex:${l.montants[g.id]};background:${g.couleur}" title="${echapper(g.nom)} : ${euros(l.montants[g.id])}"></i>`).join("")}</span></td>
        ${groupes.map((g) => { const m = l.montants[g.id]; const texte = `<span class="montant">${euros(m, { centimes: false })}</span>`;
    return `<td class="num">${!m ? "" : g.comptes.length === 1 && g.id ? `<a href="${lienJournal(d, { compte: g.comptes[0], ...(l.categorie ? { categorie: l.categorie } : {}) })}">${texte}</a>` : texte}</td>`; }).join("")}
        <td class="num"><span class="montant">${euros(l.total, { centimes: false })}</span></td></tr>`).join("")}</tbody></table></div>`
    : `<p class="tb-vide">Aucune dépense ${d.mois ? `en ${nomMois(d.mois)}` : `en ${d.annee}`}.</p>`}
    ${attribution(d)}`;
}

const AIDE = lire(`<p>Chaque dépense va à la personne à qui est la carte (ou le compte) qui l'a payée. Ce qui part d'un compte
    sans titulaire, comme le compte joint, est <b>commun</b> : loyer, crédits, courses payées avec lui…</p>
    <p>Un achat par carte à débit différé compte à sa date d'achat ; son prélèvement groupé est ignoré. Les versements vers
    l'épargne ne sont pas des dépenses. Clique une catégorie pour voir ses opérations dans le Journal.</p>`);

enregistrer({
  id: "qui-achete", titre: "Qui achète quoi", page: "budget", largeur: "moitie",
  async afficher(corps, ctx) {
    const adresse = (d) => `/api/qui-achete-quoi${d?.mois ? `?mois=${d.mois}` : d?.annee ? `?annee=${d.annee}` : ""}`;
    let d = await ctx.charger(adresse(ctx.reglages?.periode === "annee" ? { annee: ctx.annee } : null));
    const dessiner = () => { corps.innerHTML = dessin(d) + AIDE; };
    dessiner();
    const aller = async (vers) => { d = await api.get(adresse(vers)); dessiner(); };
    corps.addEventListener("click", async (ev) => {
      const nav = ev.target.closest("[data-nav]"), periode = ev.target.closest("[data-periode]");
      try {
        if (nav) await aller(d.mois ? { mois: decalerMois(d.mois, Number(nav.dataset.nav)) } : { annee: d.annee + Number(nav.dataset.nav) });
        else if (periode?.dataset.periode === "annee") await aller({ annee: d.annee });
        else if (periode) await aller(d.mois ? d : null);
      } catch (err) { api.toast(err.message, "erreur"); }
    });
    corps.addEventListener("change", async (ev) => {
      const choix = ev.target.closest("[data-compte]");
      if (!choix) return;
      try {
        await api.put(`/api/comptes/${choix.dataset.compte}/titulaire`, { titulaire_id: Number(choix.value) || null });
        await aller(d);
        corps.querySelector(".qa-qui").open = true;
      } catch (err) { api.toast(err.message, "erreur"); }
    });
  },
});
