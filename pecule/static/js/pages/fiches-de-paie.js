// Les fiches de paie : déposer les PDF (ou l'archive .zip du coffre-fort), voir où part le brut, ce qui change d'un mois
// à l'autre et d'une année à l'autre. Pécule garde les chiffres, jamais les fichiers (pecule/paie.py).
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros, pluriel } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const nomMois = (m) => MOIS[Number(m.slice(5, 7)) - 1];
const moisAnnee = (m) => `${nomMois(m)} ${m.slice(0, 4)}`;
const montant = (c, options) => (c === null || c === undefined ? "–" : `<span class="montant">${euros(c, options)}</span>`);
const taux = (part, tout) => (tout > 0 ? `${(100 * part / tout).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %` : "–");
const liste = (mots) => (mots.length > 1 ? `${mots.slice(0, -1).join(", ")} et ${mots.at(-1)}` : mots[0] || "");

function depot(nom) {
  return `<label class="im-depot" id="fp-depot">${icone("upload")}
      <b>Dépose ${nom ? `les fiches de paie` : "tes fiches de paie"} ici, ou clique pour les choisir</b>
      <small>Des PDF, ou l'archive .zip de ton coffre-fort en une seule fois. Pécule reconnaît la personne à son prénom, garde les
        chiffres et oublie les fichiers. Déposer deux fois la même fiche ne la compte qu'une fois.</small>
      <input type="file" accept=".pdf,.zip,application/pdf,application/zip" multiple class="sr-only"></label>
    <div id="fp-recu" aria-live="polite"></div>`;
}

function tuiles(v) {
  const t = v.total;
  const n = v.fiches.length;
  const primes = v.familles.filter((f) => ["ponctuelles", "participation"].includes(f.id)).reduce((s, f) => s + f.montant, 0);
  const face = (cle) => (v.avant ? ` · ${euros(t[cle] - v.avant[cle], { signe: true, centimes: false })} face à ${v.annee - 1}` : "");
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur montant">${euros(valeur, { centimes: false })}</b><small>${note}</small></div>`;
  return `<section class="tb-tuiles" id="fp-tuiles" aria-label="L'année ${v.annee} en chiffres">
      ${tuile("Versé sur le compte", t.net_paye, `${euros(t.net_paye / n, { centimes: false })} par mois en moyenne${face("net_paye")}`)}
      ${tuile("Salaire brut", t.brut, `avant cotisations${face("brut")}`)}
      ${tuile("Primes ponctuelles et participation", primes, "fin d'année, vacances, intéressement…")}
      ${tuile("Cotisations", t.cotisations, `${taux(t.cotisations, t.brut)} du brut`)}
      ${tuile("Impôt prélevé", t.impot, `${taux(t.impot, t.net_imposable)} du net imposable`)}
      ${tuile("Net imposable", t.net_imposable, n === 12 ? "à comparer à ta déclaration" : `sur ${pluriel(n, "mois", "mois")}`)}
    </section>`;
}

function graphe(el, v) {
  if (typeof echarts === "undefined") return;
  const p = G.palette();
  const serie = (nom, cle, couleur, dernier) => {
    const s = G.barres(couleur, v.fiches.map((f) => f[cle] || 0), { nom, pile: "paie" });
    return { ...s, itemStyle: { color: couleur, borderColor: p.surface, borderWidth: 1, borderRadius: dernier ? [4, 4, 0, 0] : 0 } };
  };
  G.monter(el, {
    ...G.base(p), tooltip: G.bulleEuros(p, { titre: (m) => moisAnnee(m) }),
    xAxis: G.axeCategories(p, v.fiches.map((f) => f.mois), { libelles: (m) => COURTS[Number(m.slice(5, 7)) - 1] }), yAxis: G.axeEuros(p),
    series: [serie("Versé sur le compte", "net_paye", p.series[0]), serie("Cotisations", "cotisations", p.series[1]),
      serie("Impôt prélevé", "impot", p.series[2], true)],
  });
}

function carteFamilles(v) {
  const lignes = v.familles.map((f) => `<tr><th scope="row">${echapper(f.nom)}</th><td class="num">${montant(f.montant)}</td>
      ${v.avant ? `<td class="num">${montant(f.avant)}</td><td class="num">${montant(f.montant - f.avant, { signe: true })}</td>` : ""}</tr>`).join("");
  return `<section class="card tb-carte"><h2>D'où vient l'argent</h2>${lignes ? `<div class="cp-defile"><table class="table" id="fp-familles"><thead><tr>
      <th scope="col">Ligne de paie</th><th scope="col" class="num">${v.annee}</th>${v.avant
    ? `<th scope="col" class="num">${v.annee - 1}</th><th scope="col" class="num">Écart</th>` : ""}</tr></thead><tbody>${lignes}</tbody></table></div>
      <p class="an-note">${icone("info")}<span>Avant cotisations et impôt pour le salaire et les primes${v.avant && v.fiches.length < 12 ? ` ; ${v.annee - 1} sur les mêmes mois` : ""}.</span></p>`
    : '<p class="tb-vide" id="fp-familles">Ces fiches donnent les totaux, pas le détail des lignes.</p>'}</section>`;
}

function cartePrimes(v) {
  return `<section class="card tb-carte"><h2>Les primes de l'année</h2>${v.ponctuelles.length
    ? `<div class="cp-defile"><table class="table" id="fp-primes"><thead><tr><th scope="col">Prime</th><th scope="col">Quand</th>
        <th scope="col" class="num">Montant</th></tr></thead><tbody>${v.ponctuelles.map((x) => `<tr><th scope="row">${echapper(x.nom)}</th>
        <td>${liste(x.mois.map(nomMois))}</td><td class="num">${montant(x.montant)}</td></tr>`).join("")}</tbody></table></div>`
    : '<p class="tb-vide" id="fp-primes">Pas de prime ponctuelle sur ces fiches.</p>'}</section>`;
}

function virement(f) {
  if (f.virement) return `<span class="fp-recu">${icone("check")}le ${dateCourte(f.virement)}</span>`;
  return f.virement === false ? '<span class="tag">pas trouvé</span>' : "–";
}

function detail(f) {
  const partie = (titre, cle) => {
    const lignes = f.lignes.filter((l) => l.partie === cle);
    return lignes.length ? `<h4>${titre}</h4><ul>${lignes.map((l) => `<li><span>${echapper(l.libelle)}</span>${montant(l.montant)}</li>`).join("")}</ul>` : "";
  };
  const pourquoi = f.changements.length ? `<p class="fp-pourquoi"><b>Face à la fiche d'avant :</b> ${f.changements.map((c) =>
    `${echapper(c.nom)} ${montant(c.ecart, { signe: true })}`).join(" · ")}</p>` : "";
  const ecart = f.ecart ? `<p class="an-note">${icone("warning")}<span>L'addition de cette fiche ne tombe pas juste, à ${montant(Math.abs(f.ecart))} près :
    une ligne a pu être mal lue. Les totaux, eux, viennent de la fiche.</span></p>` : "";
  const reste = [["Cotisations", -(f.cotisations || 0)], ["Impôt prélevé", -(f.impot || 0)]].filter(([, c]) => c)
    .map(([nom, c]) => `<li><span>${nom}</span>${montant(c)}</li>`).join("");
  const recu = f.virement === null ? "" : `<p class="fp-tel">Reçu au journal : ${virement(f)}</p>`;
  return `${pourquoi}${recu}${ecart}<div class="fp-brut">${partie("Ce qui fait le brut", "brut")}</div><div class="fp-lignes"><div>${partie("Ajouté ou retiré ensuite", "divers")}${partie("Saisies", "saisie")}</div>
      <div>${reste ? `<h4>Retenu avant le versement</h4><ul>${reste}</ul>` : ""}</div></div>
    <p class="inline-actions"><button type="button" class="btn btn-ghost" data-supprimer="${f.id}" data-nom="${moisAnnee(f.mois)}">${icone("trash")}Supprimer cette fiche</button></p>`;
}

function carteMois(v) {
  const lignes = v.fiches.map((f) => `<tr class="fp-mois"><th scope="row"><button type="button" class="fp-deplier" data-fiche="${f.id}" aria-expanded="false">${
    icone("right")}${nomMois(f.mois)}</button>${f.ecart ? ` <span class="tag">à vérifier</span>` : ""}</th>
      <td class="num">${montant(f.brut)}</td><td class="num">${montant(f.cotisations)}</td><td class="num">${montant(f.impot)}</td>
      <td class="num"><b>${montant(f.net_paye)}</b></td><td>${virement(f)}</td></tr>
    <tr class="fp-detail" id="fp-d-${f.id}" hidden><td colspan="6">${detail(f)}</td></tr>`).join("");
  return `<section class="card tb-carte"><h2>Mois par mois</h2><div class="cp-defile"><table class="table" id="fp-mois"><thead><tr><th scope="col">Mois</th>
      <th scope="col" class="num">Brut</th><th scope="col" class="num">Cotisations</th><th scope="col" class="num">Impôt</th>
      <th scope="col" class="num">Versé</th><th scope="col">Reçu au journal</th></tr></thead><tbody>${lignes}</tbody></table></div>
      <p class="an-note">${icone("info")}<span>Clique sur un mois : le détail de la fiche, et ce qui explique l'écart avec le mois d'avant.</span></p></section>`;
}

function carteAnnees(v) {
  const e = v.evolution;
  if (e.length < 2) return "";
  const avecBase = e.filter((x) => x.base);
  const [debut, fin] = [avecBase[0], avecBase.at(-1)];
  const phrase = debut && fin && debut !== fin ? `<p id="fp-hausse">Ton salaire de base est passé de ${montant(debut.base)} fin ${debut.annee} à ${montant(fin.base)}
    fin ${fin.annee}, soit <b>${fin.base >= debut.base ? "+" : "−"}${taux(Math.abs(fin.base - debut.base), debut.base)}</b>.</p>` : "";
  return `<section class="card tb-carte"><h2>D'une année à l'autre</h2>${phrase}<div class="cp-defile"><table class="table" id="fp-annees"><thead><tr>
      <th scope="col">Année</th><th scope="col" class="num">Salaire de base</th><th scope="col" class="num">Brut</th><th scope="col" class="num">Primes ponctuelles</th>
      <th scope="col" class="num">Cotisations</th><th scope="col" class="num">Impôt</th><th scope="col" class="num">Versé</th></tr></thead><tbody>${e.slice().reverse()
    .map((x) => `<tr${x.annee === v.annee ? ' aria-current="true"' : ""}><th scope="row">${x.annee}${x.mois < 12 ? ` <small>(${x.mois} mois)</small>` : ""}</th>${
      [x.base, x.brut, x.ponctuelles, x.cotisations, x.impot].map((c) => `<td class="num">${montant(c, { centimes: false })}</td>`).join("")}
      <td class="num"><b>${montant(x.net_paye, { centimes: false })}</b></td></tr>`).join("")}</tbody></table></div></section>`;
}

/** Ce que la lecture a donné, et la question « à qui sont ces fiches ? » quand aucun prénom du foyer n'y est écrit. */
function recu(r, foyer) {
  const noms = foyer.filter((p) => r.personnes.includes(p.id)).map((p) => echapper(p.nom));
  const quand = r.du === r.au ? `de ${r.du && moisAnnee(r.du)}` : `de ${moisAnnee(r.du)} à ${moisAnnee(r.au)}`;
  const bon = r.lues ? `<p>${icone("check")}<span><b>${pluriel(r.lues, "fiche lue", "fiches lues")}</b> pour ${liste(noms)}, ${quand}${
    r.remplacees ? `, dont ${pluriel(r.remplacees, "déjà là et remplacée", "déjà là et remplacées")}` : ""}.</span></p>` : "";
  const qui = r.sans_nom.length ? `<div id="fp-qui"><p><b>${r.sans_nom.length > 1 ? `À qui sont ces ${r.sans_nom.length} fiches ?` : "À qui est cette fiche ?"}</b>
      Aucun prénom du foyer n'y est reconnu.</p><p class="inline-actions">${foyer.map((p) => `<button type="button" class="btn" data-de="${p.id}">${echapper(p.nom)}</button>`).join("")}</p></div>` : "";
  const mal = r.erreurs.length ? `<details${r.lues ? "" : " open"}><summary>${icone("warning")}${pluriel(r.erreurs.length, "fichier non lu", "fichiers non lus")}</summary>
      <ul>${r.erreurs.map((e) => `<li><b>${echapper(e.fichier)}</b> : ${echapper(e.message)}</li>`).join("")}</ul></details>` : "";
  return `<div class="card fp-bilan">${bon}${qui}${mal}</div>`;
}

let enAttente = null;   // des fiches lues depuis la barre d'imports du Tableau de bord, montrées à l'ouverture de la page

/** Fait lire des fiches choisies ailleurs, puis ouvre la page sur le compte rendu. À appeler dans l'événement du choix. */
export async function deposer(choisis, { seulementSiLues = false } = {}) {
  const fichiers = [...choisis];
  const r = await api.faireLire("/api/paie", fichiers);
  if (seulementSiLues && !r.lues && !r.sans_nom.length) return false;
  enAttente = { r, fichiers };
  location.hash = `#/fiches-de-paie${r.lues ? `?${new URLSearchParams({ de: r.personnes[0], annee: r.au.slice(0, 4) })}` : ""}`;
  return true;
}

export async function afficher(conteneur, parametres, dernier = enAttente) {
  enAttente = null;
  const q = parametres.query;
  const demande = new URLSearchParams();
  if (q.get("de")) demande.set("de", q.get("de"));
  demande.set("annee", q.get("annee") || parametres.annee);
  const v = await api.get(`/api/paie?${demande}`);
  const personne = v.personnes.find((p) => p.id === v.personne);
  const aller = (de, annee) => { location.hash = `#/fiches-de-paie?${new URLSearchParams({ de, ...(annee ? { annee } : {}) })}`; };
  const qui = v.personnes.length > 1 ? `<span class="segmented" role="group" aria-label="Personne" id="fp-personnes">${v.personnes.map((p) =>
    `<button type="button" data-personne="${p.id}" aria-pressed="${p.id === v.personne}">${echapper(p.nom)}</button>`).join("")}</span>` : "";
  const annees = v.annees.length > 1 ? `<span class="segmented" role="group" aria-label="Année" id="fp-annee">${v.annees.map((a) =>
    `<button type="button" data-annee="${a}" aria-pressed="${a === v.annee}">${a}</button>`).join("")}</span>` : "";
  const vide = !v.fiches.length;
  conteneur.innerHTML = `<div class="fp-page"><div class="head"><div><h1>Fiches de paie</h1><div class="head-sub">${vide
    ? `Aucune fiche pour ${echapper(personne?.nom || "cette personne")} pour l'instant.`
    : `${echapper(personne.nom)}, ${v.annee} : ${pluriel(v.fiches.length, "fiche")}.`}</div></div><div class="head-tools">${qui}${annees}</div></div>
    ${vide ? depot(personne) : `${tuiles(v)}<div class="an-pile">
      <section class="card tb-carte"><h2>Où part ton salaire</h2><div class="td-graphique" id="fp-graphe" role="img"
        aria-label="Chaque mois : ce qui est versé, les cotisations et l'impôt prélevé"></div></section>
      ${carteMois(v)}<div class="fp-deux">${carteFamilles(v)}${cartePrimes(v)}</div>${carteAnnees(v)}${depot(personne)}</div>`}</div>`;
  const page = conteneur.querySelector(".fp-page");
  if (!vide) graphe(page.querySelector("#fp-graphe"), v);

  const zone = page.querySelector("#fp-recu");
  const choix = page.querySelector("#fp-depot input");
  const montrer = (r, fichiers) => {
    zone.innerHTML = recu(r, v.personnes);
    zone.querySelectorAll("[data-de]").forEach((b) => b.addEventListener("click", () => envoyer(fichiers, b.dataset.de)));
  };
  const envoyer = async (fichiers, de = null) => {
    if (!fichiers.length) return;
    zone.innerHTML = `<p class="an-note">${icone("receipt")}<span>Lecture en cours : compte une dizaine de secondes pour plusieurs années de fiches.</span></p>`;
    try {
      const r = await api.faireLire(`/api/paie${de ? `?de=${de}` : ""}`, fichiers);
      const cible = r.personnes.includes(v.personne) || !r.personnes.length ? v.personne : r.personnes[0];
      if (!r.lues) { montrer(r, fichiers); return; }
      // sans quitter la page : ce qui vient d'être lu s'affiche, avec le compte rendu sous le dépôt
      const query = new URLSearchParams({ de: cible, annee: r.au.slice(0, 4) });
      await afficher(conteneur, { ...parametres, query }, { r, fichiers });
    } catch (err) {
      zone.innerHTML = "";
      api.toast(err.message, "erreur");
    }
  };
  if (dernier) {
    montrer(dernier.r, dernier.fichiers);
    page.querySelector(".head").after(zone);      // le compte rendu se lit en premier, le dépôt est tout en bas
  }
  choix.addEventListener("change", () => { envoyer([...choix.files]); choix.value = ""; });
  const bloc = page.querySelector("#fp-depot");
  bloc.addEventListener("dragover", (e) => { e.preventDefault(); bloc.classList.add("survol"); });
  bloc.addEventListener("dragleave", () => bloc.classList.remove("survol"));
  bloc.addEventListener("drop", (e) => { e.preventDefault(); bloc.classList.remove("survol"); envoyer([...e.dataTransfer.files]); });

  page.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.personne) aller(b.dataset.personne, v.annee);
    else if (b.dataset.annee) aller(v.personne, b.dataset.annee);
    else if (b.dataset.fiche) {
      const ligne = page.querySelector(`#fp-d-${b.dataset.fiche}`);
      ligne.hidden = !ligne.hidden;
      b.setAttribute("aria-expanded", String(!ligne.hidden));
    } else if (b.dataset.supprimer && window.confirm(`Supprimer la fiche de ${b.dataset.nom} ? Tu pourras la déposer de nouveau.`)) {
      try {
        await api.del(`/api/paie/${b.dataset.supprimer}`);
        api.toast("Fiche supprimée.", "ok");
        await afficher(conteneur, { ...parametres, query: new URLSearchParams({ de: v.personne, annee: v.annee }) });
      } catch (err) { api.toast(err.message, "erreur"); }
    }
  });
}
