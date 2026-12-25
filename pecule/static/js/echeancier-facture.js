// L'échéancier d'un fournisseur d'eau ou d'électricité et la charge fixe qu'il met à jour : lu dans la facture, ou saisi
// (une mensualité, un jour, un premier mois, un nombre). Les champs vivent dans le formulaire de la page.
import { MOIS, echapper, euros, pourChamp, versCentimes } from "./format.js";
import { icone } from "./icones.js";

export const aujourdhui = () => new Date().toLocaleDateString("sv-SE");
const jourLong = (iso) => `${Number(iso.slice(8, 10))} ${MOIS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;
const deux = (n) => String(n).padStart(2, "0");
const moisPlus = (mois, n) => {
  const t = Number(mois.slice(0, 4)) * 12 + Number(mois.slice(5, 7)) - 1 + n;
  return `${Math.floor(t / 12)}-${deux((t % 12) + 1)}`;
};
const dansLeMois = (mois, jour) => `${mois}-${deux(Math.min(jour, new Date(Number(mois.slice(0, 4)), Number(mois.slice(5, 7)), 0).getDate()))}`;

const lignes = (echeances) => `${echeances.map((e) => `<li><span>${jourLong(e.date)}${e.solde ? " <small>solde de la facture</small>" : ""}</span><b class="montant">${euros(e.montant)}</b></li>`).join("")}
  <li class="ma-ech-total"><span>Total</span><b class="montant">${euros(echeances.reduce((s, e) => s + e.montant, 0))}</b></li>`;

/** Les charges qui paient ce compteur : la première est proposée, les autres peuvent partir en pause. */
function choixCharge(v) {
  const proposees = v.charges.filter((c) => c.propose);
  const choisie = proposees[0]?.id ?? null;
  const nom = (c) => `${echapper(c.libelle)} : ${euros(c.montant)}${c.periodicite ? `, ${echapper(c.periodicite)}` : ""}`;
  return `<label class="field"><span>Charge à remplacer</span><select name="ech_charge">
      ${v.charges.map((c) => `<option value="${c.id}"${c.id === choisie ? " selected" : ""}>${nom(c)}</option>`).join("")}
      <option value=""${choisie === null ? " selected" : ""}>Aucune : créer la charge « ${echapper(v.compteur.nom)} »</option></select>
      <small>L'ancien montant reste jusqu'à la première échéance.</small></label>
    ${proposees.map((c) => `<label class="check" data-ech-doublon="${c.id}"><input type="checkbox" name="ech_pause" value="${c.id}"> Mettre en pause « ${nom(c)} » (même poste)</label>`).join("")}`;
}

/** Celui que la facture annonce : ce qui sera prélevé, et la charge à mettre à jour (cochée d'office).
 * `seul` : un échéancier reçu à part, sans facture à enregistrer. */
export function blocLu(v, echeances, { seul = false } = {}) {
  return `<fieldset class="ma-echeancier" id="ma-echeancier"><legend>${icone("calendar")}Échéancier lu dans ${seul ? "le PDF" : "la facture"}</legend>
    <ul>${lignes(echeances)}</ul>
    ${seul ? "" : '<label class="check"><input type="checkbox" name="poser_echeancier" checked> Mettre à jour mes charges fixes avec cet échéancier</label>'}
    <div data-ech-suite>${choixCharge(v)}</div></fieldset>`;
}

/** Celui qu'on saisit. `facultatif` : au bas d'une facture, derrière une case à cocher. */
export function blocSaisi(v, { facultatif = false } = {}) {
  const derniere = v.factures.filter((x) => x.statut === "réel").at(-1)?.date_facture || "";
  const charge = v.charges.find((c) => c.propose);
  const ceMois = aujourdhui().slice(0, 7);
  // les mensualités repartent le mois qui suit la facture ; une vieille facture : le mois prochain
  const apres = derniere && moisPlus(derniere, 1) >= ceMois ? moisPlus(derniere, 1) : moisPlus(ceMois, 1);
  const choix = [...new Set([...Array(13).keys()].map((n) => moisPlus(ceMois, n)).concat(apres))].sort();
  const mensualite = v.en_ce_moment.mensualite ?? charge?.montant ?? null;
  const champ = (nom, libelle, valeur, attributs = "", note = "") => `<label class="field"><span>${libelle}</span><input name="${nom}" value="${valeur}" autocomplete="off" ${attributs}>${note ? `<small>${note}</small>` : ""}</label>`;
  return `<fieldset class="ma-echeancier" id="ma-echeancier"><legend>${icone("calendar")}Nouvel échéancier</legend>
    ${facultatif ? '<label class="check"><input type="checkbox" name="poser_echeancier"> Saisir mon nouvel échéancier et mettre à jour mes charges fixes</label>' : ""}
    <p class="ma-ech-note" data-ech-solde-facture hidden></p>
    <div data-ech-suite><p class="ma-ech-note">Recopie-le depuis le courrier ou l'espace client de ton fournisseur.</p>
      <div class="ma-champs">
        ${champ("ech_montant", "Mensualité (€)", mensualite === null ? "" : pourChamp(mensualite), 'type="text" inputmode="decimal"')}
        ${champ("ech_jour", "Jour du prélèvement", charge?.jour ?? 5, 'type="number" min="1" max="31"')}
        ${champ("ech_nombre", "Nombre de mensualités", v.compteur.factures_par_an > 1 ? 9 : 11, 'type="number" min="1" max="12"')}
        <label class="field"><span>Première mensualité</span><select name="ech_premier">${choix.map((m) => `<option value="${m}"${m === apres ? " selected" : ""}>${MOIS[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}</option>`).join("")}</select></label>
        ${champ("ech_solde", "Solde de la facture à payer (€)", "", 'type="text" inputmode="decimal"', "vide s'il est nul ou remboursé")}
        ${champ("ech_solde_date", "Prélevé le", "", 'type="date"')}
      </div><ul data-ech-apercu></ul>${choixCharge(v)}</div></fieldset>`;
}

/** Les échéances des champs saisis ; une erreur dit ce qui manque. */
function saisies(form) {
  const montant = versCentimes(form.ech_montant.value), solde = versCentimes(form.ech_solde.value);
  const jour = Number(form.ech_jour.value), nombre = Number(form.ech_nombre.value);
  if (!montant || Number.isNaN(montant) || montant < 0) throw new Error("Échéancier : écris la mensualité, par exemple 95,00.");
  if (!Number.isInteger(jour) || jour < 1 || jour > 31) throw new Error("Échéancier : le jour va de 1 à 31.");
  if (!Number.isInteger(nombre) || nombre < 1 || nombre > 12) throw new Error("Échéancier : de 1 à 12 mensualités.");
  if (Number.isNaN(solde) || solde < 0) throw new Error("Échéancier : solde illisible ; laisse-le vide s'il t'est remboursé.");
  if (solde && !form.ech_solde_date.value) throw new Error("Échéancier : donne la date de prélèvement du solde.");
  const liste = [...Array(nombre).keys()].map((n) => ({ date: dansLeMois(moisPlus(form.ech_premier.value, n), jour), montant, solde: false }));
  if (solde) liste.push({ date: form.ech_solde_date.value, montant: solde, solde: true });
  return liste.sort((a, b) => a.date.localeCompare(b.date));
}

/** Une facture dont on connaît le total et ce qui est déjà réglé : son solde, à payer ou remboursé. */
function soldeDeLaFacture(form) {
  const note = form.querySelector("[data-ech-solde-facture]");
  if (!note || !form.reglees) return;
  const total = versCentimes(form.total_facture.value), reglees = versCentimes(form.reglees.value);
  note.hidden = !(total > 0 && reglees > 0);
  if (note.hidden) return;
  const solde = total - reglees;
  note.innerHTML = solde > 0 ? `Facture moins mensualités réglées : <b class="montant">${euros(solde)}</b> à payer.`
    : solde < 0 ? `Facture moins mensualités réglées : <b class="montant">${euros(-solde)}</b> en ta faveur, rien à payer.` : "Tes mensualités ont payé toute la facture.";
  if (form.ech_solde.dataset.touche) return;
  form.ech_solde.value = solde > 0 ? pourChamp(solde) : "";
}

export function brancher(form, v) {
  const bloc = form.querySelector("#ma-echeancier"), apercu = bloc.querySelector("[data-ech-apercu]");
  const maj = () => {
    bloc.querySelector("[data-ech-suite]").hidden = form.poser_echeancier ? !form.poser_echeancier.checked : false;
    bloc.querySelectorAll("[data-ech-doublon]").forEach((l) => { l.hidden = l.dataset.echDoublon === form.ech_charge.value; });
    if (!apercu) return;
    soldeDeLaFacture(form);
    try { apercu.innerHTML = lignes(saisies(form)); } catch { apercu.innerHTML = ""; }
  };
  form.ech_solde?.addEventListener("input", () => { form.ech_solde.dataset.touche = "1"; });
  form.ech_charge.addEventListener("change", () => {
    const c = v.charges.find((x) => String(x.id) === form.ech_charge.value);
    if (c?.jour && form.ech_jour) form.ech_jour.value = c.jour;
  });
  form.addEventListener("input", maj);
  form.addEventListener("change", maj);
  maj();
}

/** Ce qui part au serveur ; null si la case n'est pas cochée (ou s'il n'y a pas d'échéancier). */
export function lire(form, lues = []) {
  if (!form.ech_charge || (form.poser_echeancier && !form.poser_echeancier.checked)) return null;
  return { echeances: form.ech_montant ? saisies(form) : lues,
    charge_id: form.ech_charge.value ? Number(form.ech_charge.value) : null,
    pauses: [...form.querySelectorAll("[data-ech-doublon]:not([hidden]) input:checked")].map((x) => Number(x.value)) };
}
