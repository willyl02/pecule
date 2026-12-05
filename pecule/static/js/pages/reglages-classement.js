// Réglages → Classement : règles par mot-clé, correspondances bancaires, reclasser en masse, rejouer les règles.
import * as api from "../api.js";
import { echapper, euros, plier } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_CLASSEMENT = {
  id: "classement", titre: "Classement", resume: "Règles, correspondances bancaires, reclasser en masse", icone: "tag", afficher: classement,
};

const VUES = [["regles", "Règles"], ["correspondances", "Correspondances bancaires"], ["reclasser", "Reclasser en masse"], ["rejouer", "Rejouer les règles"]];
const echec = (err) => api.toast(err.message, "erreur");
const lignes = (n) => `${n} ligne${n > 1 ? "s" : ""}`;
const HORS_LISTE = `<span class="tag hors" title="Cette catégorie ou sous-catégorie n'existe pas (ou plus) dans Réglages → Catégories">hors liste</span>`;

/** Attend que l'on ait fini de taper avant d'appeler `fn`. */
function patient(fn, ms = 250) {
  let minuteur;
  return (...args) => { clearTimeout(minuteur); minuteur = setTimeout(() => fn(...args), ms); };
}

async function classement(boite, parametres) {
  const q = parametres.query;
  let vue = VUES.some(([v]) => v === q.get("vue")) ? q.get("vue") : "regles";
  // « Créer une règle » depuis le Journal : le formulaire de nouvelle règle arrive prérempli (une fois)
  let prerempli = q.get("mot_cle") ? { mot_cle: q.get("mot_cle"), categorie: q.get("categorie") || "", sous_categorie: q.get("sous_categorie") || "" } : null;
  // « Créer une règle » depuis la Surveillance : Reclasser en masse arrive avec le libellé cherché (une fois)
  if (vue === "reclasser" && q.get("texte")) prerempli = { texte: q.get("texte") };
  boite.innerHTML = `<div class="segmented cl-vues" role="tablist">${VUES.map(([v, l]) =>
      `<button type="button" role="tab" data-vue="${v}" aria-pressed="${v === vue}">${l}</button>`).join("")}</div>
    <div id="cl-vue"></div>`;
  const zone = boite.querySelector("#cl-vue");
  const montrer = async () => {
    boite.querySelectorAll("[data-vue]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.vue === vue)));
    history.replaceState(null, "", `#/reglages?section=classement&vue=${vue}`);
    const categories = await api.get("/api/categories");
    const donnee = prerempli;
    prerempli = null;
    await ({ regles, correspondances, reclasser, rejouer })[vue](zone, categories, donnee);
  };
  boite.querySelectorAll("[data-vue]").forEach((b) => b.addEventListener("click", () => { vue = b.dataset.vue; montrer().catch(echec); }));
  await montrer();
}

// ------------------------------------------------- listes de choix (datalist)
function listesDeChoix(categories) {
  return `<datalist id="dl-cat">${categories.map((c) => `<option value="${echapper(c.nom)}">`).join("")}</datalist>
    <datalist id="dl-sc"></datalist>`;
}

/** Avant de choisir une sous-catégorie : la liste de celles de la catégorie saisie à côté (un seul écouteur par zone). */
function brancherSousCategories(racine, categories) {
  racine.categoriesConnues = categories;
  if (racine.dataset.sousCategories) return;
  racine.dataset.sousCategories = "1";
  racine.addEventListener("focusin", (e) => {
    const categories = racine.categoriesConnues;
    const champ = e.target.closest("input[list=dl-sc]");
    if (!champ) return;
    const voisin = champ.form?.querySelector(`[name="${champ.dataset.cat || "categorie"}"]`);
    const nom = voisin?.value.trim();
    const choisies = nom ? categories.filter((c) => c.nom === nom) : categories;
    const noms = [...new Set(choisies.flatMap((c) => c.sous_categories.map((s) => s.nom)))];
    racine.querySelector("#dl-sc").innerHTML = noms.map((n) => `<option value="${echapper(n)}">`).join("");
  });
}

const champ = (nom, valeur, libelle, extra = "", indice = libelle) =>
  `<input type="text" name="${nom}" value="${echapper(valeur ?? "")}" aria-label="${libelle}" placeholder="${indice}" ${extra}>`;

// ------------------------------------------- liste modifiable sur place (règles, correspondances)
async function listeEnLignes(zone, categories, { url, intro, avant = "", apres = () => {}, colonnes, entete, nom, ajouter, versCorps, cherche, quatre }) {
  const classe = `cl-ligne${quatre ? " cl-4" : ""}`;
  const actions = (x) => `<div class="inline-actions">
      <button class="btn btn-ghost icon-btn" type="button" data-modifier title="Modifier" aria-label="Modifier">${icone("pencil")}</button>
      <button class="btn btn-ghost icon-btn btn-danger" type="button" data-supprimer title="Supprimer" aria-label="Supprimer">${icone("trash")}</button></div>`;
  const enEdition = (x, [symbole, titre] = ["check", "Enregistrer"]) => `${colonnes(x).map((c) => c.champ).join("")}<div class="inline-actions">
      <button class="btn btn-ghost icon-btn" type="submit" title="${titre}" aria-label="${titre}">${icone(symbole)}</button>
      ${x.id ? `<button class="btn btn-ghost icon-btn" type="button" data-annuler title="Annuler" aria-label="Annuler">${icone("close")}</button>` : ""}</div>`;
  const enLecture = (x) => `${colonnes(x).map((c) => c.texte).join("")}${actions(x)}`;
  let liste = [];
  let filtre = "";

  const peindre = async () => {
    liste = await api.get(url);
    zone.innerHTML = `${listesDeChoix(categories)}<p class="st-intro">${intro}</p>${avant}
      <form class="${classe} cl-nouvelle" data-id="">${enEdition({}, ["plus", ajouter])}</form>
      <div class="cl-outils"><input type="search" id="cl-filtre" placeholder="Chercher" value="${echapper(filtre)}" aria-label="Chercher">
        <small id="cl-compte"></small></div>
      <div class="cl-liste"><div class="${classe} cl-tete">${entete.map((t) => `<span>${t}</span>`).join("")}<span></span></div>
        ${liste.map((x) => `<form class="${classe}" data-id="${x.id}">${enLecture(x)}</form>`).join("")}</div>`;
    zone.querySelectorAll("form.cl-ligne").forEach(brancher);
    brancherSousCategories(zone, categories);
    apres(zone);
    const champFiltre = zone.querySelector("#cl-filtre");
    champFiltre.addEventListener("input", () => { filtre = champFiltre.value; filtrer(); });
    filtrer();
  };

  const filtrer = () => {
    const q = plier(filtre.trim());
    let vues = 0;
    zone.querySelectorAll(".cl-liste form").forEach((f) => {
      const x = liste.find((e) => String(e.id) === f.dataset.id);
      f.hidden = Boolean(q) && !plier(cherche(x)).includes(q);
      if (!f.hidden) vues += 1;
    });
    const n = liste.length;
    zone.querySelector("#cl-compte").textContent = q ? `${vues} sur ${n}` : `${n || "aucune"} ${nom}${n > 1 ? "s" : ""}`;
  };

  const brancher = (f) => {
    const id = f.dataset.id ? Number(f.dataset.id) : null;
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api.post(url, { id, ...versCorps(f) });
        api.toast(id ? "Enregistré." : "Ajouté.", "ok");
        await peindre();
        zone.querySelector(".cl-nouvelle input")?.focus();
      } catch (err) { echec(err); }
    });
    f.addEventListener("click", async (e) => {
      const x = liste.find((l) => l.id === id);
      if (e.target.closest("[data-modifier]")) {
        f.innerHTML = enEdition(x);
        f.querySelector("input")?.focus();
      } else if (e.target.closest("[data-annuler]")) {
        f.innerHTML = enLecture(x);
      } else if (e.target.closest("[data-supprimer]")) {
        if (!confirm(`Supprimer « ${cherche(x).trim()} » ?`)) return;
        try { await api.del(`${url}/${id}`); await peindre(); } catch (err) { echec(err); }
      }
    });
  };
  await peindre();
}

const texte = (valeur, classe = "") => `<span class="${classe}">${valeur ? echapper(valeur) : '<span class="cl-vide">—</span>'}</span>`;

function regles(zone, categories, prerempli) {
  return listeEnLignes(zone, categories, {
    url: "/api/regles",
    intro: `Une règle classe toute ligne dont le libellé <b>contient</b> son mot-clé, majuscules ou non. Si plusieurs règles
      conviennent, <b>la plus longue gagne</b> : « MARCHE EXEMPLE ESSENCE » passe avant « MARCHE EXEMPLE ». La liste est dans
      cet ordre-là. Attention, « GAZ » reconnaît aussi « GAZETTE ».`,
    avant: `<form class="card cl-essai" id="essai">
        <label class="field"><span>Essayer un libellé</span><input type="text" name="libelle" placeholder="CB MARCHE EXEMPLE 12/03"></label>
        <label class="field"><span>Catégorie banque</span><input type="text" name="cat_banque" placeholder="facultatif"></label>
        <label class="field"><span>Sous-catégorie banque</span><input type="text" name="sc_banque" placeholder="facultatif"></label>
        <div class="cl-resultat" aria-live="polite"></div></form>`,
    entete: ["Mot-clé", "Catégorie", "Sous-catégorie"],
    nom: "règle",
    ajouter: "Ajouter la règle",
    colonnes: (x) => [
      { texte: texte(x.mot_cle, "cl-mot"), champ: champ("mot_cle", x.mot_cle, "Mot-clé", "required autocomplete=off") },
      { texte: `<span>${echapper(x.categorie)} ${x.hors_liste ? HORS_LISTE : ""}</span>`, champ: champ("categorie", x.categorie, "Catégorie", "list=dl-cat required") },
      { texte: texte(x.sous_categorie), champ: champ("sous_categorie", x.sous_categorie, "Sous-catégorie", "list=dl-sc") },
    ],
    versCorps: (f) => ({ mot_cle: f.mot_cle.value, categorie: f.categorie.value, sous_categorie: f.sous_categorie.value }),
    cherche: (x) => `${x.mot_cle} ${x.categorie} ${x.sous_categorie}`,
    apres: (z) => {
      brancherEssai(z);
      if (!prerempli) return;
      const f = z.querySelector(".cl-nouvelle");
      for (const [nom, valeur] of Object.entries(prerempli)) f.elements[nom].value = valeur;
      const essai = z.querySelector("#essai");
      essai.libelle.value = prerempli.mot_cle;
      essai.dispatchEvent(new Event("input"));
      api.toast("Raccourcis le mot-clé à ce qui ne change pas d'une opération à l'autre (sans la date ni le numéro).");
      f.mot_cle.focus();
      prerempli = null;
    },
  });
}

function brancherEssai(zone) {
  const f = zone.querySelector("#essai");
  const resultat = f.querySelector(".cl-resultat");
  const essayer = patient(async () => {
    const libelle = f.libelle.value.trim();
    if (!libelle && !f.cat_banque.value.trim()) { resultat.innerHTML = ""; return; }
    try {
      const r = await api.get(`/api/classer?${new URLSearchParams(Object.fromEntries(new FormData(f)))}`);
      const ou = `<b>${echapper(r.categorie)}${r.sous_categorie ? ` / ${echapper(r.sous_categorie)}` : ""}</b>`;
      resultat.innerHTML = r.par === "règle" ? `→ ${ou} <small>par la règle « ${echapper(r.mot_cle)} »</small>`
        : r.par === "correspondance" ? `→ ${ou} <small>par la correspondance bancaire</small>`
          : `→ ${ou} <small>aucune règle ni correspondance ne reconnaît cette ligne</small>`;
    } catch (err) { resultat.textContent = err.message; }
  });
  f.addEventListener("input", essayer);
  f.addEventListener("submit", (e) => e.preventDefault());
}

function correspondances(zone, categories) {
  return listeEnLignes(zone, categories, {
    url: "/api/correspondances",
    intro: `Quand aucune règle ne reconnaît une ligne importée, Pécule reprend la catégorie que la banque lui a donnée, traduite
      ici dans les tiennes. Une sous-catégorie de la banque laissée vide vaut pour toutes ses sous-catégories. Les
      majuscules ne comptent pas, les accents si.`,
    entete: ["Catégorie banque", "Sous-catégorie banque", "Catégorie", "Sous-catégorie"],
    nom: "correspondance",
    ajouter: "Ajouter la correspondance",
    quatre: true,
    colonnes: (x) => [
      { texte: texte(x.cat_banque), champ: champ("cat_banque", x.cat_banque, "Catégorie de la banque", "required", "Catégorie banque") },
      { texte: x.id && !x.sc_banque ? '<span class="cl-vide">toutes</span>' : texte(x.sc_banque),
        champ: champ("sc_banque", x.sc_banque, "Sous-catégorie de la banque (vide : toutes)", "", "Sous-cat. banque") },
      { texte: `<span>${echapper(x.categorie)} ${x.hors_liste ? HORS_LISTE : ""}</span>`, champ: champ("categorie", x.categorie, "Catégorie", "list=dl-cat required") },
      { texte: texte(x.sous_categorie), champ: champ("sous_categorie", x.sous_categorie, "Sous-catégorie", "list=dl-sc") },
    ],
    versCorps: (f) => ({ cat_banque: f.cat_banque.value, sc_banque: f.sc_banque.value, categorie: f.categorie.value,
      sous_categorie: f.sous_categorie.value }),
    cherche: (x) => `${x.cat_banque} ${x.sc_banque} ${x.categorie} ${x.sous_categorie}`,
  });
}

// --------------------------------------------------------- reclasser en masse
const MODES = [["libelle", "Reclasser un libellé"], ["categorie", "Renommer une catégorie"], ["sous_categorie", "Renommer une sous-catégorie"]];

async function reclasser(zone, categories, prerempli) {
  let mode = "libelle";
  const formulaire = () => {
    if (mode === "libelle") {
      return `<label class="field"><span>Le libellé contient</span>${champ("texte", "", "Texte cherché", "required autocomplete=off")}
          <small>Majuscules ou non.</small></label>
        <label class="field"><span>Nouvelle catégorie</span>${champ("nouvelle_categorie", "", "Nouvelle catégorie", "list=dl-cat required")}</label>
        <label class="field"><span>Nouvelle sous-catégorie</span>${champ("nouvelle_sous_categorie", "", "Nouvelle sous-catégorie", 'list=dl-sc data-cat="nouvelle_categorie"')}</label>
        <label class="check"><input type="checkbox" name="creer_regle" checked> Créer aussi la règle (ou la mettre à jour), pour les prochains imports</label>`;
    }
    const souscat = mode === "sous_categorie";
    return `${souscat ? `<label class="field"><span>Dans la catégorie</span>${champ("categorie", "", "Catégorie", "list=dl-cat")}
          <small>Vide : dans toutes les catégories.</small></label>` : ""}
      <label class="field"><span>${souscat ? "Sous-catégorie à renommer" : "Catégorie à renommer"}</span>
        ${champ("texte", "", "Nom actuel", `${souscat ? 'list=dl-sc data-cat="categorie"' : "list=dl-cat"} required`)}<small>Le nom exact.</small></label>
      <label class="field"><span>Nouveau nom</span>${champ("nouveau_nom", "", "Nouveau nom", "required")}
        <small>S'il existe déjà, les deux sont réunies.</small></label>`;
  };
  const peindre = () => {
    zone.innerHTML = `${listesDeChoix(categories)}<p class="st-intro">Pour corriger beaucoup de lignes d'un coup. Pécule montre
        d'abord ce qui sera touché. Renommer change le nom partout : catégories, journal, règles, correspondances. Les lignes
        reclassées par libellé comptent ensuite comme <b>classées à la main</b> : rejouer les règles ne les touchera plus.</p>
      <div class="segmented cl-vues" id="mode">${MODES.map(([v, l]) => `<button type="button" data-mode="${v}" aria-pressed="${v === mode}">${l}</button>`).join("")}</div>
      <form class="card cl-form" id="reclasser">${formulaire()}
        <div class="cl-apercu" aria-live="polite">Saisis ce qu'il faut chercher : l'aperçu s'affiche ici.</div>
        <div class="inline-actions"><button class="btn btn-primary" type="submit">Appliquer</button></div></form>`;
    zone.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => { mode = b.dataset.mode; peindre(); }));
    brancherSousCategories(zone, categories);
    const f = zone.querySelector("#reclasser");
    const apercu = f.querySelector(".cl-apercu");
    let dernier = null;
    const demande = () => ({
      mode, texte: f.texte.value, categorie: f.categorie?.value.trim() || null,
      nouvelle_categorie: f.nouvelle_categorie?.value ?? null, nouvelle_sous_categorie: f.nouvelle_sous_categorie?.value ?? null,
      nouveau_nom: f.nouveau_nom?.value ?? null, creer_regle: Boolean(f.creer_regle?.checked),
    });
    const calculer = patient(async () => {
      const { texte, categorie } = demande();
      if (!texte.trim()) { dernier = null; apercu.textContent = "Saisis ce qu'il faut chercher : l'aperçu s'affiche ici."; return; }
      try {
        dernier = await api.post("/api/reclasser/apercu", { mode, texte, categorie });
        apercu.innerHTML = dernier.lignes
          ? `Aperçu : <b>${lignes(dernier.lignes)}, ${euros(dernier.montant)}</b>`
          : "Aucune ligne du journal ne correspond.";
      } catch (err) { apercu.textContent = err.message; }
    });
    f.addEventListener("input", (e) => { if (["texte", "categorie"].includes(e.target.name)) calculer(); });
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const corps = demande();
      const combien = dernier ? `${lignes(dernier.lignes)} (${euros(dernier.montant)})` : "les lignes trouvées";
      const question = mode === "libelle"
        ? `Reclasser ${combien} en « ${corps.nouvelle_categorie} / ${corps.nouvelle_sous_categorie} » ?`
        : `Renommer « ${corps.texte} » en « ${corps.nouveau_nom} » partout (${combien}) ?`;
      if (!confirm(question)) return;
      try {
        const r = await api.post("/api/reclasser", corps);
        api.toast(`${lignes(r.lignes)} ${mode === "libelle" ? "reclassée" : "renommée"}${r.lignes > 1 ? "s" : ""}${r.regle ? ", règle enregistrée" : ""}.`, "ok");
        categories = await api.get("/api/categories");
        peindre();
      } catch (err) { echec(err); }
    });
  };
  peindre();
  if (prerempli?.texte) {
    const f = zone.querySelector("#reclasser");
    f.texte.value = prerempli.texte;
    f.texte.dispatchEvent(new Event("input", { bubbles: true }));   // l'aperçu se calcule
    f.nouvelle_categorie?.focus();
  }
}

// ----------------------------------------------------------- rejouer les règles
async function rejouer(zone) {
  zone.innerHTML = `<p class="st-intro">Applique à nouveau les règles au journal, par exemple après en avoir ajouté ou corrigé.
      Seules les règles comptent ici (la catégorie donnée par la banque n'est pas gardée au journal). Une ligne
      <b>classée à la main</b> ne bouge jamais.</p>
    <div class="cards">
      <div class="card"><h3>Les lignes à classer</h3>
        <p class="st-intro">Les lignes « À classer », sans catégorie, ou en « Divers / Non catégorisé ».</p>
        <button class="btn btn-primary" type="button" data-portee="a_classer">${icone("repeat")}Rejouer sur les lignes à classer</button></div>
      <div class="card"><h3>Toutes les lignes, sauf celles classées à la main</h3>
        <p class="st-intro">Utile après avoir corrigé une règle : les lignes qu'elle avait classées suivent la correction.</p>
        <button class="btn" type="button" data-portee="toutes_sauf_main">${icone("repeat")}Rejouer sur toutes les lignes</button></div>
    </div>`;
  zone.querySelectorAll("[data-portee]").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.portee === "toutes_sauf_main"
        && !confirm("Rejouer les règles sur tout le journal ? Les lignes classées à la main ne bougent pas.")) return;
    b.disabled = true;
    try {
      const r = await api.post("/api/rejouer", { portee: b.dataset.portee });
      api.toast(r.lignes ? `${lignes(r.lignes)} changée${r.lignes > 1 ? "s" : ""}.` : "Aucune ligne n'a changé.", "ok");
    } catch (err) { echec(err); } finally { b.disabled = false; }
  }));
}
