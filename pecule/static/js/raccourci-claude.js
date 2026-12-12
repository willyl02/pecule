// Le raccourci Claude Desktop (0.9.3), à côté du logo Pécule : un clic ouvre Claude Desktop sur le PC, pour lui poser
// tes questions avec ton abonnement Claude. Il n'apparaît que sur le PC où Claude Desktop est installé, et se masque
// dans Réglages → Claude (préférence « raccourci_claude » de chaque personne, affiché par défaut).
import * as api from "./api.js";
import { icone } from "./icones.js";

export async function ouvrirClaudeDesktop() {
  try {
    const r = await api.post("/api/claude/ouvrir");
    if (r.relie) {
      api.toast("Claude Desktop s'ouvre : demande-lui ce que tu veux savoir sur vos finances.", "ok");
    } else {
      api.toast("Claude Desktop s'ouvre. Pour qu'il lise Pécule, relie-le dans Réglages → Claude.");
    }
  } catch (e) {
    api.toast(e.message, "erreur");
  }
}

/** Montre ou cache les raccourcis (barre latérale et barre du haut sur petit écran) d'après /api/moi. */
export function peindreRaccourci(moi) {
  const visible = Boolean(moi?.claude_desktop) && moi?.preferences?.raccourci_claude !== "non";
  document.querySelectorAll("[data-raccourci-claude]").forEach((bouton) => {
    bouton.hidden = !visible;
    if (!bouton.dataset.pret) {
      bouton.dataset.pret = "1";
      bouton.innerHTML = `${icone("claude")}<span class="rc-question" aria-hidden="true">?</span>`;
      bouton.title = "Ouvrir Claude Desktop pour lui poser une question";
      bouton.setAttribute("aria-label", "Ouvrir Claude Desktop");
      bouton.addEventListener("click", ouvrirClaudeDesktop);
    }
  });
}
