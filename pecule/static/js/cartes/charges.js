// Les cartes de Charges qui peuvent être copiées sur le Tableau de bord (spec lot 7 § 6.1) : le calendrier du mois
// (spec lot 6 § 6.2) et les douze charges les plus lourdes. docs/reference/recurrent.md.
import * as api from "../api.js";
import { MOIS, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import * as G from "../graphiques.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

// ------------------------------------------------------------------ calendrier du mois (spec lot 6 § 6.2)
const JOURS_SEMAINE = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];
const PAR_CASE = 3;
const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const signe = (e) => (e.genre === "revenu" ? e.montant : -e.montant);
const GENRES = { revenu: "revenu", charge: "charge", echelonne: "échelonné", debit_differe: "débit carte" };

function echeance(e, court = false) {
  return `<span class="rc-cal-ech${e.genre === "revenu" ? " rc-cal-entree" : ""}"><span class="rc-cal-lib">${echapper(e.libelle)}</span>
    <span class="montant">${euros(signe(e), { signe: true, centimes: court ? false : undefined })}</span></span>`;
}

function calendrier(m) {
  const max = Math.max(0, ...m.jours.map((j) => j.sorties));
  const palier = (j) => (j.sorties && max ? Math.min(4, Math.ceil((4 * j.sorties) / max)) : 0);
  const bas = '<span class="rc-cal-bas">' + icone("warning") + "point bas</span>";
  const cases = m.jours.map((j) => `<button type="button" class="rc-cal-jour${j.releve ? " rc-cal-releve" : ""}" data-jour="${j.jour}"
      data-nb="${j.echeances.length}" data-palier="${palier(j)}" aria-label="${j.jour} ${nomMois(m.mois)} : ${j.echeances.length} échéance${j.echeances.length > 1 ? "s" : ""}">
      <span class="rc-cal-num">${j.jour}</span>
      ${j.echeances.slice(0, PAR_CASE).map((e) => echeance(e, true)).join("")}
      ${j.echeances.length > PAR_CASE ? `<span class="rc-cal-plus">+ ${j.echeances.length - PAR_CASE}</span>` : ""}
      ${j.point_bas ? bas : ""}</button>`).join("");
  const vides = Array.from({ length: m.premier_jour }, () => '<span class="rc-cal-vide" aria-hidden="true"></span>').join("");
  const liste = m.jours.filter((j) => j.echeances.length).map((j) => `<li${j.releve ? ' class="rc-cal-releve"' : ""}>
      <b>${j.jour} ${MOIS[Number(m.mois.slice(5, 7)) - 1]}</b>${j.point_bas ? bas : ""}
      <span class="rc-cal-lignes">${j.echeances.map((e) => echeance(e)).join("")}</span></li>`).join("");
  const plus = m.plus_charge ? ` · Jour le plus chargé : le ${m.plus_charge.jour} (<span class="montant">${euros(m.plus_charge.sorties)}</span>)` : "";
  return `<div class="rc-cal-tete"><h2>Le calendrier du mois — ${nomMois(m.mois)}</h2>
      <div class="rc-cal-nav"><button type="button" class="btn btn-ghost btn-icone" data-mois="${m.precedent}" title="Mois précédent">${icone("left", "Mois précédent")}</button>
        <button type="button" class="btn btn-ghost btn-icone" data-mois="${m.suivant}" title="Mois suivant">${icone("right", "Mois suivant")}</button></div></div>
    <p class="rc-cal-resume" id="rc-cal-resume">Sorties prévues : <b class="montant">${euros(m.sorties)}</b> · Entrées prévues :
      <b class="montant">${euros(m.entrees)}</b>${plus}</p>
    <div class="rc-cal-grille" role="group" aria-label="Le mois jour par jour">
      ${JOURS_SEMAINE.map((j) => `<span class="rc-cal-entete">${j}</span>`).join("")}${vides}${cases}</div>
    <ul class="rc-cal-liste">${liste || '<li class="tb-vide">Aucune échéance ce mois-ci.</li>'}</ul>
    <div class="rc-cal-legende" aria-label="Le fond fonce avec le total des sorties du jour">sorties du jour : moins
      ${[1, 2, 3, 4].map((n) => `<span class="rc-cal-palier" data-palier="${n}"></span>`).join("")} plus
      ${m.en_cours ? ` · ${bas} : le moment le plus serré de la projection` : ""}</div>
    <div id="rc-cal-detail" class="rc-cal-detail" aria-live="polite"></div>
    ${m.sans_jour.length ? `<p class="tb-attention" id="rc-cal-sans-jour">${icone("warning")}<span>Sans jour, donc pas placées : ${
  m.sans_jour.map(echapper).join(", ")}.</span></p>` : ""}
    ${lire(`<p>Les échéances du mois : charges cochées « Projection » qui ont un jour, échéances des paiements
      échelonnés, revenus attendus et débits différés des cartes. Le fond d'une case fonce avec le total de ses
      sorties ; les jours déjà relevés sont atténués. Touche un jour pour voir toutes ses échéances.</p>`)}`;
}

async function afficherCalendrier(carte, mois) {
  const m = await api.get(`/api/charges/calendrier${mois ? `?${new URLSearchParams({ mois })}` : ""}`);
  carte.innerHTML = calendrier(m);
  carte.calendrier = m;    // pas de data-mois sur la carte : il est réservé aux flèches
}

function brancherCalendrier(carte, copie) {
  carte.addEventListener("click", async (ev) => {
    const nav = ev.target.closest("[data-mois]");
    if (nav) {
      try {
        await afficherCalendrier(carte, nav.dataset.mois);
        // dans sa page, le mois va dans l'adresse ; copiée ailleurs, la carte change de mois sans y toucher
        if (!copie) history.replaceState(null, "", `#/charges?${new URLSearchParams({ mois: nav.dataset.mois })}`);
      } catch (err) { api.toast(err.message, "erreur"); }
      return;
    }
    const jour = ev.target.closest(".rc-cal-jour");
    if (!jour) return;
    const j = carte.calendrier.jours[Number(jour.dataset.jour) - 1];
    carte.querySelectorAll(".rc-cal-jour[aria-pressed]").forEach((x) => x.removeAttribute("aria-pressed"));
    jour.setAttribute("aria-pressed", "true");
    carte.querySelector("#rc-cal-detail").innerHTML = `<h3 class="tb-h3">Le ${j.jour} ${nomMois(carte.calendrier.mois)}</h3>${j.echeances.length
      ? `<ul class="rc-cal-lignes">${j.echeances.map((e) => `<li>${echeance(e)}<small>${GENRES[e.genre]}${e.categorie
        ? ` · ${echapper(e.categorie)}` : ""}</small></li>`).join("")}</ul>` : '<p class="tb-vide">Aucune échéance ce jour-là.</p>'}`;
  });
}

enregistrer({
  id: "calendrier", titre: "Le calendrier du mois", page: "charges", cadre: false,
  async afficher(corps, ctx) {
    corps.innerHTML = '<section class="card tb-carte rc-calendrier" id="rc-calendrier"></section>';
    const carte = corps.querySelector("#rc-calendrier");
    brancherCalendrier(carte, ctx.copie);
    await afficherCalendrier(carte, ctx.copie ? null : ctx.query.get("mois"));
  },
});

const SEGMENTS = 5;   // au-delà, les catégories se regroupent dans « Autres » (cinq teintes, pas plus)

enregistrer({
  id: "charges-repartition", titre: "Répartition par catégorie", page: "charges",
  async afficher(corps, ctx) {
    const s = await ctx.charger(`/api/charges/synthese?annee=${ctx.annee}`);
    const total = s.total_annuel || 0;
    const parts = s.par_categorie.slice(0, SEGMENTS);
    const reste = s.par_categorie.slice(SEGMENTS).reduce((x, c) => x + c.annuel, 0);
    if (reste) parts.push({ categorie: "Autres", annuel: reste, autres: true });
    const p = G.palette();
    const couleur = (i, c) => (c.autres ? p.base : p.series[i]);
    if (!parts.length) { corps.innerHTML = '<p class="tb-vide">Aucune charge chiffrée.</p>'; return; }
    corps.innerHTML = `<div class="rc-repartition">
        <div class="rc-anneau" id="rc-anneau" role="img" aria-label="Répartition des charges de l'année par catégorie"></div>
        <ul class="rc-legende">${parts.map((c, i) => `<li><span class="rc-pastille" style="background:${couleur(i, c)}"></span>
          <span class="rc-nom">${echapper(c.categorie || "Sans catégorie")}</span>
          <b class="montant">${euros(c.annuel)}</b><small>${total ? Math.round((c.annuel / total) * 100) : 0} %</small></li>`).join("")}</ul></div>`;
    G.monter(corps.querySelector(".rc-anneau"), {
      ...G.base(p), legend: { show: false },
      tooltip: { ...G.bulleEuros(p), trigger: "item",
        formatter: (x) => `${echapper(x.name)} : <b>${echapper(euros(x.value))}</b> (${Math.round(x.percent)} %)` },
      series: [{ type: "pie", radius: ["58%", "86%"], avoidLabelOverlap: true, label: { show: false }, emphasis: { scale: false },
        itemStyle: { borderColor: p.surface, borderWidth: 2 },
        data: parts.map((c, i) => ({ name: c.categorie || "Sans catégorie", value: c.annuel, itemStyle: { color: couleur(i, c) } })) }],
    });
  },
});

/** Les douze charges les plus lourdes de l'année (échelonnés compris). */
export function listeLourdes(s) {
  const lourdes = s.plus_lourdes.map((x) => `<li><span class="rc-nom">${echapper(x.libelle)}${x.origine === "echelonne"
    ? ' <span class="tag">échelonné</span>' : ""}<small>${echapper(x.categorie || "")}</small></span><b class="montant">${euros(x.annuel)}</b></li>`).join("");
  return lourdes;
}

enregistrer({
  id: "charges-lourdes", titre: "Les douze plus lourdes", page: "charges", cadre: false,
  async afficher(corps, ctx) {
    const s = await ctx.charger(`/api/charges/synthese?annee=${ctx.annee}`);
    corps.innerHTML = `<section class="card tb-carte"><h2>Les douze plus lourdes</h2><ol class="rc-lourdes" id="rc-lourdes">${listeLourdes(s)}</ol></section>`;
  },
});

// ------------------------------------------------------------------ taux de charges fixes (0.17.0)
const pc = (x) => `${(x * 100).toFixed(1).replace(".", ",")} %`;
const NIVEAUX = { ok: "confortable", attention: "à surveiller", haut: "élevé" };
const MAX_POSTES = 7;

// La ligne des revenus : le mois médian face à la moyenne, et les mois de pic qu'il écarte.
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
function revenusDuTaux(t) {
  if (t.revenus_mediane === t.revenus_moyenne) return "";
  const pics = t.pics.length ? ` · pics écartés : ${t.pics.map((m) => MOIS_COURTS[m - 1]).join(", ")}` : "";
  return `<p class="tc-revenus" id="tc-revenus">${t.revenus_mode === "mediane"
    ? `Mois ordinaire (médian) : <span class="montant">${euros(t.revenus_mediane)}</span> · moyenne de l'année :
      <span class="montant">${euros(t.revenus_moyenne)}</span>${pics}`
    : `Moyenne de l'année : <span class="montant">${euros(t.revenus_moyenne)}</span> · mois ordinaire (médian) :
      <span class="montant">${euros(t.revenus_mediane)}</span>`}</p>`;
}

// Trois lectures du taux, au choix à côté du chiffre : lissé sur l'année (une charge annuelle pour un douzième), les mois
// sans prime (ce qui y tombe vraiment face à ce qu'ils rapportent) et le mois le plus serré.
const CLE_VUE = "pecule-tc-vue";
const VUES = [["lisse", "Lissé"], ["ordinaires", "Hors primes"], ["serre", "Pire mois"]];
const vueChoisie = () => { try { return localStorage.getItem(CLE_VUE) || "lisse"; } catch { return "lisse"; } };

/** La lecture affichée : son taux, ses montants, sa phrase. Repli sur le lissé quand elle n'existe pas. */
export function lecture(t, vue) {
  const niveau = (x) => (x < t.seuils[0] ? "ok" : x <= t.seuils[1] ? "attention" : "haut");
  const reste = (r, c) => `il reste <b class="montant ${r - c < 0 ? "tb-moins" : ""}">${euros(r - c)}</b> pour le reste.`;
  if (vue === "ordinaires" && t.ordinaires) {
    const o = t.ordinaires;
    return { vue, taux: o.taux, niveau: o.niveau, nom: "Taux hors mois de prime", phrase: `Hors mois de prime
      (${t.pics.map((m) => MOIS_COURTS[m - 1]).join(", ")} écartés), il tombe en moyenne <span class="montant">${euros(o.charges)}</span>
      de charges par mois pour <span class="montant">${euros(o.revenus)}</span> de revenus : ${reste(o.revenus, o.charges)}` };
  }
  const max = t.mois_max && t.par_mois[t.mois_max - 1];
  if (vue === "serre" && max) {
    return { vue, taux: max.taux, niveau: niveau(max.taux), nom: "Mois le plus serré", phrase: `En ${MOIS[t.mois_max - 1]}, le mois
      le plus serré, il tombe <span class="montant">${euros(max.charges)}</span> de charges pour
      <span class="montant">${euros(max.revenus)}</span> de revenus : ${reste(max.revenus, max.charges)}` };
  }
  return { vue: "lisse", taux: t.taux, niveau: t.niveau, nom: "Taux lissé sur l'année", phrase: `<span class="montant">${euros(t.charges)}</span>
    de charges fixes par mois sur <span class="montant">${euros(t.revenus)}</span> de revenus ${t.revenus_mode === "mediane"
    ? "d'un mois ordinaire" : "par mois en moyenne"} : ${reste(t.revenus, t.charges)}` };
}

function choixVue(t, l) {
  const offertes = VUES.filter(([v]) => v === "lisse" || (v === "ordinaires" ? t.ordinaires : t.mois_max));
  if (offertes.length < 2) return "";
  return `<div class="segmented tc-vues" id="tc-vues" role="group" aria-label="Lecture du taux">${offertes.map(([v, libelle]) =>
    `<button type="button" data-tc-vue="${v}" aria-pressed="${v === l.vue}">${libelle}</button>`).join("")}</div>`;
}

/** Toutes les dépenses récurrentes ramenées au mois, face aux revenus récurrents ramenés au mois. */
export function tauxCharges(t, vue = "lisse") {
  if (!t.revenus) {
    return `<p class="tb-vide" id="tc-taux">${icone("info")}Déclare tes revenus récurrents (page <a href="#/revenus">Revenus</a>)
      pour calculer la part de tes revenus prise par les charges fixes${t.charges ? ` (<span class="montant">${euros(t.charges)}</span> par mois)` : ""}.</p>`;
  }
  const l = lecture(t, vue);
  const plusHaut = Math.max(t.taux, t.ordinaires?.taux || 0, (t.mois_max && t.par_mois[t.mois_max - 1].taux) || 0);
  const echelle = Math.max(1, Math.ceil(plusHaut * 10) / 10);
  const pos = (x) => `${Math.min(100, (x / echelle) * 100)}%`;
  const [s1, s2] = t.seuils;
  let postes = t.postes;
  if (postes.length > MAX_POSTES) {
    const reste = postes.slice(MAX_POSTES - 1);
    postes = [...postes.slice(0, MAX_POSTES - 1), { groupe: `Autres (${reste.length})`, mensuel: reste.reduce((s, p) => s + p.mensuel, 0) }];
  }
  const plus = Math.max(...postes.map((p) => p.mensuel), 1);
  const notes = [
    t.epargne ? `À part, non comptés : <span class="montant">${euros(t.epargne)}</span> par mois versés sur l'épargne.` : "",
    t.credits_sans_charge.length ? `Crédits sans charge, comptés pour leur mensualité : ${t.credits_sans_charge.map(echapper).join(", ")}.` : "",
    t.sans_montant.length ? `Sans montant, donc hors du calcul : ${t.sans_montant.map(echapper).join(", ")}.` : "",
  ];
  return `<div class="tc-taux tc-${l.niveau}" id="tc-taux" data-vue="${l.vue}">
    <div class="tc-tete"><b class="tc-valeur">${pc(l.taux)}</b><span class="tc-niveau">${NIVEAUX[l.niveau]}</span>${choixVue(t, l)}</div>
    <div class="tc-jauge" role="meter" aria-valuemin="0" aria-valuemax="${Math.round(echelle * 100)}" aria-valuenow="${Math.round(l.taux * 100)}"
      aria-label="${l.nom} : ${pc(l.taux)}">
      <span class="tc-zone tc-zone-ok" style="width:${pos(s1)}"></span>
      <span class="tc-zone tc-zone-attention" style="left:${pos(s1)};width:calc(${pos(s2)} - ${pos(s1)})"></span>
      <span class="tc-zone tc-zone-haut" style="left:${pos(s2)};right:0"></span>
      <span class="tc-rempli" style="width:${pos(l.taux)}"></span>
      ${l.vue !== "lisse" ? `<span class="tc-lisse" style="left:${pos(t.taux)}" title="Taux lissé : ${pc(t.taux)}"></span>` : ""}
      <span class="tc-repere" style="left:${pos(s1)}" title="Repère : ${pc(s1)}"></span>
      <span class="tc-repere" style="left:${pos(s2)}" title="Repère : ${pc(s2)}"></span>
    </div>
    <p class="tc-phrase" id="tc-phrase">${l.phrase}</p>
    ${l.vue === "lisse" ? revenusDuTaux(t) : `<p class="tc-revenus">Taux lissé sur l'année : ${pc(t.taux)} (le trait sur la jauge).</p>`}
    <ul class="tc-postes" id="tc-postes">${postes.map((p) => `<li><span class="tc-groupe">${echapper(p.groupe)}</span>
      <span class="tc-barre"><span style="width:${(p.mensuel / plus) * 100}%"></span></span>
      <b class="montant">${euros(p.mensuel)}</b><small>${pc(p.mensuel / t.revenus)}</small></li>`).join("")}</ul>
    ${t.par_mois.some((m) => m.taux !== null) ? `<h3 class="tc-sous-titre">Mois par mois en ${t.annee}</h3>
    <p class="tc-mois-phrase">Ce qui tombe vraiment chaque mois (une charge annuelle en entier, le mois où elle est
      prélevée), face aux revenus du mois.${t.mois_max ? ` Le plus chargé : <b>${MOIS[t.mois_max - 1]}</b>
      (${pc(t.par_mois[t.mois_max - 1].taux)}).` : ""}</p>
    <div class="tb-graphique tc-graphique" id="tc-g-mois" role="img" aria-label="Taux de charges fixes de chaque mois"></div>` : ""}
    ${notes.map((n, i) => (n ? `<p class="tc-note">${i === 2 ? icone("warning") : ""}<span>${n}</span></p>` : "")).join("")}
  </div>`;
}

/** Les barres du taux de chaque mois (couleur selon les repères) et, en pointillé, le taux de la lecture choisie. */
function graphiqueMois(el, t, l) {
  if (!el) return;
  const p = G.palette();
  const [s1, s2] = t.seuils;
  const couleur = (x) => (x < s1 ? p.good : x <= s2 ? p.warn : p.bad);
  const pct = (x) => (x === null || x === undefined ? null : Math.round(x * 1000) / 10);
  const libelle = (x) => `${String(x).replace(".", ",")} %`;
  G.monter(el, {
    ...G.base(p),
    legend: { ...G.base(p).legend, data: ["Taux du mois", l.nom] },
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: { ...G.axeEuros(p), axisLabel: { color: p.muted, fontSize: 12, formatter: (v) => `${v} %` } },
    tooltip: { ...G.bulleEuros(p), formatter: (points) => {
      const i = [].concat(points)[0].dataIndex;
      const m = t.par_mois[i];
      return `<b>${echapper(MOIS[i])}</b><br>${m.taux === null ? "Pas de revenus ce mois-là"
        : `${libelle(pct(m.taux))} : ${echapper(euros(m.charges))} de charges sur ${echapper(euros(m.revenus))} de revenus`}`;
    } },
    series: [
      { ...G.barres(p.accent, t.par_mois.map((m) => (m.taux === null ? null
        : { value: pct(m.taux), itemStyle: { color: couleur(m.taux), borderRadius: [4, 4, 0, 0] } })), { nom: "Taux du mois" }),
        itemStyle: { color: p.good } },
      { ...G.courbe(p.ink2, t.par_mois.map(() => pct(l.taux)), { nom: l.nom, pointille: true }) },
    ],
  });
}

enregistrer({
  id: "taux-charges", titre: "Taux de charges fixes", page: "charges", largeur: "moitie",
  async afficher(corps, ctx) {
    const mode = ctx.reglages?.revenus === "moyenne" ? "moyenne" : "mediane";
    const t = await ctx.charger(`/api/charges/taux?revenus=${mode}`);
    corps.innerHTML = `${tauxCharges(t, vueChoisie())}
      ${lire(`<p>La part des revenus prise chaque mois par <b>toutes les dépenses fixes</b> : les charges récurrentes
        (hors pause), les crédits et les paiements en plusieurs fois. Tout est ramené au mois : une charge annuelle compte
        pour un douzième, un paiement en plusieurs fois pour ses échéances des douze prochains mois divisées par douze.
        Un crédit qu'aucune charge ne paie compte pour sa mensualité ; un crédit payé par une charge n'est compté qu'une fois.</p>
        <p>Les revenus sont les revenus récurrents déclarés (salaires, primes…), mois par mois sur l'année (le montant
        prévu de chaque mois pour un salaire irrégulier). Par défaut, Pécule prend le <b>mois médian</b> : la moitié des
        mois rapporte moins, l'autre plus, si bien que les gros mois (primes, treizième mois) ne gonflent pas un mois
        ordinaire. La roue crantée de la tuile peut prendre la moyenne de l'année à la place (le total divisé par douze). Les
        versements programmés vers l'épargne ne sont pas des dépenses : ils sont donnés à part.</p>
        <p>Repères : sous 50 %, confortable ; de 50 à 70 %, à surveiller ; au-delà, élevé.</p>
        <p><b>Mois par mois</b> : le taux lissé étale une charge annuelle sur douze mois, mais elle est prélevée en une
        fois. Les barres montrent chaque mois de l'année ce qui tombe vraiment (charges du mois, mensualités, échéances
        des paiements en plusieurs fois) divisé par les revenus de ce mois-là ; le pointillé rappelle le taux choisi.</p>
        <p><b>Trois lectures</b>, au choix à côté du chiffre. <b>Lissé</b> : les charges ramenées au mois face au mois
        ordinaire, comme si chaque mois payait sa part des charges annuelles. <b>Hors primes</b> : les mois de prime
        écartés, ce qui tombe vraiment les autres mois (charges annuelles comprises quand elles y tombent) face à ce qu'ils
        rapportent ; c'est le taux vécu au quotidien quand les primes ne servent pas à payer les charges.
        <b>Pire mois</b> : le mois le plus serré de l'année. Le trait sur la jauge garde la place du taux lissé.</p>`)}`;
    const peindre = () => graphiqueMois(corps.querySelector("#tc-g-mois"), t, lecture(t, corps.querySelector("#tc-taux").dataset.vue));
    if (!t.revenus) return;
    peindre();
    corps.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-tc-vue]");
      if (!b) return;
      try { localStorage.setItem(CLE_VUE, b.dataset.tcVue); } catch { /* le choix vaut pour cet affichage */ }
      corps.querySelector("#tc-taux").outerHTML = tauxCharges(t, b.dataset.tcVue);
      peindre();
    });
  },
});
