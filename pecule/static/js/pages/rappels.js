// Rappels : ce qui attend un geste, les dates de l'année à venir (les miennes et celles que Pécule connaît), les
// garanties, et l'export vers l'agenda.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { charger as chargerATraiter, marquerFait, peindreATraiter } from "../cartes/a-traiter.js";
import { dialogue } from "../cartes/vue.js";

const ICONES = { rappel: "bell", garantie: "shield", credit: "bank", "plusieurs-fois": "split", depense: "calendar", charge: "repeat" };
const IDEES = [["Contrôle technique", 24], ["Entretien de la chaudière", 12], ["Déclaration de revenus", 12],
  ["Comparer les assurances", 12], ["Relever les compteurs", 1]];
const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const options = (liste, choisi) => liste.map(([v, l]) => `<option value="${v}"${Number(v) === Number(choisi) ? " selected" : ""}>${echapper(l)}</option>`).join("");

function duree(jours) {
  if (jours < 60) return `${jours} jour${jours > 1 ? "s" : ""}`;
  const mois = Math.round(jours / 30.44);
  return mois < 24 ? `${mois} mois` : `${Math.floor(mois / 12)} ans${mois % 12 ? ` et ${mois % 12} mois` : ""}`;
}

function rendezVous(e) {
  const jour = e.date.length === 10 ? Number(e.date.slice(8)) : "";
  const notes = [e.repete, e.pour && `pour ${e.pour}`, e.detail].filter(Boolean).map(echapper).join(" · ");
  const titre = e.lien ? `<a href="${e.lien}">${echapper(e.titre)}</a>` : echapper(e.titre);
  return `<li class="ra-date${e.retard ? " ra-retard" : ""}"><span class="ra-jour">${jour || "–"}</span>${icone(ICONES[e.genre])}
    <span class="at-texte"><b>${titre}</b>${notes || e.retard ? `<small>${e.retard ? "En retard. " : ""}${notes}</small>` : ""}</span>
    ${e.montant ? `<span class="montant">${euros(e.montant)}</span>` : ""}
    ${e.genre === "rappel" && e.a_faire ? `<span class="at-gestes"><button type="button" class="btn btn-ghost" data-fait="${e.id}">${icone("check")}Fait</button>
      <button type="button" class="btn btn-ghost icon-btn" data-modifier="${e.id}" title="Modifier">${icone("pencil", `Modifier « ${echapper(e.titre)} »`)}</button></span>` : ""}</li>`;
}

function annee(d, filtre) {
  const dates = d.dates.filter((e) => !filtre || e.genre === filtre);
  const mois = [...new Set(dates.map((e) => e.date.slice(0, 7)))];
  return mois.length ? mois.map((m) => `<section class="ra-mois"><h3>${nomMois(m)}</h3><ul>${dates.filter((e) => e.date.startsWith(m)).map(rendezVous).join("")}</ul></section>`).join("")
    : '<p class="tb-vide">Aucune date dans l\'année qui vient.</p>';
}

function garantie(g) {
  const reste = g.finie ? `finie le ${dateCourte(g.fin)}` : `jusqu'au ${dateCourte(g.fin)}, encore ${duree(g.jours)}`;
  return `<li class="ra-garantie${g.finie ? " ra-finie" : ""}${g.bientot ? " ra-retard" : ""}"><div class="ra-tete"><b>${echapper(g.objet)}</b>
      <span class="at-gestes">${g.operation_id ? `<a class="btn btn-ghost" href="#/journal?${new URLSearchParams({ texte: g.vendeur, annee: "toutes" })}">L'achat</a>` : ""}
        <button type="button" class="btn btn-ghost icon-btn" data-garantie="${g.id}" title="Modifier">${icone("pencil", `Modifier « ${echapper(g.objet)} »`)}</button></span></div>
    <div class="pj-barre" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(g.part * 100)}"
      aria-label="Garantie écoulée"><span style="width:${Math.round(g.part * 100)}%"></span></div>
    <small>${reste} · achat du ${dateCourte(g.achat)}${g.vendeur ? ` · ${echapper(g.vendeur)}` : ""}${g.montant ? ` · <span class="montant">${euros(g.montant)}</span>` : ""}${
  g.note ? `<br>${echapper(g.note)}` : ""}</small></li>`;
}

export async function afficher(conteneur, parametres) {
  const ici = location.hash;
  const [d, attente] = await Promise.all([api.get("/api/rappels"), chargerATraiter()]);
  if (location.hash !== ici) return;
  const redessiner = () => afficher(conteneur, parametres);
  const courent = d.garanties.filter((g) => !g.finie);
  const finies = d.garanties.filter((g) => g.finie);
  const presents = Object.entries(d.genres).filter(([g]) => d.dates.some((e) => e.genre === g));
  conteneur.innerHTML = `
    <div class="head"><div><h1>Rappels</h1><div class="head-sub">Ce qui attend, les dates à ne pas manquer, les garanties.</div></div>
      <div class="head-tools"><button class="btn btn-primary" type="button" id="ra-nouveau">${icone("plus")}Nouveau rappel</button>
        <button class="btn" type="button" id="ra-agenda">${icone("calendar")}Mettre dans mon agenda</button></div></div>
    <div class="ra-page">
      <section class="card tb-carte" id="ra-attente"><h2>À traiter</h2><div></div></section>
      <section class="card tb-carte" id="ra-dates"><h2>L'année à venir</h2>
        ${lire(`<p>Tes rappels, et les dates que Pécule connaît déjà : dernière mensualité d'un crédit, paiements en plusieurs fois,
          dépenses prévues, charges qui ne tombent pas tous les mois, fins de garantie. Un tiret remplace le jour quand seul le mois est connu.</p>`)}
        ${presents.length > 1 ? `<label class="field ra-filtre"><span class="sr-only">Montrer</span><select id="ra-filtre"><option value="">Toutes les dates</option>${
    presents.map(([g, nom]) => `<option value="${g}">${echapper(nom)}</option>`).join("")}</select></label>` : ""}
        <div id="ra-liste">${annee(d)}</div>
        ${d.faits.length ? `<details class="ra-faits"><summary>Déjà faits (${d.faits.length})</summary><ul>${d.faits.map((f) => `<li>${icone("check")}<span>${echapper(f.titre)}
          <small>${dateCourte(f.date)}</small></span><button type="button" class="btn btn-ghost" data-refaire="${f.id}">Remettre</button></li>`).join("")}</ul></details>` : ""}</section>
      <section class="card tb-carte" id="ra-garanties"><div class="ra-tete"><h2>Garanties</h2>
          <button class="btn" type="button" id="ra-garantie">${icone("plus")}Ajouter</button></div>
        ${lire(`<p>Un achat neuf chez un professionnel est garanti deux ans par la loi ; certains vendeurs donnent plus. Pécule prévient
          un mois avant la fin. Depuis le Journal, ouvre la dépense puis « Garantie » : la date, le montant et le vendeur sont repris.
          Aucune facture n'est gardée ici.</p>`)}
        ${courent.length ? `<ul class="ra-liste">${courent.map(garantie).join("")}</ul>` : '<p class="tb-vide">Aucune garantie en cours : un lave-linge, un téléphone, un vélo…</p>'}
        ${finies.length ? `<details class="ra-faits"><summary>Finies (${finies.length})</summary><ul class="ra-liste">${finies.map(garantie).join("")}</ul></details>` : ""}</section>
    </div>`;
  const $ = (sel) => conteneur.querySelector(sel);
  await peindreATraiter($("#ra-attente > div"), { apres: redessiner, donnees: attente });
  const agir = (action) => async () => { try { await action(); } catch (err) { api.toast(err.message, "erreur"); } };
  const brancher = () => {
    conteneur.querySelectorAll("#ra-liste [data-fait]").forEach((b) => b.addEventListener("click", agir(() => marquerFait(Number(b.dataset.fait), redessiner))));
    conteneur.querySelectorAll("[data-modifier]").forEach((b) => b.addEventListener("click", () => formulaire(d, d.rappels.find((r) => r.id === Number(b.dataset.modifier)), redessiner)));
  };
  brancher();
  $("#ra-filtre")?.addEventListener("change", (e) => { $("#ra-liste").innerHTML = annee(d, e.target.value); brancher(); });
  conteneur.querySelectorAll("[data-refaire]").forEach((b) => b.addEventListener("click", agir(async () => {
    await api.post(`/api/rappels/${b.dataset.refaire}/fait`, { fait: false });
    await redessiner();
  })));
  conteneur.querySelectorAll("[data-garantie]").forEach((b) => b.addEventListener("click", () => saisirGarantie(d.garanties.find((g) => g.id === Number(b.dataset.garantie)), redessiner)));
  $("#ra-nouveau").addEventListener("click", () => formulaire(d, null, redessiner));
  $("#ra-garantie").addEventListener("click", () => saisirGarantie(null, redessiner));
  $("#ra-agenda").addEventListener("click", () => exporter(d));
  const achat = parametres.query.get("garantie");
  if (achat) {
    history.replaceState(null, "", "#/rappels");
    parametres.query.delete("garantie");
    await agir(async () => saisirGarantie(await api.get(`/api/garanties/achat/${achat}`), redessiner))();
  }
}

/** Ouvre une boîte avec `html`, envoie le formulaire à `envoyer`, supprime avec `supprimer`. */
function boite(titre, html, { envoyer, supprimer = null, apres, bouton = "Enregistrer" }) {
  const b = dialogue("ra-dialogue", titre);
  b.innerHTML = `<form class="ma-form"><h2>${echapper(titre)}</h2>${html}<p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">${bouton}</button><button class="btn btn-ghost" type="button" data-fermer>Annuler</button>
      ${supprimer ? `<button class="btn btn-ghost btn-danger" type="button" data-supprimer>${icone("trash")}Supprimer</button>` : ""}</div></form>`;
  const f = b.querySelector("form");
  const agir = async (action) => {
    try { await action(); b.close(); await apres?.(); } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
  };
  f.addEventListener("submit", (e) => { e.preventDefault(); agir(() => envoyer(f)); });
  f.querySelector("[data-fermer]").addEventListener("click", () => b.close());
  f.querySelector("[data-supprimer]")?.addEventListener("click", () => agir(supprimer));
  b.showModal();
  return f;
}

function lireMontant(champ) {
  const m = versCentimes(champ.value);
  if (Number.isNaN(m)) throw new Error("Le montant n'est pas lisible.");
  return m || null;
}

function formulaire(d, r, apres) {
  const aujourdhui = new Date();
  const iso = `${aujourdhui.getFullYear()}-${String(aujourdhui.getMonth() + 1).padStart(2, "0")}-${String(aujourdhui.getDate()).padStart(2, "0")}`;
  const f = boite(r ? `Modifier « ${r.titre} »` : "Nouveau rappel", `
    ${r ? "" : `<p class="ra-idees">${IDEES.map(([t, m]) => `<button type="button" class="btn btn-ghost" data-idee="${m}">${t}</button>`).join("")}</p>`}
    <div class="ma-champs">
      <label class="field ma-large"><span>À faire</span><input type="text" name="titre" required maxlength="80" autocomplete="off" value="${echapper(r?.titre || "")}"></label>
      <label class="field"><span>${r?.rythme ? "La première fois" : "Quand"}</span><input type="date" name="depart" required value="${r?.depart || iso}"></label>
      <label class="field"><span>Se répète</span><select name="rythme">${options(d.rythmes, r?.rythme ?? 0)}</select></label>
      <label class="field"><span>Me prévenir</span><select name="avant">${options(d.avant, r?.avant ?? 7)}</select></label>
      <label class="field"><span>Montant (€, facultatif)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" value="${r?.montant ? pourChamp(r.montant) : ""}"></label>
      ${d.personnes.length > 1 ? `<label class="field"><span>Pour qui</span><select name="pour_id"><option value="">Tout le foyer</option>${options(d.personnes.map((p) => [p.id, p.nom]), r?.pour_id ?? "")}</select></label>` : ""}
      <label class="field ma-large"><span>Note (facultatif)</span><input type="text" name="note" maxlength="300" autocomplete="off" value="${echapper(r?.note || "")}"></label>
    </div>`, {
    apres,
    envoyer: async (x) => {
      const corps = { titre: x.titre.value, depart: x.depart.value, rythme: Number(x.rythme.value), avant: Number(x.avant.value),
        montant: lireMontant(x.montant), note: x.note.value, pour_id: Number(x.pour_id?.value) || null };
      await (r ? api.put(`/api/rappels/${r.id}`, corps) : api.post("/api/rappels", corps));
    },
    supprimer: r && (() => api.del(`/api/rappels/${r.id}`)),
  });
  f.querySelectorAll("[data-idee]").forEach((b) => b.addEventListener("click", () => {
    f.titre.value = b.textContent;
    f.rythme.value = b.dataset.idee;
    f.depart.focus();
  }));
}

function saisirGarantie(g, apres) {
  const annees = g && g.mois % 12 === 0;
  boite(g?.id ? `Modifier « ${g.objet} »` : "Nouvelle garantie", `
    <div class="ma-champs">
      <label class="field ma-large"><span>Ce qui est garanti</span><input type="text" name="objet" required maxlength="80" autocomplete="off" placeholder="ex. Lave-linge" value="${echapper(g?.objet || "")}"></label>
      <label class="field"><span>Acheté le</span><input type="date" name="achat" required value="${g?.achat || ""}"></label>
      <label class="field"><span>Durée</span><span class="ra-duree"><input type="number" name="duree" min="1" max="360" required value="${g ? (annees ? g.mois / 12 : g.mois) : 2}">
        <select name="unite" aria-label="Unité"><option value="12"${!g || annees ? " selected" : ""}>ans</option><option value="1"${g && !annees ? " selected" : ""}>mois</option></select></span></label>
      <label class="field"><span>Vendeur (facultatif)</span><input type="text" name="vendeur" maxlength="80" autocomplete="off" value="${echapper(g?.vendeur || "")}"></label>
      <label class="field"><span>Prix (€, facultatif)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" value="${g?.montant ? pourChamp(g.montant) : ""}"></label>
      <label class="field ma-large"><span>Note (facultatif) : où est rangée la facture…</span><input type="text" name="note" maxlength="300" autocomplete="off" value="${echapper(g?.note || "")}"></label>
    </div>`, {
    apres,
    envoyer: async (x) => {
      const corps = { objet: x.objet.value, achat: x.achat.value, mois: Number(x.duree.value) * Number(x.unite.value), vendeur: x.vendeur.value,
        montant: lireMontant(x.montant), note: x.note.value, operation_id: g?.operation_id ?? null };
      await (g?.id ? api.put(`/api/garanties/${g.id}`, corps) : api.post("/api/garanties", corps));
    },
    supprimer: g?.id && (() => api.del(`/api/garanties/${g.id}`)),
  });
}

function exporter(d) {
  const cases = [...Object.entries(d.genres), ["toutes-les-charges", "Toutes les charges, mois par mois"]];
  boite("Mettre dans mon agenda", `<p>Pécule prépare un fichier de l'année à venir. Ouvre-le sur ton téléphone ou ton PC : ton agenda propose d'ajouter les dates.
      Refais-le quand elles ont changé ; la plupart des agendas mettent alors à jour les mêmes rendez-vous au lieu de les doubler.</p>
    <fieldset class="ra-choix"><legend class="sr-only">Quoi mettre</legend>${cases.map(([g, nom]) => `<label class="check"><input type="checkbox" name="genre" value="${g}"${
  ["rappel", "garantie", "credit", "depense"].includes(g) ? " checked" : ""}> ${echapper(nom)}</label>`).join("")}
      <label class="check"><input type="checkbox" name="montants"> Écrire aussi les montants (à éviter si ton agenda est partagé)</label></fieldset>`, {
    bouton: "Préparer le fichier",
    envoyer: async (f) => {
      const genres = [...f.querySelectorAll("[name=genre]:checked")].map((x) => x.value);
      if (!genres.length) throw new Error("Coche au moins une case.");
      const a = document.createElement("a");
      a.href = `/api/rappels/agenda.ics?${new URLSearchParams({ genres: genres.join(","), montants: f.montants.checked })}`;
      a.download = "pecule.ics";
      document.body.append(a);
      a.click();
      a.remove();
    },
  });
}
