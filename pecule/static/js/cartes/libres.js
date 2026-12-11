// Les tuiles libres du Tableau de bord (spec lot 9 § 6.4) : « Courbe ou barres » suit de 1 à 5 éléments (une
// catégorie, une sous-catégorie, une charge, les opérations dont le libellé contient un texte, le solde d'un livret,
// ou un ensemble : revenus, dépenses, solde, épargne versée) ; « Chiffre » donne le total d'un élément sur une période
// face à la même période un an plus tôt. Les calculs sont ceux du serveur (/api/tuiles/serie, /api/tuiles/chiffre).
import * as api from "../api.js";
import { echapper, euros, MOIS, plier } from "../format.js";
import * as G from "../graphiques.js";
import { EDITEURS_REGLAGES, enregistrer } from "./index.js";

const TEXTE_MIN = 2;
const TEXTE_MAX = 40;
const NOMS_ENSEMBLE = { revenus: "Revenus", depenses: "Dépenses", solde: "Solde", epargne: "Épargne versée" };
let disponibles = null;   // /api/tuiles/elements, lu une fois par affichage de la page

function chargerDisponibles(neuf = false) {
  if (!disponibles || neuf) disponibles = api.get("/api/tuiles/elements").catch((err) => { disponibles = null; throw err; });
  return disponibles;
}

/** Une clé lisible d'un élément (pour les sélecteurs et la comparaison). */
export function cleElement(e) {
  if (!e) return "";
  if (e.genre === "sous_categorie") return `sous_categorie:${e.categorie} › ${e.nom}`;
  if (e.genre === "libelle") return `libelle:${e.texte}`;
  return `${e.genre}:${e.nom ?? e.id}`;
}

/** Le nom d'un élément à l'écran, d'après la liste des éléments proposables. */
function nomElement(e, d) {
  if (!e) return "";
  if (e.genre === "ensemble") return NOMS_ENSEMBLE[e.nom] || e.nom;
  if (e.genre === "categorie") return e.nom;
  if (e.genre === "sous_categorie") return `${e.categorie} › ${e.nom}`;
  if (e.genre === "libelle") return `« ${e.texte} »`;
  const liste = e.genre === "charge" ? d?.charges : d?.livrets;
  return liste?.find((x) => x.id === e.id)?.libelle || (e.genre === "charge" ? "une charge supprimée" : "un livret supprimé");
}

/** Le dialogue de choix d'un élément, ouvert au-dessus de `parent` ; rend l'élément choisi, ou null. */
export async function choisirElement(parent) {
  const d = await chargerDisponibles(true);
  const groupes = [
    ["Ensemble", d.ensemble.map((x) => ({ genre: "ensemble", nom: x.nom }))],
    ["Catégories", d.categories.map((x) => ({ genre: "categorie", nom: x.nom }))],
    ["Sous-catégories", d.sous_categories.map((x) => ({ genre: "sous_categorie", categorie: x.categorie, nom: x.nom }))],
    ["Charges", d.charges.map((x) => ({ genre: "charge", id: x.id }))],
    ["Livrets (solde)", d.livrets.map((x) => ({ genre: "livret", id: x.id }))],
  ].filter(([, liste]) => liste.length);
  parent.querySelector("#tb-element")?.remove();
  const dialogue = document.createElement("dialog");
  dialogue.className = "ma-dialogue";
  dialogue.id = "tb-element";
  dialogue.setAttribute("aria-label", "Choisir un élément");
  dialogue.innerHTML = `<div class="tl-choix"><h2>Choisir un élément</h2>
      <input type="search" placeholder="Rechercher une catégorie, une charge, un livret…" aria-label="Rechercher">
      ${groupes.map(([titre, liste]) => `<section class="tl-groupe"><h3>${echapper(titre)}</h3><div class="tl-choix-liste">${liste.map((e) => {
    const nom = nomElement(e, d);
    return `<button type="button" class="btn" data-element="${echapper(JSON.stringify(e))}" data-cle="${echapper(cleElement(e))}"
          data-recherche="${echapper(plier(nom))}">${echapper(nom)}</button>`;
  }).join("")}</div></section>`).join("")}
      <section class="tl-groupe tl-texte"><h3>Libellé contenant…</h3>
        <p class="st-intro">Les opérations dont le libellé contient ce texte (sans tenir compte des accents ni des majuscules).</p>
        <div class="tl-texte-ligne"><input name="texte" maxlength="${TEXTE_MAX}" placeholder="par exemple : boulangerie">
          <button type="button" class="btn" data-action="texte">Utiliser ce texte</button></div>
        <p class="msg" hidden></p></section>
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="annuler">Annuler</button></div></div>`;
  parent.append(dialogue);
  return new Promise((resoudre) => {
    let choix = null;
    const finir = (e) => { choix = e; dialogue.close(); };
    dialogue.addEventListener("close", () => { dialogue.remove(); resoudre(choix); });
    dialogue.querySelector("input[type=search]").addEventListener("input", (ev) => {
      const q = plier(ev.target.value.trim());
      dialogue.querySelectorAll("[data-recherche]").forEach((b) => { b.hidden = Boolean(q) && !b.dataset.recherche.includes(q); });
      dialogue.querySelectorAll(".tl-groupe:not(.tl-texte)").forEach((s) => {
        s.hidden = ![...s.querySelectorAll("[data-recherche]")].some((b) => !b.hidden);
      });
    });
    // Entrée ne doit pas envoyer le formulaire de la roue crantée qui contient ce dialogue
    dialogue.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" || ev.target.tagName !== "INPUT") return;
      ev.preventDefault();
      if (ev.target.name === "texte") dialogue.querySelector("[data-action=texte]").click();
    });
    dialogue.addEventListener("click", (ev) => {
      const b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.element) finir(JSON.parse(b.dataset.element));
      else if (b.dataset.action === "annuler") finir(null);
      else if (b.dataset.action === "texte") {
        const texte = dialogue.querySelector("input[name=texte]").value.split(/\s+/).filter(Boolean).join(" ");
        if (texte.length < TEXTE_MIN) {
          const msg = dialogue.querySelector(".tl-texte .msg");
          msg.textContent = `Écris au moins ${TEXTE_MIN} caractères.`;
          msg.hidden = false;
        } else finir({ genre: "libelle", texte });
      }
    });
    dialogue.showModal();
  });
}

// ------------------------------------------------------------- roue crantée
EDITEURS_REGLAGES.elements = (bloc, r, valeur) => {
  let elements = Array.isArray(valeur) ? [...valeur] : [];
  async function peindre() {
    const d = await chargerDisponibles().catch(() => null);
    bloc.innerHTML = `<fieldset class="tl-elements"><legend>${echapper(r.libelle)} (${r.min} à ${r.max})</legend>
      <ol>${elements.map((e, i) => `<li data-cle="${echapper(cleElement(e))}"><span class="tl-pastille" style="background:var(--serie-${i + 1})"></span>
        <span class="tl-nom">${echapper(nomElement(e, d))}</span>
        <button type="button" class="btn btn-ghost" data-retirer="${i}" aria-label="Retirer « ${echapper(nomElement(e, d))} »">✕</button></li>`).join("")}</ol>
      ${elements.length ? "" : '<p class="st-intro">Aucun élément pour l\'instant.</p>'}
      <button type="button" class="btn" data-ajouter-element${elements.length >= r.max ? " disabled" : ""}>+ Ajouter un élément</button></fieldset>`;
  }
  bloc.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.retirer !== undefined) elements.splice(Number(b.dataset.retirer), 1);
    else if (b.hasAttribute("data-ajouter-element")) {
      const e = await choisirElement(bloc.closest("dialog") || document.body);
      if (e && !elements.some((x) => cleElement(x) === cleElement(e))) elements = [...elements, e].slice(0, r.max);
    } else return;
    await peindre();
  });
  peindre();
  return { valeur: () => elements };
};

EDITEURS_REGLAGES.element = (bloc, r, valeur) => {
  let element = valeur || null;
  async function peindre() {
    const d = await chargerDisponibles().catch(() => null);
    bloc.innerHTML = `<div class="tl-element"><span class="champ-titre">${echapper(r.libelle)}</span>
      <span class="tl-nom" data-cle="${echapper(cleElement(element))}">${element ? echapper(nomElement(element, d)) : "Aucun pour l'instant"}</span>
      <button type="button" class="btn" data-ajouter-element>${element ? "Changer…" : "Choisir…"}</button></div>`;
  }
  bloc.addEventListener("click", async (ev) => {
    if (!ev.target.closest("[data-ajouter-element]")) return;
    const e = await choisirElement(bloc.closest("dialog") || document.body);
    if (e) { element = e; await peindre(); }
  });
  peindre();
  return { valeur: () => element };
};

// ------------------------------------------------------------------ affichage
/** Le titre automatique : « A », « A et B », « n éléments » (quand la personne n'en a pas choisi). */
function titreAuto(noms) {
  if (noms.length <= 1) return noms[0] || "";
  if (noms.length === 2) return `${noms[0]} et ${noms[1]}`;
  return `${noms.length} éléments`;
}

function poserTitre(corps, ctx, titre) {
  if (ctx.tuile?.titre || !titre) return;
  const h2 = corps.closest(".carte-cadre")?.querySelector(":scope > h2");
  if (h2) h2.textContent = titre;
}

function introuvable(libelle, ctx) {
  return `<p class="msg tl-introuvable">Élément introuvable : ${echapper(libelle)}${ctx.regler
    ? ' <button type="button" class="btn btn-ghost" data-regler>Régler la tuile</button>' : ""}</p>`;
}

function brancherRegler(corps, ctx) {
  corps.querySelectorAll("[data-regler]").forEach((b) => b.addEventListener("click", () => ctx.regler?.()));
}

enregistrer({
  id: "courbe", titre: "Courbe ou barres", page: "tableau-de-bord", largeur: "moitie", reglerAvantAjout: true,
  indice: "Une catégorie, une dépense, un livret… période par période.",
  async afficher(corps, ctx) {
    const r = ctx.reglages || {};
    const elements = r.elements || [];
    if (!elements.length) {
      corps.innerHTML = `<p class="msg">Choisis au moins un élément à suivre.${ctx.regler
        ? ' <button type="button" class="btn btn-ghost" data-regler>Régler la tuile</button>' : ""}</p>`;
      brancherRegler(corps, ctx);
      return;
    }
    const d = await api.post("/api/tuiles/serie", { elements, regroupement: r.regroupement || "mois",
      periode: r.periode || "annee", annee: ctx.annee });
    poserTitre(corps, ctx, titreAuto(d.series.map((s) => s.libelle)));
    // la couleur suit l'élément (sa place dans la liste), pas son rang parmi ceux qu'on a pu dessiner
    const dessinees = d.series.map((s, i) => ({ ...s, couleur: i })).filter((s) => !s.introuvable);
    const messages = d.series.filter((s) => s.introuvable).map((s) => introuvable(s.libelle, ctx)).join("");
    if (!dessinees.length) { corps.innerHTML = messages; brancherRegler(corps, ctx); return; }
    const etiquettes = d.periodes.map((p) => p.libelle);
    corps.innerHTML = `${messages}
      ${dessinees.length > 1 ? `<ul class="tl-legende">${dessinees.map((s) => `<li><span class="tl-pastille" style="background:var(--serie-${
  s.couleur + 1})"></span>${echapper(s.libelle)}</li>`).join("")}</ul>` : ""}
      <div class="tl-graphique" role="img" aria-label="${echapper(dessinees.map((s) => s.libelle).join(", "))}, par période"></div>
      <details class="tl-chiffres"><summary>Voir les chiffres</summary><div class="cp-defile"><table class="table">
        <thead><tr><th>Période</th>${dessinees.map((s) => `<th class="num">${echapper(s.libelle)}</th>`).join("")}</tr></thead>
        <tbody>${etiquettes.map((l, k) => `<tr><td>${echapper(l)}</td>${dessinees.map((s) => `<td class="num montant">${
  echapper(euros(s.valeurs[k]))}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
    brancherRegler(corps, ctx);
    const p = G.palette();
    const style = r.style || "courbe";
    G.monter(corps.querySelector(".tl-graphique"), {
      ...G.base(p), legend: { show: false },
      grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
      xAxis: G.axeCategories(p, etiquettes), yAxis: G.axeEuros(p),
      series: dessinees.map((s) => {
        const couleur = p.series[s.couleur];
        return style === "barres" ? G.barres(couleur, s.valeurs, { nom: s.libelle })
          : G.courbe(couleur, s.valeurs, { nom: s.libelle, aire: style === "aire" });
      }),
    });
  },
});

const jour = (iso, annee) => {
  const j = Number(iso.slice(8, 10));
  return `${j === 1 ? "1er" : j} ${MOIS[Number(iso.slice(5, 7)) - 1]}${annee ? ` ${iso.slice(0, 4)}` : ""}`;
};

/** « juin 2026 » pour un mois entier, sinon « du 1er au 10 juin », « du 1er janvier au 15 mars 2026 »… */
export function periodeEnMots(du, au) {
  const finDuMois = new Date(Date.UTC(Number(au.slice(0, 4)), Number(au.slice(5, 7)), 0)).getUTCDate();
  if (du.slice(0, 7) === au.slice(0, 7) && du.endsWith("-01") && Number(au.slice(8, 10)) === finDuMois) {
    return `${MOIS[Number(du.slice(5, 7)) - 1]} ${du.slice(0, 4)}`;
  }
  if (du.slice(0, 4) !== au.slice(0, 4)) return `du ${jour(du, true)} au ${jour(au, true)}`;
  if (du.slice(0, 7) === au.slice(0, 7)) return `du ${du.endsWith("-01") ? "1er" : Number(du.slice(8, 10))} au ${jour(au)} ${au.slice(0, 4)}`;
  return `du ${jour(du)} au ${jour(au)} ${au.slice(0, 4)}`;
}

/** L'écart sur un an, en mots (jamais par la couleur seule). */
export function ecartEnMots(evolution) {
  if (evolution === null || evolution === undefined) return "pas de comparaison";
  const pct = Math.round(evolution * 100);
  if (pct === 0) return "= stable sur un an";
  return pct > 0 ? `▲ +${pct} % sur un an, en hausse` : `▼ −${Math.abs(pct)} % sur un an, en baisse`;
}

enregistrer({
  id: "chiffre", titre: "Chiffre", page: "tableau-de-bord", largeur: "tiers", reglerAvantAjout: true,
  indice: "Un total sur une période, comparé à l'an dernier.",
  async afficher(corps, ctx) {
    const r = ctx.reglages || {};
    if (!r.element) {
      corps.innerHTML = `<p class="msg">Choisis l'élément à compter.${ctx.regler
        ? ' <button type="button" class="btn btn-ghost" data-regler>Régler la tuile</button>' : ""}</p>`;
      brancherRegler(corps, ctx);
      return;
    }
    const d = await api.post("/api/tuiles/chiffre", { element: r.element, periode: r.periode || "mois" });
    poserTitre(corps, ctx, d.libelle);
    if (d.introuvable) { corps.innerHTML = introuvable(d.libelle, ctx); brancherRegler(corps, ctx); return; }
    const livret = r.element.genre === "livret";
    corps.innerHTML = `<div class="tl-chiffre">
      <b class="tl-valeur montant">${echapper(euros(d.valeur))}</b>
      <span class="tl-ecart" data-sens="${d.evolution > 0 ? "hausse" : d.evolution < 0 ? "baisse" : "egal"}">${echapper(ecartEnMots(d.evolution))}</span>
      <span class="tl-periode">${livret ? `solde au ${jour(d.au, true)}` : echapper(periodeEnMots(d.du, d.au))}</span>
      ${d.precedente !== null && d.precedente !== undefined ? `<small class="tl-avant">Il y a un an : ${echapper(euros(d.precedente))}</small>` : ""}
    </div>`;
  },
});
