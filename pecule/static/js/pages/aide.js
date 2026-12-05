// Aide de Pécule : les gestes des lots livrés, pas à pas, puis ce qui arrive avec les lots suivants (lu dans le menu).
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

const reglage = (section, texte) => `<a href="#/reglages?section=${section}">Réglages → ${texte}</a>`;

const GUIDE = [
  ["download", "Installer Pécule",
   `<p>Télécharge <code>Pecule-Setup-&lt;version&gt;.exe</code> sur la page <i>Releases</i> du dépôt GitHub de Pécule et
    double-clique dessus : pas besoin d'être administrateur. L'installateur n'est pas signé : si Windows affiche « Windows a
    protégé votre ordinateur », clique sur « Informations complémentaires », puis « Exécuter quand même ».</p>
    <p>Pécule s'ouvre dans sa propre fenêtre et garde une icône près de l'horloge (Ouvrir, Sauvegarder maintenant, Lancer au
    démarrage de Windows, Quitter). Laisse « Lancer à l'ouverture de session » coché : c'est ce qui le rend joignable depuis
    vos téléphones.</p>`],
  ["phone", "Ouvrir Pécule sur ton téléphone",
   `<p>Pécule passe par <b>Tailscale</b>, un réseau privé et chiffré entre vos appareils. ${reglage("telephone", "Sur ton téléphone")}
    coche les étapes une à une : Tailscale installé et connecté sur le PC, certificats HTTPS activés une fois pour toutes,
    puis « Ouvrir l'accès ». Scanne ensuite le QR code avec le téléphone (où Tailscale est installé lui aussi).</p>
    <p>Pour l'avoir comme une appli : sur iPhone, Safari → Partager → « Sur l'écran d'accueil » ; sur Android, Chrome → ⋮ →
    « Installer l'application ». Le PC doit rester allumé, avec Pécule lancé.</p>`],
  ["users", "La seconde personne du foyer",
   `<ol><li>Elle installe Tailscale sur son téléphone et se connecte avec <b>son propre</b> compte.</li>
    <li>Depuis la console Tailscale (page Machines), partage le PC avec elle : menu ⋯ → « Share… » → son adresse.</li>
    <li>Dans ${reglage("personnes", "Personnes et accès")}, ajoute son identité Tailscale (l'adresse de son compte) à sa fiche.</li>
    <li>Elle ouvre l'adresse de Pécule : il la reconnaît. Vous avez les mêmes droits ; le journal dit qui a fait quoi.</li></ol>`],
  ["upload", "Importer les relevés",
   `<p>Dans <a href="#/importer">Importer</a>, dépose les fichiers tels que la banque et PayPal les donnent, plusieurs à la
    fois si tu veux. Pécule les reconnaît à leur nom :</p>
    <ul><li>compte courant : <code>&lt;numéro de compte&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> (du premier au dernier jour) ;</li>
    <li>carte à débit différé : <code>carte_&lt;4 derniers chiffres&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> ;</li>
    <li>PayPal : <code>Download.csv</code>.</li></ul>
    <p>Un aperçu montre d'abord, fichier par fichier, les lignes nouvelles et celles déjà présentes (ignorées) ; rien n'est
    écrit avant « Importer ». Une sauvegarde est faite juste avant. Le badge « Journal à jour au » dit jusqu'où vont les
    relevés chargés.</p>`],
  ["warning", "Un trou entre deux relevés",
   `<p>Si le nouveau relevé commence plus d'un jour après la fin du précédent, l'aperçu l'annonce : « N jours manquants :
    retélécharge à partir du … ». Le mieux : retélécharge le relevé depuis cette date (un relevé qui recouvre des jours déjà
    chargés ne crée pas de doublons), puis dépose-le à la place. Si tu continues quand même, ces jours ne seront jamais
    importés : il faudra saisir leurs opérations à la main dans le <a href="#/journal">Journal</a>.</p>`],
  ["upload", "Reprendre le classeur, puis comparer",
   `<p>Une seule fois, pour quitter Excel : ${reglage("reprise", "Reprise du classeur")}. Choisis le classeur : Pécule en lit
    une copie (le classeur n'est jamais modifié), montre ce qu'il va reprendre et les lignes qu'il n'a pas pu lire. « Reprendre
    le classeur » remplace alors le journal, les imports, PayPal et les référentiels ; les personnes et leurs préférences
    restent. Tu peux recommencer tant que tu travailles encore dans Excel.</p>
    <p>Ensuite, « Comparer avec le classeur » met côte à côte les chiffres du classeur et ceux de Pécule : nombre d'opérations,
    totaux, revenus et dépenses de l'année, mois par mois. Tout doit être identique.</p>`],
  ["check", "Pointer, corriger, reclasser",
   `<p>Dans le <a href="#/journal">Journal</a>, coche des lignes puis « Pointer » ; un clic sur une ligne la modifie (catégorie,
    commentaire, budget). Pour corriger beaucoup de lignes d'un coup : ${reglage("classement", "Classement")} → « Reclasser en
    masse » : saisis une partie du libellé, l'aperçu dit combien de lignes seront touchées, et la règle est enregistrée pour
    les prochains imports.</p>`],
  ["gauge", "Le tableau de bord",
   `<p>L'année en un coup d'œil, en vision budget : revenus, dépenses, solde et taux d'épargne, puis le tableau mois par
    mois et ses graphiques. L'année se choisit en haut de l'écran.</p>
    <p><b>Rapprocher un compte</b> : choisis le compte, saisis le solde de départ et le solde de ton dernier relevé.
    L'écart doit tomber à zéro ; sinon, « Voir les opérations non pointées » ouvre le journal sur ce qu'il reste à pointer.</p>
    <p><b>Projection du mois</b> : le solde du compte suivi jusqu'à la fin du mois, avec les charges et les revenus encore à
    venir. Pécule signale le point bas et un éventuel découvert ; une charge sans jour n'y figure pas.</p>`],
  ["chart", "La prévision",
   `<p>Les douze mois de l'année, poste par poste. Chaque mois a un mode : <b>Auto</b> (le réel pour les mois terminés,
    la simulation ensuite), <b>Réel</b> ou <b>Simulation</b>. En simulation, clique une case pour saisir un montant
    par-dessus le réglage du poste (Entrée pour garder, Échap pour annuler) ; la petite croix efface la saisie.</p>
    <p>Le réglage d'un poste vaut pour tous ses mois simulés ; les charges, elles, suivent leur échéancier. Changer le mode
    d'un mois efface ses saisies : Pécule le demande avant.</p>`],
  ["repeat", "Les charges",
   `<p>Les dépenses qui reviennent, avec leur coût sur l'année. Trie en cliquant un titre de colonne, filtre par texte ou par
    catégorie, clique une ligne pour la modifier ; « Ajouter » en crée une. Le jour de prélèvement place la charge dans la
    projection du mois.</p>
    <p>Une alerte <b>doublon</b> signale deux charges qui se ressemblent : « C'est voulu » l'écarte. <b>Récurrences
    détectées</b> cherche dans le journal les dépenses revenues au moins trois fois ; coche ce que tu veux reprendre, puis
    « Appliquer ». Les règlements de carte, hors budget, ne sont pas cochés : leurs achats sont déjà comptés un par un.</p>`],
  ["income", "Les revenus",
   `<p>Les rentrées qui reviennent (salaires, allocations…), dans le même tableau que les charges. Elles alimentent la
    projection du mois et la prévision ; leur jour d'encaissement les place dans le mois.</p>`],
  ["card", "Les paiements échelonnés",
   `<p>Un achat payé en plusieurs fois : indique le marchand, le montant total, le nombre d'échéances (2 à 24) et la date de
    la première. L'aperçu donne le montant par échéance et la date de la dernière ; « Ajouter » reste grisé tant qu'un
    contrôle échoue.</p>
    <p>Chaque paiement compte dans l'échéancier et dans les charges jusqu'à sa dernière échéance, puis passe dans
    « Terminés » tout seul.</p>`],
  ["chart", "L'analyse",
   `<p><a href="#/analyse">Analyse</a> : chaque catégorie mois par mois, avec son total, sa moyenne, sa part de l'année et
    sa petite courbe ; Dépenses, Revenus ou Tous en haut. La carte de chaleur montre d'un coup d'œil les mois lourds.</p>
    <p>Clique une catégorie pour son détail : ses sous-catégories mois par mois, les cinq plus lourdes empilées et les
    autres en gris. Le classement des sous-catégories ouvre l'explorateur sur la ligne choisie.</p>`],
  ["wave", "Les tendances",
   `<p><b>Pareto</b> : les quelques sous-catégories qui font l'essentiel des dépenses (zone A jusqu'à 80 % du total, B
    jusqu'à 95 %, C le reste). <b>Moyenne mobile</b> sur trois mois : un ▲ marque les mois à plus de 15 % au-dessus de
    la moyenne de l'année, listés sous le graphique. <b>50/30/20</b> : la part des besoins, des envies et de l'épargne
    face à la cible ; la nature de chaque catégorie se règle dans ${reglage("categories", "Catégories")}.</p>`],
  ["search", "L'explorateur",
   `<p>Choisis une période (année, trimestre, semestre ou mois), un type, une catégorie, une sous-catégorie, un compte,
    avec ou sans le hors budget : <a href="#/explorateur">Explorateur</a> donne le total, le nombre d'opérations, les
    moyennes, la part de l'année et l'écart avec l'année précédente, puis le détail par mois et les 15 plus grosses
    opérations (un clic les retrouve dans le journal). L'adresse garde les filtres : mets-la en favori.</p>`],
  ["pie", "Le budget",
   `<p>D'où vient l'argent de l'année et où il va, en un schéma : les revenus se répartissent entre le socle
    incompressible, les dépenses pilotables et l'épargne ; un excédent reste « non affecté », un déficit est comblé par
    la trésorerie.</p>
    <p>Par défaut, une catégorie de nature Épargne va en épargne ; pour les autres, la part couverte par les charges
    récurrentes est incompressible et le reste pilotable. Le tableau sous le schéma permet de ranger une catégorie dans
    un autre bloc.</p>`],
  ["bars", "Les graphiques",
   `<p><a href="#/graphiques">Graphiques</a> : l'année en sept graphiques. Le rythme des revenus et des dépenses et le
    solde du compte en fin de mois, la cascade des revenus au solde, les 12 postes les plus lourds, le socle par
    catégorie, la part fixe et variable des dépenses, et la part des dépenses identifiées (classées dans une catégorie
    qui a une nature).</p>`],
  ["card", "Les cartes à débit différé",
   `<p>Une carte à débit différé est un compte du journal : ses achats y arrivent un par un avec son relevé, et le compte
    courant porte un seul prélèvement « DEBIT DIFFERE » par mois. <a href="#/cartes-paypal">Cartes &amp; PayPal</a>
    compare les deux, carte par carte : le détail est <b>Complet</b> quand les achats reconstituent les prélèvements,
    <b>Partiel</b> s'il manque un relevé de carte ou si les derniers achats ne sont pas encore prélevés.</p>
    <p>Le rapprochement mois par mois montre où est l'écart (une icône et le mot « écart ») ; en dessous, les achats
    par mois, par catégorie et par sous-catégorie. Les cartes se déclarent dans ${reglage("comptes", "Comptes")}.</p>`],
  ["receipt", "Le relevé PayPal",
   `<p>La vue PayPal de <a href="#/cartes-paypal?vue=paypal">Cartes &amp; PayPal</a> liste les opérations du relevé
    PayPal importé (<code>Download.csv</code>), avec leur nature : achat, prélèvement bancaire, remboursement… Le filtre
    par nature reste dans l'adresse.</p>
    <p>Chaque prélèvement bancaire est rapproché de la ligne « PAYPAL » du journal (même montant, 0 à 6 jours plus
    tard) : la colonne « À la banque » donne sa date et ouvre le journal. « Pas encore au relevé bancaire » attend le
    prochain import du compte.</p>`],
  ["eye", "La surveillance",
   `<p><a href="#/surveillance">Surveillance</a> fait quatre contrôles à chaque ouverture : les charges attendues pas
    encore prélevées, les écarts de montant d'une charge, les libellés jamais vus des 60 derniers jours et les paiements
    non ventilés. Elle se calcule à la <b>date de la dernière opération du journal</b>, pas à celle du jour : après un
    import, elle est à jour.</p>
    <p>Un écart de montant : mets la charge à jour si le nouveau montant est le bon. Un paiement non ventilé : « Créer une
    règle » ouvre Reclasser en masse avec son libellé, pour ces lignes et les prochains imports.</p>`],
  ["piggy", "L'épargne",
   `<p><a href="#/epargne">Épargne</a> : un livret par sous-catégorie d'une catégorie de nature Épargne. Les versements
    et les retraits viennent du journal ; les intérêts sont projetés avec le taux réglé dans
    ${reglage("hypotheses", "Hypothèses")}.</p>
    <p>Le <b>solde au 1er janvier</b> se saisit chaque année (un clic sur le montant, Entrée pour enregistrer, Échap pour
    annuler) ; sans saisie, il est <b>reporté</b> : le solde projeté de l'année précédente. Le solde relevé, facultatif,
    se compare au solde estimé. Le contrôle d'attribution dit ce qui reste à reclasser.</p>`],
  ["chat", "Poser tes questions à Claude",
   `<p>Relié à <b>Claude Desktop</b>, installé sur ce PC, Pécule répond aux questions que tu poses à Claude : « combien
    avons-nous dépensé en courses ce trimestre ? », « quels postes ont le plus augmenté ? ». Pour le relier :
    ${reglage("claude", "Claude")} → « Relier à Claude Desktop » (Claude Desktop doit être fermé pendant l'opération :
    Pécule propose de le fermer), puis rouvre Claude Desktop.</p>
    <p>Claude ne peut <b>rien modifier</b> dans Pécule. Mais <b>ce qu'il lit pour répondre part dans la conversation</b>
    avec Claude : il ne lit que ce que la question demande. Pour arrêter, « Retirer » dans la même rubrique ; désinstaller
    Pécule le retire aussi.</p>`],
  ["archive", "Sauvegarder et restaurer",
   `<p>Pécule copie sa base une fois par jour d'utilisation, et avant chaque import, reprise, restauration et mise à jour.
    Dans ${reglage("sauvegardes", "Sauvegardes")}, choisis un dossier lui-même à l'abri (OneDrive, disque externe…) et combien
    de copies garder. « Restaurer… » sur une ligne remet Pécule dans l'état de cette copie (une sauvegarde de l'état actuel est
    faite juste avant : on peut revenir en arrière).</p>`],
  ["repeat", "Réinstaller ou changer de PC",
   `<p>Installe Pécule, crée ta personne, puis ${reglage("sauvegardes", "Sauvegardes")} → « Restaurer depuis un fichier… » et
    choisis la dernière sauvegarde (un fichier <code>.db</code> de ton dossier de sauvegardes). Tout revient : journal,
    réglages, personnes. Désinstaller Pécule ne supprime jamais tes données.</p>`],
  ["download", "Mettre à jour Pécule",
   `<p>${reglage("mises-a-jour", "Mises à jour")} : « Vérifier maintenant », puis « Installer » sur le PC. Pécule vérifie
    l'empreinte du fichier téléchargé, fait une sauvegarde, s'installe et se relance tout seul. Le canal bêta donne les
    nouveautés plus tôt.</p>`],
];

const QUESTIONS = [
  ["Où sont mes données ?",
   "Sur ce PC seulement, dans le dossier de Pécule de ta session Windows (%LOCALAPPDATA%\\Pecule), et dans tes sauvegardes. Rien ne part sur internet : les téléphones passent par Tailscale, le réseau privé du foyer. Seule la recherche de mise à jour interroge GitHub, avec le numéro de version. Si tu as relié Claude Desktop, ce que Claude lit pour te répondre part dans votre conversation."],
  ["Je cherche une page, une charge ou une opération",
   "Appuie sur Ctrl + K (ou ⌘ + K sur un Mac), tape quelques lettres, puis Entrée. La recherche trouve les pages, les charges et les revenus par leur libellé, et les opérations du journal."],
  ["Pécule ne répond plus sur mon téléphone",
   "Vérifie que le PC est allumé (pas en veille), que Pécule est lancé (son icône près de l'horloge) et que Tailscale est connecté sur les deux appareils. Réglages → Sur ton téléphone dit ce qui manque."],
];

function aVenir(menu) {
  const parLot = new Map();
  for (const groupe of menu) for (const p of groupe.pages) {
    if (!p.pret) parLot.set(p.lot, [...(parLot.get(p.lot) || []), p.titre]);
  }
  if (!parLot.size) return "";
  const lots = [...parLot.entries()].sort((a, b) => a[0] - b[0]);
  return `<section class="card aide-avenir"><h2>Ce que Pécule ne fait pas encore</h2>
    <p>Pécule reprend le classeur en cinq lots ; chacun arrive par une mise à jour. En attendant, ces pages disent
    « arrive avec le lot … ».</p>
    <ul>${lots.map(([lot, pages]) => `<li><b>Lot ${lot}</b> : ${pages.map(echapper).join(", ")}.</li>`).join("")}</ul></section>`;
}

export async function afficher(conteneur) {
  let menu = [];
  try { menu = await api.get("/api/navigation"); } catch { /* la liste des lots est un plus */ }
  conteneur.innerHTML = `<div class="head"><div><h1>Aide</h1>
      <div class="head-sub">Pécule tient les finances du foyer, sur ce PC : le journal des opérations, l'import des relevés,
      la reprise du classeur, les sauvegardes, le tableau de bord, la prévision, les charges, les revenus, les paiements
      échelonnés, les pages pour comprendre (analyse, tendances, explorateur, budget, graphiques), les cartes et PayPal,
      la surveillance et l'épargne, avec Claude en lecture seule. Voici les gestes, pas à pas.</div></div></div>
    <div class="aide">
      <div class="cards aide-guide">${GUIDE.map(([ic, titre, texte], i) => `<details class="card"${i === 0 ? " open" : ""}>
        <summary>${icone(ic)}<b>${titre}</b></summary><div class="aide-texte">${texte}</div></details>`).join("")}</div>
      ${aVenir(menu)}
      <h2 class="aide-titre">Questions</h2>
      <div class="cards">${QUESTIONS.map(([q, r]) => `<details class="card"><summary>${icone("help")}<b>${q}</b></summary>
        <div class="aide-texte"><p>${echapper(r)}</p></div></details>`).join("")}</div>
    </div>`;
}
