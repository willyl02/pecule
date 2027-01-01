// Le registre des cartes (spec lot 7 § 6.1) : chaque carte sait charger ses données et se dessiner dans l'élément
// qu'on lui donne. Sa page d'origine et le Tableau de bord appellent la même fonction : une copie ne peut pas
// diverger de l'original.
//
// Carte = { id, titre, page, largeur: "pleine" | "deux-tiers" | "moitie" | "tiers", cadre?: boolean (false : la
//           carte dessine son propre cadre), afficher(corps, ctx): Promise<void> }
// Contexte = { annee, page (celle qui affiche), query (les paramètres de son adresse), copie (la carte est hors de sa
//            page : elle ignore alors `query`), charger(url), recharger() } ; sur le Tableau de bord (lot 9), chaque
//            tuile ajoute { tuile, reglages, titre, regler() } (regler : ouvre sa roue crantée).
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

const CARTES = new Map();
const NOMS_PAGES = {
  "tableau-de-bord": "le Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "le Bilan", epargne: "Épargne", patrimoine: "Patrimoine", prevision: "la Prévision",
  credits: "Crédits", rappels: "Rappels",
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

/** Le cadre d'une carte : son titre (ou celui choisi pour sa tuile), son corps, et pour une copie le lien vers sa
 * page d'origine. Une carte sans cadre n'a de titre que s'il a été choisi (un `h2.tuile-titre` au-dessus du corps). */
export function cadre(c, { copie = false, titre = "" } = {}) {
  const lien = copie && c.page ? `<a class="carte-origine" href="#/${c.page}">Ouvrir dans ${echapper(nomPage(c.page))}</a>` : "";
  if (!c.cadre) {
    return `<div class="carte-cadre carte-${c.largeur} carte-nue" data-carte="${c.id}">${titre ? `<h2 class="tuile-titre">${echapper(titre)}</h2>` : ""}<div class="carte-corps"></div>${lien}</div>`;
  }
  return `<section class="card tb-carte carte-cadre carte-${c.largeur}${c.classe ? ` ${c.classe}` : ""}" data-carte="${c.id}"><h2${
    titre ? ' class="tuile-titre"' : ""}>${echapper(titre || c.titre)}</h2>
    <div class="carte-corps"></div>${lien}</section>`;
}

/** Dessine les tuiles du Tableau de bord dans `conteneur` : une `div.tuile` par tuile (largeur `--w` en douzièmes,
 * hauteur `--h` en rangées, 0 : automatique), qui contient le cadre de sa carte. Un type inconnu du registre est
 * sauté ; une carte en erreur le dit dans son cadre sans empêcher les autres. */
export async function afficherTuiles(conteneur, tuiles, ctx) {
  const liste = tuiles.filter((t) => carte(t.type));
  conteneur.innerHTML = liste.map((t) => {
    const c = carte(t.type);
    // la roue crantée (0.10.7), posée tout de suite : elle répond avant que les cartes aient fini de se dessiner
    const roue = ctx.regler ? `<button type="button" class="tuile-roue" data-roue aria-label="Régler la tuile « ${echapper(t.titre || c.titre)} »"
      title="Régler la tuile (titre, réglages, largeur, hauteur)">${icone("settings")}</button>` : "";
    return `<div class="tuile${t.h ? " tuile-fixe" : ""}" data-tuile="${t.id}" data-carte="${t.type}" data-w="${t.w}" style="--w:${t.w};--h:${t.h}">${
      cadre(c, { copie: c.page !== ctx.page, titre: t.titre })}${roue}</div>`;
  }).join("");
  await Promise.all(liste.map(async (t) => {
    const c = carte(t.type);
    const corps = conteneur.querySelector(`[data-tuile="${t.id}"] .carte-corps`);
    try {
      await c.afficher(corps, { ...ctx, copie: c.page !== ctx.page, tuile: t, reglages: t.reglages || {},
        titre: t.titre || c.titre, regler: () => ctx.regler?.(t) });
    } catch (err) {
      corps.innerHTML = `<p class="msg">Cette carte n'a pas pu s'afficher : ${echapper(err.message)}</p>`;
    }
  }));
}

/** Les éditeurs de la roue crantée, par genre de réglage : (bloc, réglage, valeur) → { valeur() }. Les cartes qui ont
 * des réglages propres y ajoutent le leur (« chiffres » des Indicateurs, éléments des tuiles libres). */
export const EDITEURS_REGLAGES = {
  choix(bloc, r, valeur) {
    bloc.innerHTML = `<label class="champ">${echapper(r.libelle)} <select name="${r.cle}">${r.options.map(([v, l]) =>
      `<option value="${v}"${v === valeur ? " selected" : ""}>${echapper(l)}</option>`).join("")}</select></label>`;
    return { valeur: () => bloc.querySelector("select").value };
  },
};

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
