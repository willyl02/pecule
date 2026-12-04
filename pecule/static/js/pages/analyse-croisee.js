// Analyse : catégories × mois et leur carte de chaleur, classement des sous-catégories, détail d'une catégorie
// (docs/reference/analyse.md § 1). Vision budget, année choisie ; le type et la catégorie sont dans l'adresse.
// Le fichier ne s'appelle pas analyse.js : les bloqueurs de publicité bloquent ce nom de script (voir app.js).
import * as api from "../api.js";
import { MOIS, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const TYPES = [["Dépense", "Dépenses"], ["Revenu", "Revenus"], ["Tous", "Tout"]];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const PREMIERES = 15;   // sous-catégories montrées d'emblée ; les suivantes sous « Les N suivantes »

const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const adresse = (page, params) => `#/${page}?${new URLSearchParams(params)}`;
const montant = (v) => (v ? `<span class="montant">${euros(v)}</span>` : '<span class="an-zero">–</span>');
const pluriel = (n, un, plusieurs) => `${n} ${n > 1 ? plusieurs : un}`;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function choixDuType(type) {
  const boutons = TYPES.map(([t, libelle]) => `<button type="button" data-type="${t}" aria-pressed="${t === type}">${libelle}</button>`);
  return `<div class="segmented" id="an-type" role="group" aria-label="Opérations analysées">${boutons.join("")}</div>`;
}

function brancherType(conteneur, categorie) {
  conteneur.querySelectorAll("#an-type button").forEach((b) => b.addEventListener("click", () => {
    location.hash = adresse("analyse", categorie ? { type: b.dataset.type, categorie } : { type: b.dataset.type });
  }));
}

/** Petite courbe des douze mois, sans axe ; un point sur le mois le plus haut. */
function allure(mois, nom) {
  const L = 84, H = 22, m = 2;
  const haut = Math.max(...mois);
  if (haut <= 0) return "";
  const x = (i) => m + (i * (L - 2 * m)) / 11;
  const y = (v) => H - m - (Math.max(v, 0) * (H - 2 * m)) / haut;
  const trace = mois.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");
  const pic = mois.indexOf(haut);
  return `<svg viewBox="0 0 ${L} ${H}" role="img" aria-label="${echapper(`${nom} : le plus haut en ${MOIS[pic]}`)}">
    <path d="${trace}" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${x(pic).toFixed(1)}" cy="${y(haut).toFixed(1)}" r="2.2" fill="currentColor"/></svg>`;
}

/** Mélange deux couleurs « #rrggbb » : t = 0 donne a, t = 1 donne b. */
function melanger(a, b, t) {
  const rvb = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const [ca, cb] = [rvb(a), rvb(b)];
  return `#${ca.map((v, i) => Math.round(v + (cb[i] - v) * t).toString(16).padStart(2, "0")).join("")}`;
}

function bulleSimple(p) {
  return { ...G.bulleEuros(p), trigger: "item", axisPointer: undefined };
}

// ------------------------------------------------------------------ vue d'ensemble
function tableau(croise, type) {
  const visibles = croise.lignes.filter((l) => l.total !== 0);
  const lignes = visibles.map((l) => `<tr>
      <th scope="row"><a href="${adresse("analyse", { type, categorie: l.categorie })}">${echapper(l.categorie)}</a></th>
      ${l.mois.map((v) => `<td class="num">${montant(v)}</td>`).join("")}
      <td class="num"><b class="montant">${euros(l.total)}</b></td>
      <td class="num montant">${euros(l.moyenne)}</td>
      <td class="num">${pourcent(l.part)}</td>
      <td class="an-allure">${allure(l.mois, l.categorie)}</td>
    </tr>`).join("");
  const pied = `<tr><th scope="row">Total</th>${croise.mois_totaux.map((v) => `<td class="num">${montant(v)}</td>`).join("")}
      <td class="num montant">${euros(croise.total)}</td><td class="num montant">${euros(croise.moyenne)}</td>
      <td class="num">${croise.total ? pourcent(1) : "–"}</td><td></td></tr>`;
  const masquees = croise.lignes.length - visibles.length;
  return {
    visibles,
    html: `<div class="cp-defile"><table class="table an-table" id="an-table">
        <thead><tr><th scope="col">Catégorie</th>${MOIS_COURTS.map((m) => `<th scope="col" class="num">${m}</th>`).join("")}
          <th scope="col" class="num">Total</th><th scope="col" class="num">Moyenne</th><th scope="col" class="num">Part</th>
          <th scope="col">Allure</th></tr></thead>
        <tbody>${lignes || `<tr><td colspan="17" class="tb-vide">Aucun montant en ${croise.annee ?? ""}.</td></tr>`}</tbody>
        <tfoot>${pied}</tfoot></table></div>
      <p class="an-note" id="an-vides">${masquees ? `${pluriel(masquees, "catégorie sans montant", "catégories sans montant")}, masquée${masquees > 1 ? "s" : ""}.`
        : "Toutes les catégories ont un montant."}</p>
      ${croise.hors_liste ? `<p class="an-note an-hors-liste" id="an-hors-liste">${icone("warning")}<span>Hors liste :
        <b class="montant">${euros(croise.hors_liste)}</b> d'opérations dont la catégorie n'est pas (ou plus) dans tes
        catégories. Elles ne comptent pas dans les totaux ci-dessus.</span></p>` : ""}`,
  };
}

function classement(sc, type) {
  const max = sc.lignes[0]?.montant || 0;
  const li = (l, i) => {
    const params = { categorie: l.categorie, sous_categorie: l.sous_categorie };
    if (type !== "Tous") params.type = type;
    return `<li>
      <span class="an-rang">${i + 1}</span>
      <span class="an-nom"><a href="${adresse("explorateur", params)}">${echapper(l.sous_categorie)}</a><small>${echapper(l.categorie)}</small></span>
      <span class="an-barre" aria-hidden="true"><span style="width:${max ? (100 * l.montant) / max : 0}%"></span></span>
      <span class="montant">${euros(l.montant)}</span>
      <span class="an-part">${pourcent(l.part)}</span>
    </li>`;
  };
  const premieres = sc.lignes.slice(0, PREMIERES).map(li).join("");
  const suivantes = sc.lignes.slice(PREMIERES);
  return `<ol class="an-sous" id="an-sous">${premieres || '<li class="tb-vide">Aucune sous-catégorie chiffrée.</li>'}</ol>
    ${suivantes.length ? `<details class="an-suite"><summary>${suivantes.length > 1 ? `Les ${suivantes.length} suivantes` : "La suivante"}</summary>
      <ol class="an-sous" start="${PREMIERES + 1}">${suivantes.map((l, i) => li(l, i + PREMIERES)).join("")}</ol></details>` : ""}
    ${sc.sans_sous_categorie ? `<p class="an-note">Sans sous-catégorie : <span class="montant">${euros(sc.sans_sous_categorie)}</span>.</p>` : ""}`;
}

function carteDeChaleur(el, visibles) {
  const p = G.palette();
  const donnees = [];
  visibles.forEach((l, j) => l.mois.forEach((v, i) => { if (v > 0) donnees.push([i, j, v]); }));
  const haut = Math.max(0, ...donnees.map((d) => d[2]));
  el.style.height = `${Math.max(visibles.length, 1) * 28 + 84}px`;
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 10, top: 6, bottom: 46, containLabel: true },
    tooltip: {
      ...bulleSimple(p),
      formatter: (x) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(visibles[x.value[1]].categorie)} · ${MOIS[x.value[0]]}</div>
        <b style="font-weight:600">${echapper(euros(x.value[2]))}</b>`,
    },
    xAxis: { ...G.axeCategories(p, MOIS_COURTS), position: "top", splitArea: { show: false } },
    yAxis: { ...G.axeCategories(p, visibles.map((l) => l.categorie)), inverse: true, axisLine: { show: false } },
    visualMap: {
      min: 0, max: haut || 1, calculable: false, orient: "horizontal", left: 0, bottom: 0, itemWidth: 10, itemHeight: 160,
      text: [euros(haut, { centimes: false }), "0 €"], textGap: 8, textStyle: { color: p.muted, fontSize: 12 },
      inRange: { color: [melanger(p.surface, p.entree, 0.1), melanger(p.surface, p.entree, 0.55), p.entree] },
    },
    series: [{
      type: "heatmap", name: "Montant", data: donnees,
      itemStyle: { borderColor: p.surface, borderWidth: 2, borderRadius: 3 }, emphasis: { disabled: true },
    }],
  });
}

async function vueEnsemble(conteneur, annee, type) {
  const r = await api.get(`/api/analyse?${new URLSearchParams({ annee, type })}`);
  const libelle = TYPES.find(([t]) => t === type)[1].toLowerCase();
  const t = tableau({ ...r.croise, annee }, type);
  conteneur.innerHTML = `
    <div class="head"><div><h1>Analyse</h1>
      <div class="head-sub">Les ${type === "Tous" ? "opérations" : libelle} de ${annee}, catégorie par catégorie et mois par mois
        (vision budget) : <b class="montant">${euros(r.croise.total)}</b>, soit <span class="montant">${euros(r.croise.moyenne)}</span> par mois.</div></div>
      <div class="head-tools">${choixDuType(type)}</div></div>
    <div class="an-pile">
      <section class="card tb-carte"><h2>Catégories × mois</h2>
        ${lire(`<p>Une ligne par catégorie qui a un montant cette année, dans l'ordre de tes catégories. La part est celle
          du total de l'année ; l'allure montre les douze mois, le point marque le mois le plus haut. Clique une catégorie
          pour voir ses sous-catégories mois par mois.</p>`)}
        ${t.html}</section>
      <section class="card tb-carte"><h2>Carte de chaleur</h2>
        ${lire(`<p>Plus la case est foncée, plus le mois a pesé pour la catégorie. Une case vide : rien ce mois-là.
          Survole une case pour lire son montant.</p>`)}
        <div class="cp-defile"><div class="an-chaleur" id="an-chaleur"></div></div></section>
      <section class="card tb-carte"><h2>Sous-catégories, des plus lourdes aux plus légères</h2>
        ${lire(`<p>Toutes catégories confondues. La barre compare chaque sous-catégorie à la plus lourde ; la part est celle
          du total de l'année. Clique une sous-catégorie pour retrouver ses opérations dans l'explorateur.</p>`)}
        ${classement(r.sous_categories, type)}</section>
    </div>`;
  brancherType(conteneur);
  if (t.visibles.length) carteDeChaleur(conteneur.querySelector("#an-chaleur"), t.visibles);
  else conteneur.querySelector("#an-chaleur").outerHTML = `<p class="tb-vide">Rien à montrer en ${annee}.</p>`;
}

// ------------------------------------------------------------------ détail d'une catégorie
function barresDuDetail(el, lignes, p) {
  const chiffrees = lignes.map((l, i) => ({ ...l, i })).filter((l) => l.total > 0);
  const lourdes = [...chiffrees].sort((a, b) => b.total - a.total || a.i - b.i).slice(0, 5).sort((a, b) => a.i - b.i);
  const retenues = new Set(lourdes.map((l) => l.i));
  const reste = chiffrees.filter((l) => !retenues.has(l.i));
  // la couleur suit la sous-catégorie (son rang dans tes sous-catégories), jamais son poids
  const groupes = lourdes.map((l, k) => ({ nom: l.sous_categorie, mois: l.mois, total: l.total, couleur: p.series[k] }));
  if (reste.length) {
    groupes.push({ nom: "Autres", mois: MOIS.map((_, m) => reste.reduce((s, l) => s + l.mois[m], 0)),
      total: reste.reduce((s, l) => s + l.total, 0), couleur: p.muted });
  }
  // le haut de chaque pile est arrondi ; un liseré de la couleur du fond sépare les segments
  const sommet = MOIS.map((_, m) => groupes.reduce((dernier, g, k) => (g.mois[m] > 0 ? k : dernier), -1));
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    tooltip: G.bulleEuros(p, { titre: (t) => MOIS[MOIS_COURTS.indexOf(t)] || t }),
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: G.axeEuros(p),
    series: groupes.map((g, k) => ({
      type: "bar", name: g.nom, stack: "detail", barMaxWidth: 26, emphasis: { disabled: true },
      itemStyle: { color: g.couleur, borderColor: p.surface, borderWidth: 1 },
      data: g.mois.map((v, m) => (sommet[m] === k ? { value: v, itemStyle: { borderRadius: [4, 4, 0, 0] } } : v)),
    })),
  });
  return groupes;
}

async function vueDetail(conteneur, annee, type, categorie) {
  const d = await api.get(`/api/analyse/categorie?${new URLSearchParams({ annee, type, categorie })}`);
  const visibles = d.lignes.filter((l) => l.total !== 0);
  const masquees = d.lignes.length - visibles.length;
  const libelle = TYPES.find(([t]) => t === type)[1].toLowerCase();
  const ligne = (l) => `<tr><th scope="row">${echapper(l.sous_categorie)}</th>
      ${l.mois.map((v) => `<td class="num">${montant(v)}</td>`).join("")}
      <td class="num"><b class="montant">${euros(l.total)}</b></td>
      <td class="num montant">${euros(l.moyenne)}</td><td class="num">${pourcent(l.part)}</td></tr>`;
  conteneur.innerHTML = `
    <div class="head"><div><h1>${echapper(categorie)}</h1>
      <div class="head-sub">Les ${type === "Tous" ? "opérations" : libelle} de la catégorie en ${annee}, sous-catégorie par
        sous-catégorie : <b class="montant">${euros(d.total)}</b>.</div></div>
      <div class="head-tools"><a class="btn btn-ghost" id="an-retour" href="${adresse("analyse", { type })}">${icone("left")}Toutes les catégories</a>
        ${choixDuType(type)}</div></div>
    <div class="an-pile">
      <section class="card tb-carte"><h2>Mois par mois</h2>
        ${lire(`<p>Une pile par mois : les cinq sous-catégories les plus lourdes de l'année, chacune dans sa couleur, et
          le reste réuni en « Autres », en gris. Survole un mois pour lire ses montants.</p>`)}
        <ul class="lg-legende" id="an-legende"></ul>
        <div class="an-g-detail" id="an-g-detail"></div></section>
      <section class="card tb-carte"><h2>Sous-catégories</h2>
        <div class="cp-defile"><table class="table an-table" id="an-detail-table">
          <thead><tr><th scope="col">Sous-catégorie</th>${MOIS_COURTS.map((m) => `<th scope="col" class="num">${m}</th>`).join("")}
            <th scope="col" class="num">Total</th><th scope="col" class="num">Moyenne</th><th scope="col" class="num">Part</th></tr></thead>
          <tbody>${visibles.map(ligne).join("") || `<tr><td colspan="16" class="tb-vide">Aucun montant en ${annee} pour cette catégorie.</td></tr>`}</tbody>
          <tfoot><tr><th scope="row">Total</th>${d.mois_totaux.map((v) => `<td class="num">${montant(v)}</td>`).join("")}
            <td class="num montant">${euros(d.total)}</td><td class="num montant">${euros(Math.round(d.total / 12))}</td><td></td></tr></tfoot>
        </table></div>
        ${masquees ? `<p class="an-note">${pluriel(masquees, "sous-catégorie sans montant, masquée", "sous-catégories sans montant, masquées")}.</p>` : ""}
      </section>
    </div>`;
  brancherType(conteneur, categorie);
  const el = conteneur.querySelector("#an-g-detail");
  if (!visibles.some((l) => l.total > 0)) {
    el.outerHTML = `<p class="tb-vide">Rien à montrer en ${annee}.</p>`;
    return;
  }
  const groupes = barresDuDetail(el, d.lignes, G.palette());
  conteneur.querySelector("#an-legende").innerHTML = groupes.map((g) => `<li><span class="lg-pastille" style="background:${g.couleur}"></span>
    ${echapper(g.nom)} <span class="montant">${euros(g.total)}</span></li>`).join("");
}

export async function afficher(conteneur, parametres) {
  const demande = parametres.query.get("type");
  const type = TYPES.some(([t]) => t === demande) ? demande : "Dépense";
  const categorie = parametres.query.get("categorie");
  if (categorie) await vueDetail(conteneur, parametres.annee, type, categorie);
  else await vueEnsemble(conteneur, parametres.annee, type);
}
