// Le registre des cartes (spec lot 7 § 6.1) : chaque carte sait charger ses données et se dessiner dans l'élément
// qu'on lui donne. Sa page d'origine et le Tableau de bord appellent la même fonction : une copie ne peut pas
// diverger de l'original.
//
// Carte = { id, titre, page, largeur: "pleine" | "deux-tiers" | "moitie" | "tiers", cadre?: boolean (false : la
//           carte dessine son propre cadre), afficher(corps, ctx): Promise<void> }
// Contexte = { annee, page (celle qui affiche), query (les paramètres de son adresse), copie (la carte est hors de sa
//            page : elle ignore alors `query`), charger(url), recharger() }
import * as api from "../api.js";
import { echapper } from "../format.js";

const CARTES = new Map();
const NOMS_PAGES = {
  "tableau-de-bord": "le Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "le Bilan", epargne: "Épargne", prevision: "la Prévision",
};

export function enregistrer(carte) {
  CARTES.set(carte.id, { largeur: "pleine", cadre: true, ...carte });
}

export function carte(id) {
  return CARTES.get(id);
}

export function cartesDe(page) {
  return [...CARTES.values()].filter((c) => c.page === page);
}

export function toutes() {
  return [...CARTES.values()];
}

/** Le contexte d'un affichage : une même adresse n'est chargée qu'une fois pour toutes les cartes. */
export function contexte({ annee, page, query = new URLSearchParams(), recharger = async () => {} }) {
  const memo = new Map();
  return {
    annee, page, query, copie: false, recharger,
    charger(url) {
      if (!memo.has(url)) memo.set(url, api.get(url));
      return memo.get(url);
    },
  };
}

export function nomPage(page) {
  return NOMS_PAGES[page] || page;
}

/** Le cadre d'une carte : son titre, son corps, et pour une copie le lien vers sa page d'origine. */
export function cadre(c, { copie = false } = {}) {
  const lien = copie ? `<a class="carte-origine" href="#/${c.page}">Ouvrir dans ${echapper(nomPage(c.page))}</a>` : "";
  if (!c.cadre) {
    return `<div class="carte-cadre carte-${c.largeur} carte-nue" data-carte="${c.id}"><div class="carte-corps"></div>${lien}</div>`;
  }
  return `<section class="card tb-carte carte-cadre carte-${c.largeur}${c.classe ? ` ${c.classe}` : ""}" data-carte="${c.id}"><h2>${echapper(c.titre)}</h2>
    <div class="carte-corps"></div>${lien}</section>`;
}

/** Dessine les cartes `ids` dans `conteneur`, dans l'ordre ; une carte inconnue est sautée, une carte en erreur
 * le dit dans son cadre sans empêcher les autres. */
export async function afficherCartes(conteneur, ids, ctx) {
  const liste = ids.map(carte).filter(Boolean);
  conteneur.innerHTML = liste.map((c) => cadre(c, { copie: c.page !== ctx.page })).join("");
  await Promise.all(liste.map(async (c) => {
    const corps = conteneur.querySelector(`[data-carte="${c.id}"] .carte-corps`);
    try {
      await c.afficher(corps, { ...ctx, copie: c.page !== ctx.page });
    } catch (err) {
      corps.innerHTML = `<p class="msg">Cette carte n'a pas pu s'afficher : ${echapper(err.message)}</p>`;
    }
  }));
}
