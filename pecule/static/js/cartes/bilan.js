// Les cartes du Bilan qui peuvent être copiées sur le Tableau de bord (spec lot 7 § 6.1) : l'analyse de Claude
// (spec lot 6 § 6.6) et « Ce qui a bougé ». Dans le Bilan, le mois de la page ; en copie, le dernier mois complet,
// nommé dans la carte.
import * as api from "../api.js";
import { MOIS, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

/** Le bilan que montrent les cartes : le mois de la page, ou le mois par défaut pour une copie. */
export function donneesBilan(ctx) {
  const mois = ctx.copie ? null : ctx.query.get("mois");
  return ctx.charger(`/api/bilan${mois ? `?${new URLSearchParams({ mois })}` : ""}`);
}

const titre = (texte, b, copie) => `${texte}${copie ? ` — ${nomMois(b.mois)}` : ""}`;
const sansOperation = '<p class="tb-vide">Pas encore d\'opération : rien à montrer.</p>';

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

function carteAnalyse(b, copie = false) {
  if (b.analyse) {
    const quand = new Date(b.analyse.ecrit_le);
    const le = Number.isNaN(quand.getTime()) ? b.analyse.ecrit_le
      : `${quand.getDate() === 1 ? "1er" : quand.getDate()} ${MOIS[quand.getMonth()]} ${quand.getFullYear()}`;
    return `<section class="card tb-carte bi-analyse" id="bi-analyse"><h2>${titre("L'analyse de Claude", b, copie)}</h2>
        <div class="bi-texte">${texteEnHtml(b.analyse.texte)}</div>
        <p class="bi-signature">Écrite par Claude le ${le}.
          <button type="button" class="btn-lien" data-action="supprimer-analyse">Supprimer l'analyse</button></p></section>`;
  }
  return `<section class="card tb-carte bi-analyse" id="bi-analyse"><h2>${titre("L'analyse de Claude", b, copie)}</h2>
      <p class="an-note">${icone("info")}<span>Pas encore d'analyse pour ${nomMois(b.mois)}. Dans Claude Desktop, bouton
        <b>+</b> → <b>Pécule</b> → <b>Bilan du mois</b> ; ou demande : « Fais le bilan de ${nomMois(b.mois)} avec Pécule et
        enregistre-le ». Claude lit ce bilan, écrit son analyse et la range ici, pour vous deux. Avec les crédits qu'on lui
        demande d'enregistrer, c'est tout ce qu'il peut écrire dans Pécule.</span></p></section>`;
}

function carteEcarts(b, copie = false) {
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
  return `<section class="card tb-carte" id="bi-ecarts"><h2>${titre("Ce qui a bougé", b, copie)}</h2>${corps}
      ${lire(`<p>Les dépenses de chaque sous-catégorie face à leur moyenne des douze mois d'avant (un mois sans dépense
        y compte pour 0) : les trois plus fortes hausses et les trois plus fortes baisses, à partir de 10 € d'écart.</p>`)}</section>`;
}

enregistrer({
  id: "analyse-claude", titre: "L'analyse de Claude", page: "bilan", cadre: false,
  async afficher(corps, ctx) {
    const b = await donneesBilan(ctx);
    if (!b.mois) { corps.innerHTML = `<section class="card tb-carte"><h2>L'analyse de Claude</h2>${sansOperation}</section>`; return; }
    corps.innerHTML = carteAnalyse(b, ctx.copie);
    corps.addEventListener("click", async (ev) => {
      if (!ev.target.closest("[data-action='supprimer-analyse']")) return;
      if (!confirm(`Supprimer l'analyse de ${nomMois(b.mois)} ? Claude pourra en écrire une nouvelle.`)) return;
      try {
        await api.del(`/api/bilan/${b.mois}/analyse`);
        api.toast("Analyse supprimée.", "ok");
        await ctx.recharger();
      } catch (err) { api.toast(err.message, "erreur"); }
    });
  },
});

enregistrer({
  id: "ce-qui-a-bouge", titre: "Ce qui a bougé", page: "bilan", cadre: false,
  async afficher(corps, ctx) {
    const b = await donneesBilan(ctx);
    corps.innerHTML = b.mois ? carteEcarts(b, ctx.copie)
      : `<section class="card tb-carte"><h2>Ce qui a bougé</h2>${sansOperation}</section>`;
  },
});
