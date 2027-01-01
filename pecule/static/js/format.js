// Mise en forme pour l'affichage : texte échappé, montants, dates.
const MILLIERS = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
let avecCentimes = true;
let discret = false;

/** Préférence « centimes » de la personne connectée. */
export function reglerCentimes(oui) { avecCentimes = oui; }

/** Les montants masqués (discret.js). */
export function reglerDiscret(oui) { discret = oui; }
export const estDiscret = () => discret;

export function echapper(texte) {
  return String(texte ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** 123456 → « 1 234,56 € » (espaces insécables) ; sans centimes si la personne l'a choisi. */
export function euros(centimes, { signe = false, centimes: forcer } = {}) {
  if (centimes === null || centimes === undefined) return "–";
  if (discret) return "••• €";
  const garder = forcer ?? avecCentimes;
  const absolu = Math.abs(centimes);
  const entiers = garder ? Math.floor(absolu / 100) : Math.round(absolu / 100);
  let texte = MILLIERS.format(entiers).replace(/\s/g, " ");
  if (garder) texte += `,${String(absolu % 100).padStart(2, "0")}`;
  const prefixe = centimes < 0 ? "-" : (signe && centimes > 0 ? "+" : "");
  return `${prefixe}${texte} €`;
}

/** Le salaire net de la personne (préférence « temps_travail » : {salaire: centimes par mois, heures: par semaine}). */
let parHeure = 0;
export function reglerTravail(valeur) {
  parHeure = 0;
  try {
    const t = JSON.parse(valeur || "null");
    if (t?.salaire > 0 && t?.heures > 0) parHeure = t.salaire / ((t.heures * 52) / 12);
  } catch (e) { /* réglage illisible : pas d'équivalence */ }
}

/** Un montant en temps de travail (« 3 h 20 ») ; vide sans salaire renseigné, ou quand les montants sont masqués. */
export function enTravail(centimes) {
  if (!parHeure || discret || !centimes) return "";
  const minutes = Math.max(1, Math.round((Math.abs(centimes) / parHeure) * 60));
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  return h >= 100 ? `${MILLIERS.format(Math.round(minutes / 60)).replace(/\s/g, " ")} h` : `${h} h${minutes % 60 ? ` ${String(minutes % 60).padStart(2, "0")}` : ""}`;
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

/** « 1 234,56 », « 1234.5 €  » → centimes (même lecture que le serveur) ; null si vide, NaN si illisible. */
export function versCentimes(texte) {
  let t = String(texte ?? "").replace(/[\s"'€  ]/g, "").replace("−", "-");
  if (!t) return null;
  const i = Math.max(t.lastIndexOf(","), t.lastIndexOf("."));
  if (i >= 0) t = `${t.slice(0, i).replace(/[.,]/g, "")}.${t.slice(i + 1)}`;
  if (!/^[+-]?\d*\.?\d*$/.test(t) || t === "." || t === "-" || t === "+") return NaN;
  return Math.round(Number(t) * 100);
}

/** Centimes → texte à modifier dans un champ (« 1234,56 »). */
export function pourChamp(centimes) {
  if (centimes === null || centimes === undefined) return "";
  return (centimes / 100).toFixed(2).replace(".", ",");
}

export const pluriel = (n, mot, pl = `${mot}s`) => `${n.toLocaleString("fr-FR")} ${n > 1 ? pl : mot}`;

export const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
  "novembre", "décembre"];
