// À vérifier (#/surveillance) : les virements notés encore attendus, puis quatre contrôles recalculés à chaque ouverture, à la date où le journal est à jour (docs/reference/
// surveillance.md) — charges attendues pas encore prélevées, écarts de montant, libellés jamais vus, paiements non
// ventilés. Ne dépend pas de l'année choisie.
import * as api from "../api.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import * as V from "../virements.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const ECART = new Intl.NumberFormat("fr-FR", { style: "percent", signDisplay: "always", maximumFractionDigits: 0 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const lien = (page, params) => `#/${page}?${new URLSearchParams(params)}`;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

/** Une carte : titre avec son nombre, l'explication, le tableau ou « Rien à signaler ». */
function carte(id, titre, n, aide, entetes, lignes) {
  const corps = n
    ? `<div class="cp-defile"><table class="table su-table"><thead><tr>${entetes.map(([t, num]) =>
        `<th scope="col"${num ? ' class="num"' : ""}>${t}</th>`).join("")}</tr></thead><tbody>${lignes}</tbody></table></div>`
    : `<p class="su-rien">${icone("check")}Rien à signaler.</p>`;
  return `<section class="card tb-carte" id="${id}"><h2>${titre} <span class="su-nombre">${n}</span></h2>${lire(aide)}${corps}</section>`;
}

function attendues(liste) {
  const lignes = liste.map((a) => `<tr class="su-ligne">
      <th scope="row"><a href="${lien("charges", { texte: a.libelle })}">${echapper(a.libelle)}</a></th>
      <td>${echapper(a.categorie || "–")}</td>
      <td class="num montant">${euros(a.montant)}</td>
      <td class="num">le ${a.jour}</td>
      <td>${a.dernier ? dateCourte(a.dernier) : "jamais"}</td>
      <td><span class="su-motif">${icone(a.motif === "Rien trouvé ce mois-ci" ? "clock" : "warning")}${echapper(a.motif)}</span></td></tr>`).join("");
  return carte("sv-attendues", "Charges attendues, pas encore prélevées", liste.length,
    `<p>Les charges récurrentes dont le jour de prélèvement est passé ce mois-ci, qui sont dues ce mois et dont aucun
      prélèvement n'est au journal ce mois-ci. Un prélèvement est reconnu à son libellé bancaire (colonne « Libellé
      bancaire » des charges), à défaut aux 12 premières lettres du nom de la charge.</p>`,
    [["Charge"], ["Catégorie"], ["Montant", 1], ["Jour", 1], ["Dernier prélèvement"], ["Motif"]], lignes);
}

function ecarts(liste) {
  const motif = (e) => (e.paliers.length ? `Plusieurs montants : ${e.paliers.map((m) => euros(m)).join(" / ")}` : e.motif);
  const lignes = liste.map((e) => `<tr class="su-ligne">
      <th scope="row"><a href="${lien("charges", { texte: e.libelle })}">${echapper(e.libelle)}</a></th>
      <td class="num montant">${euros(e.montant)}</td>
      <td class="num montant">${euros(e.dernier_montant)}</td>
      <td class="num"><span class="su-ecart">${icone("warning")}${ECART.format(e.ecart).replace(/\s/g, " ")}</span></td>
      <td>${dateCourte(e.dernier)}</td>
      <td><span class="su-motif">${icone("warning")}${echapper(motif(e))}</span></td></tr>`).join("");
  return carte("sv-ecarts", "Écarts de montant", liste.length,
    `<p>Les charges prélevées au moins trois fois dont les montants ont changé : plusieurs paliers (un montant à plus de
      10 % du précédent), ou un dernier prélèvement à plus de 10 % du montant déclaré. L'écart compare le dernier
      prélèvement au montant déclaré : mets la charge à jour si le nouveau montant est le bon.</p>`,
    [["Charge"], ["Déclaré", 1], ["Dernier", 1], ["Écart", 1], ["Date"], ["Motif"]], lignes);
}

function nouveaux(liste) {
  const lignes = liste.map((l) => `<tr class="su-ligne">
      <td>${dateCourte(l.date)}</td>
      <th scope="row"><a href="${lien("journal", { texte: l.libelle })}">${echapper(l.libelle)}</a></th>
      <td class="num"><span class="montant ${l.type === "Revenu" ? "revenu" : ""}">${euros(l.type === "Dépense" ? -l.montant : l.montant, { signe: l.type === "Revenu" })}</span></td>
      <td>${echapper(l.compte || "–")}</td>
      <td>${echapper(l.categorie || "–")}</td></tr>`).join("");
  return carte("sv-nouveaux", "Libellés jamais vus", liste.length,
    `<p>Les opérations des 60 derniers jours dont le début du libellé (14 caractères) n'apparaît pas plus tôt dans le
      journal : un nouveau marchand, un nouvel abonnement, ou un prélèvement à vérifier. La plus récente en premier.</p>`,
    [["Date"], ["Libellé"], ["Montant", 1], ["Compte"], ["Catégorie"]], lignes);
}

function nonVentiles(nv) {
  const lignes = nv.lignes.map((l) => `<tr class="su-ligne">
      <th scope="row">${echapper(l.cle)}</th>
      <td class="num">${l.nombre.toLocaleString("fr-FR")}</td>
      <td class="num montant">${euros(l.montant)}</td>
      <td class="num">${pourcent(l.part)}</td>
      <td class="num">${pourcent(l.cumul)}</td>
      <td><a class="su-action" href="${lien("reglages", { section: "classement", vue: "reclasser", texte: l.cle })}">${icone("tag")}Créer une règle</a></td></tr>`).join("");
  return carte("sv-non-ventiles", "Paiements non ventilés", nv.lignes.length,
    `<p>Les dépenses de la catégorie « Paiements non ventilés » de tout le journal, regroupées par début de libellé
      (30 caractères), des plus lourdes aux plus légères. « Créer une règle » ouvre Reclasser en masse avec ce libellé :
      tu y choisis la bonne catégorie, pour ces lignes et les prochains imports.</p>${nv.total
  ? `<p class="su-total">Total : <b class="montant">${euros(nv.total)}</b>.</p>` : ""}`,
    [["Libellé"], ["Lignes", 1], ["Montant", 1], ["Part", 1], ["Cumul", 1], [""]], lignes);
}

export async function afficher(conteneur) {
  const s = await api.get("/api/surveillance");
  const total = s.attendues.length + s.ecarts.length + s.nouveaux.length + s.non_ventiles.lignes.length + s.virements.length;
  conteneur.innerHTML = `
    <div class="head"><div><h1>À vérifier</h1>
      <div class="head-sub" id="sv-au">${s.au
    ? `Quatre contrôles, au ${dateCourte(s.au)}, date de la dernière opération du journal${total ? "" : " : rien à signaler"}.`
    : "Le journal est vide : rien à surveiller pour l'instant."}</div></div></div>
    <div class="su-grille">
      ${s.virements.length ? `<section class="card tb-carte" id="sv-virements"><h2>Virements attendus <span class="su-nombre">${s.virements.length}</span></h2>
        <div id="sv-virements-liste">${V.liste(s.virements)}</div><p class="an-note"><a href="#/comptes">Tous les virements</a></p></section>` : ""}
      ${attendues(s.attendues)}
      ${ecarts(s.ecarts)}
      ${nouveaux(s.nouveaux)}
      ${nonVentiles(s.non_ventiles)}
    </div>`;
  const attendusIci = conteneur.querySelector("#sv-virements-liste");
  if (attendusIci) V.brancher(attendusIci, () => afficher(conteneur));
  // sur téléphone, chaque ligne devient une fiche : chaque valeur porte le titre de sa colonne
  conteneur.querySelectorAll(".su-table").forEach((t) => {
    const titres = [...t.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    t.querySelectorAll("tbody tr").forEach((tr) => [...tr.children].forEach((c, i) => {
      if (c.tagName === "TD" && titres[i]) c.dataset.titre = titres[i];
    }));
  });
}
