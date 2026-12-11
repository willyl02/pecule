// Le bilan du mois (spec lot 6 § 6.5) : l'analyse écrite par Claude, les chiffres face à « d'habitude », ce qui a
// bougé, besoin / envie / épargne, les plus grosses dépenses et le patrimoine. Vision budget, au dernier relevé.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const echec = (err) => api.toast(err.message, "erreur");

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

/** Le texte de Claude, tout échappé : une ligne vide sépare deux paragraphes, une ligne « - … » est un point de liste. */
export function texteEnHtml(texte) {
  return texte.split(/\n\s*\n/).map((bloc) => {
    const lignes = bloc.split("\n").map((l) => l.trim()).filter(Boolean);
    let html = "";
    let liste = [];
    let paragraphe = [];
    const fermer = () => {
      if (paragraphe.length) html += `<p>${paragraphe.map(echapper).join("<br>")}</p>`;
      if (liste.length) html += `<ul>${liste.map((l) => `<li>${echapper(l)}</li>`).join("")}</ul>`;
      paragraphe = [];
      liste = [];
    };
    for (const ligne of lignes) {
      if (/^[-•]\s+/.test(ligne)) {
        if (paragraphe.length) { const p = paragraphe; paragraphe = []; html += `<p>${p.map(echapper).join("<br>")}</p>`; }
        liste.push(ligne.replace(/^[-•]\s+/, ""));
      } else {
        if (liste.length) { html += `<ul>${liste.map((l) => `<li>${echapper(l)}</li>`).join("")}</ul>`; liste = []; }
        paragraphe.push(ligne);
      }
    }
    fermer();
    return html;
  }).join("");
}

function carteAnalyse(b) {
  if (b.analyse) {
    const quand = new Date(b.analyse.ecrit_le);
    const le = Number.isNaN(quand.getTime()) ? b.analyse.ecrit_le
      : `${quand.getDate() === 1 ? "1er" : quand.getDate()} ${MOIS[quand.getMonth()]} ${quand.getFullYear()}`;
    return `<section class="card tb-carte bi-analyse" id="bi-analyse"><h2>L'analyse de Claude</h2>
        <div class="bi-texte">${texteEnHtml(b.analyse.texte)}</div>
        <p class="bi-signature">Écrite par Claude le ${le}.
          <button type="button" class="btn-lien" data-action="supprimer-analyse">Supprimer l'analyse</button></p></section>`;
  }
  return `<section class="card tb-carte bi-analyse" id="bi-analyse"><h2>L'analyse de Claude</h2>
      <p class="an-note">${icone("info")}<span>Pas encore d'analyse pour ${nomMois(b.mois)}. Dans Claude Desktop, bouton
        <b>+</b> → <b>Pécule</b> → <b>Bilan du mois</b> ; ou demande : « Fais le bilan de ${nomMois(b.mois)} avec Pécule et
        enregistre-le ». Claude lit ce bilan, écrit son analyse et la range ici, pour vous deux. C'est la seule chose
        qu'il peut écrire dans Pécule.</span></p></section>`;
}

function tuiles(b) {
  const h = b.habitude;
  const c = b.chiffres;
  const tuile = (titre, valeur, habitude) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b><small>${h ? `d'habitude : ${habitude}` : "pas encore d'habitude (premier mois)"}</small></div>`;
  return `<section class="tb-tuiles" id="bi-tuiles" aria-label="Les chiffres du mois">
      ${tuile("Revenus", `<span class="montant">${euros(c.revenus)}</span>`, h && euros(h.revenus))}
      ${tuile("Dépenses", `<span class="montant">${euros(c.depenses)}</span>`, h && euros(h.depenses))}
      ${tuile("Solde du mois", `<span class="montant">${euros(c.solde, { signe: true })}</span>`, h && euros(h.solde, { signe: true }))}
      ${tuile("Taux d'épargne", pourcent(c.taux_epargne), h && pourcent(h.taux_epargne))}
    </section>`;
}

function carteEcarts(b) {
  const ligne = (x, sens) => `<tr><th scope="row">${echapper(x.sous_categorie || x.categorie)}<small>${echapper(x.sous_categorie ? x.categorie : "")}</small></th>
      <td><span class="bi-sens bi-${sens}">${icone("trend")}${sens === "hausse" ? "en hausse" : "en baisse"}</span></td>
      <td class="num montant">${euros(x.montant)}</td><td class="num montant">${euros(x.habitude)}</td>
      <td class="num"><b class="montant">${euros(x.ecart, { signe: true })}</b></td></tr>`;
  const lignes = [...b.ecarts.hausses.map((x) => ligne(x, "hausse")), ...b.ecarts.baisses.map((x) => ligne(x, "baisse"))].join("");
  const corps = !b.habitude ? '<p class="tb-vide">Premier mois du journal : rien à comparer.</p>'
    : lignes ? `<div class="cp-defile"><table class="table bi-table"><thead><tr><th scope="col">Sous-catégorie</th><th scope="col"></th>
        <th scope="col" class="num">Ce mois-ci</th><th scope="col" class="num">D'habitude</th><th scope="col" class="num">Écart</th></tr></thead>
        <tbody>${lignes}</tbody></table></div>`
      : '<p class="tb-vide">Rien n\'a bougé de plus de 10 € par rapport à d\'habitude.</p>';
  return `<section class="card tb-carte" id="bi-ecarts"><h2>Ce qui a bougé</h2>${corps}
      ${lire(`<p>Les dépenses de chaque sous-catégorie face à leur moyenne des douze mois d'avant (un mois sans dépense
        y compte pour 0) : les trois plus fortes hausses et les trois plus fortes baisses, à partir de 10 € d'écart.</p>`)}</section>`;
}

function legende(elements) {
  return `<ul class="lg-legende">${elements.map(([couleur, nom]) => `<li><span class="lg-pastille" style="background:${couleur}"></span>${echapper(nom)}</li>`).join("")}</ul>`;
}

function couleursNatures(p) {
  return { Besoin: p.series[0], Envie: p.series[1], "Épargne": p.series[2], "Non classé": p.muted };
}

function grapheNatures(el, n, p) {
  if (!el || typeof echarts === "undefined") return;
  const couleurs = couleursNatures(p);
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 4, bottom: 4, containLabel: true },
    tooltip: { ...G.bulleEuros(p), axisPointer: { type: "none" }, formatter: (liste) => [].concat(liste)
      .map((x) => `${echapper(x.seriesName)} : <b>${pourcent(x.value)}</b>`).join("<br>") },
    xAxis: { type: "value", min: 0, max: 1, interval: 0.25, splitLine: { show: false },
      axisLabel: { color: p.muted, fontSize: 12, formatter: (v) => `${Math.round(v * 100)} %` } },
    yAxis: { type: "category", data: ["Cible", "Ce mois-ci"], inverse: true, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: p.ink2, fontSize: 12.5 } },
    series: n.parts.map((x) => ({ type: "bar", name: x.nature, stack: "n", barWidth: 22, emphasis: { disabled: true },
      itemStyle: { color: couleurs[x.nature], borderColor: p.surface, borderWidth: 1 }, data: [x.cible ?? 0, x.part ?? 0] })),
  });
}

function carteNatures(b, p) {
  const couleurs = couleursNatures(p);
  const lignes = b.natures.parts.map((x) => `<tr><th scope="row">${echapper(x.nature)}</th><td class="num montant">${euros(x.montant)}</td>
      <td class="num">${pourcent(x.part)}</td><td class="num">${x.cible === null ? "–" : pourcent(x.cible)}</td></tr>`).join("");
  return `<section class="card tb-carte"><h2>Besoins, envies, épargne</h2>
      ${legende(b.natures.parts.map((x) => [couleurs[x.nature], x.nature]))}
      <div class="td-g-regle" id="bi-g-natures" role="img" aria-label="Besoins, envies et épargne du mois face à la cible"></div>
      <div class="cp-defile"><table class="table td-table"><thead><tr><th scope="col">Nature</th><th scope="col" class="num">Montant</th>
        <th scope="col" class="num">Part</th><th scope="col" class="num">Cible</th></tr></thead><tbody>${lignes}</tbody></table></div>
      ${lire("<p>Les dépenses du mois selon la nature de leur catégorie, face à la règle 50/30/20 (comme dans Tendances).</p>")}</section>`;
}

function carteGrosses(b) {
  const lignes = b.plus_grosses.map((x) => `<tr><td>${dateCourte(x.date)}</td><th scope="row">${echapper(x.libelle)}</th>
      <td>${echapper(x.categorie)}<small>${echapper(x.sous_categorie)}</small></td><td class="num"><b class="montant">${euros(x.montant)}</b></td></tr>`).join("");
  return `<section class="card tb-carte"><h2>Les plus grosses dépenses</h2>${lignes
    ? `<div class="cp-defile"><table class="table bi-table" id="bi-grosses"><thead><tr><th scope="col">Date</th><th scope="col">Libellé</th>
        <th scope="col">Catégorie</th><th scope="col" class="num">Montant</th></tr></thead><tbody>${lignes}</tbody></table></div>`
    : '<p class="tb-vide" id="bi-grosses">Aucune dépense ce mois-ci.</p>'}</section>`;
}

function cartePatrimoine(b) {
  const pa = b.patrimoine;
  return `<section class="card tb-carte" id="bi-patrimoine"><h2>Le patrimoine</h2>${pa
    ? `<p class="bi-patrimoine">Fin ${nomMois(b.mois)} : <b class="montant">${euros(pa.net)}</b>${pa.variation === null
      ? "" : `, soit <b class="montant">${euros(pa.variation, { signe: true })}</b> sur le mois`}.
      <a href="#/epargne">Le détail dans Épargne</a></p>`
    : '<p class="tb-vide">Pas de patrimoine calculé pour ce mois.</p>'}</section>`;
}

export async function afficher(conteneur, parametres) {
  const mois = parametres.query.get("mois");
  const b = await api.get(`/api/bilan${mois ? `?${new URLSearchParams({ mois })}` : ""}`);
  if (!b.mois) {
    conteneur.innerHTML = `<div class="bi-page"><div class="head"><div><h1>Bilan du mois</h1></div></div>
      <p class="msg">Pas encore d'opération : <a href="#/importer">importe un relevé</a> pour faire le bilan d'un mois.</p></div>`;
    return;
  }
  const p = G.palette();
  const options = b.disponibles.slice().reverse().map((m) => `<option value="${m}"${m === b.mois ? " selected" : ""}>${nomMois(m)}</option>`).join("");
  const fleche = (cible, nom, titre) => (cible ? `<button type="button" class="btn btn-ghost btn-icone" data-mois="${cible}" title="${titre}">${icone(nom, titre)}</button>`
    : `<button type="button" class="btn btn-ghost btn-icone" disabled title="${titre}">${icone(nom, titre)}</button>`);
  conteneur.innerHTML = `<div class="bi-page">
    <div class="head"><div><h1>Bilan du mois</h1><div class="head-sub">${nomMois(b.mois)}, en vision budget.</div></div>
      <div class="head-tools bi-choix">${fleche(b.precedent, "left", "Mois précédent")}
        <select id="bi-mois" aria-label="Mois du bilan">${options}</select>${fleche(b.suivant, "right", "Mois suivant")}</div></div>
    ${b.complet ? "" : `<p class="an-note">${icone("info")}<span>Mois en cours : chiffres au relevé du ${dateCourte(b.au)}.</span></p>`}
    ${carteAnalyse(b)}
    ${tuiles(b)}
    <div class="an-pile">${carteEcarts(b)}${carteNatures(b, p)}${carteGrosses(b)}${cartePatrimoine(b)}</div></div>`;
  grapheNatures(conteneur.querySelector("#bi-g-natures"), b.natures, p);
  const page = conteneur.querySelector(".bi-page");
  const aller = (m) => { location.hash = `#/bilan?${new URLSearchParams({ mois: m })}`; };
  page.addEventListener("click", async (ev) => {
    const nav = ev.target.closest("[data-mois]");
    if (nav) { aller(nav.dataset.mois); return; }
    if (!ev.target.closest("[data-action='supprimer-analyse']")) return;
    if (!confirm(`Supprimer l'analyse de ${nomMois(b.mois)} ? Claude pourra en écrire une nouvelle.`)) return;
    try {
      await api.del(`/api/bilan/${b.mois}/analyse`);
      api.toast("Analyse supprimée.", "ok");
      await afficher(conteneur, parametres);
    } catch (err) { echec(err); }
  });
  page.querySelector("#bi-mois").addEventListener("change", (ev) => aller(ev.target.value));
}
