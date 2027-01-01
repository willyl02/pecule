// Comparer : un mois, une année ou des dates au choix, face à une autre période. Ce qui a changé, par catégorie ou par
// commerce ; chaque ligne mène à ses opérations. Les choix vivent dans l'adresse (#/comparer?mois=…&avec=…).
import * as api from "../api.js";
import { echapper, euros, MOIS } from "../format.js";
import { icone } from "../icones.js";
import { decalerMois, navMois, nomMois } from "../cartes/nav-mois.js";

const AVEC = { avant: "avant", "an-dernier": "un an plus tôt", "moyenne-3": "la moyenne des 3 mois d'avant",
  "moyenne-6": "la moyenne des 6 mois d'avant", "moyenne-12": "la moyenne des 12 mois d'avant", dates: "d'autres dates" };
const AVANT = { mois: "le mois d'avant", annee: "l'année d'avant", dates: "la même durée, juste avant" };
const pourcent = (p) => (p === null ? "" : `${p > 0 ? "+" : ""}${Math.round(p * 100)} %`);
const entiers = (c) => euros(c, { centimes: false });
const ecart = (c) => `<span class="montant">${c > 0 ? "+" : ""}${entiers(c)}</span>`;
const majuscule = (t) => t[0].toUpperCase() + t.slice(1);
const jour = (iso) => `${Number(iso.slice(8))}${iso.endsWith("-01") ? "er" : ""} ${MOIS[Number(iso.slice(5, 7)) - 1]}`;

function bornes(e) {
  if (e.vue === "annee") return { du: `${e.annee}-01-01`, au: `${e.annee}-12-31` };
  if (e.vue === "dates") return { du: e.du, au: e.au };
  if (!e.mois) return {};                                          // le dernier mois complet du journal
  const [a, m] = e.mois.split("-").map(Number);
  return { du: `${e.mois}-01`, au: `${e.mois}-${String(new Date(a, m, 0).getDate()).padStart(2, "0")}` };
}

/** Les opérations derrière un chiffre, dans le Journal. */
function journal(d, periode, extra) {
  return `#/journal?${new URLSearchParams({ annee: "toutes", du: periode.du, au: periode.au, type: d.type, budget: "true", ...extra })}`;
}

function barre(l, max) {
  const part = Math.round((Math.abs(l.ecart) / max) * 50);
  return `<span class="co-barre" aria-hidden="true">${part ? `<i class="${l.ecart > 0 ? "co-plus" : "co-moins"}" style="width:${part}%"></i>` : ""}</span>`;
}

function ligne(d, l, max, { nom, extra, sous = false, plis = "", cache = false, note = "" }) {
  const ici = { du: d.du, au: d.arret || d.au };
  const montant = (v, periode) => (v && periode?.du ? `<a href="${journal(d, periode, extra)}"><span class="montant">${entiers(v)}</span></a>`
    : `<span class="montant">${v ? entiers(v) : "–"}</span>`);
  return `<tr${sous ? ` class="co-sous" data-sous="${echapper(plis)}"` : ""}${cache ? " hidden" : ""}><th scope="row">${!sous && plis ? `<button type="button" class="co-plier"
      data-plier="${echapper(plis)}" aria-expanded="false">${icone("right")}${echapper(nom)}</button>` : echapper(nom)}${note ? ` <small>${note}</small>` : ""}</th>
    <td class="co-dessin">${barre(l, max)}</td>
    <td class="num co-autre">${montant(l.autre, d.autre)}</td><td class="num">${montant(l.ici, ici)}<small class="co-etroit">contre ${l.autre ? `<span class="montant">${entiers(l.autre)}</span>` : "0"}</small></td>
    <td class="num"><b>${l.ecart ? ecart(l.ecart) : "="}</b>${l.part !== null && l.ecart ? `<small>${pourcent(l.part)}</small>` : ""}</td></tr>`;
}

function parCategorie(d) {
  const max = Math.max(...d.categories.map((c) => Math.abs(c.ecart)), 1);
  return d.categories.map((c) => {
    const nom = c.categorie || "Sans catégorie", detail = c.sous.length > 1 || (c.sous[0]?.sous_categorie ?? "") !== "";
    return ligne(d, c, max, { nom, extra: c.categorie ? { categorie: c.categorie } : {}, plis: detail ? nom : "" })
      + (detail ? c.sous.map((s) => ligne(d, s, max, { nom: s.sous_categorie || "Sans sous-catégorie", sous: true, plis: nom, cache: true,
        extra: { categorie: c.categorie, ...(s.sous_categorie ? { sous_categorie: s.sous_categorie } : {}) } })).join("") : "");
  }).join("");
}

function parCommerce(d) {
  const max = Math.max(...d.commerces.map((c) => Math.abs(c.ecart)), 1);
  return d.commerces.map((c) => ligne(d, c, max, { nom: c.nom, extra: { texte: c.texte },
    note: !c.autre ? "nouveau" : !c.ici ? "plus rien" : c.nombre > 1 ? `${c.nombre} fois` : "" })).join("");
}

/** « Le plus : Courses (+120 €)… À l'inverse : Transport (−40 €)… » */
function resume(d) {
  const tri = [...d.categories].filter((c) => c.ecart).sort((a, b) => b.ecart - a.ecart);
  const dire = (liste) => liste.map((c) => `${echapper(c.categorie || "Sans catégorie")} (${ecart(c.ecart)})`).join(", ");
  const plus = tri.filter((c) => c.ecart > 0).slice(0, 3), moins = tri.filter((c) => c.ecart < 0).reverse().slice(0, 3);
  return [plus.length ? `En plus : ${dire(plus)}.` : "", moins.length ? `En moins : ${dire(moins)}.` : ""].filter(Boolean).join(" ");
}

export async function afficher(conteneur, parametres) {
  const q = parametres.query;
  const e = { vue: ["annee", "dates"].includes(q.get("vue")) ? q.get("vue") : "mois", mois: q.get("mois") || "", annee: Number(q.get("an")) || parametres.annee,
    du: q.get("du") || "", au: q.get("au") || "", avec: AVEC[q.get("avec")] ? q.get("avec") : "avant", avec_du: q.get("avec_du") || "",
    avec_au: q.get("avec_au") || "", type: q.get("type") === "Revenu" ? "Revenu" : "Dépense", entier: q.get("entier") === "true",
    par: q.get("par") === "commerce" ? "commerce" : "categorie" };
  const ici = location.hash.split("?")[0];
  conteneur.innerHTML = `<div class="head"><div><h1>Comparer</h1><div class="head-sub">Ce qui a changé d'une période à l'autre.</div></div></div>
    <form class="card co-choix" id="co-choix"></form><div id="co-resultat" aria-live="polite"></div>`;
  const form = conteneur.querySelector("#co-choix"), zone = conteneur.querySelector("#co-resultat");

  const peindreChoix = (d) => {
    const bouton = (cle, v, texte) => `<button type="button" class="btn btn-ghost" data-${cle}="${v}" aria-pressed="${e[cle] === v}">${texte}</button>`;
    const date = (n, nom) => `<input type="date" name="${n}" aria-label="${nom}" value="${e[n]}">`;
    const quand = e.vue === "mois" ? navMois(nomMois(e.mois)) : e.vue === "annee" ? navMois(String(e.annee), "", "Année")
      : `<span class="co-dates">du ${date("du", "Du")} au ${date("au", "Au")}</span>`;
    form.innerHTML = `<div class="co-ligne"><span class="qa-periode" role="group" aria-label="Période">${bouton("vue", "mois", "Mois")}${bouton("vue", "annee", "Année")}${bouton("vue", "dates", "Dates")}</span>${quand}
        <span class="qa-periode co-type" role="group" aria-label="Quoi">${bouton("type", "Dépense", "Dépenses")}${bouton("type", "Revenu", "Revenus")}</span></div>
      <div class="co-ligne"><label class="co-avec">Comparer avec <select name="avec">${Object.entries(AVEC).filter(([v]) => e.vue === "mois" || !v.startsWith("moyenne")).map(([v, t]) =>
    `<option value="${v}"${e.avec === v ? " selected" : ""}>${v === "avant" ? AVANT[e.vue] : t}</option>`).join("")}</select></label>
        ${e.avec === "dates" ? `<span class="co-dates">du ${date("avec_du", "L'autre période, du")} au ${date("avec_au", "L'autre période, au")}</span>` : ""}
        ${d?.en_cours ? `<label class="check"><input type="checkbox" name="jusqu_ici"${e.entier ? "" : " checked"}> S'arrêter au même jour</label>` : ""}</div>`;
  };

  const peindre = (d) => {
    const arret = d.arret ? `, jusqu'au ${jour(d.arret)}` : "", sens = d.type === "Dépense" ? "dépensés" : "reçus";
    const t = d.total;
    const lignes = e.par === "commerce" ? parCommerce(d) : parCategorie(d);
    zone.innerHTML = `<div class="tb-tuiles">
        <div class="tb-tuile"><span class="tb-titre">${echapper(majuscule(d.nom))}${arret}</span><b class="tb-valeur"><span class="montant">${euros(t.ici)}</span></b><small>${sens}, en ${t.nombre} opération${t.nombre > 1 ? "s" : ""}</small></div>
        <div class="tb-tuile"><span class="tb-titre">${echapper(majuscule(d.autre.nom))}${arret && ", au même jour"}</span><b class="tb-valeur"><span class="montant">${euros(t.autre)}</span></b><small>${sens}</small></div>
        <div class="tb-tuile"><span class="tb-titre">Écart</span><b class="tb-valeur"><span class="montant">${euros(t.ecart, { signe: true })}</span></b><small>${pourcent(t.part) || "–"}</small></div></div>
      <section class="card tb-carte"><div class="co-tete"><h2>Ce qui a changé</h2><span class="qa-periode" role="group" aria-label="Ranger par">
          <button type="button" class="btn btn-ghost" data-par="categorie" aria-pressed="${e.par === "categorie"}">Par catégorie</button>
          <button type="button" class="btn btn-ghost" data-par="commerce" aria-pressed="${e.par === "commerce"}">Par commerce</button></span></div>
        ${resume(d) ? `<p class="co-resume">${resume(d)}</p>` : ""}
        ${d.epargne ? `<p class="co-resume">${d.type === "Dépense" ? "Mis de côté, compté à part" : "Repris sur l'épargne, compté à part"} : <span class="montant">${euros(d.epargne.ici)}</span>, pour <span class="montant">${euros(d.epargne.autre)}</span>.</p>` : ""}
        ${lignes ? `<div class="table-defile"><table class="table co-table"><thead><tr><th scope="col">${e.par === "commerce" ? "Commerce" : "Catégorie"}</th>
            <th scope="col" class="co-dessin"><span class="sr-only">Écart</span></th><th scope="col" class="num co-autre">${echapper(majuscule(d.autre.nom))}</th>
            <th scope="col" class="num">${echapper(majuscule(d.nom))}</th><th scope="col" class="num">Écart</th></tr></thead><tbody>${lignes}</tbody></table></div>
          ${e.par === "commerce" && d.autres_commerces ? `<p class="co-resume">Et ${d.autres_commerces} autre${d.autres_commerces > 1 ? "s" : ""}, qui ont moins bougé.</p>` : ""}`
    : '<p class="tb-vide">Aucune opération dans ces deux périodes.</p>'}
        <details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>Une barre vers la droite, en orange : plus que l'autre période ; vers la gauche, en bleu : moins.
          Touche un montant pour voir ses opérations dans le Journal. Un achat par carte compte à sa date d'achat ; les versements d'épargne sont à part, ce ne sont pas des dépenses.
          Un commerce se reconnaît aux mots de son libellé, sans les dates ni les références.</p></details></section>`;
  };

  let demande = 0, dernier = null;
  const charger = async () => {
    const moi = ++demande;
    if (e.avec.startsWith("moyenne") && e.vue !== "mois") e.avec = "avant";
    const manque = (e.vue === "dates" && !(e.du && e.au)) || (e.avec === "dates" && !(e.avec_du && e.avec_au));
    const garde = { vue: e.vue !== "mois" && e.vue, mois: e.vue === "mois" && e.mois, an: e.vue === "annee" && e.annee, du: e.vue === "dates" && e.du, au: e.vue === "dates" && e.au,
      avec: e.avec !== "avant" && e.avec, avec_du: e.avec === "dates" && e.avec_du, avec_au: e.avec === "dates" && e.avec_au,
      type: e.type !== "Dépense" && e.type, entier: e.entier, par: e.par !== "categorie" && e.par };
    const adresse = new URLSearchParams(Object.entries(garde).filter(([, v]) => v).map(([k, v]) => [k, String(v)])).toString();
    if (location.hash.split("?")[0] === ici) history.replaceState(null, "", `${ici}${adresse ? `?${adresse}` : ""}`);
    if (manque) { peindreChoix(dernier); zone.innerHTML = '<p class="tb-vide">Choisis les dates à comparer.</p>'; return; }
    const p = new URLSearchParams({ ...bornes(e), avec: e.avec, type: e.type, entier: e.entier, ...(e.avec === "dates" ? { avec_du: e.avec_du, avec_au: e.avec_au } : {}) });
    const d = await api.get(`/api/comparer?${p}`);
    if (moi !== demande || location.hash.split("?")[0] !== ici) return;
    dernier = d;
    if (e.vue === "mois") e.mois = d.du.slice(0, 7);
    peindreChoix(d);
    peindre(d);
  };
  const essayer = () => charger().catch((err) => { peindreChoix(dernier); zone.innerHTML = `<p class="tb-vide">${echapper(err.message)}</p>`; });

  form.addEventListener("submit", (ev) => ev.preventDefault());
  form.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.nav) {
      if (e.vue === "mois") e.mois = decalerMois(e.mois, Number(b.dataset.nav));
      else e.annee += Number(b.dataset.nav);
    } else if (b.dataset.vue) {
      if (b.dataset.vue === "dates" && dernier && !e.du) { e.du = dernier.du; e.au = dernier.arret || dernier.au; }
      e.vue = b.dataset.vue;
    } else if (b.dataset.type) e.type = b.dataset.type;
    essayer();
  });
  form.addEventListener("change", (ev) => {
    if (ev.target.name === "jusqu_ici") e.entier = !ev.target.checked;
    else {
      if (ev.target.name === "avec" && ev.target.value === "dates" && dernier && !e.avec_du) { e.avec_du = dernier.autre.du || ""; e.avec_au = dernier.autre.au || ""; }
      e[ev.target.name] = ev.target.value;
    }
    essayer();
  });
  zone.addEventListener("click", (ev) => {
    const pli = ev.target.closest("[data-plier]"), par = ev.target.closest("[data-par]");
    if (pli) {
      const ouvert = pli.getAttribute("aria-expanded") !== "true";
      pli.setAttribute("aria-expanded", String(ouvert));
      zone.querySelectorAll(".co-sous").forEach((tr) => { if (tr.dataset.sous === pli.dataset.plier) tr.hidden = !ouvert; });
    } else if (par) { e.par = par.dataset.par; essayer(); }
  });
  await essayer();
}
