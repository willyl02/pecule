// Mise en forme pour l'affichage : texte échappé, montants, dates.
const MILLIERS = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
let avecCentimes = true;

/** Préférence « centimes » de la personne connectée. */
export function reglerCentimes(oui) { avecCentimes = oui; }

export function echapper(texte) {
  return String(texte ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** 123456 → « 1 234,56 € » (espaces insécables) ; sans centimes si la personne l'a choisi. */
export function euros(centimes, { signe = false, centimes: forcer } = {}) {
  if (centimes === null || centimes === undefined) return "–";
  const garder = forcer ?? avecCentimes;
  const absolu = Math.abs(centimes);
  const entiers = garder ? Math.floor(absolu / 100) : Math.round(absolu / 100);
  let texte = MILLIERS.format(entiers).replace(/\s/g, " ");
  if (garder) texte += `,${String(absolu % 100).padStart(2, "0")}`;
  const prefixe = centimes < 0 ? "-" : (signe && centimes > 0 ? "+" : "");
  return `${prefixe}${texte} €`;
}

/** « 2026-03-05 » → « 05/03/2026 ». */
export function dateCourte(iso) {
  if (!iso) return "";
  const [a, m, j] = iso.slice(0, 10).split("-");
  return `${j}/${m}/${a}`;
}

/** Sans accents ni majuscules, pour chercher. */
export function plier(texte) {
  return String(texte ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}
