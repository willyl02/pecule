// Pécule : chef d'orchestre de l'interface (bandeau, routeur, thème, année, recherche, premier lancement).
// Chaque page est un module pages/<id>.js qui exporte afficher(conteneur, parametres).
import * as api from "./api.js";
import { echapper, dateCourte, plier, reglerCentimes } from "./format.js";
import { icone, logo } from "./icones.js";

const etat = { moi: null, menu: [], pages: {}, passage: 0 };
const THEMES = ["auto", "clair", "sombre"];
const LIBELLE_THEME = { auto: "Thème : automatique", clair: "Thème : clair", sombre: "Thème : sombre" };
const $ = (sel, racine = document) => racine.querySelector(sel);

function stocker(cle, valeur) {
  try {
    if (valeur === undefined) return localStorage.getItem(cle);
    if (valeur === null) localStorage.removeItem(cle); else localStorage.setItem(cle, valeur);
  } catch (e) { /* stockage indisponible */ }
  return null;
}

// ================================================================== démarrage
async function demarrer() {
  document.querySelectorAll(".brand-mark").forEach((b) => { b.innerHTML = logo(Number(b.dataset.size) || 28); });
  try {
    [etat.moi, etat.menu] = await Promise.all([api.get("/api/moi"), api.get("/api/navigation")]);
  } catch (err) {
    $("#page").innerHTML = `<p class="msg">Pécule ne répond pas (${echapper(err.message)}). Relance Pécule depuis le menu Démarrer.</p>`;
    return;
  }
  etat.pages = Object.fromEntries(etat.menu.flatMap((g) => g.pages).map((p) => [p.id, p]));
  appliquerPreferences(etat.moi.preferences);
  if (etat.moi.installation) { afficherInstallation(); return; }
  installerChrome();
  window.addEventListener("hashchange", router);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (choixTheme() === "auto") router(); });
  router();
}

/** Préférences de la personne : thème, densité, centimes (la page d'ouverture est lue par le routeur). */
function appliquerPreferences(prefs = {}) {
  const theme = prefs.theme || "auto";
  stocker("pecule-theme", theme === "auto" ? null : (theme === "sombre" ? "dark" : "light"));
  peindreTheme();
  const compacte = prefs.densite === "compacte";
  stocker("pecule-densite", compacte ? "compacte" : null);
  if (compacte) document.documentElement.dataset.densite = "compacte"; else delete document.documentElement.dataset.densite;
  reglerCentimes(prefs.centimes !== "non");
}

async function rafraichirMoi() {
  etat.moi = await api.get("/api/moi");
  appliquerPreferences(etat.moi.preferences);
  peindreBarre();
}

async function definirPreference(cle, valeur) {
  await api.post("/api/preferences", { cle, valeur });
  await rafraichirMoi();
}

// ===================================================================== thème
function choixTheme() { return etat.moi?.preferences?.theme || "auto"; }

function peindreTheme() {
  const choix = choixTheme();
  if (choix === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choix === "sombre" ? "dark" : "light";
  const bouton = $("#theme-btn");
  bouton.innerHTML = icone("contrast");
  bouton.title = LIBELLE_THEME[choix];
  bouton.setAttribute("aria-label", LIBELLE_THEME[choix]);
}

async function changerTheme() {
  const suivant = THEMES[(THEMES.indexOf(choixTheme()) + 1) % THEMES.length];
  try {
    await definirPreference("theme", suivant);
    api.toast(LIBELLE_THEME[suivant]);
    router();
  } catch (err) { api.toast(err.message, "erreur"); }
}

// ================================================================ habillage
function installerChrome() {
  $("#menu-btn").innerHTML = icone("menu");
  $("#menu-btn").addEventListener("click", () => $("#rail").classList.toggle("open"));
  $("#theme-btn").addEventListener("click", changerTheme);
  $(".search-ico").innerHTML = icone("search");
  $("#search-btn").addEventListener("click", ouvrirRecherche);
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); ouvrirRecherche(); }
  });
  $("#annee").addEventListener("change", (e) => { stocker("pecule-annee", e.target.value); router(); });
  peindreNav();
  peindreBarre();
}

function annee() {
  const choisie = Number(stocker("pecule-annee"));
  return etat.moi.annees.includes(choisie) ? choisie : etat.moi.annee;
}

function peindreBarre() {
  const moi = etat.moi;
  const choisie = annee();
  $("#annee").innerHTML = moi.annees.map((a) => `<option value="${a}" ${a === choisie ? "selected" : ""}>${a}</option>`).join("");
  const badge = $("#badge-journal");
  badge.hidden = !moi.journal_a_jour;
  badge.innerHTML = moi.journal_a_jour ? `${icone("calendar")}Journal à jour au ${dateCourte(moi.journal_a_jour)}` : "";
  const ou = moi.login ? `par Tailscale (${moi.login})` : "sur ce PC";
  $("#who").innerHTML = `${icone("user")}<span>${echapper(moi.nom)}</span>`;
  $("#who").title = `Connecté ${ou}`;
  $("#rail-who").innerHTML = `${icone("user")}<span>${echapper(moi.nom)}</span>`;
  $("#rail-who").title = `Connecté ${ou}`;
}

function pageCourante() { return location.hash.slice(2).split("?")[0]; }

function peindreNav() {
  const courante = pageCourante();
  $("#nav").innerHTML = etat.menu.map((g, i) => {
    const titre = g.groupe ? `<div class="nav-group">${echapper(g.groupe)}</div>` : (i ? '<div class="nav-sep" role="separator"></div>' : "");
    return titre + g.pages.map((p) => `<a class="nav-item${p.pret ? "" : " later"}" href="#/${p.id}" ${p.id === courante ? 'aria-current="page"' : ""}
        ${p.pret ? "" : `title="Arrive avec le lot ${p.lot}"`}>${icone(p.icone)}<span>${echapper(p.titre)}</span></a>`).join("");
  }).join("");
  $("#nav").querySelectorAll("a").forEach((a) => a.addEventListener("click", () => $("#rail").classList.remove("open")));
}

// ==================================================================== routeur
function pageParDefaut() {
  const voulue = etat.pages[etat.moi.preferences?.page_ouverture];
  if (voulue?.pret) return voulue.id;
  return Object.values(etat.pages).find((p) => p.pret && p.id !== "reglages" && p.id !== "aide")?.id || "reglages";
}

async function router() {
  const [chemin, requete] = location.hash.slice(1).split("?");
  const id = (chemin || "").replace(/^\//, "");
  const page = etat.pages[id];
  if (!page) { history.replaceState(null, "", `#/${pageParDefaut()}`); return router(); }
  peindreNav();
  $("#rail").classList.remove("open");
  document.title = `${page.titre} — Pécule`;
  const passage = ++etat.passage;
  const conteneur = $("#page");
  const parametres = {
    page, query: new URLSearchParams(requete || ""), moi: etat.moi, annee: annee(), menu: etat.menu,
    app: { rafraichirMoi, definirPreference, toast: api.toast },
  };
  let module;
  try {
    module = await import(page.pret ? `./pages/${page.id}.js` : "./pages/a-venir.js");
  } catch (err) {
    if (passage !== etat.passage) return;
    conteneur.innerHTML = `<div class="head"><h1>${echapper(page.titre)}</h1></div><p class="msg">Cette page est en cours de construction.</p>`;
    return;
  }
  if (passage !== etat.passage) return;  // l'utilisateur est déjà ailleurs
  conteneur.innerHTML = "";
  try {
    await module.afficher(conteneur, parametres);
  } catch (err) {
    conteneur.innerHTML = `<p class="msg">Cette page n'a pas pu s'afficher : ${echapper(err.message)}</p>`;
  }
  window.scrollTo(0, 0);
}

// ======================================================= recherche (Ctrl + K)
function ouvrirRecherche() {
  const fond = $("#palette");
  const champ = $("#palette-input");
  const liste = $("#palette-list");
  const toutes = Object.values(etat.pages);
  let choix = 0;
  let trouvees = toutes;
  const peindre = () => {
    const q = plier(champ.value.trim());
    trouvees = toutes.filter((p) => !q || plier(p.titre).includes(q));
    choix = Math.min(choix, Math.max(trouvees.length - 1, 0));
    liste.innerHTML = trouvees.length
      ? trouvees.map((p, i) => `<li role="option" data-id="${p.id}" aria-selected="${i === choix}">${icone(p.icone)}<span>${echapper(p.titre)}</span>
          ${p.pret ? "" : `<small>lot ${p.lot}</small>`}</li>`).join("")
      : '<li class="palette-vide">Aucune page ne correspond.</li>';
  };
  const fermer = () => { fond.hidden = true; champ.onkeydown = null; champ.oninput = null; };
  const aller = (id) => { fermer(); $("#rail").classList.remove("open"); location.hash = `#/${id}`; };
  champ.value = "";
  peindre();
  fond.hidden = false;
  champ.focus();
  champ.oninput = () => { choix = 0; peindre(); };
  champ.onkeydown = (e) => {
    if (e.key === "Escape") fermer();
    else if (e.key === "ArrowDown") { e.preventDefault(); choix = Math.min(choix + 1, trouvees.length - 1); peindre(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); choix = Math.max(choix - 1, 0); peindre(); }
    else if (e.key === "Enter" && trouvees[choix]) aller(trouvees[choix].id);
  };
  liste.onclick = (e) => { const li = e.target.closest("[data-id]"); if (li) aller(li.dataset.id); };
  fond.onclick = (e) => { if (e.target === fond) fermer(); };
}

// ========================================================= premier lancement
function afficherInstallation() {
  document.body.classList.add("installation");
  $("#page").innerHTML = `<div class="bienvenue">
    <div class="brand">${logo(40)}<span class="brand-name">Pécule</span></div>
    <h1>Bienvenue</h1>
    <p>Pécule tient les finances du foyer, ici, sur ce PC. Pour commencer, dis-moi qui l'utilise sur ce PC.</p>
    <form class="card" id="premiere">
      <label class="field"><span>Ton prénom</span><input type="text" name="nom" required autocomplete="given-name"></label>
      <label class="field"><span>Ton identité Tailscale (facultatif)</span><input type="text" name="login" placeholder="prenom@exemple.fr">
        <small>L'adresse de ton compte Tailscale, pour ouvrir Pécule depuis ton téléphone. Tu pourras l'ajouter plus tard
        dans Réglages → Personnes, avec la seconde personne du foyer.</small></label>
      <button class="btn btn-accent" type="submit">Commencer</button>
    </form>
  </div>`;
  $("#premiere").addEventListener("submit", async (e) => {
    e.preventDefault();
    const donnees = new FormData(e.target);
    try {
      await api.post("/api/personnes", { nom: donnees.get("nom"), logins: [donnees.get("login")].filter(Boolean), ce_pc: true });
      location.hash = "";
      location.reload();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

demarrer();
