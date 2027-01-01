// Le tableau de bord d'un livret (ouvert depuis Épargne ou le menu) : son année, la projection des dix années
// suivantes au rythme des douze derniers mois ou à un versement simulé, et ses derniers mouvements.
import * as api from "../api.js";
import * as G from "../graphiques.js";
import { dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { saisirSolde } from "../livrets-releves.js";
import * as V from "../virements.js";

const TAUX = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 2 });

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function tuiles(t, annee) {
  const l = t.livret;
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const taux = l.taux === null || l.taux === undefined
    ? tuile("Taux", `<a class="ep-a-renseigner" href="#/reglages?section=hypotheses">${icone("warning")}à renseigner</a>`, "dans Réglages → Hypothèses")
    : tuile("Taux", TAUX.format(l.taux), l.taux_propre === null || l.taux_propre === undefined ? "celui du Livret A (Hypothèses)" : "taux propre du livret");
  let plafond;
  if (l.plafond === null || l.plafond === undefined) plafond = tuile("Plafond", '<span class="an-zero">aucun</span>', "se règle dans Épargne (crayon)");
  else if (l.reste_plafond < 0) plafond = tuile("Plafond dépassé de", `<span class="ep-ecart">${icone("warning")}<span class="montant">${euros(-l.reste_plafond)}</span></span>`, `plafond de ${euros(l.plafond)}`);
  else plafond = tuile("Reste avant le plafond", `<span class="montant">${euros(l.reste_plafond)}</span>`, `plafond de ${euros(l.plafond)}`);
  const origine = l.origine_debut === "saisi" ? "saisi" : l.origine_debut;
  return `<div class="tb-tuiles" id="lv-tuiles">
    ${tuile("Estimé aujourd'hui", `<span class="montant">${euros(l.solde_estime)}</span>`, `${euros(l.solde_debut)} au 1er janvier (${echapper(origine)})`)}
    ${tuile(`Projeté au 31/12/${annee}`, `<span class="montant">${euros(l.solde_fin)}</span>`, `dont ${euros(l.interets)} d'intérêts${l.interets_reels ? " réels" : ""}`)}
    ${taux}
    ${plafond}
  </div>`;
}

/** Le solde du livret une fois comptés les virements que la banque a déjà annoncés, sauf s'ils sont peut-être déjà dans un
    solde saisi ou un relevé du livret. */
function enCours(t, l, annee) {
  const connu = [l.releve_jusqu_au, l.soldes_vus[0]?.date].filter(Boolean).map((d) => d.slice(0, 10)).sort().pop() || "";
  const jour = (v) => v.cotes.find((c) => c.banque)?.banque.date || "";
  const vus = t.virements.filter((v) => v.statut === "à la banque" && jour(v) > connu && jour(v).startsWith(String(annee)));
  if (!vus.length) return "";
  const effet = vus.reduce((s, v) => s + (v.vers_ref === `livret:${l.id}` ? v.montant : -v.montant), 0);
  return `<p class="an-note" id="lv-apres">${icone("bank")}<span>Avec ce que la banque a déjà passé, le livret est à
    <b class="montant">${euros(l.solde_estime + effet)}</b> (<span class="montant">${euros(effet, { signe: true })}</span>). Le solde du haut suivra au prochain relevé du compte.</span></p>`;
}

function projection(t, simule) {
  const fin = t.projection[t.projection.length - 1];
  const plafond = t.plafond_atteint
    ? ` Le plafond est atteint en <b>${t.plafond_atteint}</b> : les versements s'arrêtent là, les intérêts continuent.` : "";
  const lignes = t.projection.map((p) => `<tr><th scope="row">${p.annee}</th>
      <td class="num montant">${euros(p.solde_debut)}</td>
      <td class="num">${p.plafonne ? `<span class="lv-plafonne" title="Versements limités par le plafond">${icone("warning")}</span>` : ""}<span class="montant">${euros(p.versements)}</span></td>
      <td class="num montant">${euros(p.interets)}</td>
      <td class="num"><b class="montant">${euros(p.solde_fin)}</b></td></tr>`).join("");
  return `<p class="lv-phrase">À <b class="montant">${euros(t.versement_mensuel)}</b> par mois, le livret atteindrait
      <b class="montant">${euros(fin.solde_fin)}</b> fin ${fin.annee}.${plafond}</p>
    <form class="lv-simulation" id="lv-simulation">
      <label class="field"><span>Versement par mois</span><input type="text" name="versement" inputmode="decimal" autocomplete="off"
        value="${pourChamp(t.versement_mensuel)}"></label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Recalculer</button>
        ${simule ? '<button class="btn btn-ghost" type="button" data-action="rythme">Revenir au rythme</button>' : ""}</div>
      <small class="lv-rythme">Rythme des douze derniers mois : <span class="montant">${euros(t.rythme_mensuel, { signe: true })}</span> par mois
        (versements moins retraits).</small>
    </form>
    <div class="lv-graphique" id="lv-graphique" role="img" aria-label="Solde projeté au 31 décembre, année par année"></div>
    <div class="cp-defile"><table class="table lv-table" id="lv-projection">
      <thead><tr><th scope="col">Année</th><th scope="col" class="num">Au 1er janvier</th><th scope="col" class="num">Versements</th>
        <th scope="col" class="num">Intérêts</th><th scope="col" class="num">Au 31/12</th></tr></thead>
      <tbody>${lignes}</tbody></table></div>`;
}

function prevus(t) {
  if (!t.versements_prevus.length) {
    return `<p class="an-note" id="lv-prevus">${icone("info")}<span>Une charge peut alimenter ce livret (l'argent de poche
      viré chaque mois, par exemple) : dans <a href="#/charges">Charges</a>, choisis ce livret dans « Livret alimenté ».
      Ses prélèvements compteront alors comme des versements ici.</span></p>`;
  }
  const items = t.versements_prevus.map((p) => `<li><span class="lv-libelle"><a href="#/charges">${echapper(p.libelle)}</a>
      <small>${echapper(p.periodicite || "sans périodicité")}${p.jour ? `, le ${p.jour}` : ""}</small></span>
      <span class="lv-prochaine">${p.prochaine ? `prochain le ${dateCourte(p.prochaine)}` : "date inconnue"}</span>
      <span class="montant">+${euros(p.montant)}</span></li>`).join("");
  const mensuel = t.versements_prevus.reduce((s, p) => s + p.mensuel, 0);
  return `<ul class="lv-mouvements lv-prevus" id="lv-prevus">${items}</ul>
    <p class="an-note">Soit <b class="montant">${euros(mensuel)}</b> par mois : la projection part au moins de là.</p>`;
}

function mouvements(t) {
  const l = t.livret;
  const journal = `#/journal?${new URLSearchParams({ categorie: l.categorie, sous_categorie: l.sous_categorie })}`;
  const items = t.mouvements.map((m) => `<li><span class="lv-date">${dateCourte(m.date)}</span>
      <span class="lv-libelle">${echapper(m.libelle)}</span>
      <span class="montant ${m.type === "Dépense" ? "lv-verse" : "lv-retire"}">${m.type === "Dépense" ? "+" : "−"}${euros(m.montant)}</span></li>`).join("");
  return items
    ? `<ul class="lv-mouvements" id="lv-mouvements">${items}</ul><p class="an-note"><a href="${journal}">Tout voir dans le Journal</a></p>`
    : `<p class="an-note" id="lv-mouvements">${icone("info")}<span>Aucun mouvement : classe les virements de ce livret dans
        « ${echapper(l.categorie)} / ${echapper(l.sous_categorie)} » dans le <a href="${journal}">Journal</a>.</span></p>`;
}

function graphique(t, annee) {
  const el = document.getElementById("lv-graphique");
  if (!el || typeof echarts === "undefined") return;
  const p = G.palette();
  const annees = [annee, ...t.projection.map((x) => x.annee)];
  const soldes = [t.livret.solde_fin, ...t.projection.map((x) => x.solde_fin)];
  const series = [G.courbe(p.series[0], soldes, { nom: "Solde au 31/12", aire: true })];
  if (t.livret.plafond !== null && t.livret.plafond !== undefined) {
    series.push(G.courbe(p.muted, annees.map(() => t.livret.plafond), { nom: "Plafond", pointille: true }));
  }
  G.monter(el, { ...G.base(p), xAxis: G.axeCategories(p, annees.map(String)), yAxis: G.axeEuros(p, { min: 0 }), series });
}

export async function afficher(conteneur, parametres, versement = null) {
  const id = parametres.query.get("id");
  const annee = parametres.annee;
  const requete = new URLSearchParams({ annee });
  if (versement !== null) requete.set("versement", versement);
  // un lien vers un livret supprimé depuis : on le dit, sans requête en erreur
  const ici = location.hash;   // une réponse arrivée après un changement de page ne repeint rien
  const livrets = await api.get("/api/livrets");
  if (location.hash !== ici) return;
  if (!livrets.some((x) => String(x.id) === id)) {
    conteneur.innerHTML = `<div class="head"><h1>Livret</h1></div><p class="msg">Ce livret n'existe plus.
      <a href="#/epargne">Retour à l'Épargne</a></p>`;
    return;
  }
  const t = await api.get(`/api/livrets/${encodeURIComponent(id)}/tableau?${requete}`);
  if (location.hash !== ici) return;
  const l = t.livret;
  const titre = l.nom || l.titulaire;
  document.title = `${titre} — Pécule`;
  const details = [l.nom ? l.titulaire : "", l.type || "", `${l.categorie} / ${l.sous_categorie}`].filter(Boolean).join(" · ");
  conteneur.innerHTML = `
    <div class="head"><div><a class="lv-retour" href="#/epargne">${icone("left")}Épargne</a><h1>${echapper(titre)}</h1>
      <div class="head-sub">${echapper(details)}</div></div>
      <div class="inline-actions"><button class="btn" type="button" id="lv-solde">${icone("pencil")}Solde à la banque</button>
        <button class="btn btn-primary" type="button" id="lv-virement">${icone("plus")}Nouveau virement</button></div></div>
    ${tuiles(t, annee)}
    <div class="an-pile">
      <section class="card tb-carte"><h2>Projection sur ${t.projection.length} ans</h2>
        ${lire(`<p>La projection part du solde projeté au 31 décembre ${annee} et ajoute chaque année douze versements,
          placés en moyenne à mi-année, au taux du livret. Par défaut, le versement est le rythme des douze derniers mois
          (versements moins retraits), ou les versements prévus par les charges s'ils sont plus élevés ; change-le pour
          simuler. Un plafond arrête les versements, pas
          les intérêts. Les taux réglementés changent : c'est une projection, pas une promesse.</p>`)}
        ${projection(t, versement !== null)}</section>
      <section class="card tb-carte"><h2>Versements prévus</h2>${prevus(t)}</section>
      ${t.virements.length ? `<section class="card tb-carte" id="lv-virements"><h2>Virements en cours</h2>${enCours(t, l, annee)}
        <div id="lv-virements-liste">${V.liste(t.virements)}</div></section>` : ""}
      <section class="card tb-carte"><h2>Derniers mouvements</h2>${mouvements(t)}</section>
    </div>`;
  graphique(t, annee);
  conteneur.querySelector("#lv-solde").addEventListener("click", () => saisirSolde(l, () =>
    afficher(conteneur, parametres, versement).catch((err) => api.toast(err.message, "erreur"))));
  conteneur.querySelector("#lv-virement").addEventListener("click", () =>
    V.ouvrir(() => { location.hash = "#/comptes"; }, { de: `livret:${l.id}` }));
  const enAttente = conteneur.querySelector("#lv-virements-liste");
  if (enAttente) V.brancher(enAttente, () => afficher(conteneur, parametres, versement));
  const f = conteneur.querySelector("#lv-simulation");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const v = versCentimes(f.elements.versement.value);
    if (v === null || Number.isNaN(v) || v < 0) { api.toast("Versement illisible : écris par exemple 150.", "erreur"); return; }
    afficher(conteneur, parametres, v).catch((err) => api.toast(err.message, "erreur"));
  });
  f.querySelector("[data-action=rythme]")?.addEventListener("click", () => {
    afficher(conteneur, parametres).catch((err) => api.toast(err.message, "erreur"));
  });
}
