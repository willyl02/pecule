// Les vues en tuiles (spec lot 9 § 6.1 à 6.3, étendue aux sections en 0.10.7) : le Tableau de bord et les zones de
// cartes des sections (Graphiques, Budget, Charges, Tendances, Bilan, Épargne, Patrimoine, Prévision) se composent de la même
// façon. Chaque tuile a sa roue crantée (titre, réglages, largeur, hauteur) ; « Modifier la vue » ajoute la barre
// d'outils de chaque tuile (déplacer, élargir, rehausser, régler, retirer), le glisser-déposer et l'ajout de tuiles.
// Chaque changement est enregistré aussitôt : préférence `tableau_de_bord`, ou `vue_<zone>` pour une section.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";
import { afficherTuiles, carte, EDITEURS_REGLAGES } from "./index.js";
// toutes les cartes, pour que chaque section puisse en ajouter une de n'importe quelle page
import "./tableau-de-bord.js";
import "./graphiques.js";
import "./budget.js";
import "./charges.js";
import "./tendances.js";
import "./bilan.js";
import "./patrimoine.js";
import "./projection-patrimoine.js";
import "./projets.js";
import "./budgets-mois.js";
import "./qui-achete.js";
import "./cagnotte.js";
import "./prime.js";
import "./prevision.js";
import "./credits.js";
import "./libres.js";
import "./assistant.js";
import "./mois.js";
import "./a-traiter.js";

export const LARGEURS = [3, 4, 6, 8, 9, 12];
export const HAUTEUR_MIN = 0.5, HAUTEUR_MAX = 8;
const RANGEE = 120;   // px, comme .tuile-fixe dans app.css
const POURCENTS = { 3: "25 %", 4: "33 %", 6: "50 %", 8: "66 %", 9: "75 %", 12: "100 %" };
const TITRES_PAGES = {
  "tableau-de-bord": "Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "Bilan", epargne: "Épargne", patrimoine: "Patrimoine", prevision: "Prévision",
  credits: "Crédits", rappels: "Rappels",
};
/** Les zones de tuiles de chaque section (pecule/tuiles.py, ZONES). */
export const ZONES_DES_PAGES = {
  graphiques: ["graphiques"], budget: ["budget"], charges: ["charges-haut", "charges-lourdes"], tendances: ["tendances"],
  bilan: ["bilan-haut", "bilan-ecarts"], epargne: ["epargne"], patrimoine: ["patrimoine"], prevision: ["prevision"],
  credits: ["credits"],
};

/** La hauteur écrite à la française : « 2,4 », « Auto » pour 0. */
export const hauteurEnMots = (h) => (h ? String(h).replace(".", ",") : "Auto");

/** Arrondit au dixième, entre HAUTEUR_MIN et HAUTEUR_MAX. */
const auDixieme = (h) => Math.min(HAUTEUR_MAX, Math.max(HAUTEUR_MIN, Math.round(h * 10) / 10));

/** La hauteur que la tuile occupe à l'écran, en rangées au dixième (pour partir d'« Auto »). */
function hauteurMesuree(el) {
  const ecart = parseFloat(getComputedStyle(el.parentElement).rowGap) || 0;
  return auDixieme((el.getBoundingClientRect().height + ecart) / (RANGEE + ecart));
}

function titreDe(t, types) {
  return t.titre || carte(t.type)?.titre || types[t.type]?.libelle || t.type;
}

function barre(t, i, n, types) {
  const titre = echapper(titreDe(t, types));
  const k = LARGEURS.indexOf(t.w);
  const b = (outil, texte, libelle, inactif) => `<button type="button" class="btn btn-ghost" data-outil="${outil}"
    aria-label="${libelle}" title="${libelle}"${inactif ? " disabled" : ""}>${texte}</button>`;
  return `<div class="tuile-outils" role="toolbar" aria-label="Outils de la tuile « ${titre} »">
    <span class="tuile-groupe">${b("avant", "←", "Déplacer avant", i === 0)}${b("apres", "→", "Déplacer après", i === n - 1)}</span>
    <span class="tuile-groupe" title="Largeur">${b("largeur-", "−", "Largeur : moins", k <= 0)}<span class="tuile-valeur"
      data-valeur="largeur">↔ ${POURCENTS[t.w] || `${t.w}/12`}</span>${b("largeur+", "+", "Largeur : plus", k >= LARGEURS.length - 1)}</span>
    <span class="tuile-groupe" title="Hauteur (au dixième de rangée)">${b("hauteur-", "−", "Hauteur : moins un dixième", t.h && t.h <= HAUTEUR_MIN)}<span class="tuile-valeur"
      data-valeur="hauteur">↕ ${hauteurEnMots(t.h)}</span>${b("hauteur+", "+", "Hauteur : plus un dixième", t.h >= HAUTEUR_MAX)}</span>
    <span class="tuile-groupe">${b("regler", icone("settings"), `Régler la tuile « ${titre} »`)}${
  b("retirer", icone("trash"), `Retirer la tuile « ${titre} »`)}</span></div>`;
}

export function defauts(type) {
  return Object.fromEntries((type.reglages || []).map((r) => [r.cle, structuredClone(r.defaut)]));
}

/** Un `<dialog>` partagé par les sections, créé à la première demande. */
export function dialogue(id, libelle) {
  let d = document.getElementById(id);
  if (!d) {
    d = document.createElement("dialog");
    d.className = "ma-dialogue";
    d.id = id;
    d.setAttribute("aria-label", libelle);
    document.body.append(d);
  }
  return d;
}

/** Le catalogue : les cartes par page, puis les tuiles libres ; une carte peut être posée plusieurs fois. `lieu` dit
 * où va la tuile (« du Tableau de bord », « de cette zone »). */
export function catalogue(dialogue, typesListe, tuiles, ajouter, lieu = "du Tableau de bord") {
  const presents = new Set(tuiles.map((t) => t.type));
  const bouton = (t) => `<button type="button" class="btn" data-ajouter="${t.type}">${echapper(carte(t.type).titre || t.libelle)}${
    presents.has(t.type) ? `<small>déjà ${lieu === "du Tableau de bord" ? "sur le Tableau de bord" : "ici"}</small>` : ""}</button>`;
  const cartes = typesListe.filter((t) => t.page && carte(t.type));
  const libres = typesListe.filter((t) => !t.page && carte(t.type));
  const pages = [...new Set(cartes.map((t) => t.page))];
  dialogue.innerHTML = `<div class="tb-catalogue"><h2>Ajouter une tuile</h2>
      <p class="st-intro">Une tuile ajoutée va en bas ${echapper(lieu)} ; une carte reste aussi dans sa page.</p>
      ${pages.map((page) => `<section><h3>${echapper(TITRES_PAGES[page] || page)}</h3><div class="tb-catalogue-liste">${
    cartes.filter((t) => t.page === page).map(bouton).join("")}</div></section>`).join("")}
      ${libres.length ? `<section class="tb-libres"><h3>Tuiles libres</h3><div class="tb-catalogue-liste">${libres.map((t) => `<button type="button"
        class="btn" data-ajouter="${t.type}">${echapper(t.libelle)}<small>${echapper(carte(t.type).indice || "")}</small></button>`).join("")}</div></section>` : ""}
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="fermer">Fermer</button></div></div>`;
  dialogue.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
  dialogue.querySelectorAll("[data-ajouter]").forEach((b) => b.addEventListener("click", async () => {
    dialogue.close();
    await ajouter(b.dataset.ajouter);
  }));
  dialogue.showModal();
}

/** La roue crantée : le titre, les réglages du type, puis la taille (largeur en % de la page, hauteur au dixième) ;
 * `enregistrer(tuile)` rend un message d'erreur ou rien. */
export function regler(dialogue, t, type, enregistrer) {
  const titreCarte = carte(t.type)?.titre || type.libelle;
  const editeurs = [];
  dialogue.innerHTML = `<form class="tb-reglage-form" method="dialog" novalidate><h2>Régler la tuile</h2>
      <label class="champ">Titre <input name="titre" maxlength="60" value="${echapper(t.titre || "")}" placeholder="${echapper(titreCarte)}"></label>
      <div class="tb-reglages"></div>
      <fieldset class="tb-taille"><legend>Taille</legend>
        <label class="champ">Largeur (% de la page) <select name="w">${LARGEURS.map((w) => `<option value="${w}"${
  w === t.w ? " selected" : ""}>${POURCENTS[w]}</option>`).join("")}</select></label>
        <div class="champ tb-hauteur">Hauteur (rangées, au dixième)
          <span class="tb-hauteur-ligne"><button type="button" class="btn btn-ghost" data-pas="-1" aria-label="Hauteur : moins un dixième">−</button>
            <input name="h" type="number" inputmode="decimal" step="0.1" min="${HAUTEUR_MIN}" max="${HAUTEUR_MAX}" placeholder="Auto"
              aria-label="Hauteur en rangées" value="${t.h || ""}">
            <button type="button" class="btn btn-ghost" data-pas="1" aria-label="Hauteur : plus un dixième">+</button>
            <label class="tb-auto"><input type="checkbox" name="auto"${t.h ? "" : " checked"}> Auto</label></span>
          <small>De ${hauteurEnMots(HAUTEUR_MIN)} à ${HAUTEUR_MAX} rangées de ${RANGEE} px ; « Auto » : la tuile prend la place de son contenu.</small></div>
      </fieldset>
      <p class="msg" hidden></p>
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="annuler">Annuler</button>
        <button type="submit" class="btn btn-primary">Enregistrer</button></div></form>`;
  const zone = dialogue.querySelector(".tb-reglages");
  for (const r of type.reglages || []) {
    const editeur = EDITEURS_REGLAGES[r.genre];
    if (!editeur) continue;
    const bloc = document.createElement("div");
    bloc.className = "tb-reglage";
    bloc.dataset.cle = r.cle;
    zone.append(bloc);
    editeurs.push([r.cle, editeur(bloc, r, t.reglages?.[r.cle] ?? structuredClone(r.defaut))]);
  }
  const msg = dialogue.querySelector(".msg");
  const form = dialogue.querySelector("form");
  const champH = form.elements.h, auto = form.elements.auto;
  // « Auto » coché vide la hauteur ; une hauteur tapée (ou un pas) décoche « Auto »
  auto.addEventListener("change", () => {
    if (auto.checked) champH.value = "";
    else if (!champH.value) champH.value = t.h || 3;
  });
  champH.addEventListener("input", () => { auto.checked = champH.value === ""; });
  form.querySelectorAll("[data-pas]").forEach((b) => b.addEventListener("click", () => {
    const depart = champH.value === "" ? (t.h || 3) : Number(champH.value);
    champH.value = auDixieme(depart + Number(b.dataset.pas) / 10);
    auto.checked = false;
  }));
  dialogue.querySelector("[data-action=annuler]").addEventListener("click", () => dialogue.close());
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const reglages = { ...(t.reglages || {}) };
    for (const [cle, ed] of editeurs) reglages[cle] = ed.valeur();
    let h = 0;
    if (!auto.checked && champH.value !== "") {
      h = Number(champH.value);
      if (!Number.isFinite(h) || h < HAUTEUR_MIN || h > HAUTEUR_MAX || Math.abs(h * 10 - Math.round(h * 10)) > 1e-6) {
        msg.textContent = `La hauteur va de ${hauteurEnMots(HAUTEUR_MIN)} à ${HAUTEUR_MAX} rangées, au dixième (laisse vide pour « Auto »).`;
        msg.hidden = false;
        return;
      }
      h = Math.round(h * 10) / 10;
    }
    const erreur = await enregistrer({ ...t, titre: form.elements.titre.value.trim(), reglages, w: Number(form.elements.w.value), h });
    if (erreur) { msg.textContent = erreur; msg.hidden = false; } else dialogue.close();
  });
  dialogue.showModal();
}

/** Dessine les tuiles `tuiles` dans `grille`, chacune avec sa roue crantée ; en édition, avec sa barre d'outils et le
 * glisser-déposer. `enregistrer(nouvelles)` enregistre la composition et redessine ; il rend le message d'erreur du
 * serveur, ou rien. */
export async function monterVue(grille, { tuiles, types, ctx, edition, enregistrer, dialogueReglage }) {
  const visibles = tuiles.filter((t) => carte(t.type));
  const n = visibles.length;
  const enregistrerOuDire = async (nouvelles) => {
    const erreur = await enregistrer(nouvelles);
    if (erreur) api.toast(erreur, "erreur");
  };
  const remplacer = (t) => enregistrer(tuiles.map((x) => (x.id === t.id ? t : x)));
  ctx.regler = (t) => regler(dialogueReglage, t, types[t.type] || { reglages: [] }, remplacer);
  // la roue crantée de chaque tuile (posée par afficherTuiles), toujours là ; en édition, celle de la barre d'outils
  // la remplace
  grille.addEventListener("click", (ev) => {
    const b = ev.target.closest(".tuile-roue");
    if (!b || !grille.contains(b)) return;
    const t = tuiles.find((x) => x.id === b.closest(".tuile").dataset.tuile);
    if (t) ctx.regler(t);
  });
  const dessin = afficherTuiles(grille, tuiles, ctx);
  if (!edition) { await dessin; return; }

  visibles.forEach((t, i) => grille.querySelector(`[data-tuile="${t.id}"]`)?.insertAdjacentHTML("afterbegin", barre(t, i, n, types)));
  /** Déplace la tuile `id` avant ou après la tuile visible `cible` (les tuiles inconnues gardent leur place). */
  const deplacer = (id, cible, apres) => {
    const liste = tuiles.filter((x) => x.id !== id);
    const j = liste.findIndex((x) => x.id === cible);
    liste.splice(apres ? j + 1 : j, 0, tuiles.find((x) => x.id === id));
    return liste;
  };
  grille.addEventListener("click", async (ev) => {
    const b = ev.target.closest(".tuile-outils [data-outil]");
    if (!b || !grille.contains(b)) return;
    const t = tuiles.find((x) => x.id === b.closest(".tuile").dataset.tuile);
    const i = visibles.indexOf(t);
    const outil = b.dataset.outil;
    if (outil === "avant") await enregistrerOuDire(deplacer(t.id, visibles[i - 1].id, false));
    else if (outil === "apres") await enregistrerOuDire(deplacer(t.id, visibles[i + 1].id, true));
    else if (outil.startsWith("largeur")) {
      const k = LARGEURS.indexOf(t.w) + (outil.endsWith("+") ? 1 : -1);
      await enregistrerOuDire(tuiles.map((x) => (x === t ? { ...x, w: LARGEURS[k] } : x)));
    } else if (outil.startsWith("hauteur")) {
      // au dixième ; depuis « Auto », on part de la hauteur que la tuile a à l'écran
      const depart = t.h || hauteurMesuree(b.closest(".tuile"));
      const h = auDixieme(depart + (outil.endsWith("+") ? 0.1 : -0.1));
      await enregistrerOuDire(tuiles.map((x) => (x === t ? { ...x, h } : x)));
    } else if (outil === "regler") ctx.regler(t);
    else if (outil === "retirer") await enregistrerOuDire(tuiles.filter((x) => x !== t));
  });
  // Glisser-déposer (ordinateur) : avant ou après la tuile visée, selon la moitié où l'on lâche.
  let tenue = null;
  grille.querySelectorAll(":scope > .tuile").forEach((el) => {
    el.draggable = true;
    el.addEventListener("dragstart", (ev) => {
      tenue = el.dataset.tuile;
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", tenue);
      el.classList.add("tuile-tenue");
    });
    el.addEventListener("dragend", () => {
      tenue = null;
      grille.querySelectorAll(".tuile").forEach((x) => x.classList.remove("tuile-tenue", "tuile-avant", "tuile-apres"));
    });
    el.addEventListener("dragover", (ev) => {
      if (!tenue || tenue === el.dataset.tuile) return;
      ev.preventDefault();
      const r = el.getBoundingClientRect();
      const apres = ev.clientX > r.left + r.width / 2;
      el.classList.toggle("tuile-apres", apres);
      el.classList.toggle("tuile-avant", !apres);
    });
    el.addEventListener("dragleave", () => el.classList.remove("tuile-avant", "tuile-apres"));
    el.addEventListener("drop", async (ev) => {
      if (!tenue || tenue === el.dataset.tuile) return;
      ev.preventDefault();
      const r = el.getBoundingClientRect();
      const id = tenue;
      tenue = null;
      await enregistrerOuDire(deplacer(id, el.dataset.tuile, ev.clientX > r.left + r.width / 2));
    });
  });
  await dessin;
}

// ------------------------------------------------------------------ les sections
const EDITION = new Set();   // les sections en mode « Modifier la vue » (le mode survit au redessin de la page)

/** Dessine la zone de tuiles `zone` d'une section dans `el` (sa vue, ou celle d'origine) ; en édition, avec ses outils
 * et « Ajouter une tuile ici ». Un changement n'enregistre et ne redessine que la zone. Elle ne lève jamais : une page
 * peut la lancer sans l'attendre, et brancher ses propres formulaires tout de suite. */
export async function afficherZone(el, zone, ctx) {
  if (!el) return;   // la page a été quittée avant ce redessin
  const edition = EDITION.has(ctx.page);   // lu d'emblée : un « Modifier » cliqué pendant la lecture redessine la page
  let lu;
  try {
    lu = await api.get(`/api/vues/${encodeURIComponent(zone)}`);
  } catch (err) {
    if (el.isConnected) el.innerHTML = `<p class="msg">Ces cartes n'ont pas pu s'afficher : ${echapper(err.message)}</p>`;
    return;
  }
  const { types: typesListe, vue } = lu;
  if (!el.isConnected) return;
  el.className = `tuile-grille vue-zone${edition ? " vue-edition" : ""}`;
  el.dataset.zone = zone;
  const types = Object.fromEntries(typesListe.map((t) => [t.type, t]));
  const tuiles = vue.tuiles;
  const redessiner = () => afficherZone(el, zone, ctx);
  async function enregistrer(nouvelles) {
    try {
      const valeur = nouvelles === null ? null : JSON.stringify({ version: 2, tuiles: nouvelles });
      await api.post("/api/preferences", { cle: `vue_${zone}`, valeur });
      await redessiner();
      return null;
    } catch (err) { return err.message; }
  }
  // une copie neuve de l'élément : les écouteurs du dessin précédent partent avec l'ancien
  const neuf = el.cloneNode(false);
  el.replaceWith(neuf);
  el = neuf;
  const dialogueReglage = dialogue("vue-reglage", "Régler la tuile");
  await monterVue(el, { tuiles, types, ctx: { ...ctx }, edition, enregistrer, dialogueReglage });
  if (!edition || !el.isConnected) return;
  el.insertAdjacentHTML("beforeend", `<button type="button" class="btn vue-ajouter" data-zone-ajouter>${icone("plus")}Ajouter une tuile ici</button>`);
  el.querySelector("[data-zone-ajouter]").addEventListener("click", () => catalogue(dialogue("vue-catalogue", "Ajouter une tuile"),
    typesListe, tuiles, async (type) => {
      const spec = types[type];
      const t = { type, w: spec.largeur, h: spec.hauteur, titre: "", reglages: defauts(spec) };
      if (carte(type)?.reglerAvantAjout) {   // une tuile libre : ses réglages d'abord
        regler(dialogueReglage, t, spec, (pret) => enregistrer([...tuiles, pret]));
        return;
      }
      const erreur = await enregistrer([...tuiles, t]);
      if (erreur) api.toast(erreur, "erreur");
    }, "de cette zone"));
}

/** Les boutons « Modifier la vue » d'une section, dans son en-tête (`.head`) : en édition, « Revenir à la vue
 * d'origine » (toutes ses zones) et « Terminer ». `redessiner` redessine toute la page. */
export function outilsVue(conteneur, page, redessiner) {
  const head = conteneur.querySelector(".head");
  if (!head || head.querySelector(".vue-outils")) return;
  const edition = EDITION.has(page);
  head.insertAdjacentHTML("beforeend", `<div class="head-tools vue-outils">${edition
    ? `<button type="button" class="btn btn-ghost" data-vue="origine">Revenir à la vue d'origine</button>
      <button type="button" class="btn btn-primary" data-vue="terminer">${icone("check")}Terminer</button>`
    : `<button type="button" class="btn" data-vue="modifier">${icone("pencil")}Modifier la vue</button>`}</div>`);
  head.querySelector(".vue-outils").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-vue]");
    if (!b) return;
    if (b.dataset.vue === "modifier") EDITION.add(page);
    else if (b.dataset.vue === "terminer") EDITION.delete(page);
    else if (b.dataset.vue === "origine") {
      if (!confirm("Revenir à la vue d'origine de cette section ? Les tuiles ajoutées sont retirées, les réglages oubliés.")) return;
      try {
        await Promise.all((ZONES_DES_PAGES[page] || []).map((zone) => api.post("/api/preferences", { cle: `vue_${zone}`, valeur: null })));
      } catch (err) { api.toast(err.message, "erreur"); }
    }
    await redessiner();
  });
}
