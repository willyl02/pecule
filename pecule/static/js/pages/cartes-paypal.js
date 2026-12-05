// Cartes & PayPal : les cartes à débit différé (synthèse, rapprochement des règlements, répartitions) et le relevé
// PayPal avec ses correspondances bancaires (docs/reference/cartes-paypal.md). Année choisie ; la vue et la nature
// PayPal sont dans l'adresse.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const VUES = [["cartes", "Cartes"], ["paypal", "PayPal"]];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const CATEGORIES_MONTREES = 10;   // les autres sont réunies en « Autres », en gris
const PREMIERES = 15;             // sous-catégories montrées d'emblée
const PRELEVEMENT = "Prélèvement bancaire";

const nomDuMois = (m) => MOIS[m - 1].charAt(0).toUpperCase() + MOIS[m - 1].slice(1);
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const adresse = (params) => `#/cartes-paypal?${new URLSearchParams(params)}`;
const pluriel = (n, un, plusieurs) => `${n.toLocaleString("fr-FR")} ${n > 1 ? plusieurs : un}`;
const montant = (v) => (v ? `<span class="montant">${euros(v)}</span>` : '<span class="an-zero">–</span>');

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function choixDeLaVue(vue) {
  const boutons = VUES.map(([v, libelle]) => `<button type="button" data-vue="${v}" aria-pressed="${v === vue}">${libelle}</button>`);
  return `<div class="segmented" id="ca-vues" role="group" aria-label="Vue">${boutons.join("")}</div>`;
}

/** Un écart non nul : une icône et le mot, jamais la couleur seule. */
function ecart(v) {
  if (!v) return '<span class="ca-ok">0 €</span>';
  return `<span class="ca-ecart">${icone("warning")}<span class="montant">${euros(v)}</span> écart</span>`;
}

// ------------------------------------------------------------------ cartes
const DETAILS = {
  Complet: ["check", "le détail reconstitue les règlements"],
  Partiel: ["warning", "des achats pas encore prélevés, ou un relevé de carte à importer"],
  Aucun: ["info", "aucun achat cette année"],
};

function synthese(s) {
  const ligne = (l) => {
    const [ic, aide] = DETAILS[l.detail];
    return `<tr data-detail="${l.detail}">
      <th scope="row">${echapper(l.compte)}</th>
      <td class="num">${l.achats.toLocaleString("fr-FR")}</td>
      <td class="num montant">${euros(l.total)}</td>
      <td class="num">${l.panier === null ? "–" : `<span class="montant">${euros(l.panier)}</span>`}</td>
      <td>${l.premier ? dateCourte(l.premier) : "–"}</td><td>${l.dernier ? dateCourte(l.dernier) : "–"}</td>
      <td class="num montant">${euros(l.preleve)}</td>
      <td class="num">${ecart(l.ecart)}</td>
      <td><span class="ca-detail ca-detail-${l.detail.toLowerCase()}" title="${aide}">${icone(ic)}${l.detail}</span></td>
    </tr>`;
  };
  return `<div class="cp-defile"><table class="table ca-table" id="ca-synthese">
      <thead><tr><th scope="col">Carte</th><th scope="col" class="num">Achats</th><th scope="col" class="num">Total</th>
        <th scope="col" class="num">Panier moyen</th><th scope="col">1er achat</th><th scope="col">Dernier achat</th>
        <th scope="col" class="num">Règlements prélevés</th><th scope="col" class="num">Écart</th><th scope="col">Détail</th></tr></thead>
      <tbody>${s.lignes.map(ligne).join("")}</tbody>
      <tfoot><tr><th scope="row">Total</th><td class="num">${s.totaux.achats.toLocaleString("fr-FR")}</td>
        <td class="num montant">${euros(s.totaux.total)}</td><td></td><td></td><td></td>
        <td class="num montant">${euros(s.totaux.preleve)}</td><td class="num">${ecart(s.totaux.ecart)}</td><td></td></tr></tfoot>
    </table></div>`;
}

function rapprochement(r, cartes) {
  const parCarte = (m) => cartes.map((c) => `${echapper(c)} : prélevé ${euros(m.par_carte[c].preleve)}, détaillé ${euros(m.par_carte[c].detaille)}`).join("\n");
  const lignes = r.mois.map((m) => `<tr title="${parCarte(m)}">
      <th scope="row">${nomDuMois(m.mois)}</th>
      <td class="num">${montant(m.preleve)}</td><td class="num">${montant(m.detaille)}</td>
      <td class="num">${m.preleve || m.detaille ? ecart(m.ecart) : '<span class="an-zero">–</span>'}</td></tr>`).join("");
  return `<div class="cp-defile"><table class="table ca-table" id="ca-rapprochement">
      <thead><tr><th scope="col">Mois de règlement</th><th scope="col" class="num">Prélevé</th>
        <th scope="col" class="num">Détaillé</th><th scope="col" class="num">Écart</th></tr></thead>
      <tbody>${lignes}</tbody>
      <tfoot><tr><th scope="row">Année</th><td class="num montant">${euros(r.totaux.preleve)}</td>
        <td class="num montant">${euros(r.totaux.detaille)}</td><td class="num">${ecart(r.totaux.ecart)}</td></tr></tfoot>
    </table></div>`;
}

/** Barres empilées par mois, une teinte par carte (son rang dans les comptes, jamais son poids). */
function grapheDesMois(el, parMois, cartes, p) {
  const sommet = parMois.map((m) => cartes.reduce((dernier, c, k) => (m.par_carte[c] > 0 ? k : dernier), -1));
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    tooltip: G.bulleEuros(p, { titre: (t) => MOIS[MOIS_COURTS.indexOf(t)] || t }),
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: G.axeEuros(p),
    series: cartes.map((c, k) => ({
      type: "bar", name: c, stack: "cartes", barMaxWidth: 26, emphasis: { disabled: true },
      itemStyle: { color: couleurCarte(p, k), borderColor: p.surface, borderWidth: 1 },
      data: parMois.map((m, i) => (sommet[i] === k ? { value: m.par_carte[c], itemStyle: { borderRadius: [4, 4, 0, 0] } } : m.par_carte[c])),
    })),
  });
}

const couleurCarte = (p, k) => (k < p.series.length ? p.series[k] : p.muted);

/** Barres horizontales : les catégories les plus lourdes, le reste en « Autres » (gris). */
function grapheDesCategories(el, pc, p) {
  const chiffrees = pc.lignes.filter((l) => l.total > 0).sort((a, b) => b.total - a.total);
  const montrees = chiffrees.slice(0, CATEGORIES_MONTREES);
  const reste = chiffrees.slice(CATEGORIES_MONTREES).reduce((s, l) => s + l.total, 0);
  const barres = montrees.map((l) => ({ nom: l.categorie, valeur: l.total, couleur: p.series[0] }));
  if (reste) barres.push({ nom: "Autres", valeur: reste, couleur: p.muted });
  el.style.height = `${barres.length * 30 + 40}px`;
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 18, top: 6, bottom: 4, containLabel: true },
    tooltip: { ...G.bulleEuros(p), trigger: "item", axisPointer: undefined,
      formatter: (x) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(x.name)}</div>
        <b style="font-weight:600">${echapper(euros(x.value))}</b> · ${pourcent(pc.total ? x.value / pc.total : null)}` },
    xAxis: { ...G.axeEuros(p), splitNumber: 3, axisLabel: { ...G.axeEuros(p).axisLabel, hideOverlap: true } },
    yAxis: { ...G.axeCategories(p, barres.map((b) => b.nom)), inverse: true, axisLine: { show: false } },
    series: [{
      type: "bar", name: "Achats", barMaxWidth: 18, emphasis: { disabled: true },
      data: barres.map((b) => ({ value: b.valeur, itemStyle: { color: b.couleur, borderRadius: [0, 4, 4, 0] } })),
    }],
  });
}

function sousCategories(sc) {
  const max = sc.lignes[0]?.total || 0;
  const li = (l, i) => `<li>
      <span class="an-rang">${i + 1}</span>
      <span class="an-nom">${echapper(l.sous_categorie || "Sans sous-catégorie")}<small>${echapper(l.categorie)}</small></span>
      <span class="an-barre" aria-hidden="true"><span style="width:${max > 0 ? Math.max(0, (100 * l.total) / max) : 0}%"></span></span>
      <span class="montant">${euros(l.total)}</span>
      <span class="an-part">${pourcent(l.part)}</span></li>`;
  const suivantes = sc.lignes.slice(PREMIERES);
  return `<ol class="an-sous" id="ca-sous-categories">${sc.lignes.slice(0, PREMIERES).map(li).join("")
    || '<li class="tb-vide">Aucun achat chiffré.</li>'}</ol>
    ${suivantes.length ? `<details class="an-suite"><summary>${suivantes.length > 1 ? `Les ${suivantes.length} suivantes` : "La suivante"}</summary>
      <ol class="an-sous" start="${PREMIERES + 1}">${suivantes.map((l, i) => li(l, i + PREMIERES)).join("")}</ol></details>` : ""}`;
}

async function vueCartes(conteneur, annee) {
  const v = await api.get(`/api/cartes?${new URLSearchParams({ annee })}`);
  const entete = (sous) => `<div class="head"><div><h1>Cartes & PayPal</h1><div class="head-sub">${sous}</div></div>
      <div class="head-tools">${choixDeLaVue("cartes")}</div></div>`;
  if (!v.cartes.length) {
    conteneur.innerHTML = `${entete(`Les cartes à débit différé en ${annee}.`)}
      <section class="card tb-carte"><p class="tb-vide" id="ca-synthese">Aucune carte à débit différé : un compte de nature
        « carte » se déclare dans <a href="#/reglages?section=referentiels">Réglages → Référentiels</a>.</p></section>`;
    brancher(conteneur);
    return;
  }
  const t = v.synthese.totaux;
  conteneur.innerHTML = `${entete(`${pluriel(v.cartes.length, "carte", "cartes")} à débit différé en ${annee} :
      ${pluriel(t.achats, "achat", "achats")} pour <b class="montant">${euros(t.total)}</b>, remboursements déduits.`)}
    <div class="an-pile">
      <section class="card tb-carte"><h2>Synthèse par carte</h2>
        ${lire(`<p>Les achats de l'année sur chaque carte (date de l'achat), leurs règlements « DEBIT DIFFERE » prélevés sur
          le compte, et l'écart entre les deux. Un remboursement sur une carte se retranche de ses achats (le classeur, lui,
          l'ajoutait). « Complet » : le détail de la carte reconstitue ses règlements ; « Partiel » : des achats pas encore
          prélevés (le dernier mois), ou un relevé de carte à importer.</p>`)}
        ${synthese(v.synthese)}</section>
      <section class="card tb-carte"><h2>Rapprochement des règlements</h2>
        ${lire(`<p>Mois par mois, selon la date de règlement : ce que la banque a prélevé pour les cartes, face aux achats
          détaillés qu'elle a réglés ce mois-là. Un écart nul : le détail reconstitue exactement le règlement. Survole un
          mois pour lire chaque carte.</p>`)}
        ${rapprochement(v.rapprochement, v.cartes)}</section>
      <section class="card tb-carte"><h2>Achats mois par mois</h2>
        ${lire(`<p>Une pile par mois (date de l'achat), une couleur par carte. Survole un mois pour lire ses montants.</p>`)}
        <ul class="lg-legende" id="ca-legende"></ul>
        <div class="ca-g-mois" id="ca-g-mois"></div></section>
      <section class="card tb-carte"><h2>Par catégorie</h2>
        ${lire(`<p>Toutes cartes confondues, les ${CATEGORIES_MONTREES} catégories les plus lourdes ; les autres sont réunies en
          « Autres », en gris.</p>`)}
        <div class="ca-g-categories" id="ca-g-categories"></div></section>
      <section class="card tb-carte"><h2>Par sous-catégorie</h2>
        ${lire(`<p>Des plus lourdes aux plus légères, toutes cartes confondues ; la part est celle du total de l'année.</p>`)}
        ${sousCategories(v.par_sous_categorie)}</section>
    </div>`;
  brancher(conteneur);
  const p = G.palette();
  conteneur.querySelector("#ca-legende").innerHTML = v.cartes.map((c, k) => `<li><span class="lg-pastille" style="background:${couleurCarte(p, k)}"></span>
    ${echapper(c)} <span class="montant">${euros(v.par_mois.reduce((s, m) => s + m.par_carte[c], 0))}</span></li>`).join("");
  if (v.par_mois.some((m) => m.total)) grapheDesMois(conteneur.querySelector("#ca-g-mois"), v.par_mois, v.cartes, p);
  else conteneur.querySelector("#ca-g-mois").outerHTML = `<p class="tb-vide">Aucun achat en ${annee}.</p>`;
  if (v.par_categorie.lignes.some((l) => l.total > 0)) grapheDesCategories(conteneur.querySelector("#ca-g-categories"), v.par_categorie, p);
  else conteneur.querySelector("#ca-g-categories").outerHTML = `<p class="tb-vide">Aucun achat en ${annee}.</p>`;
}

// ------------------------------------------------------------------ PayPal
function tuiles(s) {
  const t = (titre, valeur, note, id = "") => `<div class="tb-tuile"${id ? ` id="${id}"` : ""}><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return `<div class="tb-tuiles" id="pp-tuiles">
    ${t("Achats", `<span class="montant">${euros(s.total_achats)}</span>`, pluriel(s.achats, "achat", "achats"))}
    ${t("Prélèvements bancaires", s.prelevements.toLocaleString("fr-FR"), `${pluriel(s.apparies, "retrouvé", "retrouvés")} au relevé de la banque`)}
    ${t("Pas encore à la banque", s.non_apparies ? `<span class="ca-ecart">${icone("warning")}${s.non_apparies}</span>` : "0",
    s.non_apparies ? "prélèvement non retrouvé au relevé" : "tout est rapproché")}
    ${t("Remboursements", `<span class="montant">${euros(s.remboursements)}</span>`, "reçus sur PayPal")}
  </div>`;
}

function banque(l) {
  if (l.nature !== PRELEVEMENT) return '<span class="an-zero">–</span>';
  if (!l.apparie) return `<span class="ca-ecart">${icone("clock")}pas encore au relevé bancaire</span>`;
  const mois = Number(l.correspondance_date.slice(5, 7));
  const lien = `#/journal?${new URLSearchParams({ texte: l.marchand || "PAYPAL", mois })}`;
  const ecartJours = l.ecart_jours === null || l.ecart_jours === undefined ? "" : ` <small class="pp-jours">J+${l.ecart_jours}</small>`;
  return `<a href="${lien}" title="Voir l'opération au journal">${dateCourte(l.correspondance_date)}</a>${ecartJours}`;
}

async function vuePaypal(conteneur, annee, nature) {
  const r = await api.get(`/api/paypal?${new URLSearchParams({ annee, nature: nature || "" })}`);
  const choix = [["", "Toutes les natures"], ...r.natures.map((n) => [n, n])]
    .map(([v, libelle]) => `<option value="${echapper(v)}"${v === (nature || "") ? " selected" : ""}>${echapper(libelle)}</option>`).join("");
  const lignes = r.lignes.map((l) => `<tr>
      <td>${dateCourte(l.date)}<small class="pp-heure">${echapper((l.heure || "").slice(0, 5))}</small></td>
      <td class="pp-marchand">${echapper(l.marchand || "–")}</td>
      <td class="num"><span class="montant ${l.montant > 0 ? "revenu" : ""}">${euros(l.montant)}</span></td>
      <td class="pp-nature">${echapper(l.nature)}</td>
      <td class="pp-classe">${echapper([l.categorie, l.sous_categorie].filter(Boolean).join(" · ") || "–")}</td>
      <td>${banque(l)}</td></tr>`).join("");
  conteneur.innerHTML = `
    <div class="head"><div><h1>Cartes & PayPal</h1>
      <div class="head-sub">Le relevé PayPal de ${annee} : ${pluriel(r.lignes.length, "ligne", "lignes")}${nature ? ` « ${echapper(nature)} »` : ""},
        les plus récentes d'abord.</div></div>
      <div class="head-tools">${choixDeLaVue("paypal")}</div></div>
    ${tuiles(r.synthese)}
    <section class="card tb-carte"><h2>Relevé</h2>
      ${lire(`<p>Un achat PayPal est réglé par un prélèvement bancaire, en général un ou deux jours plus tard. Pécule
        retrouve ce prélèvement au journal : sa date bancaire, l'écart en jours (J+n) et un lien vers l'opération. Un
        prélèvement « pas encore au relevé bancaire » attend le prochain import du compte.</p>`)}
      <div class="pp-natures" id="pp-natures"><label>Nature <select>${choix}</select></label></div>
      <div class="cp-defile"><table class="table pp-table" id="pp-table">
        <thead><tr><th scope="col">Date</th><th scope="col">Marchand</th>
          <th scope="col" class="num">Montant</th><th scope="col">Nature</th><th scope="col">Catégorie</th><th scope="col">À la banque</th></tr></thead>
        <tbody>${lignes || `<tr><td colspan="6" class="tb-vide">Aucune ligne PayPal${nature ? " de cette nature" : ""} en ${annee}.</td></tr>`}</tbody>
      </table></div></section>`;
  brancher(conteneur);
  conteneur.querySelector("#pp-natures select").addEventListener("change", (e) => {
    location.hash = adresse(e.target.value ? { vue: "paypal", nature: e.target.value } : { vue: "paypal" });
  });
}

function brancher(conteneur) {
  conteneur.querySelectorAll("#ca-vues button").forEach((b) => b.addEventListener("click", () => {
    location.hash = adresse({ vue: b.dataset.vue });
  }));
}

export async function afficher(conteneur, parametres) {
  const vue = parametres.query.get("vue") === "paypal" ? "paypal" : "cartes";
  if (vue === "paypal") await vuePaypal(conteneur, parametres.annee, parametres.query.get("nature") || "");
  else await vueCartes(conteneur, parametres.annee);
}
