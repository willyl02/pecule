// La carte « Patrimoine » de la page du même nom (spec lot 6 § 6.4), aussi copiable sur le Tableau de bord (spec lot 7 § 6.1) :
// comptes, livrets, biens et dettes mois par mois, et la saisie des biens et dettes, qui marche aussi depuis la copie.
import * as api from "../api.js";
import { dateCourte, echapper, euros, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

const echec = (err) => api.toast(err.message, "erreur");

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

// ------------------------------------------------------------------ patrimoine (spec lot 6 § 6.4)
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const COMPOSANTES = [["comptes", "Comptes"], ["livrets", "Livrets"], ["biens", "Biens"], ["dettes", "Dettes"]];
const nomMoisCourt = (m) => `${MOIS_COURTS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;

function legendePatrimoine(p) {
  const items = [...COMPOSANTES.map(([, nom], i) => [p.series[i], nom, ""]), [p.ink, "Net", "ligne"]];
  return `<ul class="lg-legende" id="pa-legende">${items.map(([couleur, nom, forme]) => `<li><span class="lg-pastille${forme ? ` lg-${forme}` : ""}"
    style="background:${couleur}"></span>${nom}</li>`).join("")}</ul>`;
}

function cartePatrimoine(pa, p) {
  const a = pa.actuel;
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const evolution = pa.evolution
    ? tuile(`Évolution depuis ${nomMoisCourt(pa.evolution.depuis)}`, `<span class="montant">${euros(pa.evolution.ecart, { signe: true })}</span>`,
      "du patrimoine net")
    : tuile("Évolution", '<span class="an-zero">–</span>', "un seul mois au journal");
  const tuiles = a ? `<div class="tb-tuiles" id="pa-tuiles">
      ${tuile("Patrimoine net", `<span class="montant">${euros(a.net)}</span>`, `au relevé du ${dateCourte(pa.au)}`)}
      ${evolution}
      ${tuile("Comptes et livrets", `<span class="montant">${euros(a.comptes + a.livrets)}</span>`, `dont ${euros(a.livrets)} en livrets`)}
      ${tuile("Biens moins dettes", `<span class="montant">${euros(a.biens - a.dettes)}</span>`,
    `${euros(a.biens)} de biens, ${euros(a.dettes)} de dettes${a.dont_credits ? ", crédits compris" : ""}`)}
    </div>` : '<p class="tb-vide">Le journal est vide : le patrimoine se calcule à partir des opérations importées.</p>';
  const sansDepart = pa.comptes_sans_depart.length ? `<p class="tb-attention">${icone("warning")}<span>${pa.comptes_sans_depart.map(echapper).join(", ")} :
      pas de solde de départ, la courbe des comptes part de 0. Renseigne-le dans le
      <a href="#/tableau-de-bord">rapprochement du Tableau de bord</a>.</span></p>` : "";
  const credits = pa.credits.lignes;
  const ligneCredits = credits.length ? `<tr id="pa-credits"><th scope="row" colspan="2"><a href="#/credits">${credits.length > 1 ? `${credits.length} crédits en cours` : echapper(credits[0].nom)}</a>
      ${credits.length > 1 ? `<small>${credits.map((c) => `${echapper(c.nom)} <span class="montant">${euros(c.restant)}</span>`).join(" · ")}</small>` : ""}</th>
      <td class="num"><span class="montant">${euros(a.dont_credits)}</span><small class="ep-reporte">repris de Crédits</small></td><td></td></tr>` : "";
  const questions = pa.credits.a_dire.map((d) => `<div class="pa-question" data-dette="${d.id}">${icone("info")}<p><b>${echapper(d.nom)}</b>,
      saisie ici à la main, est-ce un crédit de ta page <a href="#/credits">Crédits</a> ? Leur restant dû peut maintenant entrer tout
      seul dans le patrimoine ; en attendant ta réponse, rien n'est compté deux fois.</p>
      <div class="inline-actions"><button type="button" class="btn" data-est-credit="oui">Oui, c'est l'un d'eux</button>
        <button type="button" class="btn btn-ghost" data-est-credit="non">Non, c'est une autre dette</button></div></div>`).join("");
  const sansBien = a?.dont_credits && !pa.elements.some((x) => x.genre === "bien") ? `<p class="pa-note">${icone("info")}<span>Tes crédits sont comptés,
      mais pas ce qu'ils ont payé : ajoute la maison ou la voiture, sinon le patrimoine paraît plus bas qu'il n'est.</span></p>` : "";
  const lignes = pa.elements.map((x) => `<tr data-id="${x.id}"${x.dans_credits ? ' class="pa-ailleurs"' : ""}><th scope="row">${echapper(x.nom)}
      ${x.dans_credits ? `<small>comptée par la page Crédits · <button type="button" class="btn-lien" data-action="a-part" data-id="${x.id}">la compter à part</button></small>` : ""}</th>
      <td>${x.genre === "bien" ? "Bien" : "Dette"}</td>
      <td class="num">${x.derniere ? `<span class="montant">${euros(x.derniere.valeur)}</span><small class="ep-reporte">au ${dateCourte(x.derniere.date)}</small>`
    : '<span class="an-zero">aucune valeur</span>'}</td>
      <td class="ep-actions"><button type="button" class="btn btn-ghost btn-icone" data-action="nouvelle-valeur" data-id="${x.id}" title="Nouvelle valeur">${icone("plus", "Nouvelle valeur")}</button>
        <button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${x.id}" title="Modifier">${icone("pencil", "Modifier")}</button>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${x.id}" title="Supprimer">${icone("trash", "Supprimer")}</button></td></tr>`).join("");
  return `<section class="card tb-carte" id="ep-patrimoine"><h2>Patrimoine</h2>
      ${lire(`<p>Tout ce que le foyer possède, moins ce qu'il doit, à chaque fin de mois depuis le début du journal (le
        dernier point est daté du dernier relevé). <b>Comptes</b> : le solde des comptes courants (solde de départ du
        rapprochement et opérations). <b>Livrets</b> : ceux d'<a href="#/epargne">Épargne</a>. <b>Biens</b> et <b>dettes</b> : ce que tu
        saisis ci-dessous (la maison estimée, une dette familiale…) ; entre deux valeurs, Pécule trace une ligne droite, après
        la dernière la valeur reste. Le restant dû de tes <a href="#/credits">crédits</a> s'ajoute tout seul aux dettes : pour
        les mois passés, Pécule remonte les échéances depuis le dernier chiffre de la banque. Les cartes à débit différé ne comptent pas : leurs achats sont
        réglés le mois suivant.</p>`)}
      ${tuiles}
      ${a ? `${legendePatrimoine(p)}<div class="td-graphique" id="pa-graphique" role="img" aria-label="Patrimoine mois par mois"></div>` : ""}
      ${sansDepart}
      <h3 class="ep-titre">Biens et dettes</h3>
      ${questions}${sansBien}
      ${pa.elements.length || ligneCredits ? `<div class="cp-defile"><table class="table ep-table" id="pa-elements">
        <thead><tr><th scope="col">Nom</th><th scope="col">Bien ou dette</th><th scope="col" class="num">Dernière valeur</th><th scope="col"></th></tr></thead>
        <tbody>${lignes}${ligneCredits}</tbody></table></div>`
    : '<p class="tb-vide" id="pa-elements">Aucun bien ni dette : la maison, une voiture, un prêt… se saisissent ici.</p>'}
      <div class="inline-actions"><button type="button" class="btn" id="pa-ajouter">${icone("plus")}Ajouter un bien ou une dette</button></div>
      <dialog class="ma-dialogue" id="pa-dialogue"></dialog>
    </section>`;
}

function graphiquePatrimoine(pa, p) {
  const el = document.getElementById("pa-graphique");
  if (!el || typeof echarts === "undefined") return;
  const series = COMPOSANTES.map(([cle, nom], i) => ({
    ...G.barres(p.series[i], pa.mois.map((m) => (cle === "dettes" ? -m[cle] : m[cle])), { nom, pile: "patrimoine" }),
    itemStyle: { color: p.series[i], borderColor: p.surface, borderWidth: 1 },
  }));
  series.push(G.courbe(p.ink, pa.mois.map((m) => m.net), { nom: "Net" }));
  G.monter(el, { ...G.base(p), legend: { show: false }, xAxis: G.axeCategories(p, pa.mois.map((m) => nomMoisCourt(m.mois))),
    yAxis: G.axeEuros(p), series });
}

function formulairePatrimoine(mode, x, avecCredits) {
  const aujourdhui = new Date();
  const jour = `${aujourdhui.getFullYear()}-${String(aujourdhui.getMonth() + 1).padStart(2, "0")}-${String(aujourdhui.getDate()).padStart(2, "0")}`;
  const titre = { ajouter: "Ajouter un bien ou une dette", modifier: `Modifier « ${echapper(x?.nom || "")} »`,
    valeur: `Nouvelle valeur — ${echapper(x?.nom || "")}` }[mode];
  const identite = `<label class="field"><span>Nom</span><input type="text" name="nom" required maxlength="80" autocomplete="off"
      value="${echapper(x?.nom || "")}" placeholder="ex. Maison, Prêt immobilier"></label>
    <label class="field"><span>Bien ou dette</span><select name="genre">
      <option value="bien"${x?.genre === "dette" ? "" : " selected"}>Bien</option><option value="dette"${x?.genre === "dette" ? " selected" : ""}>Dette</option></select></label>`;
  const valeur = `<label class="field"><span>Date</span><input type="date" name="date" value="${jour}"${mode === "valeur" ? " required" : ""}></label>
    <label class="field"><span>Valeur (€)${mode === "ajouter" ? ", facultative" : ""}</span><input type="text" name="valeur" inputmode="decimal"
      autocomplete="off"${mode === "valeur" ? " required" : ""} placeholder="une dette en positif"></label>`;
  return `<form class="ma-form" id="pa-form" data-mode="${mode}"${x ? ` data-id="${x.id}"` : ""}><h2>${titre}</h2>
      <div class="ma-champs">${mode !== "valeur" ? identite : ""}${mode !== "modifier" ? valeur : ""}</div>
      ${mode === "ajouter" && avecCredits ? `<p class="ma-note">Tes crédits sont déjà comptés par la page Crédits : n'ajoute ici que les autres dettes.</p>` : ""}
      <p class="ma-erreur" role="alert"></p>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
        <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

async function envoyerPatrimoine(f) {
  const mode = f.dataset.mode;
  const valeur = f.elements.valeur ? versCentimes(f.elements.valeur.value) : null;
  if (Number.isNaN(valeur) || (valeur ?? 0) < 0) throw new Error("Valeur illisible : écris par exemple 250 000.");
  if (mode === "ajouter") {
    const corps = { nom: f.elements.nom.value, genre: f.elements.genre.value };
    if (valeur !== null) Object.assign(corps, { date: f.elements.date.value, valeur });
    await api.post("/api/patrimoine/elements", corps);
    return "Ajouté au patrimoine.";
  }
  if (mode === "modifier") {
    await api.put(`/api/patrimoine/elements/${f.dataset.id}`, { nom: f.elements.nom.value, genre: f.elements.genre.value });
    return "Modifié.";
  }
  if (valeur === null) throw new Error("Donne la valeur.");
  await api.put(`/api/patrimoine/elements/${f.dataset.id}/valeurs/${encodeURIComponent(f.elements.date.value)}`, { valeur });
  return "Valeur enregistrée.";
}

function brancherPatrimoine(carte, pa, redessiner) {
  const dialogue = carte.querySelector("#pa-dialogue");
  const ouvrir = (mode, x) => {
    dialogue.innerHTML = formulairePatrimoine(mode, x, pa.credits.comptes);
    const f = dialogue.querySelector("#pa-form");
    f.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const message = await envoyerPatrimoine(f);
        dialogue.close();
        api.toast(message, "ok");
        redessiner();
      } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
    });
    dialogue.showModal();
    f.querySelector("input").focus();
  };
  carte.addEventListener("click", async (ev) => {
    if (ev.target.closest("#pa-ajouter")) { ouvrir("ajouter"); return; }
    const reponse = ev.target.closest("[data-est-credit]"), aPart = ev.target.closest("[data-action=a-part]");
    if (reponse || aPart) {
      const dette = reponse ? reponse.closest("[data-dette]").dataset.dette : aPart.dataset.id;
      const oui = reponse?.dataset.estCredit === "oui";
      try {
        await api.put(`/api/patrimoine/elements/${dette}/credit`, { dans_credits: oui });
        api.toast(oui ? "Noté : c'est la page Crédits qui la compte." : "Noté : elle est comptée en plus des crédits.", "ok");
        redessiner();
      } catch (err) { echec(err); }
      return;
    }
    const b = ev.target.closest("[data-action][data-id]");
    if (!b) return;
    const x = pa.elements.find((y) => String(y.id) === b.dataset.id);
    if (!x) return;
    if (b.dataset.action === "nouvelle-valeur") ouvrir("valeur", x);
    else if (b.dataset.action === "modifier") ouvrir("modifier", x);
    else if (b.dataset.action === "supprimer") {
      if (!confirm(`Supprimer « ${x.nom} » et toutes ses valeurs du patrimoine ?`)) return;
      try {
        await api.del(`/api/patrimoine/elements/${x.id}`);
        api.toast("Supprimé du patrimoine.", "ok");
        redessiner();
      } catch (err) { echec(err); }
    }
  });
}

enregistrer({
  id: "patrimoine", titre: "Patrimoine", page: "patrimoine", cadre: false,
  async afficher(corps, ctx) {
    const pa = await ctx.charger("/api/patrimoine");
    const p = G.palette();
    corps.innerHTML = cartePatrimoine(pa, p);
    graphiquePatrimoine(pa, p);
    brancherPatrimoine(corps.querySelector("#ep-patrimoine"), pa, () => ctx.recharger());
  },
});
