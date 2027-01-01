// Le témoin de la banque, à droite de son logo : une pastille (verte, orange ou rouge) et le bouton qui lit la banque, avec
// le nombre de lectures qui restent. En haut à droite, la date et l'heure de la dernière lecture.
import * as api from "./api.js";
import { dateCourte, echapper, pluriel } from "./format.js";
import { icone } from "./icones.js";

const SIGNES = { ok: "", attention: "!", coupee: "×" };
let vu = null;         // le dernier état connu
let occupee = false;   // une lecture est en cours
let le = 0;

const jourDe = (d) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;

/** « 19:56 », « demain à 08:05 » */
function heure(iso) {
  const d = new Date(iso), demain = new Date();
  const h = iso.slice(11, 16);
  if (jourDe(d) === jourDe(demain)) return h;
  demain.setDate(demain.getDate() + 1);
  return `${jourDe(d) === jourDe(demain) ? "demain" : `le ${dateCourte(iso)}`} à ${h}`;
}

/** Ce qu'il reste de lectures : « encore 3 lectures sur 4 », ou l'heure de la prochaine. */
export const reste = (l) => (l.restantes ? `encore ${pluriel(l.restantes, "lecture")} sur ${l.sur}` : `prochaine lecture possible ${/^\d/.test(heure(l.prochaine)) ? "à " : ""}${heure(l.prochaine)}`);

function peindreBadge() {
  const badge = document.getElementById("badge-banque");
  badge.hidden = !vu;
  if (!vu) return;
  badge.classList.toggle("en-retard", vu.etat !== "ok");
  badge.title = `${vu.banque} : ${vu.raison}`;
  badge.innerHTML = `${icone("bank")}${occupee ? "Lecture de la banque…" : vu.lue_le ? `Banque lue le ${dateCourte(vu.lue_le).slice(0, 5)} à ${vu.lue_le.slice(11, 16)}` : "Banque pas encore lue"}`;
}

function peindre() {
  peindreBadge();
  document.querySelectorAll("[data-temoin]").forEach((el) => {
    el.hidden = !vu;
    if (!vu) { el.innerHTML = ""; return; }
    const lue = vu.lue_le ? `, lue le ${dateCourte(vu.lue_le)} à ${vu.lue_le.slice(11, 16)}` : "";
    const texte = `${vu.banque} : ${vu.raison}${lue}`;
    const lire = occupee ? "Lecture de la banque en cours" : vu.lisible ? `Lire la banque maintenant (${reste(vu)})` : "Lecture impossible : voir la connexion";
    el.innerHTML = `<a class="tm-point tm-${vu.etat}" href="#/reglages?section=banque" title="${echapper(texte)}" aria-label="${echapper(texte)}">${SIGNES[vu.etat]}</a>
      <button class="tm-lire${occupee ? " tm-tourne" : ""}" type="button" title="${echapper(lire)}" aria-label="${echapper(lire)}"${
  occupee || !vu.lisible || !vu.restantes ? " disabled" : ""}>${icone("repeat")}${vu.lisible ? `<i>${vu.restantes}</i>` : ""}</button>`;
  });
}

/** Relit l'état : à chaque page, une fois par minute au plus. */
export async function rafraichir(tout_de_suite = false) {
  if (!tout_de_suite && Date.now() - le < 60000) return;
  le = Date.now();
  try { vu = await api.get("/api/banque/temoin"); peindre(); } catch (e) { /* la prochaine page redemandera */ }
}

/** Lit la banque, le dit, et met le témoin à jour. Rend vrai si elle a répondu. */
export async function lireLaBanque() {
  if (occupee) return false;
  occupee = true;
  peindre();
  let lue = null;
  try { lue = await api.post("/api/banque/lire"); } catch (err) { api.toast(err.message, "erreur"); }
  occupee = false;
  await rafraichir(true);
  peindre();
  if (lue) {
    const n = lue.virements_vus;
    api.toast(`La banque est lue.${n ? ` ${n > 1 ? `${n} virements attendus y sont` : "Un virement attendu y est"}.` : ""}`, "ok");
  }
  return Boolean(lue);
}

/** `apres` redessine la page ouverte si elle montre la banque. */
export function demarrer(apres) {
  document.addEventListener("click", async (ev) => {
    if (ev.target.closest(".tm-lire") && await lireLaBanque()) apres();
  });
  setTimeout(() => rafraichir(true), 45000);   // la première lecture toute seule a lieu vingt secondes après l'ouverture
}
