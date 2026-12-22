// La navigation d'un mois à l'autre dans une carte : ‹ décembre 2026 ›, et « Aujourd'hui » quand on s'en éloigne.
import { MOIS } from "../format.js";
import { icone } from "../icones.js";

export const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];

/** « 2026-12 » → « décembre 2026 ». */
export const nomMois = (m) => (m ? `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}` : "");

export function decalerMois(m, n) {
  const t = Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - 1 + n;
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`;
}

/** Les flèches autour de `libelle` ; `retour` : le texte du bouton qui ramène au départ (vide : pas de bouton). */
export function navMois(libelle, retour = "", quoi = "Mois") {
  const b = (n, texte, sens) => `<button type="button" class="tb-nav-btn" data-nav="${n}" aria-label="${texte}">${icone(sens)}</button>`;
  const f = quoi === "Année" ? ["Année précédente", "Année suivante"] : ["Mois précédent", "Mois suivant"];
  return `<span class="tb-nav">${b(-1, f[0], "left")}<span class="tb-nav-libelle" aria-live="polite">${libelle}</span>${b(1, f[1], "right")}
    ${retour ? `<button type="button" class="tb-nav-retour" data-nav="0">${retour}</button>` : ""}</span>`;
}
