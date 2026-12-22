// Réglages → Logo de la banque : importer un PNG, lui donner un nom, choisir celui qui s'affiche à côté de « Pécule ».
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

const COTE = 512;

/** L'image choisie, réduite à 512 pixels de côté au plus, en PNG (le fond transparent est gardé). */
async function enPng(fichier) {
  let image;
  try { image = await createImageBitmap(fichier); } catch (e) { throw new Error("Cette image n'est pas lisible : choisis un PNG."); }
  const echelle = Math.min(1, COTE / Math.max(image.width, image.height));
  const toile = document.createElement("canvas");
  toile.width = Math.max(1, Math.round(image.width * echelle));
  toile.height = Math.max(1, Math.round(image.height * echelle));
  toile.getContext("2d").drawImage(image, 0, 0, toile.width, toile.height);
  return new Promise((ok, ko) => toile.toBlob((b) => (b ? ok(b) : ko(new Error("Cette image n'a pas pu être lue."))), "image/png"));
}

async function logo(boite, parametres) {
  const { logos, choisi } = await api.get("/api/logos");
  boite.innerHTML = `<p class="st-intro">Le logo de ta banque s'affiche en haut du menu, à côté de « Pécule ». Les logos importés servent à tout
      le foyer ; chacun choisit celui qu'il voit.</p>
    ${logos.length ? `<h3>Tes logos</h3><ul class="lg-liste">${logos.map((l) => `
      <li data-logo="${l.id}"${l.id === choisi?.id ? " data-choisi" : ""}><img src="/api/logos/${l.id}/image" alt="">
        <input type="text" value="${echapper(l.nom)}" maxlength="60" aria-label="Nom du logo ${echapper(l.nom)}">
        <button type="button" class="btn" data-afficher aria-pressed="${l.id === choisi?.id}">${l.id === choisi?.id ? `${icone("check")}Affiché` : "Afficher"}</button>
        <button type="button" class="btn btn-ghost btn-icone" data-supprimer title="Supprimer">${icone("trash", `Supprimer ${echapper(l.nom)}`)}</button></li>`).join("")}</ul>` : ""}
    <h3>Importer un logo</h3>
    <form class="lg-ajout" id="lg-ajout"><span class="lg-apercu"></span>
      <label class="field"><span>Image</span><input type="file" name="fichier" accept="image/png,image/jpeg,image/webp" required>
        <small>un PNG carré, 512 × 512 par exemple</small></label>
      <label class="field"><span>Nom du logo</span><input type="text" name="nom" maxlength="60" required autocomplete="off" placeholder="ex. Ma banque"></label>
      <button class="btn btn-primary" type="submit">${icone("upload")}Importer</button></form>`;

  const faire = async (action, message) => {
    try {
      await action();
      if (message) api.toast(message, "ok");
      await parametres.app.rafraichirMoi();
      await logo(boite, parametres);
    } catch (err) { api.toast(err.message, "erreur"); }
  };
  boite.querySelectorAll("[data-logo]").forEach((li) => {
    const id = Number(li.dataset.logo), nom = li.querySelector("input");
    nom.addEventListener("change", () => {
      if (!nom.value.trim()) { nom.value = nom.defaultValue; return; }
      faire(() => api.put(`/api/logos/${id}`, { nom: nom.value }), "Nom enregistré.");
    });
    // un second clic sur « Affiché » retire le logo du menu
    li.querySelector("[data-afficher]").addEventListener("click", () => faire(() => api.put("/api/logos/choix", { id: id === choisi?.id ? null : id })));
    li.querySelector("[data-supprimer]").addEventListener("click", () => {
      if (confirm(`Supprimer le logo « ${nom.defaultValue} » pour tout le foyer ?`)) faire(() => api.del(`/api/logos/${id}`));
    });
  });

  const f = boite.querySelector("#lg-ajout"), apercu = f.querySelector(".lg-apercu");
  let pret = null;
  f.elements.fichier.addEventListener("change", async () => {
    const fichier = f.elements.fichier.files[0];
    pret = null;
    apercu.innerHTML = "";
    if (!fichier) return;
    try {
      const png = await enPng(fichier);
      if (f.elements.fichier.files[0] !== fichier) return;   // un autre fichier a été choisi entre-temps
      pret = png;
      const url = URL.createObjectURL(png);
      apercu.innerHTML = `<img src="${url}" alt="Aperçu du logo">`;
      apercu.firstChild.addEventListener("load", () => URL.revokeObjectURL(url));
      if (!f.elements.nom.value) f.elements.nom.value = fichier.name.replace(/\.[^.]*$/, "").replace(/[-_]+/g, " ").slice(0, 60);
    } catch (err) { f.elements.fichier.value = ""; api.toast(err.message, "erreur"); }
  });
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!pret) return;
    const corps = new FormData();
    corps.append("nom", f.elements.nom.value);
    corps.append("fichier", pret, "logo.png");
    faire(() => api.envoyer("/api/logos", corps), "Logo importé : il s'affiche en haut du menu.");
  });
}

export const SECTION_LOGO = { id: "logo", titre: "Logo de la banque", resume: "L'image à côté de « Pécule », en haut du menu", icone: "bank", afficher: logo };
