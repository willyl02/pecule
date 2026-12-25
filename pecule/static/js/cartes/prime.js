// La carte « Que faire de cette prime ? » : la même somme dans la cagnotte, dans un crédit ou sur un livret, avec ce que
// chaque choix rapporte. Rien n'est enregistré : c'est un comparateur.
import * as api from "../api.js";
import { echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { nomMois } from "./nav-mois.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const taux = (t) => (t === null || t === undefined ? "taux inconnu" : `${(t * 100).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} %`);
const GENRES = { cagnotte: "Mettre", credit: "Rembourser", epargne: "Garder" };
const VERS = { cagnotte: "dans la", credit: "sur", epargne: "sur" };

/** Le remboursement solde-t-il le crédit ? Pour une prime à venir, ce qu'il en restera ce mois-là. */
function enEntier(d, c) {
  const credit = d.credits.find((x) => x.id === c.id);
  if (!credit || c.montant < credit.restant) return "";
  return d.mois ? ` (tout ce qu'il en restera en ${nomMois(d.mois)})` : " (tout ce qu'il en reste)";
}

function conseil(d) {
  return `<section class="pr-conseil"><h3>Une répartition possible pour <span class="montant">${euros(d.montant)}</span>${d.mois ? `, en ${nomMois(d.mois)}` : ""}</h3><ol>${d.conseil.map((c) => `
    <li data-genre="${c.genre}">${GENRES[c.genre]} <b class="montant">${euros(c.montant)}</b> ${VERS[c.genre]}
      <b>${echapper(c.genre === "cagnotte" ? "cagnotte des dépenses prévues" : c.nom === "Un livret" ? "un livret" : c.nom)}</b>${c.genre === "cagnotte"
  ? (d.mois ? " : de quoi payer ce qui tombe jusqu'à la prime suivante" : " : de quoi payer tes dépenses prévues d'ici un an") : c.genre === "credit" ? `${enEntier(d, c)} : il coûte plus que l'épargne ne rapporte` : ""}.</li>`).join("")}</ol>
    ${d.mois && d.credits.length ? `<p class="pr-origine" data-solde-prevu>${icone("calendar")}<span>Les crédits sont pris à leur solde prévu fin ${nomMois(d.mois)}, une fois
      payées toutes les mensualités jusque-là, pas à celui d'aujourd'hui.</span></p>` : ""}
    <p class="pr-origine">C'est une simulation : Pécule n'enregistre rien et ne déplace pas d'argent. La
      <a href="#/charges">cagnotte</a>, c'est ce que tu gardes de côté pour les dépenses que tu prévois : vacances, travaux…</p></section>`;
}

function credit(c) {
  const lignes = [c.mois ? `restera <b class="montant">${euros(c.restant)}</b> fin ${nomMois(c.mois)} (<span class="montant">${euros(c.restant_aujourdhui)}</span> aujourd'hui)`
    : `reste <b class="montant">${euros(c.restant)}</b>`,
  c.sans_taux ? "sans taux connu, Pécule ne peut pas compter les intérêts" : `<b class="montant">${euros(c.economie_interets)}</b> d'intérêts en moins`,
    c.solde ? `crédit soldé : <span class="montant">${euros(c.mensualite)}</span> de moins par mois` : c.mois_gagnes > 0
      ? `fini ${c.mois_gagnes} mois plus tôt (${nomMois(c.nouvelle_fin)})` : "",
    c.indemnite_max ? `jusqu'à <span class="montant">${euros(c.indemnite_max)}</span> d'indemnité : vérifie ton contrat` : "",
    `la même somme sur le livret d'ici là : <span class="montant">${euros(c.sur_livret)}</span>`].filter(Boolean);
  return `<li class="pr-option${c.interessant ? " pr-bon" : ""}"><h4>${echapper(c.nom)} <small>${taux(c.taux)}${
    c.montant < c.demande ? ` · <span class="montant">${euros(c.montant)}</span> suffisent` : ""}</small>
    ${c.interessant ? `<span class="pr-marque">${icone("check")}Vaut le coup</span>` : ""}</h4><ul>${lignes.map((l) => `<li>${l}</li>`).join("")}</ul></li>`;
}

function resultat(d) {
  const m = d.matelas, e = d.epargne, c = d.cagnotte;
  const prudence = m.mois !== null && m.mois < 3 ? `<p class="tb-attention">${icone("info")}<span>Tes livrets (<span class="montant">${euros(m.epargne)}</span>${d.mois ? " aujourd'hui" : ""}) couvrent
    ${m.mois.toLocaleString("fr-FR")} mois de charges fixes. En dessous de trois mois, garder une partie de la prime en réserve évite d'emprunter au premier imprévu.</span></p>` : "";
  return `${conseil(d)}${prudence}
    <h3>Les choix un par un</h3><ul class="pr-options">
      <li class="pr-option${c.manque ? " pr-bon" : ""}"><h4>Cagnotte des dépenses prévues</h4><ul><li>${c.manque
  ? `${d.mois ? "à garder" : "il manque"} <b class="montant">${euros(c.manque)}</b>${c.prochaine ? ` ; prochaine dépense : ${echapper(c.prochaine.libelle)}, <span class="montant">${euros(c.prochaine.montant)}</span> en ${nomMois(c.prochaine.mois)}` : ""}`
  : d.mois ? "rien à garder sur cette prime" : "rien ne manque aujourd'hui"}</li></ul></li>
      ${d.credits.map((x) => credit({ ...x, demande: d.montant, mois: d.mois })).join("")}
      <li class="pr-option"><h4>${e ? `${echapper(e.nom)} <small>${taux(e.taux)}</small>` : "Un livret"}</h4><ul><li>${e
  ? `<b class="montant">${euros(e.interets_un_an)}</b> d'intérêts en un an, et l'argent reste disponible`
  : 'aucun livret dans <a href="#/epargne">Épargne</a> : Pécule ne connaît pas de taux'}</li></ul></li></ul>`;
}

const AIDE = lire(`<p>Tape un montant : Pécule compare la même somme mise dans la <b>cagnotte</b> des dépenses prévues, dans le
    <b>remboursement anticipé</b> de chaque crédit (durée raccourcie) et sur ton <b>livret</b> au meilleur taux.</p>
    <p>Une <b>prime prévue</b> (les boutons) est comparée à sa date : la cagnotte prend ce qu'il faut garder jusqu'à la prime
    suivante, et chaque crédit est pris au solde qu'il aura à la fin de ce mois-là. Pour une somme que tu as déjà, tape-la et choisis « je l'ai déjà ».</p>
    <p>Un crédit « vaut le coup » quand les intérêts économisés, indemnité déduite, dépassent ce que la somme rapporterait
    sur le livret jusqu'à la fin prévue du crédit. L'<b>indemnité</b> affichée est le maximum que la loi permet ; ton contrat
    peut prévoir moins, ou rien.</p>
    <p>L'ordre proposé : la cagnotte d'abord (une dépense non couverte finit en découvert), puis les crédits qui valent le
    coup, du plus cher au moins cher, puis l'épargne. C'est un calcul, pas un conseil financier : de l'argent remboursé ne
    se récupère pas, celui du livret si.</p>`);

enregistrer({
  id: "prime", titre: "Que faire de cette prime ?", page: "epargne",
  async afficher(corps, ctx) {
    const { primes } = await ctx.charger("/api/cagnotte");
    const demandee = ctx.copie ? null : primes.find((p) => p.mois === ctx.query?.get("prime"));
    let prevue = demandee || primes[0] || null;   // la prime prévue dont vient le montant ; null : tapé à la main
    corps.innerHTML = `<form class="pr-form"><label class="field"><span>Montant de la prime (€)</span>
        <input type="text" name="montant" inputmode="decimal" autocomplete="off" required placeholder="ex. 1 500" value="${prevue ? pourChamp(prevue.surplus) : ""}"></label>
      <button type="submit" class="btn btn-primary">Comparer</button>
      ${primes.length ? '<button type="button" class="btn btn-ghost" data-prime="" aria-pressed="false">je l\'ai déjà</button>' : ""}
      ${primes.slice(0, 3).map((p) => `<button type="button" class="btn btn-ghost" data-prime="${p.mois}" aria-pressed="false">prime de ${nomMois(p.mois)}</button>`).join("")}</form>
      <p class="pr-origine" data-origine hidden></p><div class="pr-resultat" aria-live="polite"></div>${AIDE}`;
    const f = corps.querySelector("form"), sortie = corps.querySelector(".pr-resultat");
    const comparer = async () => {
      const montant = versCentimes(f.elements.montant.value);
      if (!montant || Number.isNaN(montant) || montant < 0) { sortie.innerHTML = '<p class="msg">Écris un montant, par exemple 1 500.</p>'; return; }
      f.querySelectorAll("[data-prime]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.prime === (prevue?.mois || ""))));
      const origine = corps.querySelector("[data-origine]");
      origine.hidden = !prevue;
      if (prevue) origine.innerHTML = prevue.saisie ? 'Montant repris de « dont prime », dans <a href="#/revenus">Revenus</a>.'
        : `Prime estimée : ce que ${nomMois(prevue.mois)} a de plus qu'un mois ordinaire. Pour donner le vrai montant, remplis
          « dont prime » dans la grille du salaire, dans <a href="#/revenus">Revenus</a>.`;
      try { sortie.innerHTML = resultat(await api.get(`/api/prime?montant=${montant}${prevue ? `&mois=${prevue.mois}` : ""}`)); }
      catch (err) { sortie.innerHTML = `<p class="msg">${echapper(err.message)}</p>`; }
    };
    f.addEventListener("submit", (ev) => { ev.preventDefault(); comparer(); });
    f.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-prime]");
      if (!b) return;
      prevue = primes.find((p) => p.mois === b.dataset.prime) || null;
      if (prevue) f.elements.montant.value = pourChamp(prevue.surplus);
      comparer();
    });
    if (prevue) await comparer();
    if (demandee) corps.closest(".tuile, .carte-cadre")?.scrollIntoView({ block: "start" });
  },
});
