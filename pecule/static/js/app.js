// Pécule : chef d'orchestre de l'interface (barres, routeur, thème, année, recherche, premier lancement) ; le menu est dans menu.js.
// Chaque page est un module pages/<id>.js qui exporte afficher(conteneur, parametres).
import * as api from "./api.js";
import { charger as chargerATraiter, quandCaChange } from "./cartes/a-traiter.js";
import { basculerDiscret, installerDiscret } from "./discret.js";
import { echapper, dateCourte, euros, plier, reglerCentimes, reglerTravail } from "./format.js";
import { icone, logo } from "./icones.js";
import * as temoin from "./temoin.js";
import { allerDansLeMenu, basculerMenu, compterDansLeMenu, installerMenu, listerDansLeMenu } from "./menu.js";
import { appliquerApparence, peindreApparence } from "./apparence.js";
import { demarrerAlerte } from "./mise-a-jour.js";
import { peindreRaccourci } from "./raccourci-claude.js";
import { installerRaccourcis } from "./raccourcis.js";

const etat = { moi: null, menu: [], pages: {}, passage: 0, boite: null };
// Les pages hors du menu, ouvertes depuis une page parente : un compte (#/compte?id=…), un livret (#/livret?id=…), le
// bilan de l'année (#/bilan-annee?annee=…).
const SOUS_PAGES = [{ id: "compte", titre: "Compte", parent: "comptes", icone: "wallet" },
  { id: "livret", titre: "Livret", parent: "epargne", icone: "piggy" },
  { id: "bilan-annee", titre: "Bilan de l'année", parent: "bilan", icone: "calendar" }];
const THEMES = ["auto", "clair", "sombre"];
const LIBELLE_THEME = { auto: "Thème : automatique", clair: "Thème : clair", sombre: "Thème : sombre" };
const $ = (sel, racine = document) => racine.querySelector(sel);
// Le fichier d'une page porte son nom, sauf quand les bloqueurs de publicité visent ce nom de script sur tous les
// sites (la liste EasyPrivacy bloque « /analyse.js ») : tests/e2e/test_bloqueurs.py le vérifie.
const FICHIERS = {
  analyse: "analyse-croisee", eau: "eau-electricite", electricite: "eau-electricite",
  "credits-immobilier": "credits", "credits-banque": "credits", "credits-organismes": "credits",
};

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
  etat.pages = Object.fromEntries(etat.menu.flatMap((g) => g.pages.map((p) => [p.id, { ...p, theme: g.groupe }])));
  for (const s of SOUS_PAGES) if (etat.pages[s.parent]?.pret) etat.pages[s.id] = { ...s, pret: true };
  appliquerPreferences(etat.moi.preferences);
  if (etat.moi.installation) { afficherInstallation(); return; }
  installerChrome();
  window.addEventListener("hashchange", () => router(true));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (choixTheme() === "auto") { peindreApparence(); router(); }
  });
  router();
}

/** Préférences de la personne : thème, densité, centimes, palette, apparence (la page d'ouverture est lue par le
 * routeur). La palette « pecule » et l'accent « or » sont ceux d'app.css : pas d'attribut. L'accent du lot 7 ne vaut
 * plus que tant qu'aucun style n'est choisi (préférence `apparence` absente). */
function appliquerPreferences(prefs = {}) {
  const theme = prefs.theme || "auto";
  stocker("pecule-theme", theme === "auto" ? null : (theme === "sombre" ? "dark" : "light"));
  peindreTheme();
  const compacte = prefs.densite === "compacte";
  stocker("pecule-densite", compacte ? "compacte" : null);
  if (compacte) document.documentElement.dataset.densite = "compacte"; else delete document.documentElement.dataset.densite;
  reglerCentimes(prefs.centimes !== "non");
  reglerTravail(prefs.temps_travail);
  let apparence = null;
  try { apparence = prefs.apparence ? JSON.parse(prefs.apparence) : null; } catch (e) { apparence = null; }
  for (const [cle, defaut] of [["palette", "pecule"], ["accent", "or"]]) {
    const ignore = cle === "accent" && apparence;
    const valeur = prefs[cle] && prefs[cle] !== defaut && !ignore ? prefs[cle] : null;
    stocker(`pecule-${cle}`, valeur);
    if (valeur) document.documentElement.dataset[cle] = valeur; else delete document.documentElement.dataset[cle];
  }
  appliquerApparence(apparence, etat.moi?.styles);
}

async function rafraichirMoi() {
  etat.moi = await api.get("/api/moi");
  appliquerPreferences(etat.moi.preferences);
  peindreNav();
  rafraichirCloche(true);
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
  peindreApparence();
  const bouton = $("#theme-btn");
  if (!bouton) return;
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
  $("#menu-btn").addEventListener("click", () => basculerMenu());
  $("#theme-btn").addEventListener("click", changerTheme);
  $(".search-ico").innerHTML = icone("search");
  $("#search-btn").addEventListener("click", ouvrirRecherche);
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); ouvrirRecherche(); }
  });
  $("#annee").addEventListener("change", (e) => { stocker("pecule-annee", e.target.value); router(true); });
  installerDiscret(() => router());
  installerMenu(etat.menu, etat.pages);
  quandCaChange(peindreCloche);
  peindreCloche(0);
  installerRaccourcis({ pages: () => etat.pages, gestes: {
    "/": ["Chercher", ouvrirRecherche],
    m: ["Masquer ou afficher les montants", () => api.toast(basculerDiscret(() => router()) ? "Montants masqués." : "Montants affichés.")],
    n: ["Noter une opération à la main", () => { location.hash = "#/journal?ajouter=1"; }],
  } });
  $("#barre-bas").addEventListener("click", (e) => { if (e.target.closest("[data-menu]")) basculerMenu(); });
  peindreNav();
  peindreBarre();
  temoin.demarrer(() => { rafraichirMoi().catch(() => {}); if (MONTRENT_LA_BANQUE.includes(pageCourante()) && !document.querySelector("dialog[open]")) router(); });
  demarrerAlerte($("#mj-alerte"));   // « Une nouvelle version est disponible ! »
}

function annee() {
  const choisie = Number(stocker("pecule-annee"));
  return etat.moi.annees.includes(choisie) ? choisie : etat.moi.annee;
}

function peindreBarre() {
  const moi = etat.moi;
  peindreRaccourci(moi);   // le raccourci Claude Desktop, en bas du menu
  peindreLogoBanque(moi.logo_banque);
  const choisie = annee();
  $("#annee").innerHTML = moi.annees.map((a) => `<option value="${a}" ${a === choisie ? "selected" : ""}>${a}</option>`).join("");
  const badge = $("#badge-journal");
  badge.hidden = !moi.journal_a_jour;
  badge.classList.toggle("en-retard", Boolean(moi.journal_en_retard));
  badge.title = moi.journal_en_retard ? `${moi.journal_en_retard} jours de retard : importe le relevé` : "Importer un relevé";
  badge.innerHTML = moi.journal_a_jour ? `${icone("calendar")}${moi.banque_principale ? "Relevés" : "Journal à jour"} au ${dateCourte(moi.journal_a_jour)}` : "";
  const ou = moi.login ? `par Tailscale (${moi.login})` : "sur ce PC";
  $("#who").innerHTML = `${icone("user")}<span>${echapper(moi.nom)}</span>`;
  $("#who").title = `Connecté ${ou}`;
  $("#rail-who").innerHTML = `${icone("user")}<span>${echapper(moi.nom)}</span>`;
  $("#rail-who").title = `Connecté ${ou}`;
  let bandeau = $("#demo-bandeau");
  if (moi.demo && !bandeau) {
    $("#main").insertAdjacentHTML("afterbegin", `<div class="demo-bandeau" id="demo-bandeau" role="note">${icone("info")}
      <span><b>Démo</b> : un foyer inventé, dans une base temporaire effacée en quittant. Tes vraies données ne sont pas touchées.</span></div>`);
  } else if (!moi.demo && bandeau) bandeau.remove();
}

/** La cloche du haut : combien de choses attendent (page Rappels). Relue à chaque page, une fois par minute au plus. */
function peindreCloche(n) {
  const libelle = n ? `${n} chose${n > 1 ? "s" : ""} à traiter` : "Rien à traiter";
  document.querySelectorAll("[data-cloche]").forEach((a) => {
    a.innerHTML = `${icone("bell")}${n ? `<i class="pastille-n">${n > 99 ? "99+" : n}</i>` : ""}`;
    a.title = libelle;
    a.setAttribute("aria-label", libelle);
  });
  compterDansLeMenu("rappels", n);
}

let clocheLe = 0;
function rafraichirCloche(tout_de_suite = false) {
  if (!tout_de_suite && Date.now() - clocheLe < 60000) return;
  clocheLe = Date.now();
  chargerATraiter().catch(() => { /* la prochaine page redemandera */ });
}

/** Le logo de banque choisi (Réglages → Logo et site de la banque), à côté de « Pécule ». */
function peindreLogoBanque(l) {
  document.querySelectorAll("[data-logo-banque]").forEach((el) => {
    el.hidden = !l;
    el.innerHTML = l ? `<img src="/api/logos/${l.id}/image" alt="${echapper(l.nom)}" title="${echapper(l.nom)}">` : "";
  });
}

/** Les pages à redessiner quand le témoin vient de lire la banque. */
const MONTRENT_LA_BANQUE = ["tableau-de-bord", "comptes", "compte", "livret", "surveillance"];

function pageCourante() { return location.hash.slice(2).split("?")[0]; }

/** Les comptes et les livrets du foyer, sous « Comptes » et « Épargne » : relus à chaque page (ajout, nom changé…). */
function rafraichirLivrets() {
  for (const [page, url] of [["comptes", "/api/mes-comptes/liste"], ["epargne", "/api/livrets"]]) {
    if (etat.pages[page]?.pret) api.get(url).then((liste) => listerDansLeMenu(page, liste)).catch(() => { /* le menu garde la liste d'avant */ });
  }
}

function peindreNav() {
  const courante = pageCourante();
  compterDansLeMenu("classer", etat.moi.a_classer);
  allerDansLeMenu(courante, new URLSearchParams(location.hash.split("?")[1] || "").get("id") || "");
  peindreBarreBas(courante);
}

/** Sur un téléphone, les pages de tous les jours restent sous le pouce. */
const BARRE_BAS = [["tableau-de-bord", "Accueil"], ["journal", "Journal"], ["classer", "À classer"], ["comptes", "Comptes"]];

function peindreBarreBas(courante) {
  $("#barre-bas").innerHTML = BARRE_BAS.filter(([id]) => etat.pages[id]?.pret).map(([id, titre]) => {
    const n = id === "classer" ? etat.moi.a_classer : 0;
    return `<a href="#/${id}"${id === courante ? ' aria-current="page"' : ""}>${icone(etat.pages[id].icone)}<span>${titre}</span>${
      n ? `<i class="pastille-n">${n > 99 ? "99+" : n}</i>` : ""}</a>`;
  }).join("") + `<button type="button" data-menu>${icone("menu")}<span>Menu</span></button>`;
}

// ==================================================================== routeur
function pageParDefaut() {
  const voulue = etat.pages[etat.moi.preferences?.page_ouverture];
  if (voulue?.pret) return voulue.id;
  return Object.values(etat.pages).find((p) => p.pret && !p.parent && p.id !== "reglages" && p.id !== "aide")?.id || "reglages";
}

/** Affiche la page de l'adresse. `ailleurs` : on change de page ou d'année ; sinon, elle se redessine sur place. */
async function router(ailleurs = false) {
  const ici = location.hash;
  const [chemin, requete] = ici.slice(1).split("?");
  const id = (chemin || "").replace(/^\//, "");
  const page = etat.pages[id];
  if (!page) { history.replaceState(null, "", `#/${pageParDefaut()}`); return router(ailleurs); }
  peindreNav();
  rafraichirLivrets();
  rafraichirCloche();
  temoin.rafraichir();
  basculerMenu(false);
  document.title = `${page.complet || page.titre} — Pécule`;
  // Un lien peut choisir l'année (« #/prevision?annee=2027 ») : elle devient l'année affichée.
  const demandee = Number(new URLSearchParams(requete || "").get("annee"));
  if (etat.moi.annees.includes(demandee) && demandee !== annee()) {
    stocker("pecule-annee", String(demandee));
    peindreBarre();
  }
  const passage = ++etat.passage;
  // Chaque page a sa boîte : quittée pendant qu'elle charge, elle finit dans la sienne, hors de l'écran, et n'écrit ni
  // son contenu ni son erreur par-dessus la suivante. Redessinée sur place (thème, montants masqués), elle garde la
  // même : une fenêtre ouverte sait encore où mettre à jour ce qu'elle enregistre.
  if (ailleurs || !etat.boite) etat.boite = document.createElement("div");
  const conteneur = etat.boite;
  const parametres = {
    page, query: new URLSearchParams(requete || ""), moi: etat.moi, annee: annee(), menu: etat.menu,
    app: { rafraichirMoi, rafraichirLivrets, definirPreference, toast: api.toast },
  };
  let module;
  try {
    module = await import(page.pret ? `./pages/${FICHIERS[page.id] || page.id}.js` : "./pages/a-venir.js");
  } catch (err) {
    if (passage !== etat.passage) return;
    $("#page").replaceChildren(conteneur);
    conteneur.innerHTML = `<div class="head"><h1>${echapper(page.titre)}</h1></div><p class="msg">Cette page n'a pas pu
      se charger. Si un bloqueur de publicité est installé dans ce navigateur, autorise l'adresse de Pécule dans ses
      réglages, puis recharge la page.<br><small>${echapper(err.message)}</small></p>`;
    return;
  }
  if (passage !== etat.passage) return;  // l'utilisateur est déjà ailleurs
  if (location.hash !== ici) return router(true);   // il vient d'y partir : l'événement n'est pas encore arrivé
  $("#page").replaceChildren(conteneur);
  conteneur.innerHTML = "";
  try {
    await module.afficher(conteneur, parametres);
  } catch (err) {
    if (passage === etat.passage) conteneur.innerHTML = `<p class="msg">Cette page n'a pas pu s'afficher : ${echapper(err.message)}</p>`;
  }
  if (passage === etat.passage) window.scrollTo(0, 0);
}

// ======================================================= recherche (Ctrl + K)
// Les pages d'abord (par leur titre, l'ancien s'il a changé, ou leur thème), puis les opérations du journal dont le
// libellé, le commentaire ou le montant correspond.
function ouvrirRecherche() {
  const fond = $("#palette");
  const champ = $("#palette-input");
  const liste = $("#palette-list");
  const toutes = Object.values(etat.pages).filter((p) => !p.parent);
  let choix = 0;
  let elements = [];
  let operations = [];
  let recurrents = [];   // charges et revenus, lus à l'ouverture (quelques dizaines de lignes)
  let aide = null;       // les sujets de la page Aide, chargés à l'ouverture
  let demande = 0;
  let minuteur;
  const TITRES = { charges: "Charges", revenus: "Revenus", op: "Opérations", aide: "Aide" };
  const peindre = () => {
    const q = plier(champ.value.trim());
    const rang = (p) => [`${p.titre} ${p.complet}`, p.avant, p.theme].findIndex((texte) => plier(texte).includes(q));
    const pages = toutes.map((p) => ({ genre: "page", p, rang: rang(p) })).filter((x) => x.rang >= 0).sort((a, b) => a.rang - b.rang);
    const trouves = q.length < 2 ? [] : recurrents.filter((r) => plier(r.libelle).includes(q));
    const de = (quoi) => trouves.filter((r) => r.quoi === quoi).slice(0, 5).map((r) => ({ genre: quoi, r }));
    elements = [...pages, ...de("charges"), ...de("revenus"), ...operations.map((o) => ({ genre: "op", o })),
      ...(q.length < 3 || !aide ? [] : aide.chercher(q).slice(0, 4).map((s) => ({ genre: "aide", s })))];
    choix = Math.min(choix, Math.max(elements.length - 1, 0));
    const li = (x, i) => {
      const debut = `<li role="option" data-i="${i}" aria-selected="${i === choix}">`;
      if (x.genre === "page") {
        const note = !x.p.pret ? "bientôt" : x.rang === 1 ? `avant : ${x.p.avant}` : x.p.theme;
        return `${debut}${icone(x.p.icone)}<span>${echapper(x.p.titre)}</span>${note ? `<small>${echapper(note)}</small>` : ""}</li>`;
      }
      if (x.genre === "op") {
        return `${debut}${icone("list")}<span>${echapper(x.o.libelle)}</span>
          <small>${dateCourte(x.o.date)} · ${euros(x.o.type === "Dépense" ? -x.o.montant : x.o.montant, { signe: true })}</small></li>`;
      }
      if (x.genre === "aide") return `${debut}${icone("help")}<span>${echapper(x.s.titre)}</span></li>`;
      return `${debut}${icone(x.genre === "charges" ? "repeat" : "income")}<span>${echapper(x.r.libelle)}</span>
          <small>${euros(x.r.montant)}${x.r.periodicite ? ` · ${echapper(x.r.periodicite)}` : ""}</small></li>`;
    };
    const html = elements.map((x, i) => (x.genre !== "page" && (i === 0 || elements[i - 1].genre !== x.genre)
      ? `<li class="palette-titre" role="presentation">${TITRES[x.genre]}</li>` : "") + li(x, i)).join("");
    liste.innerHTML = html || '<li class="palette-vide">Rien ne correspond.</li>';
    liste.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  };
  const chercherOperations = () => {
    clearTimeout(minuteur);
    const texte = champ.value.trim();
    const numero = ++demande;
    if (texte.length < 2) { operations = []; peindre(); return; }
    minuteur = setTimeout(async () => {
      try {
        const r = await api.get(`/api/operations?${new URLSearchParams({ texte, par_page: 8 })}`);
        if (numero !== demande) return;
        operations = r.lignes;
        peindre();
      } catch (e) { /* la recherche de pages suffit */ }
    }, 200);
  };
  const fermer = () => { fond.hidden = true; champ.onkeydown = null; champ.oninput = null; clearTimeout(minuteur); demande += 1; };
  const aller = (x) => {
    const texte = champ.value.trim();
    fermer();
    basculerMenu(false);
    if (x.genre === "page") location.hash = `#/${x.p.id}`;
    else if (x.genre === "op") location.hash = `#/journal?${new URLSearchParams({ texte, annee: "toutes" })}`;
    else if (x.genre === "aide") location.hash = `#/aide?${new URLSearchParams({ sujet: x.s.titre })}`;
    else location.hash = `#/${x.genre}?${new URLSearchParams({ texte: x.r.libelle })}`;
  };
  champ.value = "";
  operations = [];
  recurrents = [];
  Promise.all(["charges", "revenus"].map((quoi) => api.get(`/api/${quoi}`)
    .then((lignes) => lignes.map((r) => ({ quoi, libelle: r.libelle, montant: r.montant, periodicite: r.periodicite })))
    .catch(() => [])))
    .then((listes) => { recurrents = listes.flat(); if (!fond.hidden && champ.value.trim().length >= 2) peindre(); });
  import("./pages/aide.js").then((m) => { aide = m; }).catch(() => { /* la recherche se passe de l'aide */ });
  peindre();
  fond.hidden = false;
  champ.focus();
  champ.oninput = () => { choix = 0; peindre(); chercherOperations(); };
  champ.onkeydown = (e) => {
    if (e.key === "Escape") fermer();
    else if (e.key === "ArrowDown") { e.preventDefault(); choix = Math.min(choix + 1, elements.length - 1); peindre(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); choix = Math.max(choix - 1, 0); peindre(); }
    else if (e.key === "Enter" && elements[choix]) aller(elements[choix]);
  };
  liste.onclick = (e) => { const li = e.target.closest("[data-i]"); if (li) aller(elements[Number(li.dataset.i)]); };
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
