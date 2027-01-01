// Le menu : des thèmes de couleur qui s'ouvrent et se ferment (pecule/web/navigation.py), les comptes et les livrets à
// déplier sous leur page, et le fil en haut de la page (« Mon budget › Charges »). Ce qu'on ouvre ou ferme d'un clic reste
// sur l'appareil ; aller à une page ouvre son thème sans rien refermer : le menu ne bouge pas sous la souris.
import { echapper } from "./format.js";
import { icone } from "./icones.js";

const CLE = "pecule-menu-ouverts";
const AU_DEPART = ["quotidien"];
const LISTES = { comptes: "compte", epargne: "livret" };   // page du menu → la page de chacune de ses lignes

const etat = { menu: [], pages: {}, listes: {}, nombres: {}, page: "", id: "", gardes: new Set(), ouverts: new Set() };
const $ = (sel) => document.querySelector(sel);
const tous = (sel) => [...document.querySelectorAll(sel)];
const nomDe = (l) => l.nom || l.titulaire;
const deListe = (page) => Object.values(LISTES).includes(page);

/** Le thème d'une page (ou de sa page parente), ou rien : Tableau de bord, Rappels, Réglages et Aide n'en ont pas. */
const themeDe = (id) => etat.menu.find((g) => g.groupe && g.pages.some((p) => p.id === (etat.pages[id]?.parent || id)));

// ==================================================================== dessin
const pastille = (attribut, cle) => `<i class="pastille-n" ${attribut}="${cle}" hidden></i>`;

function ligne(p) {
  return `<a class="nav-item${p.pret ? "" : " later"}" href="#/${p.id}" data-page="${p.id}">${icone(p.icone)}<span>${echapper(p.titre)}</span>${
    p.pret ? pastille("data-nombre", p.id) : '<small class="nav-bientot">bientôt</small>'}</a>`;
}

function avecListe(p) {
  const liste = etat.listes[p.id] || [], page = LISTES[p.id], cle = `liste-${p.id}`;
  if (!liste.length) return ligne(p);
  return `<div><div class="nav-avec-liste">${ligne(p)}<button type="button" class="nav-deplier" data-plier="${cle}" aria-controls="menu-${cle}"
      aria-label="${echapper(p.titre)}, un par un">${icone("right")}</button></div>
    <div class="nav-pli" id="menu-${cle}"><div><div class="nav-liste">${liste.map((l) => `<a class="nav-item nav-sous" href="#/${page}?id=${l.id}"
      data-page="${page}" data-id="${l.id}"><span>${echapper(nomDe(l))}</span></a>`).join("")}</div></div></div></div>`;
}

function theme(g) {
  return `<section class="nav-theme" data-theme-menu="${g.id}" style="--th: var(--th-${g.id})">
    <button type="button" class="nav-tete" data-plier="${g.id}" aria-controls="menu-${g.id}"><span class="nav-pave">${icone(g.icone)}</span><span>${
  echapper(g.groupe)}</span>${pastille("data-nombre-theme", g.id)}${icone("right")}</button>
    <div class="nav-pli" id="menu-${g.id}"><div><div class="nav-pages">${g.pages.map(avecListe).join("")}</div></div></div></section>`;
}

/** Tout le menu, quand ses lignes changent. Le reste du temps, `marquer` suffit : ni le focus ni le défilement ne bougent. */
function dessiner() {
  const nav = $("#nav"), defile = nav.scrollTop;
  const lignes = (g) => (g.groupe ? theme(g) : g.pages.map(ligne).join(""));
  nav.innerHTML = etat.menu.filter((g) => g.id !== "bas").map(lignes).join("");
  $("#rail-pages").innerHTML = etat.menu.filter((g) => g.id === "bas").map(lignes).join("");
  marquer();
  nav.scrollTop = defile;
}

/** La page courante, ce qui est ouvert et les nombres, sur les lignes déjà là. */
function marquer() {
  const ici = deListe(etat.page) ? etat.page : etat.pages[etat.page]?.parent || etat.page;
  tous("#rail [data-page]").forEach((a) => {
    if (a.dataset.page === ici && (a.dataset.id === undefined || a.dataset.id === etat.id)) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const courant = themeDe(etat.page)?.id;
  tous("#nav .nav-theme").forEach((s) => s.classList.toggle("ici", s.dataset.themeMenu === courant));
  tous("#nav [data-plier]").forEach((b) => {
    const ouvert = etat.ouverts.has(b.dataset.plier);
    b.setAttribute("aria-expanded", String(ouvert));
    document.getElementById(b.getAttribute("aria-controls")).classList.toggle("ouvert", ouvert);
  });
  const poser = (el, n) => { el.hidden = !n; el.textContent = n > 99 ? "99+" : n || ""; };
  tous("#rail [data-nombre]").forEach((el) => poser(el, etat.nombres[el.dataset.nombre]));
  tous("#nav [data-nombre-theme]").forEach((el) => poser(el, etat.menu.find((g) => g.id === el.dataset.nombreTheme).pages
    .reduce((s, p) => s + (etat.nombres[p.id] || 0), 0)));
}

/** « Mes comptes › Comptes › Compte courant », en haut de la page. */
function peindreFil() {
  const fil = $("#fil"), g = themeDe(etat.page), page = etat.pages[etat.page], parent = etat.pages[page?.parent];
  fil.hidden = !g;
  if (!g) { fil.innerHTML = ""; return; }
  const choisi = parent && (etat.listes[parent.id] || []).find((l) => String(l.id) === etat.id);
  const separe = '<i aria-hidden="true">›</i>';
  fil.style.setProperty("--th", `var(--th-${g.id})`);
  fil.innerHTML = `<span class="nav-pave">${icone(g.icone)}</span><b>${echapper(g.groupe)}</b>${separe}${
    parent ? `<a href="#/${parent.id}">${echapper(parent.titre)}</a>${separe}` : ""}<span>${echapper(choisi ? nomDe(choisi) : page.titre)}</span>`;
}

// ==================================================================== gestes
function basculer(cle) {
  const ouvrir = !etat.ouverts.has(cle);
  for (const ensemble of [etat.ouverts, etat.gardes]) if (ouvrir) ensemble.add(cle); else ensemble.delete(cle);
  try { localStorage.setItem(CLE, JSON.stringify([...etat.gardes])); } catch (e) { /* stockage indisponible : jusqu'au prochain chargement */ }
  marquer();
  // ce qui vient de s'ouvrir tout en bas du menu se montre, une fois déroulé
  const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
  if (ouvrir) setTimeout(() => $(`#menu-${cle}`)?.scrollIntoView({ block: "nearest", behavior }), 220);
}

/** La ligne de la page affichée, visible dans le menu ; `entier` : avec tout son thème s'il tient. */
function montrerCourante(entier) {
  const a = $('#nav [aria-current="page"]');
  if (entier) a?.closest(".nav-theme")?.scrollIntoView({ block: "nearest" });
  a?.scrollIntoView({ block: "nearest" });
}

/** Sur un téléphone, le menu passe par-dessus la page. */
export function basculerMenu(ouvert) {
  if ($("#rail").classList.toggle("open", ouvert)) montrerCourante(true);
}

/** `menu` : les groupes de /api/navigation ; `pages` : toutes les pages par identifiant, avec celles hors du menu. */
export function installerMenu(menu, pages) {
  Object.assign(etat, { menu, pages });
  let gardes = AU_DEPART;
  try { const lus = JSON.parse(localStorage.getItem(CLE)); if (Array.isArray(lus)) gardes = lus; } catch (e) { /* rien de lisible : comme au départ */ }
  etat.gardes = new Set(gardes);
  etat.ouverts = new Set(gardes);
  $("#nav").addEventListener("click", (e) => { const b = e.target.closest("[data-plier]"); if (b) basculer(b.dataset.plier); });
  $("#rail").addEventListener("click", (e) => { if (e.target.closest("a")) basculerMenu(false); });
  $("#voile").addEventListener("click", () => basculerMenu(false));
  dessiner();
}

/** La page affichée (`id` : le compte ou le livret). En y arrivant, son thème s'ouvre, d'un coup, et sa ligne se montre. */
export function allerDansLeMenu(page, id = "") {
  const change = page !== etat.page || id !== etat.id, g = themeDe(page);
  const ferme = g && !etat.ouverts.has(g.id);
  Object.assign(etat, { page, id });
  if (change) {
    if (g) etat.ouverts.add(g.id);
    if (deListe(page)) etat.ouverts.add(`liste-${etat.pages[page].parent}`);
  }
  const nav = $("#nav");
  nav.classList.add("net");
  marquer();
  if (change) montrerCourante(ferme);
  void nav.offsetHeight;
  nav.classList.remove("net");
  peindreFil();
}

/** Les comptes (« comptes ») ou les livrets (« epargne ») du foyer, à déplier sous leur page. */
export function listerDansLeMenu(cle, liste) {
  if (JSON.stringify(liste) === JSON.stringify(etat.listes[cle] || [])) return;
  etat.listes[cle] = liste;
  dessiner();
  if (etat.page === LISTES[cle]) montrerCourante();
  peindreFil();
}

/** Le nombre de choses qui attendent à une page (« classer », « rappels ») ; un thème fermé montre le total des siennes. */
export function compterDansLeMenu(page, n) {
  if ((etat.nombres[page] || 0) === (n || 0)) return;
  etat.nombres[page] = n || 0;
  marquer();
}
