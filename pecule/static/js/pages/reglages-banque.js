// Réglages → Connexion à la banque : un guide en cinq étapes, puis la banque reliée (accès, comptes suivis, lecture).
// La clé se donne depuis le PC ; l'accord se donne toujours sur le site de la banque, jamais dans Rubaro.
import * as api from "../api.js";
import { quand } from "../banque.js";
import { dateCourte, echapper, euros, pluriel } from "../format.js";
import { icone } from "../icones.js";
import { lireLaBanque, rafraichir as rafraichirTemoin, reste } from "../temoin.js";

export const SECTION_BANQUE = {
  id: "banque", titre: "Connexion à la banque", resume: "Soldes et achats lus chaque jour, et ce qu'ils changent", icone: "bank", afficher: banque,
};

const SITE = "https://enablebanking.com/cp/applications";
let courante = null;                          // la page affichée : redessinée (clair, sombre) pendant que la banque répond, elle change
const TOUTES_LES = 3000;                     // ms : Rubaro regarde si la banque a répondu
let attendue = null;                         // l'accord demandé : {url, automatique, connexion}

const dehors = (url, texte, classe = "btn") => `<a class="${classe}" href="${echapper(url)}" target="_blank" rel="noopener noreferrer">${texte}</a>`;

/** Un texte à recopier sur l'autre site, avec son bouton. */
const aCopier = (nom, texte) => `<span class="bq-copie"><span>${nom}</span><code>${echapper(texte)}</code>
  <button class="btn" type="button" data-copier="${echapper(texte)}" aria-label="Copier : ${echapper(nom)}">${icone("copy")}Copier</button></span>`;

function etape(n, faite, courante, titre, corps) {
  return `<li class="tel-etape bq-etape${faite ? " fait" : ""}" data-etape="${n}"><span class="tel-puce">${faite ? icone("check") : n}</span>
    <details${courante ? " open" : ""}><summary><b>${titre}</b></summary><div class="bq-corps">${corps}</div></details></li>`;
}

function accord(etat) {
  const mode = attendue.automatique
    ? "Quand ta banque a dit oui, un onglet affiche « C'est fait » et la suite apparaît ici toute seule."
    : `À la fin, le navigateur arrive sur une page qui <b>ne s'affiche pas</b> : c'est normal. Copie son adresse en entier (en haut du
       navigateur) et colle-la ici.`;
  return `<div class="bq-accord" id="bq-accord"><p>${icone("clock")}<span>La page de ta banque s'est ouverte dans ton navigateur : identifie-toi et donne ton
      accord. ${mode}</span></p>
    <form class="cl-cle-ligne" id="bq-retour"${attendue.automatique ? " hidden" : ""}><input type="text" name="adresse" autocomplete="off" spellcheck="false"
        placeholder="${echapper(etat.retour.adresse)}?state=…" aria-label="Adresse de la page d'arrivée">
      <button class="btn btn-primary" type="submit">Terminer</button></form>
    <p class="tel-note">${dehors(attendue.url, "Rouvrir la page de ma banque", "")} · <button class="btn-lien" type="button" data-action="abandonner">Abandonner</button>${
  attendue.automatique ? ' · <button class="btn-lien" type="button" data-action="recopier">La page ne s\'affiche pas</button>' : ""}</p></div>`;
}

function guide(etat) {
  const { cle, retour, connexions, local } = etat;
  const relies = connexions.some((c) => c.comptes.some((x) => x.ref));
  const courante = !cle.configuree ? 1 : !cle.active ? 3 : !connexions.length ? 4 : 5;
  const creer = `<p>Rubaro passe par <b>Enable Banking</b>, un service européen agréé pour lire les comptes. Il est gratuit pour ses propres comptes et ne peut
      que lire, jamais payer. Tes opérations passent par ses serveurs.</p>
    <p>${dehors(SITE, `${icone("bank")}Ouvrir Enable Banking`, "btn btn-primary")}</p>
    <ol class="tel-liste"><li>Crée ton compte avec ton adresse e-mail, puis crée une application.</li>
      <li>Environnement : <b>Production</b>. Clé : laisse <b>« Generate in the browser… and export private key »</b>.</li>
      <li>Recopie ceci :${aCopier("Application name", "Rubaro")}${aCopier("Allowed redirect URLs", retour.adresse)}${
  aCopier("Application description", "Usage personnel : lecture de mes propres comptes")}</li>
      <li>Mets ton adresse e-mail. Pour « Privacy » et « Terms », une adresse de site quelconque suffit : elles servent aux entreprises.</li>
      <li>Clique sur <b>Register</b> : un fichier <code>.pem</code> se télécharge. C'est ta clé.</li></ol>
    <p class="tel-note">Tu as déjà une application et son fichier .pem ? Passe directement à l'étape 2.</p>`;
  const donner = !local ? `<p class="tel-ailleurs">${icone("info")}<span>À faire depuis le PC où Rubaro est installé.</span></p>`
    : `<p>Choisis le fichier <code>.pem</code> dans tes Téléchargements, sans changer son nom.</p>
      <div class="inline-actions"><label class="btn ${cle.configuree ? "" : "btn-primary"} ep-importer">${icone("upload")}${cle.configuree ? "Changer de clé" : "Choisir ma clé"}
        <input type="file" id="bq-cle" accept=".pem"></label>
        ${cle.configuree ? `<button class="btn btn-ghost btn-danger" type="button" data-action="oublier">${icone("trash")}Oublier la clé</button>` : ""}</div>
      <p class="tel-note">Elle reste sur ce PC, protégée par ta session Windows, et ne part pas dans les sauvegardes. Ne l'envoie à personne.</p>`;
  const relier = `<p>Sur la page de ton application, clique sur <b>« Activate by linking accounts »</b>, choisis France puis ta banque, et coche les comptes à
      lire. Laisse de côté « Request activation », réservé aux entreprises.</p>
    <div class="inline-actions">${dehors(SITE, `${icone("bank")}Ouvrir mes applications`)}
      <button class="btn btn-primary" type="button" data-action="verifier"${cle.configuree ? "" : " disabled"}>${icone("check")}C'est fait, vérifier</button></div>`;
  const choisir = attendue && !attendue.connexion ? accord(etat) : `<p>Ta banque va te demander ton accord sur son propre site, avec ton code habituel. Rubaro ne voit
      jamais ce code.</p>
    <form class="cl-cle-ligne" id="bq-choisir"><select name="banque" aria-label="Ta banque" required${cle.active ? "" : " disabled"}><option value="">Choisis ta banque…</option></select>
      <button class="btn btn-primary" type="submit"${cle.active ? "" : " disabled"}>Continuer sur le site de la banque</button></form>`;
  return `<ol class="tel-etapes" id="bq-guide">
    ${etape(1, cle.configuree, courante === 1, "Créer l'accès gratuit", creer)}
    ${etape(2, cle.configuree, courante === 1, "Donner la clé à Rubaro", donner)}
    ${etape(3, cle.active, courante === 3, "Relier tes comptes chez Enable Banking", relier)}
    ${etape(4, connexions.length > 0, courante === 4, "Choisir ta banque et donner ton accord", choisir)}
    ${etape(5, relies, courante === 5 && !relies, "Dire quel compte est lequel", connexions.length ? "<p>C'est juste au-dessus, sur la carte de ta banque.</p>"
    : "<p>Rubaro reconnaît tes comptes à leur numéro quand il peut ; tu n'auras qu'à vérifier.</p>")}</ol>`;
}

function carteConnexion(c, etat) {
  const suivis = c.comptes.some((x) => x.ref);
  const acces = { ouverte: [true, `Accès ouvert jusqu'au ${dateCourte(c.valide_jusqu_au)}`, "Rubaro te préviendra deux semaines avant."],
    bientot: [false, `L'accès finit dans ${pluriel(c.reste, "jour")}`, "Renouvelle-le : ton accord suffit, tout le reste est gardé."],
    finie: [false, "L'accès est fini", "Renouvelle-le : ton accord suffit, tout le reste est gardé."] }[c.etat];
  const puce = ([fait, texte, detail]) => `<li class="tel-etape${fait ? " fait" : ""}"><span class="tel-puce">${fait ? icone("check") : ""}</span>
    <span><b>${texte}</b><small>${detail}</small></span></li>`;
  const groupes = Map.groupBy(etat.cibles, (x) => x.genre);
  const choix = (x) => `<option value="">Ne pas suivre</option>${[...groupes].map(([genre, l]) => `<optgroup label="${echapper(genre)}">${l.map((y) =>
    `<option value="${y.ref}"${y.ref === x.ref ? " selected" : ""}>${echapper(y.nom)}</option>`).join("")}</optgroup>`).join("")}`;
  return `<section class="card tel-carte" data-connexion="${c.id}"><h3>${icone("bank")}${echapper(c.banque)}</h3>
    <ul class="tel-etapes">${puce(acces)}${puce(c.lue_le ? [true, `Lue le ${quand(c.lue_le)}`, `${etat.reglages.rythme ? `Toute seule à ${enumerer(etat.reglages.heures.map(heure))}, quand Rubaro est ouvert.` : ""} À la main : ${reste(c.lectures)} (la loi en permet ${c.lectures.sur} par 24 heures).`]
    : [false, "Pas encore lue", suivis ? "Clique sur « Lire maintenant »." : "Dis d'abord quels comptes suivre."])}</ul>
    ${c.erreur ? `<p class="im-erreur" role="alert">${icone("warning")}<span>${echapper(c.erreur)}</span></p>` : ""}
    <div class="bq-comptes">${c.comptes.map((x) => `<label><span><b>${echapper(x.nom || "Compte")}</b><small>${x.fin_iban ? `numéro finissant par ${echapper(x.fin_iban)}` : ""}${
  x.solde === null ? "" : ` · <span class="montant">${euros(x.solde)}</span>`}</small></span>
      <select data-compte="${x.id}" aria-label="${echapper(x.nom || "Compte")} est, dans Rubaro">${choix(x)}</select></label>`).join("")}</div>
    ${attendue?.connexion === c.id ? accord(etat) : `<div class="inline-actions">
      <button class="btn${c.etat === "ouverte" && suivis ? " btn-primary" : ""}" type="button" data-action="lire"${suivis && c.etat !== "finie" && c.lectures.restantes ? "" : " disabled"}>${icone("repeat")}Lire maintenant</button>
      <button class="btn${c.etat === "ouverte" ? "" : " btn-primary"}" type="button" data-action="renouveler">${icone("clock")}Renouveler l'accès</button>
      <button class="btn btn-ghost btn-danger" type="button" data-action="deconnecter">${icone("trash")}Déconnecter</button></div>`}
  </section>`;
}

const MODES = [
  ["banque", "La banque d'abord", "Tes soldes sont ceux de la banque, et ses opérations comptent dès qu'elle les a passées. Tes relevés les complètent ensuite : ils disent qui a acheté quoi."],
  ["releves", "Les relevés d'abord", "Tes soldes et tes dépenses viennent des relevés importés. La banque est seulement montrée à côté, dans Comptes."]];
// « 7 h », « 18 h 30 »
const heure = (h) => `${Number(h.slice(0, 2))} h${h.slice(3) === "00" ? "" : ` ${h.slice(3)}`}`;
const enumerer = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} et ${l.at(-1)}` : l[0]);
const DEMI_HEURES = Array.from({ length: 48 }, (_, i) => `${String(i >> 1).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);

function choixHeure(h, i) {
  const choix = DEMI_HEURES.includes(h) ? DEMI_HEURES : [...DEMI_HEURES, h].sort();
  return `<label class="field"><span>${["Première", "Deuxième", "Troisième"][i]} lecture</span><select name="heures">${choix.map((x) =>
    `<option value="${x}"${x === h ? " selected" : ""}>${heure(x)}</option>`).join("")}</select></label>`;
}

const RYTHMES = [[3, "3 fois par jour"], [2, "2 fois par jour"], [1, "1 fois par jour"], [0, "Seulement à la main"]];

function comportement(r) {
  const rangee = (nom, valeur, choisi, contenu) => `<label class="bq-choix${valeur === choisi ? " choisi" : ""}"><input type="radio" name="${nom}" value="${valeur}"${valeur === choisi ? " checked" : ""}>
    <span>${contenu}</span></label>`;
  return `<form class="card tel-carte" id="bq-comportement"><h3>${icone("settings")}Ce que Rubaro en fait</h3>
    <fieldset class="bq-reglage"><legend>Soldes et dépenses</legend>${MODES.map(([v, t, d]) => rangee("mode", v, r.mode, `<b>${t}</b><small>${d}</small>`)).join("")}</fieldset>
    <fieldset class="bq-reglage bq-rythme"><legend>Lecture toute seule, quand Rubaro est ouvert</legend>${RYTHMES.map(([v, t]) => rangee("rythme", v, r.rythme, t)).join("")}</fieldset>
    ${r.rythme ? `<fieldset class="bq-reglage bq-heures"><legend>À ${r.rythme > 1 ? "quelles heures" : "quelle heure"}</legend>${r.heures.map(choixHeure).join("")}
      <p class="tel-note">Si Rubaro est fermé à cette heure-là, il lit dès que tu l'ouvres. Il ne lit jamais avant la première heure.</p></fieldset>` : ""}
    <p class="tel-note">Vaut pour tout le foyer. Tu peux changer d'avis : tes relevés ne bougent pas. Seul le classement fait à la main sur une ligne « banque » serait à refaire.</p></form>`;
}

async function banque(boite, parametres) {
  courante = boite;
  dessiner(boite, await api.get("/api/banque"), parametres);
}

function dessiner(boite, etat, parametres) {
  if (!etat.attente) attendue = null;
  const reliee = etat.connexions.length > 0;
  boite.innerHTML = `<p class="st-intro">Ta banque donne chaque jour son <b>solde</b> et les <b>dernières opérations</b>, à voir dans <a href="#/comptes">Comptes</a>.
      Tes relevés les complètent : eux seuls disent quelle carte a payé, donc qui a acheté quoi.</p>
    ${etat.demo ? `<p class="tel-ailleurs">${icone("info")}<span>En démonstration, Rubaro ne se connecte à aucune banque.</span></p>` : ""}
    ${etat.connexions.map((c) => carteConnexion(c, etat)).join("")}
    ${reliee ? comportement(etat.reglages) : ""}
    ${reliee ? `<details class="card tel-carte bq-plus"${attendue && !attendue.connexion ? " open" : ""}><summary>Relier une autre banque, ou changer de clé</summary>${guide(etat)}</details>`
    : `<section class="card tel-carte"><h3>${icone("bank")}Relier ma banque</h3><p class="tel-note">Environ un quart d'heure, une seule fois. Ensuite, un simple
        accord à redonner tous les trois à six mois.</p>${guide(etat)}</section>`}`;
  brancher(boite, etat, parametres);
  rafraichirTemoin(true);
  parametres?.app?.rafraichirMoi().catch(() => {});
}

function brancher(boite, etat, parametres) {
  const redessiner = (nouvel) => (courante.isConnected ? dessiner(courante, nouvel, parametres) : undefined);
  const essayer = async (faire) => {
    try { return await faire(); } catch (e) { api.toast(e.message, "erreur"); return undefined; }
  };
  const agir = (selecteur, faire) => boite.querySelectorAll(selecteur).forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    await essayer(() => faire(b));
    b.disabled = false;
  }));
  const connexion = (el) => Number(el.closest("[data-connexion]").dataset.connexion);

  agir("[data-copier]", async (b) => {
    await navigator.clipboard.writeText(b.dataset.copier);
    api.toast("Copié.", "ok");
  });
  boite.querySelector("#bq-cle")?.addEventListener("change", (ev) => essayer(async () => {
    const fichier = ev.target.files[0];
    ev.target.value = "";
    if (!fichier) return;
    redessiner(await api.put("/api/banque/cle", { nom: fichier.name, contenu: await fichier.text() }));
    api.toast("Clé enregistrée.", "ok");
  }));
  agir("[data-action=oublier]", async () => {
    if (!window.confirm("Oublier la clé ? Rubaro ne lira plus la banque ; tes relevés importés ne bougent pas.")) return;
    redessiner(await api.del("/api/banque/cle"));
  });
  agir("[data-action=verifier]", async () => {
    const d = await api.post("/api/banque/verifier");
    api.toast(d.cle.active ? "Tes comptes sont reliés." : "Enable Banking ne voit encore aucun compte relié : recharge sa page et vérifie.", d.cle.active ? "ok" : "erreur");
    redessiner(d);
  });

  // ------------------------------------------------------------ l'accord de la banque
  const demander = async (corps) => {
    const r = await api.post("/api/banque/autoriser", corps);
    attendue = { ...r, connexion: corps.connexion_id ?? null };
    window.open(r.url, "_blank", "noopener");
    redessiner(await api.get("/api/banque"));
  };
  const recu = async (nouvel) => {             // l'accord est donné : une première lecture tout de suite
    attendue = null;
    redessiner(nouvel);
    if (!nouvel.connexions.some((c) => !c.lue_le && c.comptes.some((x) => x.ref))) return;
    await essayer(async () => { await api.post("/api/banque/lire"); api.toast("Ta banque est reliée et lue.", "ok"); });
    if (courante.isConnected) redessiner(await api.get("/api/banque"));
  };
  const menu = boite.querySelector("#bq-choisir select");
  if (menu && etat.cle.active) {
    essayer(async () => {
      const noms = await api.get("/api/banque/liste");
      menu.insertAdjacentHTML("beforeend", noms.map((n) => `<option>${echapper(n)}</option>`).join(""));
    });
  }
  boite.querySelector("#bq-choisir")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    essayer(() => demander({ banque: menu.value }));
  });
  agir("[data-action=renouveler]", (b) => demander({ connexion_id: connexion(b) }));
  agir("[data-action=abandonner]", async () => { attendue = null; redessiner(etat); });
  agir("[data-action=recopier]", async () => { boite.querySelector("#bq-retour").hidden = false; });
  boite.querySelector("#bq-retour")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    essayer(async () => recu(await api.post("/api/banque/retour", { adresse: ev.target.elements.adresse.value })));
  });
  const accordOuvert = boite.querySelector("#bq-accord");
  if (accordOuvert && attendue?.automatique) {
    const regarder = async () => {
      if (!accordOuvert.isConnected) return;
      const nouvel = await api.get("/api/banque").catch(() => null);
      if (!accordOuvert.isConnected) return;
      if (!nouvel || nouvel.attente) { setTimeout(regarder, TOUTES_LES); return; }
      await recu(nouvel);
    };
    setTimeout(regarder, TOUTES_LES);
  }

  // ------------------------------------------------------------ une banque reliée
  boite.querySelector("#bq-comportement")?.addEventListener("change", async (ev) => {
    const { name, value } = ev.target;
    const heures = [...boite.querySelectorAll("#bq-comportement select[name=heures]")];
    const rang = heures.indexOf(ev.target);
    const nouvel = await essayer(() => api.put("/api/banque/reglages", { [name]: name === "rythme" ? Number(value) : name === "heures" ? heures.map((s) => s.value) : value }));
    if (nouvel) api.toast(name === "rythme" ? "Rythme enregistré." : name === "heures" ? "Heures enregistrées." : value === "banque" ? "Les soldes suivent maintenant la banque." : "Les soldes suivent maintenant tes relevés.", "ok");
    redessiner(nouvel || etat);
    (boite.querySelectorAll("#bq-comportement select[name=heures]")[rang] || boite.querySelector(`#bq-comportement input[name="${name}"]:checked`))?.focus();
  });
  boite.querySelectorAll("select[data-compte]").forEach((s) => s.addEventListener("change", async () => {
    const nouvel = await essayer(() => api.put(`/api/banque/comptes/${s.dataset.compte}`, { ref: s.value }));
    redessiner(nouvel || etat);
  }));
  agir("[data-action=lire]", async () => {
    await lireLaBanque();
    redessiner(await api.get("/api/banque"));
  });
  agir("[data-action=deconnecter]", async (b) => {
    if (!window.confirm("Déconnecter cette banque ? Ce qu'elle a lu s'efface, et tes soldes repartent des relevés. Tes relevés importés ne bougent pas.")) return;
    redessiner(await api.del(`/api/banque/${connexion(b)}`));
  });
}
