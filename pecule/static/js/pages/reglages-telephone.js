// Réglages → Sur ton téléphone : Tailscale relaie Pécule vers les téléphones du foyer (étapes qui se cochent,
// ouvrir ou couper l'accès, QR code), puis le pas à pas pour la seconde personne et pour l'installer comme une appli.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_TELEPHONE = {
  id: "telephone", titre: "Sur ton téléphone", resume: "Pécule partout, par Tailscale", icone: "phone", afficher: telephone,
};

const lien = (url, texte) => `<a href="${echapper(url)}" target="_blank" rel="noopener">${echapper(texte)}</a>`;
const etape = (n, titre, fait, aide) => `<li class="tel-etape${fait ? " fait" : ""}">
    <span class="tel-puce" aria-hidden="true">${fait ? icone("check") : n}</span>
    <span><b>${titre}</b><span class="sr-only">${fait ? " : fait" : " : à faire"}</span>${aide && !fait ? `<small>${aide}</small>` : ""}</span></li>`;

async function telephone(boite, parametres) {
  boite.innerHTML = `<p class="cl-vide">Vérification de Tailscale…</p>`;
  let info;
  try {
    info = await api.get("/api/telephone");
  } catch (e) {
    boite.innerHTML = `<p class="im-erreur">${icone("warning")}<span>${echapper(e.message)}</span></p>`;
    return;
  }
  const pret = info.installe && info.connecte && info.https;
  const ouvert = info.actif && info.autorise;
  const ici = info.ici;
  boite.innerHTML = `<p class="st-intro">Ouvre Pécule depuis vos téléphones, où que vous soyez, grâce à <b>Tailscale</b> :
      une liaison privée et chiffrée entre vos appareils, gratuite. Personne d'autre ne peut ouvrir l'adresse. Ce PC doit
      rester allumé (pas en veille), avec Pécule lancé.</p>
    ${ici ? "" : `<p class="tel-ailleurs">${icone("info")}<span>Tu es connecté par Tailscale : cet accès fonctionne. Pour
      l'ouvrir ou le couper, ouvre cette page sur le PC.</span></p>`}
    <section class="card tel-carte">
      <h3>Sur le PC</h3>
      <ol class="tel-etapes">
        ${etape(1, "Tailscale installé sur ce PC", info.installe,
          `Télécharge-le sur ${lien(info.telechargement, "tailscale.com/download")}, installe-le, puis connecte-toi (compte Google, Microsoft ou Apple).`)}
        ${etape(2, "Tailscale connecté", info.connecte, info.installe ? "Ouvre Tailscale (son icône près de l'horloge) et connecte-toi." : "")}
        ${etape(3, "Certificats HTTPS activés", info.https, info.connecte
          ? `Une fois pour toutes : dans ${lien(info.console_dns, "la console Tailscale, page DNS")}, active MagicDNS puis « Enable HTTPS ».` : "")}
        ${etape(4, "Accès ouvert à Pécule", ouvert, pret ? "Un clic sur « Ouvrir l'accès » ci-dessous." : "")}
      </ol>
      ${ici && pret ? `<div class="inline-actions">${ouvert
          ? `<button class="btn btn-ghost btn-danger" type="button" data-actif="0">Couper l'accès</button>`
          : `<button class="btn btn-primary" type="button" data-actif="1">${icone("phone")}Ouvrir l'accès</button>`}
          <button class="btn btn-ghost" type="button" data-revoir>Vérifier à nouveau</button></div>
        ${ouvert ? "" : `<p class="tel-note">Si Windows demande « Autoriser cette application à apporter des modifications ? », réponds « Oui » : c'est Tailscale.</p>`}`
        : ici ? `<div class="inline-actions"><button class="btn btn-ghost" type="button" data-revoir>Vérifier à nouveau</button></div>` : ""}
    </section>
    ${ouvert ? `<section class="card tel-carte tel-ouvert">
      <h3>${icone("check")}L'adresse de Pécule</h3>
      <div class="tel-qr-ligne">
        <img class="tel-qr" src="/api/telephone/qr.svg?v=${encodeURIComponent(info.nom)}" alt="QR code de l'adresse" width="150" height="150">
        <div><p class="tel-adresse"><a href="${echapper(info.adresse)}">${echapper(info.adresse)}</a></p>
          <ol class="tel-liste">
            <li>Sur le téléphone, installe Tailscale (Play Store ou App Store) et connecte-toi.</li>
            <li>Scanne ce QR code avec l'appareil photo, ou tape l'adresse.</li>
            <li>Pour l'avoir comme une appli : sur iPhone, Safari → Partager → « Sur l'écran d'accueil » ; sur Android,
              Chrome → ⋮ → « Installer l'application ».</li>
          </ol></div>
      </div>
    </section>` : ""}
    <section class="card tel-carte">
      <h3>${icone("users")}Pour la seconde personne</h3>
      <p class="tel-note">Chacun garde son propre compte Tailscale : c'est lui qui dit à Pécule qui se connecte.</p>
      <ol class="tel-liste">
        <li>Elle installe Tailscale sur son téléphone et se connecte avec <b>son</b> compte.</li>
        <li>Depuis ${lien(info.console_machines, "ta console Tailscale, page Machines")}, partage ce PC avec elle : menu ⋯ de la
          ligne du PC → « Share… » → son adresse. Elle accepte l'invitation sur son téléphone.</li>
        <li>Dans ${`<a href="#/reglages?section=personnes">Réglages → Personnes et accès</a>`}, ajoute à sa fiche son identité
          Tailscale (l'adresse de son compte).</li>
        <li>Elle ouvre l'adresse de Pécule (ou scanne le QR code) : Pécule la reconnaît et lui ouvre ses propres préférences.</li>
      </ol>
    </section>`;

  boite.querySelectorAll("[data-revoir]").forEach((b) => b.addEventListener("click", () => telephone(boite, parametres)));
  const bascule = boite.querySelector("[data-actif]");
  bascule?.addEventListener("click", async () => {
    const actif = bascule.dataset.actif === "1";
    bascule.disabled = true;
    bascule.textContent = actif ? "Ouverture…" : "Fermeture…";
    try {
      await api.put("/api/telephone", { actif });
      api.toast(actif ? "Accès ouvert : Pécule est joignable depuis vos téléphones." : "Accès coupé.", "ok");
    } catch (e) { api.toast(e.message, "erreur"); }
    await telephone(boite, parametres);
  });
}
