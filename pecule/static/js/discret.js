// Masquer les montants : l'œil de la barre du haut ou la touche M. Chaque montant devient « ••• € », graphiques compris
// (ils passent tous par euros()) ; les textes tout faits du serveur sont voilés au passage. Le choix reste sur l'appareil.
import { estDiscret, reglerDiscret } from "./format.js";
import { icone } from "./icones.js";

const CLE = "pecule-discret";
const MONTANT = /[-+−]?\d{1,3}(?:[\s.]\d{3})*(?:,\d{1,2})?\s?€|[-+−]?\d+(?:[,.]\d{1,2})?\s?€/g;
let observateur = null;

function voilerTexte(noeud) {
  const voile = noeud.nodeValue.replace(MONTANT, "••• €");
  if (voile !== noeud.nodeValue) noeud.nodeValue = voile;
}

function voiler(racine) {
  if (racine.nodeType === Node.TEXT_NODE) { voilerTexte(racine); return; }
  if (racine.nodeType !== Node.ELEMENT_NODE) return;
  const textes = document.createTreeWalker(racine, NodeFilter.SHOW_TEXT);
  while (textes.nextNode()) voilerTexte(textes.currentNode);
}

function poser(oui) {
  reglerDiscret(oui);
  if (oui) document.documentElement.dataset.discret = "oui"; else delete document.documentElement.dataset.discret;
  observateur?.disconnect();
  observateur = null;
  if (oui) {
    observateur = new MutationObserver((changements) => {
      for (const c of changements) {
        if (c.type === "characterData") voilerTexte(c.target); else c.addedNodes.forEach(voiler);
      }
    });
    observateur.observe(document.body, { childList: true, subtree: true, characterData: true });
    voiler(document.body);
  }
  const libelle = oui ? "Afficher les montants (M)" : "Masquer les montants (M)";
  document.querySelectorAll("[data-oeil]").forEach((b) => {
    b.innerHTML = icone(oui ? "eye-off" : "eye");
    b.title = libelle;
    b.setAttribute("aria-label", libelle);
    b.setAttribute("aria-pressed", String(oui));
  });
}

/** Au démarrage : reprend le choix de l'appareil, et relie les boutons à `redessiner` (la page en cours). */
export function installerDiscret(redessiner) {
  let garde = false;
  try { garde = localStorage.getItem(CLE) === "oui"; } catch (e) { /* stockage indisponible */ }
  poser(garde);
  document.querySelectorAll("[data-oeil]").forEach((b) => b.addEventListener("click", () => basculerDiscret(redessiner)));
}

export function basculerDiscret(redessiner) {
  const oui = !estDiscret();
  try { if (oui) localStorage.setItem(CLE, "oui"); else localStorage.removeItem(CLE); } catch (e) { /* stockage indisponible */ }
  poser(oui);
  redessiner();
  return oui;
}
