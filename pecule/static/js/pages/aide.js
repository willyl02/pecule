// Aide de Rubaro : les gestes, pas à pas, et les questions fréquentes.
import { echapper, plier } from "../format.js";
import { icone } from "../icones.js";

const reglage = (section, texte) => `<a href="#/reglages?section=${section}">Réglages → ${texte}</a>`;

const GUIDE = [
  ["download", "Installer Rubaro",
   `<p>Télécharge <code>Pecule-Setup-&lt;version&gt;.exe</code> sur la page <i>Releases</i> du dépôt GitHub de Rubaro et
    double-clique dessus : pas besoin d'être administrateur. L'installateur n'est pas signé : si Windows affiche « Windows a
    protégé votre ordinateur », clique sur « Informations complémentaires », puis « Exécuter quand même ».</p>
    <p>Rubaro s'ouvre dans sa propre fenêtre et garde une icône près de l'horloge (Ouvrir, Sauvegarder maintenant, Lancer au
    démarrage de Windows, Quitter). Laisse « Lancer à l'ouverture de session » coché : c'est ce qui le rend joignable depuis
    vos téléphones.</p>`],
  ["list", "Le menu",
   `<p>À gauche, les pages sont rangées en six thèmes, chacun sa couleur : <b>Au quotidien</b> (importer, classer, vérifier,
    le journal), <b>Mes comptes</b> (comptes, cartes, épargne, patrimoine), <b>Mon budget</b> (revenus, charges, budget,
    prévision), <b>Crédits</b>, <b>Comprendre</b> (bilan, comparaisons, graphiques…) et <b>Maison et impôts</b>. Un clic sur
    un thème l'ouvre ou le ferme, et Rubaro s'en souvient sur cet appareil.</p>
    <p>La page où tu es ouvre son thème toute seule. En haut de la page, une ligne dit où tu es : « Mon budget › Charges ».
    La petite flèche à côté de <b>Comptes</b> et d'<b>Épargne</b> déplie tes comptes et tes livrets, un par un. Un nombre sur un
    thème fermé, c'est ce qui attend dedans.</p>
    <p>Depuis la version 0.36.0, trois pages ont changé de nom : <b>Surveillance</b> est devenue
    <a href="#/surveillance">À vérifier</a>, <b>Fiscalité</b> est devenue <a href="#/fiscalite">Impôts</a>, et la
    <b>Synthèse</b> des crédits est devenue leur <a href="#/credits">Vue d'ensemble</a>. Le patrimoine a quitté Épargne pour
    <a href="#/patrimoine">sa propre page</a>. La recherche (Ctrl + K) connaît aussi les anciens noms.</p>`],
  ["phone", "Ouvrir Rubaro sur ton téléphone",
   `<p>Rubaro passe par <b>Tailscale</b>, un réseau privé et chiffré entre vos appareils. ${reglage("telephone", "Sur ton téléphone")}
    coche les étapes une à une : Tailscale installé et connecté sur le PC, certificats HTTPS activés une fois pour toutes,
    puis « Ouvrir l'accès ». Scanne ensuite le QR code avec le téléphone (où Tailscale est installé lui aussi).</p>
    <p>Pour l'avoir comme une appli : sur iPhone, Safari → Partager → « Sur l'écran d'accueil » ; sur Android, Chrome → ⋮ →
    « Installer l'application ». Le PC doit rester allumé, avec Rubaro lancé.</p>`],
  ["users", "La seconde personne du foyer",
   `<ol><li>Elle installe Tailscale sur son téléphone et se connecte avec <b>son propre</b> compte.</li>
    <li>Depuis la console Tailscale (page Machines), partage le PC avec elle : menu ⋯ → « Share… » → son adresse.</li>
    <li>Dans ${reglage("personnes", "Personnes et accès")}, ajoute son identité Tailscale (l'adresse de son compte) à sa fiche.</li>
    <li>Elle ouvre l'adresse de Rubaro : il la reconnaît. Vous avez les mêmes droits ; le journal dit qui a fait quoi.</li></ol>`],
  ["upload", "Importer les relevés",
   `<p>Dans <a href="#/importer">Importer</a>, dépose les fichiers tels que la banque et PayPal les donnent, plusieurs à la
    fois si tu veux. Rubaro les reconnaît à leur nom :</p>
    <ul><li>compte courant : <code>operations_&lt;numéro de compte&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> ou
      <code>&lt;numéro de compte&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> (du premier au dernier jour) ;</li>
    <li>carte à débit différé : <code>facturettes_&lt;4 derniers chiffres&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> ou
      <code>carte_&lt;4 derniers chiffres&gt;_&lt;JJMMAAAA&gt;_&lt;JJMMAAAA&gt;.csv</code> ;</li>
    <li>PayPal : <code>Download.csv</code>.</li></ul>
    <p>Si la banque renomme encore ses fichiers, Rubaro s'y retrouve tant que le nom garde le numéro et les deux dates :
    un mot comme « carte », « facturettes » ou « CB » dit que c'est une carte ; sans ce mot, Rubaro regarde les lignes
    (que des paiements par carte, sous un numéro à quatre chiffres : une carte). Pour un compte dans une autre banque, vois
    « Les fichiers d'une autre banque ».</p>
    <p>Un aperçu montre d'abord, fichier par fichier, les lignes nouvelles et celles déjà présentes (ignorées) ; rien n'est
    écrit avant « Importer ». Une sauvegarde est faite juste avant. Le badge « Journal à jour au » (« Relevés au » si ta
    banque est reliée) dit jusqu'où vont les relevés chargés.</p>
    <p>Plus court : la barre tout en haut du <a href="#/tableau-de-bord">Tableau de bord</a> (« Relevés CSV », « PayPal »,
    « Facture d'eau », « Facture d'électricité », « Impôts et taxes », « Bulletins de paie ») ouvre le choix des fichiers, puis Importer en montre
    l'aperçu. Tu peux aussi y déposer tes fichiers. Si un autre programme (un antivirus,
    par exemple) tient encore les fichiers, Rubaro réessaie tout seul pendant quelques secondes ; si rien ne passe,
    « Réessayer » reprend les mêmes fichiers.</p>
    <p>Après l'import, <b>Dernier import : ce qui a changé</b> résume tout : les opérations ajoutées, les prélèvements qui
    ont augmenté ou baissé, ce qui est attendu et pas encore vu, les nouveaux libellés, les budgets dépassés et ce qui
    reste à classer. Il reste en tête de la page Importer.</p>
    <p><b>Le rappel</b> : quand un relevé a plus de 10 jours de retard, un bandeau le dit en haut du Tableau de bord et le
    badge « Journal à jour au » change de couleur. « Plus tard » le repousse de trois jours, pour toi seulement. Le délai
    se règle dans Importer, au-dessus du journal des imports (« jamais » l'arrête). Un compte lu à la banque n'est jamais en
    retard ; les relevés des cartes, si.</p>`],
  ["bank", "Les fichiers d'une autre banque",
   `<p>Un compte ailleurs ? Dépose son fichier dans <a href="#/importer">Importer</a>, comme les autres. Rubaro lit les formats
    d'échange des banques, <b>OFX</b>, <b>QIF</b> et <b>CAMT.053</b> (.xml), et les tableaux <b>CSV</b> ou <b>.xlsx</b>, dont il
    reconnaît les colonnes. Si ta banque te laisse le choix, prends OFX.</p>
    <p>L'aperçu montre trois lignes du fichier, le solde annoncé quand il y est, et demande <b>à quel compte</b> il va ;
    « Nouveau compte… » le crée. Rubaro s'en souvient la fois suivante. Si une dépense y apparaît comme un revenu, « Les signes
    sont à l'envers » retourne tout le fichier. Une ligne en attente, annulée ou dans une autre monnaie est laissée de côté, et
    l'aperçu le dit.</p>`],
  ["search", "Un prélèvement au mauvais nom",
   `<p>La banque confond parfois deux abonnements proches. À l'import, quand son libellé complet désigne une autre de tes charges, au
    bon montant, Rubaro corrige le nom et le classement. Pour une ligne déjà importée, redépose le même relevé : rien n'est ajouté en
    double, et l'aperçu dit « libellé de la banque corrigé ».</p>`],
  ["warning", "Un trou entre deux relevés",
   `<p>Si le nouveau relevé commence plus d'un jour après la fin du précédent, l'aperçu l'annonce : « N jours manquants :
    retélécharge à partir du … ». Le mieux : retélécharge le relevé depuis cette date (un relevé qui recouvre des jours déjà
    chargés ne crée pas de doublons), puis dépose-le à la place. Si tu continues quand même, ces jours ne seront jamais
    importés : il faudra saisir leurs opérations à la main dans le <a href="#/journal">Journal</a>.</p>`],
  ["tag", "Classer ce qui ne l'est pas",
   `<p><a href="#/classer">À classer</a> montre les opérations sans catégorie, une à la fois, avec trois propositions au plus,
    tirées de ce que tu as déjà classé. Un clic, ou les touches <b>1</b>, <b>2</b>, <b>3</b>, et la suivante arrive ; <b>S</b>
    passe, <b>Z</b> revient en arrière. Au téléphone, glisse vers la droite pour prendre la première proposition, vers la gauche
    pour passer.</p>
    <p>« Retenir pour … » en fait une règle : les opérations du même commerce sont classées d'un coup, et les prochaines le seront
    dès l'import.</p>`],
  ["split", "Partager une opération",
   `<p>Un passage au supermarché, c'est parfois des courses, un vêtement et une ampoule. Dans le
    <a href="#/journal">Journal</a>, ouvre l'opération (le crayon) puis « <b>Partager</b> » : choisis la catégorie et le
    montant de chaque part. La première part prend ce qui reste ; « Ajouter une part » en crée d'autres.</p>
    <p>Chaque part compte dans sa catégorie, partout (budgets, analyses, bilans). Pour la banque, rien ne change :
    réimporter le relevé ne crée pas de doublon, pointer une part les pointe toutes, et une charge partagée reste un seul
    prélèvement. « Modifier le partage » puis « Annuler le partage » remet l'opération entière.</p>`],
  ["upload", "Reprendre le classeur, puis comparer",
   `<p>Une seule fois, pour quitter Excel : ${reglage("reprise", "Reprise du classeur")}. Choisis le classeur : Rubaro en lit
    une copie (le classeur n'est jamais modifié), montre ce qu'il va reprendre et les lignes qu'il n'a pas pu lire. « Reprendre
    le classeur » remplace alors le journal, les imports, PayPal et les référentiels ; les personnes et leurs préférences
    restent. Tu peux recommencer tant que tu travailles encore dans Excel.</p>
    <p>Ensuite, « Comparer avec le classeur » met côte à côte les chiffres du classeur et ceux de Rubaro : nombre d'opérations,
    totaux, revenus et dépenses de l'année, mois par mois. Tout doit être identique.</p>`],
  ["check", "Corriger, reclasser, pointer",
   `<p>Dans le <a href="#/journal">Journal</a>, le crayon d'une ligne la modifie (catégorie, commentaire, budget). Pour corriger beaucoup de lignes d'un coup : ${reglage("classement", "Classement")} → « Reclasser en
    masse » : saisis une partie du libellé, l'aperçu dit combien de lignes seront touchées, et la règle est enregistrée pour
    les prochains imports.</p>
    <p><b>Pointer</b> sert à vérifier un solde à la main. Si ta banque est reliée, Rubaro le vérifie tout seul et le pointage n'est
    plus affiché ; ce qui était pointé le reste, et il revient avec « Les relevés d'abord ». Sans banque reliée : coche des lignes puis
    « Pointer », ou « <b>Tout pointer</b> », qui pointe ce que les filtres montrent, toutes pages comprises, et rien d'autre.</p>`],
  ["bell", "Les rappels et « À traiter »",
   `<p>La <b>cloche</b> en haut de la page compte ce qui t'attend, et ouvre <a href="#/rappels">Rappels</a>. <b>À traiter</b> réunit
    ce que Rubaro a remarqué : un relevé en retard, des opérations à classer, une charge qui n'est pas passée ou qui a augmenté, un
    abonnement absent de tes charges, un découvert prévu, un crédit soldé dont la charge compte encore… Chaque ligne a un bouton
    qui mène au bon endroit ; « Plus tard » la cache une semaine, la croix pour de bon. Pour ne plus voir un genre d'alerte :
    ${reglage("alertes", "Alertes")}. C'est aussi une tuile, à mettre sur ton
    Tableau de bord.</p>
    <p><b>Nouveau rappel</b> : le contrôle technique, la chaudière, la déclaration de revenus… Une date, un rythme, combien de
    temps avant te prévenir, pour une personne ou tout le foyer. <b>L'année à venir</b> y ajoute les dates que Rubaro connaît
    déjà : la fin d'un crédit, les paiements en plusieurs fois, les dépenses prévues, les fins de garantie.</p>
    <p><b>Mettre dans mon agenda</b> prépare un fichier à ouvrir sur ton téléphone ou ton PC : les dates vont dans ton agenda, et
    tes rappels y sonnent même quand Rubaro est fermé. Refais-le quand elles ont changé.</p>`],
  ["shield", "Les garanties",
   `<p>Dans le <a href="#/journal">Journal</a>, ouvre la dépense puis « <b>Garantie</b> » : la date, le prix et le vendeur sont déjà
    remplis, il reste la durée (deux ans, la garantie légale d'un achat neuf chez un professionnel, sauf si tu dis autre chose). Ou
    « Ajouter », dans <a href="#/rappels">Rappels</a>. Rubaro prévient un mois avant la fin. La note peut dire où est rangée la
    facture : Rubaro ne garde pas la facture elle-même.</p>`],
  ["eye-off", "Masquer les montants",
   `<p>L'<b>œil</b> en haut de la page, ou la touche <b>M</b>, cache tous les montants, graphiques compris : pour montrer l'écran à
    quelqu'un, ou ouvrir Rubaro dans le train. Le même geste les remet. Le choix vaut pour cet appareil.</p>`],
  ["bolt", "Aller plus vite : clavier, téléphone, recherche",
   `<p><b>Au clavier</b>, <b>?</b> montre tous les raccourcis. <b>G</b> puis une lettre ouvre une page (G puis J, le Journal ; G puis
    T, le Tableau de bord) ; <b>/</b> ou Ctrl + K cherche une page, une opération ou un sujet de l'aide ; <b>N</b> note une
    opération à la main.</p>
    <p><b>Au téléphone</b>, la barre du bas mène au Tableau de bord, au Journal, à ce qui reste à classer et aux comptes ;
    « Menu » ouvre le reste.</p>`],
  ["clock", "Une dépense en temps de travail",
   `<p>Donne ton salaire net et tes heures par semaine dans ${reglage("affichage", "Affichage")} : quand tu ouvres une dépense du
    Journal, Rubaro dit combien de temps de travail elle représente. Chaque personne a son propre réglage.</p>`],
  ["gauge", "Le tableau de bord",
   `<p>L'année en un coup d'œil, en vision budget : revenus, dépenses, solde et taux d'épargne, puis le tableau mois par
    mois et ses graphiques. L'année se choisit en haut de l'écran.</p>
    <p>Le <b>taux d'épargne</b> est la part des revenus que vous n'avez pas consommée : ce qui reste sur le compte et ce que
    vous versez sur vos livrets. Reprendre de l'argent sur un livret n'est pas un revenu. Tant que le mois n'est pas
    entièrement relevé, le taux affiché est <b>prévu</b> : il compte les revenus, les charges et le reste des budgets
    encore attendus. Même chose pour le solde du mois dans « Les douze mois ».</p>
    <p><b>Rapprocher un compte</b> : si ta banque est reliée, c'est tout seul. Sinon, choisis le compte, saisis le solde de départ et le solde de ton dernier relevé.
    L'écart doit tomber à zéro ; sinon, « Voir les opérations non pointées » ouvre le journal sur ce qu'il reste à pointer.</p>
    <p><b>Projection du mois</b> : le solde du compte suivi jusqu'à la fin du mois, avec les charges et les revenus encore à
    venir, les crédits qu'aucune charge ne paie, et ce qu'il <b>reste des budgets</b> du mois (le budget de la Prévision
    moins ce qui est déjà dépensé). Rubaro signale le point bas et un éventuel découvert ; une charge sans jour compte au
    dernier jour du mois. Un prélèvement <b>en avance</b> n'est pas compté deux fois ; <b>en retard</b>, il reste attendu
    jusqu'à dix jours après sa date. Pour ça, Rubaro le reconnaît au journal : donne un libellé bancaire à tes charges.</p>
    <p>Les flèches ‹ › en haut changent de mois : un mois passé est tout réel ; un mois à venir (jusqu'à douze mois
    devant) part du solde prévu en fin du mois d'avant et compte les budgets de la Prévision en entier. « Aujourd'hui » revient au mois en cours. « Revenus, dépenses et solde du compte » et « Excédent ou déficit » ont les
    mêmes flèches : leurs douze mois glissent d'un mois à chaque clic, les mois à venir sous une bande « Prévision ».
    Sur téléphone, glisse du doigt sur la tuile. Le bouton en forme de maillon, à côté des flèches, <b>synchronise</b> ces
    tuiles : elles changent alors de mois ensemble. En gris, le même mois <b>il y a un an</b> pour comparer (la roue
    crantée le masque).</p>
    <p><b>Découvert à venir</b> : si le solde projeté passe sous zéro ce mois-ci ou le suivant, un bandeau le dit en haut du
    Tableau de bord, avec la date et le point bas ; « Voir » amène la Projection du mois sur ce mois. Pour regarder
    plus loin, ou moins : ${reglage("alertes", "Alertes")}.</p>
    <p><b>Revenus à venir</b> : tant que le journal n'est pas importé jusqu'à la fin du mois, les salaires du mois manquent
    aux graphiques. « Revenus, dépenses et solde du compte », « Excédent ou déficit », « Les douze mois » et « Le rythme
    de l'année » montrent donc, en vert, les revenus récurrents encore attendus (après le dernier relevé du compte,
    jusqu'au mois en cours, salaires irréguliers compris), et en pointillé le solde projeté en fin du mois en cours. Un
    revenu dont le libellé bancaire est déjà au journal ce mois-là n'est plus attendu. La roue crantée de la tuile
    (Revenus à venir) les masque.</p>`],
  ["palette", "Composer ton Tableau de bord",
   `<p>« <b>Modifier la vue</b> », en haut du <a href="#/tableau-de-bord">Tableau de bord</a>, le compose à ta façon.
    « <b>Ajouter une tuile</b> » propose les cartes du Tableau de bord, des copies de cartes d'autres pages (le rythme
    de l'année, le calendrier du mois, l'analyse de Claude, le schéma des flux…) et les tuiles libres ; une même carte
    peut être posée deux fois.</p>
    <p>Chaque tuile a sa barre d'outils : ← et → la déplacent (sur ordinateur, tu peux aussi la prendre et la glisser
    avant ou après une autre) ; − et + règlent sa <b>largeur</b> (25, 33, 50, 66, 75 ou 100 % de la ligne) et sa
    <b>hauteur</b> au dixième de rangée (« Auto » : la hauteur de son contenu ; de 0,5 à 8 rangées : le contenu défile
    dans la tuile ; depuis « Auto », + et − partent de la hauteur qu'elle a à l'écran) ; la <b>roue crantée</b> ouvre
    ses réglages : un titre à toi, pour « Indicateurs de l'année » les chiffres affichés et leur ordre, et sa
    <b>taille</b> (largeur en % de la page, hauteur à taper au dixième, ou « Auto ») ; la corbeille la retire. Chaque changement est gardé aussitôt ; « Terminer » sort du mode
    modification et « Revenir à la vue d'origine » remet le Tableau de bord d'avant.</p>
    <p>Une copie reste aussi dans sa page : c'est la même carte, avec les mêmes chiffres, qui suit l'année choisie ;
    « Ouvrir dans … » mène à sa page. Chacun de vous deux a sa propre vue. Sur téléphone, les tuiles prennent toute la
    largeur.</p>
    <p>Dans ${reglage("affichage", "Affichage")}, choisis aussi ta <b>palette</b> de couleurs des graphiques (Rubaro,
    Océan, Forêt, Crépuscule, Contraste élevé). Chaque palette est vérifiée en clair et en sombre, daltonisme compris ;
    les couleurs qui signalent une alerte ne changent pas.</p>`],
  ["chart", "Les tuiles Courbe et Chiffre",
   `<p>Deux tuiles libres, à ajouter depuis « Ajouter une tuile » ; leur roue crantée s'ouvre aussitôt pour choisir ce
    qu'elles suivent : les revenus, les dépenses, le solde ou l'épargne versée, une catégorie, une sous-catégorie, une
    charge, le solde d'un livret, ou « <b>Libellé contenant…</b> » : les opérations dont le libellé contient un texte
    (une enseigne, un mot), sans tenir compte des accents ni des majuscules.</p>
    <p><b>Courbe ou barres</b> suit jusqu'à 5 éléments, mois par mois, trimestre par trimestre ou année par année, sur
    l'année affichée ou les 6, 12, 24, 36 derniers mois, ou depuis le début ; en courbe, en barres ou en aire.
    « Voir les chiffres » donne le tableau. <b>Chiffre</b> donne un total sur le mois en cours, le mois dernier, l'année
    ou les 12 derniers mois, comparé à la même période un an plus tôt (en hausse, en baisse, ou « pas de comparaison »
    quand il n'y a rien à comparer) ; pour un livret, c'est son solde.</p>
    <p>Les sommes suivent la vision budget, comme le reste du Tableau de bord. Si une catégorie a été renommée ou un
    livret supprimé, la tuile dit « Élément introuvable » et propose de la régler ; les autres éléments restent
    dessinés.</p>`],
  ["contrast", "Changer l'apparence",
   `<p>Dans ${reglage("affichage", "Affichage")}, « Apparence » choisit un style pour le thème clair (Rubaro, Sable, Ciel,
    Contraste) et un autre pour le thème sombre (Rubaro, Ardoise, Encre, Braise). Le style du thème qui n'est pas
    affiché se voit dans son aperçu ; choisis « Clair » ou « Sombre » au-dessus pour le voir en grand.</p>
    <p>« <b>Personnalisé</b> » te laisse choisir quatre couleurs : le fond de la page, les cartes, le texte et l'accent.
    Rubaro vérifie le <b>contraste</b> avant d'enregistrer : le texte doit rester lisible sur les cartes et sur le fond,
    l'accent, les revenus, les dépenses et les alertes doivent ressortir, et les couleurs des graphiques (ta palette)
    rester aussi visibles que sur le style Rubaro. Tant qu'un point ne va pas, il est écrit et le bouton reste
    grisé.</p>
    <p>Le style choisi remplace l'ancienne couleur d'accentuation ; chacun de vous deux a le sien, sur tous ses
    appareils.</p>`],
  ["bank", "Lire ta banque chaque jour",
   `<p>Dans ${reglage("banque", "Connexion à la banque")}, un guide en cinq étapes relie Rubaro à ta banque (un quart d'heure, une seule
    fois). Ensuite, à 7 h, 13 h et 19 h, Rubaro lit le <b>solde</b> et les <b>dernières opérations</b>. En haut à
    droite, « Banque lue le… à… » donne la date et l'heure de la dernière lecture.</p>
    <p><b>La banque d'abord</b> : le solde de tes comptes (et des livrets reliés) est celui de la banque, partout dans Rubaro. Ses opérations
    débitées entrent tout de suite au Journal, avec l'étiquette « banque », et comptent dans les dépenses, les budgets et la projection. Un
    achat seulement annoncé attend d'être débité.</p>
    <p><b>Tes relevés complètent</b> : à l'import, la ligne du relevé prend la place de celle de la banque, avec son libellé et la carte qui a
    payé, donc <b>qui a acheté quoi</b>. Rien ne compte deux fois, et ce que tu avais classé ou partagé à la main reste. Les jours d'avant se
    recalent pour arriver au solde de la banque. Tant que les relevés des cartes manquent, le bilan d'un mois les attend.</p>
    <p>Pour changer : ${reglage("banque", "Connexion à la banque")} → « Ce que Rubaro en fait ». « <b>Les relevés d'abord</b> » montre la banque à
    côté, sans la compter ; le nombre de lectures par jour et leurs <b>heures</b> se règlent au même
    endroit. Si Rubaro est fermé à l'heure choisie, il lit dès que tu l'ouvres, mais jamais avant la première heure du jour.</p>
    <p>Dans <a href="#/comptes">Comptes</a>, « <b>Pas encore sur tes relevés</b> » liste ce que tes CSV n'ont pas encore apporté.</p>
    <p>En haut à gauche, la <b>pastille</b> à droite du logo de ta banque dit où en est la connexion : <b>verte</b>, tout va bien ; <b>orange</b>,
    à regarder (l'accès finit bientôt, la dernière lecture a échoué ou date) ; <b>rouge</b>, l'accès est fini. Passe la souris dessus pour
    la raison, clique pour ouvrir les Réglages.</p>
    <p>Le bouton aux <b>deux flèches</b>, juste à côté, lit la banque tout de suite. Son petit chiffre est le nombre de lectures qui restent :
    la loi en permet <b>quatre par 24 heures</b>. Rubaro en fait trois au plus tout seul et garde la quatrième pour toi (il ne s'en sert que si une autre se libère
    dans les quatre heures). Avec deux lectures par jour, il t'en reste deux. À zéro, le bouton dit
    l'heure de la prochaine.</p>
    <p>Un <b>virement noté</b> dans Comptes est « Retrouvé » dès que la banque l'a passé, et le solde du livret suit. « Vu à la banque » : elle
    l'annonce seulement, ou Rubaro hésite et te demande si c'est le bon.</p>
    <p><b>Plus rien à valider</b> : au Tableau de bord, le Rapprochement bancaire compare tout seul le solde de la banque et celui du
    journal. Un écart dit qu'une ligne manque ou compte deux fois ; « Caler sur la banque » corrige le point de départ. Une opération que
    la banque a déjà passée mais <b>datée de demain</b>, comme des frais, est déjà dans son solde : Rubaro la compte aussi.</p>
    <p>« Tes relevés disent pareil » : les relevés et ce qui les attend donnent exactement le solde de la banque. Sinon, Rubaro écrit ce
    qu'ils donnent : un relevé manque peut-être, ou le solde de départ n'est pas le bon.</p>
    <p>Rubaro passe par Enable Banking, un service agréé, en <b>lecture seule</b> : rien ne peut être payé ni déplacé. Ton code de banque se tape
    sur le site de la banque, jamais dans Rubaro. L'accord se redonne tous les trois à six mois : « À traiter » te prévient.</p>`],
  ["bank", "Le logo et le site de ta banque",
   `<p>Dans ${reglage("logo", "Logo et site de la banque")} : choisis une image (un PNG carré, 512 × 512 par exemple), donne-lui un nom, puis
    « Importer ». Elle s'affiche en haut du menu, à côté de « Rubaro ». Tu peux en importer plusieurs : « Afficher » choisit
    celle que tu vois, un second clic la retire. Chaque personne du foyer a son choix.</p>
    <p>Au même endroit, colle l'<b>adresse du site</b> de ta banque : le bouton « Ma banque » du Rapprochement bancaire (Tableau de
    bord) l'ouvre dans ton navigateur. Rubaro ne voit ni ton identifiant ni ton code.</p>`],
  ["chart", "La prévision",
   `<p>Les douze mois de l'année, poste par poste. Chaque mois a un mode : <b>Auto</b> (le réel pour les mois terminés,
    la simulation ensuite), <b>Réel</b> ou <b>Simulation</b>. En simulation, clique une case pour saisir un montant
    par-dessus le réglage du poste (Entrée pour garder, Échap pour annuler) ; la petite croix efface la saisie.</p>
    <p>Le réglage d'un poste vaut pour tous ses mois simulés ; les charges, elles, suivent leur échéancier. Changer le mode
    d'un mois efface ses saisies : Rubaro le demande avant.</p>
    <p>Le mois en cours finit au même solde que la <b>Projection du mois</b> du Tableau de bord : ce que le compte a déjà,
    plus ce qu'il reste à recevoir et à payer. Seule différence possible : un revenu réglé à la main dans la Prévision
    mais absent de <a href="#/revenus">Revenus</a>, ou une charge cochée pour l'une et pas pour l'autre.</p>
    <p><b>Changer d'année</b> : une nouvelle année reprend d'elle-même les réglages de la précédente (marqués « de 2026 »)
    et part du solde prévu fin décembre. Le bouton <b>Préparer 2027</b>, en haut de la page, les copie pour de bon, avec
    les montants du mois des salaires irréguliers : tu ajustes ensuite 2027 sans toucher à 2026. Vider un montant repris
    le met à zéro.</p>`],
  ["trend", "Et si… : essayer une hypothèse",
   `<p>Sous le tableau de <a href="#/prevision">la Prévision</a>, la rubrique <b>Et si…</b> essaie une idée sans toucher à
    la prévision : une charge qui s'arrête, une hausse de salaire, une grosse dépense, le versement d'un projet… Décris
    l'hypothèse, choisis Sortie ou Rentrée, le montant par mois, le premier mois et le dernier (ou « une seule fois »),
    puis « Ajouter ».</p>
    <p>Les tuiles disent alors ce que deviendraient le solde au 31 décembre, la marge la plus faible et le reste avant le
    découvert, à côté des chiffres de la prévision ; le graphique du solde cumulé gagne une courbe « Et si ». Seuls les
    mois pas encore terminés changent. Décoche une hypothèse pour l'écarter sans la perdre ; le crayon la modifie.</p>`],
  ["repeat", "Les charges",
   `<p>Les dépenses qui reviennent, avec leur coût sur l'année. Trie en cliquant un titre de colonne, filtre par texte ou par
    catégorie, clique une ligne pour la modifier ; « Ajouter » en crée une. Le jour de prélèvement place la charge dans la
    projection du mois.</p>
    <p>Une alerte <b>doublon</b> signale deux charges qui se ressemblent : « C'est voulu » l'écarte. <b>Récurrences
    détectées</b> cherche dans le journal les dépenses revenues au moins trois fois en un an, et celles qui reviennent
    <b>chaque année ou tous les six mois</b> à peu près au même montant (deux fois suffisent, sur trois ans), même si leur
    référence change à chaque prélèvement ; coche ce que tu veux reprendre, puis
    « Appliquer ». Les règlements de carte, hors budget, ne sont pas cochés : leurs achats sont déjà comptés un par un.</p>
    <p>Un abonnement arrêté qu'on reprendra peut-être : plutôt que de le supprimer, ouvre la charge et <b>Mettre en
    pause</b>. Elle passe, grisée, dans le bloc « En pause » sous le tableau et ne compte plus nulle part (totaux,
    projection, prévision, calendrier, À vérifier) ; ses réglages restent. Si le journal montre un nouveau
    prélèvement, la ligne le signale ; <b>Réactiver</b> la remet en service telle quelle.</p>
    <p>Une charge qui paie un crédit (prêt, crédit renouvelable, achat en plusieurs fois, carte) affiche son nombre
    d'<b>échéances restantes</b> et la date de la dernière. Coche <b>Retirer à la fin du crédit</b> dans la charge : la
    prévision et le calendrier s'arrêtent à la dernière échéance, et quand le crédit est soldé la charge passe d'elle-même
    dans « En pause » (« crédit terminé »). Rien n'est effacé : tu peux la supprimer, ou la réactiver.</p>
    <p>En tête de la page, le <b>taux de charges fixes</b> dit quelle part des revenus partent chaque mois dans les
    dépenses fixes : toutes les charges (hors pause), les crédits et les paiements en plusieurs fois, ramenés au mois
    (une charge annuelle compte pour un douzième), face aux revenus d'un mois ordinaire : le <b>mois médian</b> de
    l'année, pour que les gros mois des salaires irréguliers (primes, treizième mois) ne gonflent pas le calcul. La roue
    crantée de la tuile peut prendre la moyenne de l'année (total ÷ 12) à la place. Sous la jauge, <b>mois par mois</b>,
    des barres montrent le taux réel de chaque mois : une charge annuelle y compte en entier le mois où elle est
    prélevée, face aux revenus de ce mois-là ; le pointillé rappelle le taux lissé. Un crédit qu'aucune charge
    ne paie compte pour sa mensualité. Les versements vers l'épargne sont donnés à part. Sous 50 %, c'est confortable ;
    de 50 à 70 %, à surveiller ; au-delà, élevé. Ajoute la tuile au Tableau de bord par « Modifier la vue → Ajouter une
    tuile ».</p>`],
  ["archive", "La cagnotte des dépenses prévues",
   `<p>Dans <a href="#/charges">Charges</a> : note ce que tu prévois de payer un jour (révision de la voiture, vacances, travaux
    dans la maison, cadeaux…), avec un montant et un mois, une seule fois ou chaque année. Rubaro dit combien mettre de côté
    pour que l'argent soit là. Ce n'est pas un compte : tu gardes l'argent où tu veux.</p>
    <p>Tes charges, même annuelles, n'en font pas partie : elles partent de ton compte courant.</p>
    <p>La réponse est en tête : « Mets de côté tant par mois ». Deux façons : <b>un peu chaque mois</b>, ou une part de
    <b>chaque prime</b>. « <b>Régler</b> » dit où est l'argent (un livret, une part d'un livret ou un montant) et, si tu veux,
    ce que tu mets vraiment chaque mois : Rubaro dit si ça suffit.</p>
    <p>Une fois la dépense payée, clique sur la coche « <b>C'est payé</b> » : une dépense annuelle passe à l'année suivante,
    les autres quittent la liste.</p>
    <p>Pour un but d'épargne sans dépense précise, regarde plutôt les projets, dans <a href="#/epargne">Épargne</a>.</p>`],
  ["bank", "Que faire de cette prime ?",
   `<p>Dans <a href="#/epargne">Épargne</a> : tape une somme, Rubaro compare ce qu'elle rapporte si tu complètes la cagnotte
    des dépenses prévues, si tu rembourses un crédit en avance (lequel, combien d'intérêts et de mois en moins, indemnité
    maximale déduite) ou si tu la mets sur un livret. Il propose une répartition. C'est une simulation : aucun
    clic n'enregistre quoi que ce soit ni ne déplace d'argent.</p>
    <p>Pour un crédit immobilier, l'indemnité affichée est le maximum que la loi autorise : ton contrat peut prévoir moins.
    Vérifie-le avant de rembourser.</p>`],
  ["receipt", "Les fiches de paie",
   `<p>Dans <a href="#/fiches-de-paie">Fiches de paie</a> (thème Mon budget) : dépose tes PDF, ou l'archive .zip de ton coffre-fort
    de paie en une seule fois. Rubaro range chaque fiche à son mois et à la bonne personne (il cherche son prénom sur la fiche ; s'il
    n'en trouve aucun, il demande). Il garde les chiffres, jamais les fichiers, ni le nom de l'employeur.</p>
    <p>Tu y vois, par personne et par année : ce qui est versé, le brut, les primes, les cotisations, l'impôt prélevé et le net
    imposable. Un clic sur un mois ouvre le détail et dit <b>ce qui explique l'écart</b> avec la fiche d'avant. « Reçu au journal »
    retrouve le virement du même montant dans tes relevés.</p>
    <p><b>À vérifier</b> : l'addition des lignes ne retombe pas sur les totaux de la fiche. Avec le modèle d'un autre employeur,
    Rubaro peut ne lire que les totaux, sans le détail des lignes. Ces fiches n'alimentent ni les revenus ni la prévision.</p>`],
  ["income", "Les revenus",
   `<p>Les rentrées qui reviennent (salaires, allocations…), dans le même tableau que les charges. Elles alimentent la
    projection du mois et la prévision ; leur jour d'encaissement les place dans le mois.</p>
    <p><b>Salaire irrégulier</b> : un salaire qui change d'un mois à l'autre (primes, treizième mois). Ouvre le revenu et
    coche « Montant différent selon le mois » : une grille des douze mois apparaît. Rubaro y reprend tout de suite ce que le
    journal a réellement reçu pour les mois finis ; tape les mois à venir (vide : le montant habituel ; 0 : rien ce
    mois-là), puis « Enregistrer ». Pour retrouver les virements, Rubaro cherche le <b>libellé bancaire</b> (un mot du
    virement, le nom de l'employeur) ; sans lui, la catégorie du revenu, et si deux salaires partagent la catégorie, il
    devine le mot propre à chacun d'après les montants (vérifie-le). Le choix de l'année au-dessus de la grille prépare
    l'année suivante ; tant qu'elle n'a pas ses propres montants, elle reprend ceux de l'année d'avant (primes
    comprises).</p>
    <p><b>Dont prime</b> : sous chaque mois, écris la part qui est une prime, même à peu près. La cagnotte et « Que faire de
    cette prime ? » prennent alors ce montant. Sans rien, Rubaro l'estime : un mois qui dépasse de 20 % le mois médian, tous
    revenus réunis. 0 : pas de prime ce mois-là.</p>
    <p>Dans <a href="#/prevision">la Prévision</a>, le poste d'une catégorie qui contient un salaire irrégulier suit ces
    montants mois par mois (la colonne Réglage affiche « revenus ») ; une saisie par-dessus un mois reste possible.</p>`],
  ["chart", "L'analyse",
   `<p><a href="#/analyse">Analyse</a> : chaque catégorie mois par mois, avec son total, sa moyenne, sa part de l'année et
    sa petite courbe ; Dépenses, Revenus ou Tous en haut. La carte de chaleur montre d'un coup d'œil les mois lourds.</p>
    <p>Clique une catégorie pour son détail : ses sous-catégories mois par mois, les cinq plus lourdes empilées et les
    autres en gris. Le classement des sous-catégories ouvre l'explorateur sur la ligne choisie.</p>`],
  ["compare", "Comparer deux périodes",
   `<p><a href="#/comparer">Comparer</a> met un mois, une année ou des dates au choix face à la période d'avant, à la même un an
    plus tôt, à la moyenne des 3, 6 ou 12 mois d'avant, ou à d'autres dates. « Ce qui a changé » range les écarts
    <b>par catégorie</b> (un clic ouvre les sous-catégories) ou <b>par commerce</b>, avec ceux qui sont nouveaux et ceux où tu n'as
    plus rien dépensé. Touche un montant pour voir ses opérations.</p>
    <p>Un mois en cours se compare au même jour de l'autre mois, sinon il paraîtrait toujours meilleur ; décoche « S'arrêter au même
    jour » pour le voir face au mois entier.</p>`],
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
  ["gauge", "Les budgets du mois en direct",
   `<p>En tête de <a href="#/budget">Budget</a> : pour chaque catégorie, ce qui est dépensé, ce qu'il reste et les jours
    restants. « <b>Ça part vite</b> » prévient quand le rythme ne tiendra pas jusqu'à la fin du mois, « Dépassé » quand
    c'est fait. Tant qu'aucun relevé du mois n'est importé, la tuile le dit au lieu de faire croire que tout va bien.</p>
    <p>Ce sont les budgets de la <a href="#/prevision">Prévision</a> : le crayon en change un, ici et
    là-bas. Une catégorie sans budget propose sa moyenne des six derniers mois. Les flèches montrent les autres mois.</p>`],
  ["users", "Qui achète quoi",
   `<p>Aussi dans <a href="#/budget">Budget</a> : les dépenses de chacun, par catégorie, pour un mois ou une année. Dis
    d'abord <b>à qui est chaque carte</b> (en bas de la tuile). Un compte ou une carte laissé « Commun » compte pour vous
    deux : c'est le cas du compte joint, de ses prélèvements et des chèques. Un clic sur une catégorie ouvre ses
    opérations.</p>`],
  ["bars", "Les graphiques",
   `<p><a href="#/graphiques">Graphiques</a> : l'année en sept graphiques. Le rythme des revenus et des dépenses et le
    solde du compte en fin de mois puis jour par jour (un point par journée jusqu'à la dernière date du journal, avec le
    point bas de l'année), la cascade des revenus au solde, les 12 postes les plus lourds, le socle par
    catégorie, la part fixe et variable des dépenses, et la part des dépenses identifiées (classées dans une catégorie
    qui a une nature).</p>`],
  ["chart", "Le mois, jour après jour",
   `<p>Deux tuiles de <a href="#/graphiques">Graphiques</a>, que tu peux aussi mettre sur ton Tableau de bord. <b>Les dépenses, jour
    après jour</b> : ce qui est dépensé depuis le 1er, face au mois d'avant et à la moyenne, avec une estimation de la fin du mois ;
    son crayon permet de ne garder que les dépenses courantes.</p>
    <p><b>La frise du mois</b> : chaque rond est un jour de mouvements du compte, plein s'il est passé, vide s'il est encore
    attendu ; en dessous, le solde en fin de journée. Touche un rond pour voir ses opérations.</p>`],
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
  ["coches", "Ce qui est à vérifier",
   `<p><a href="#/surveillance">À vérifier</a> (avant : Surveillance) fait quatre contrôles à chaque ouverture : les charges attendues pas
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
    se compare au solde estimé. Le contrôle d'attribution dit ce qui reste à reclasser.</p>
    <p>Pour rester <b>synchro avec ta banque</b> : clique le solde estimé d'un livret et recopie celui qu'elle affiche, avec sa
    date ; Rubaro repart de lui. « <b>Importer les relevés de la banque</b> » prend les CSV des livrets, plusieurs à la fois : tu dis
    une fois à quel livret va chaque numéro, et sur leur période les mouvements de la banque remplacent ceux du journal. Un virement va dans un livret quand on le classe dans la sous-catégorie de ce livret.</p>
    <p>À la création, un livret reçoit son <b>titulaire</b> (une personne du foyer, ou un prénom tapé, celui d'un enfant
    par exemple), son <b>type</b> (Livret A, LEP, livret enfant…) et, s'il le faut, son <b>taux propre</b> ; sans taux
    propre, il suit le taux du Livret A. « Par titulaire » additionne les livrets de chacun.</p>
    <p>On peut aussi lui donner un <b>nom usuel</b> et un <b>plafond</b> : le type propose le plafond réglementaire
    (Livret A, LDDS, LEP, Livret Jeune, CEL, PEL), à corriger pour un livret de banque ; la page dit ce qu'il reste
    avant le plafond, ou de combien il est dépassé. Chaque livret a sa propre sous-catégorie, c'est elle qui lui
    attribue les virements : pour un deuxième Livret A, choisis « Nouvelle sous-catégorie » dans le formulaire.</p>
    <p>Tes livrets se retrouvent dans ${reglage("comptes", "Comptes")} : ce sont les mêmes, tu peux les ajouter, les modifier ou les
    supprimer d'un côté comme de l'autre.</p>
    <p>Chaque livret a son <b>tableau de bord</b> : clique son nom dans Épargne, ou son entrée sous « Épargne » dans le
    menu. Il montre l'année du livret, la projection des dix années suivantes au rythme des douze derniers mois (ou
    à un versement par mois que tu simules), l'année où le plafond serait atteint et les derniers mouvements.</p>
    <p>Une <b>charge peut alimenter un livret</b> (l'argent de poche viré chaque mois sur le livret d'un enfant) :
    dans Charges, choisis le livret dans « Livret alimenté ». Ses prélèvements, reconnus au journal par son libellé
    bancaire, comptent alors comme des versements du livret, quelle que soit leur catégorie ; le tableau de bord du
    livret montre les versements prévus et la date du prochain. Le contrôle d'attribution, lui, ne regarde que les
    catégories d'épargne.</p>`],
  ["drop", "Eau et électricité",
   `<p><a href="#/eau">Eau</a> et <a href="#/electricite">Électricité</a> : une ligne par facture. « Saisir une facture »
    demande la date, la fin de période, l'index relevé et le montant de chaque bloc (abonnement, consommation…). Chaque
    facture part de l'<b>index</b> où la précédente s'est arrêtée : le volume est la différence des deux (coche « Nouveau
    compteur » quand l'index repart d'une autre valeur). Le total calculé se compare au total imprimé : l'écart doit valoir
    0.</p>
    <p>Après les factures reçues, Rubaro <b>projette</b> les suivantes : la même période de l'année précédente, revalorisée
    par les dérives du prix et du volume, réglées sur place dans « Hypothèses ». Une facture <b>exceptionnelle</b> (une
    fuite) ne sert pas de référence. Rattachée à une sous-catégorie du journal, la page dit aussi ce qui a été
    <b>prélevé</b> chaque année.</p>`],
  ["receipt", "La taxe foncière et la fiscalité locale",
   `<p><a href="#/fiscalite">Impôts</a>, onglet Taxe foncière : « Saisir un avis » avec la base, le taux de chaque
    collectivité (vide : taxe non appliquée cette année-là) et le montant de l'avis. Le total calculé ajoute les frais de
    gestion (${reglage("hypotheses", "Hypothèses")}) et doit égaler l'avis. Une année sans avis est projetée : base
    revalorisée, taux reconduits.</p>
    <p>L'onglet <a href="#/fiscalite?onglet=locale">Fiscalité locale</a> additionne la taxe foncière et le service déchets :
    « Saisir une année de déchets » (tarif, abonnement, régularisation, nombre de levées de bac). La simulation chiffre
    une sortie de bac en moins : change l'objectif de <b>levées</b> sur place, l'économie se recalcule.</p>`],
  ["list", "L'impôt sur le revenu",
   `<p><a href="#/fiscalite?onglet=impot">Impôts, onglet Impôt sur le revenu</a> : « Saisir un avis » par année de
    revenus, avec les lignes de l'avis <b>signées comme sur l'avis</b> (une décote, une réduction, un crédit sont
    négatifs ; un solde positif reste à payer, négatif est remboursé).</p>
    <p>Trois contrôles refont chaque avis à partir de ses lignes : le revenu fiscal de référence, le barème jusqu'à
    l'impôt net, le prélèvement à la source jusqu'au solde. Ils tolèrent <b>un euro</b> d'écart (les arrondis de
    l'administration). Le bandeau en tête dit si tout est OK ; sinon, un montant est mal saisi ou de signe inversé.</p>`],
  ["upload", "Lire une facture ou un avis en PDF",
   `<p>« <b>Lire un PDF</b> », en haut des pages <a href="#/eau">Eau</a>, <a href="#/electricite">Électricité</a> et
    <a href="#/fiscalite">Impôts</a> (ou en déposant le PDF dans <a href="#/importer">Importer</a>), lit une facture
    d'eau ou d'électricité, un échéancier d'électricité, un avis de taxe foncière, un avis d'impôt sur le revenu ou l'échéancier du service déchets.</p>
    <p>L'aperçu dit ce qui a été reconnu (« Facture d'eau du … ») ou pourquoi Rubaro ne peut rien en faire : document
    inconnu, PDF sans texte (une image scannée), PDF protégé par un mot de passe, avoir sans relevé de compteur.
    « <b>Vérifier et enregistrer</b> » ouvre le formulaire habituel de la page, pré-rempli : chaque champ lu est marqué
    « lu dans le PDF », ceux qui manquent « à saisir », et les contrôles (un total qui ne tombe pas juste) s'affichent en
    tête. Rien n'est enregistré avant « Enregistrer » ; un document déjà saisi s'ouvre en modification.</p>
    <p>Une facture d'eau qui annonce ses prélèvements (le solde, puis les mensualités) propose aussi de <b>mettre à jour tes
    charges fixes</b> : la charge choisie garde son ancien montant jusqu'à la première échéance, puis suit les dates et les
    montants de la facture, jusqu'à la fin de l'année du dernier prélèvement.</p>
    <p>Une facture d'électricité n'annonce pas ses mensualités : le bouton « <b>Échéancier</b> », en haut des pages Eau et
    Électricité, les saisit en quelques champs (mensualité, jour, premier mois, nombre) et met la charge à jour de la même
    façon. Si tu as reçu l'échéancier en PDF, « Lire un PDF » le remplit tout seul.</p>
    <p>Le PDF est lu en mémoire et n'est <b>jamais</b> gardé, ni sur le PC ni dans la sauvegarde. Un nouveau fournisseur
    ou une nouvelle mise en page n'est pas reconnu : envoie un exemple (montants masqués si tu veux) pour qu'un lecteur
    soit ajouté ; d'ici là, saisis-le à la main.</p>`],
  ["gauge", "Le reste à vivre du mois",
   `<p>En tête du <a href="#/tableau-de-bord">Tableau de bord</a>, « Reste à vivre ce mois-ci » dit combien vous pouvez
    encore dépenser librement d'ici la fin du mois, et par jour. C'est le solde projeté du compte au dernier jour du
    mois (une fois passés les charges, les revenus et les débits des cartes attendus), moins le <b>solde à garder</b>
    sur le compte : « Modifier » dans le bandeau le règle (ou ${reglage("hypotheses", "Hypothèses")}) ; sans réglage, il
    vaut 0.</p>
    <p>Il est <b>daté du dernier relevé importé</b>, pas d'aujourd'hui : un achat pas encore importé n'y est pas. Un mois
    entièrement relevé dit simplement où il finit ; un reste négatif dit de combien le mois finirait sous ce que tu veux
    garder. La tuile « Reste à vivre moyen / mois », elle, est une moyenne de l'année.</p>`],
  ["calendar", "Le calendrier des prélèvements",
   `<p>Dans <a href="#/charges">Charges</a>, « Le calendrier du mois » place chaque échéance sur son jour : charges
    cochées « Projection » qui ont un jour, échéances des paiements échelonnés, revenus attendus et débits différés des
    cartes. Les flèches changent de mois. Le fond d'une case fonce avec ce qui sort ce jour-là ; les jours déjà relevés
    sont atténués et, pour le mois en cours, le <b>point bas</b> de la projection est marqué. Touche un jour pour voir
    toutes ses échéances. Une charge sans jour est listée sous le calendrier : donne-lui un jour pour la placer.</p>`],
  ["balance", "Le patrimoine",
   `<p>La page <a href="#/patrimoine">Patrimoine</a> montre celui du foyer à chaque fin de mois depuis le début du journal : les
    comptes courants, les livrets, les <b>biens</b> (la maison estimée, une voiture…) et les <b>dettes</b>. Net = comptes + livrets
    + biens − dettes ; les cartes à débit différé n'y comptent pas. « Ajouter un bien ou une dette », puis « Nouvelle valeur » quand
    elle change : entre deux valeurs, Rubaro trace une ligne droite.</p>
    <p><b>Tes crédits y entrent tout seuls</b>, avec leur restant dû mois après mois. Si tu avais saisi une dette à la main, Rubaro
    demande d'abord si c'est un de tes crédits : si oui, la page Crédits la suit et elle n'est pas comptée deux fois ; si non, elle
    s'ajoute. Tant que tu n'as pas répondu, les crédits ne comptent pas encore.</p>
    <p>Un prêt sans ce qu'il a payé fausse le total : ajoute la maison ou la voiture dans les biens.</p>`],
  ["trend", "Où va le patrimoine",
   `<p>Plus bas dans <a href="#/patrimoine">Patrimoine</a>, les années qui viennent (de 1 à 20) en trois scénarios. <b>Comme
    maintenant</b> part de ce que vous mettez vraiment de côté par mois, lu dans le journal des douze derniers mois ; tu peux écrire
    un autre montant. <b>Prudent</b> et <b>En mettant plus</b> en retirent ou en ajoutent un peu chaque mois : l'écart se
    règle.</p>
    <p>Les crédits baissent selon leur échéancier et les livrets gagnent leurs intérêts. « Garder aussi les mensualités des crédits
    finis » montre ce que ça change de les mettre de côté une fois libres. C'est une simulation, sans la hausse des prix ni les
    imprévus.</p>`],
  ["piggy", "Les projets d'épargne",
   `<p>En tête d'<a href="#/epargne">Épargne</a>, « Ajouter un projet » : un nom (voiture, vacances, travaux…), le montant à
    réunir et, si tu veux, une échéance. Rubaro montre où tu en es et combien mettre de côté chaque mois pour tenir
    l'échéance.</p>
    <p>Rattache le projet à un <b>livret</b> : il prend sa part du solde du livret, et Rubaro estime le mois où il sera
    atteint au rythme du livret, « dans les temps » ou « en retard ». Plusieurs projets sur un même livret se servent dans
    leur ordre ; la flèche fait passer un projet avant le précédent. Sans livret, tape ce qui est déjà de côté. La carte se
    copie sur le Tableau de bord comme les autres.</p>`],
  ["bank", "Les crédits",
   `<p>La <a href="#/credits">vue d'ensemble</a> des crédits résume tout : ce qui reste dû, les mensualités, les intérêts
    encore à payer, le mois où tout sera remboursé, la répartition par type (anneaux du restant dû et des mensualités)
    et la frise de chaque crédit jusqu'à sa dernière échéance. Trois pages détaillent les rubriques :
    <a href="#/credits-immobilier">Immobilier</a>, <a href="#/credits-banque">Conso banque</a> (les crédits à la
    consommation de ta banque) et <a href="#/credits-organismes">Organismes et cartes</a> (organismes spécialisés,
    cartes de magasin…). Rubaro range chaque crédit d'après son prêteur (la banque est celle du prêt immobilier) ; « Rubrique » dans sa fiche le déplace.</p>
    <p>Pour chaque crédit, donne le restant dû d'après la banque et sa date, la mensualité et le taux : Rubaro déroule
    l'échéancier et trace ce qu'il reste à rembourser. Le <b>libellé bancaire</b> (un mot du prélèvement) retrouve les
    échéances dans le journal ; deux crédits du même organisme peuvent avoir le même : chaque prélèvement va au crédit
    dont l'échéance est la plus proche de son montant. Dans <a href="#/charges">Charges</a>, la charge qui paie un
    crédit a un lien « crédit : … » vers sa fiche, et la fiche renvoie à la charge.</p>
    <p>Sous la courbe du restant dû, <b>Mensualités par mois</b> empile ce que coûtent les crédits chaque mois : la pile
    descend d'une marche à chaque crédit qui se termine.</p>
    <p><b>Remboursement anticipé</b>, sur chaque crédit, note une somme remboursée en plus : sa date, son montant et son
    effet (réduire la durée, ou réduire la mensualité jusqu'à la même date de fin). Le restant dû, la fin et les intérêts
    en tiennent compte. Coche <b>Surveiller l'opération</b> : à chaque import, Rubaro cherche la sortie d'argent du même
    montant (jusqu'à 7 % de plus pour les indemnités), de 10 jours avant à 2 mois après la date, et l'annonce dans le
    compte rendu de l'import ; passé deux mois, la fiche signale « pas retrouvé ». Un remboursement daté d'avant le
    « restant dû au » est déjà dans le chiffre de la banque : il ne change rien au calcul.</p>
    <p>Une <b>réserve</b> (crédit renouvelable, carte de crédit) a deux barres : la part du plafond utilisée, et en vert ce
    qui est déjà remboursé (depuis la dernière utilisation, le capital emprunté donné dans la fiche, ou à défaut le restant
    dû de la banque). <b>J'utilise ma réserve</b> note une utilisation : date, montant, et la mensualité choisie ou une
    durée (Rubaro calcule l'autre). Une réserve avec sa propre mensualité ajoute le montant à ce qui reste dû et prend la
    nouvelle mensualité (la dernière utilisation s'annule) ; une réserve remboursée par ses achats en plusieurs fois en
    reçoit un nouveau. La charge qui paie la réserve prend la nouvelle mensualité. Remboursée, une réserve reste ouverte :
    seule sa charge part, si « Retirer à la fin du crédit » est cochée, et elle revient à la prochaine utilisation.
    <b>Ajouter une réserve</b>, en haut des pages de crédits, ouvre la fiche prête pour un crédit renouvelable.</p>
    <p><b>Simuler</b>, sur chaque crédit, répond à « et si je remboursais X € en avance ? » : la nouvelle date de fin et
    les intérêts économisés en gardant la mensualité, ou la nouvelle mensualité en gardant la fin. Rien n'est
    enregistré ; « Noter ce remboursement anticipé » ouvre la fiche remplie. L'<b>anneau</b> de chaque prêt montre ce qui
    est remboursé, les intérêts déjà payés (estimés), le restant dû et les intérêts à venir. Une réserve dont le
    disponible passe sous 20 % du plafond est signalée, et son <b>historique des utilisations</b> s'aligne sur une frise.</p>
    <p>La vue d'ensemble donne le <b>taux d'endettement</b> : les mensualités divisées par les revenus récurrents du mois (à
    défaut, la moyenne des revenus du journal sur douze mois), avec le repère de 35 % des banques. La carte <b>Fins de
    crédit et argent libéré</b> liste, mois par mois, les crédits qui se terminent et ce qu'ils libèrent (« août 2029 :
    +210 € par mois »), avec un lien vers la Prévision de l'année ; ajoute-la au Tableau de bord par « Modifier la
    vue → Ajouter une tuile ».</p>
    <p>Pour en saisir plusieurs d'un coup : <b>Importer un fichier</b> (.json, réimporter met à jour sans doublon), ou
    demande à <b>Claude Desktop</b>, relié à Rubaro, de les enregistrer d'après les captures de ton espace client
    (« enregistre ces crédits dans Rubaro »).</p>`],
  ["split", "Les paiements en plusieurs fois",
   `<p>Dans le thème Crédits du menu, <a href="#/echelonnes">En plusieurs fois</a> : un achat payé en plusieurs fois,
    un petit crédit à durée fixe. Indique le marchand, le montant total, le nombre d'échéances (2 à 24) et la date de
    la première. L'aperçu donne le montant par échéance et la date de la dernière ; « Ajouter » reste grisé tant qu'un
    contrôle échoue.</p>
    <p>Chaque paiement compte dans l'échéancier et dans les charges jusqu'à sa dernière échéance, puis passe dans
    « Terminés » tout seul. Quand le total ne se divise pas juste, la première échéance prend les centimes : 100 € en
    3 fois font 33,34 € puis deux fois 33,33 €.</p>`],
  ["calendar", "Le bilan du mois et l'analyse de Claude",
   `<p>La page <a href="#/bilan">Bilan</a> fait le point sur un mois (par défaut le dernier mois complet) : revenus,
    dépenses, solde et taux d'épargne face à « d'habitude » (la moyenne des douze mois d'avant), ce qui a bougé,
    besoins / envies / épargne, les plus grosses dépenses et le patrimoine.</p>
    <p>En tête, <b>l'analyse écrite par Claude</b>, pour vous deux. Pour la demander, dans Claude Desktop : bouton
    <b>+</b> → <b>Rubaro</b> → <b>Bilan du mois</b> (ou « Fais le bilan de novembre avec Rubaro et enregistre-le »).
    Claude lit le bilan, écrit son analyse et la range dans Rubaro (avec les crédits, c'est <b>tout ce qu'il peut
    écrire</b>).
    « Supprimer l'analyse » l'efface ; il peut en écrire une nouvelle.</p>
    <p>Sans Claude Desktop, avec une clé d'API (rubrique suivante) : ${reglage("claude", "Claude")} →
    <b>Faire l'analyse maintenant</b>, ou laisse Rubaro la faire tout seul : « Jamais d'elle-même », « Dès qu'un mois
    complet est importé », ou « Chaque mois, à partir du jour choisi » (pour le dernier mois complet sans analyse ; après
    un échec, Rubaro réessaie quelques heures plus tard).</p>`],
  ["print", "Le bilan de l'année, à imprimer",
   `<p>Dans <a href="#/bilan">Bilan</a>, le bouton « Bilan de l'année » ouvre l'année entière : revenus, dépenses, épargne,
    les mois, les catégories, les plus gros achats, les prélèvements qui ont bougé, le patrimoine et les crédits. Une année
    en cours se compare aux <b>mêmes mois</b> de l'année d'avant ; si le journal ne les a pas tous, rien n'est comparé.</p>
    <p>« <b>Imprimer</b> » sort deux pages A4, en clair même si Rubaro est en sombre ; choisis « Enregistrer au format
    PDF » comme imprimante pour en garder un fichier.</p>`],
  ["chat", "Poser tes questions à Claude",
   `<p>La tuile <b>Demander à Claude</b>, en tête du Tableau de bord, est une messagerie : pose ta question (« combien
    avons-nous épargné cette année ? », « le dernier import est-il complet ? »), Claude va chercher les chiffres dans
    Rubaro et te répond. Chaque personne a sa conversation ; <b>Nouvelle conversation</b> l'efface. Il faut une <b>clé
    d'API</b> Claude (console.anthropic.com → API Keys ; l'usage est facturé par Anthropic, à part d'un abonnement),
    à coller depuis le PC dans ${reglage("claude", "Claude")} → « Claude dans Rubaro ». Elle est rangée sur ce PC,
    <b>hors de la base</b> : elle ne part pas dans les sauvegardes. Au même endroit, choisis le <b>modèle</b> (affiché en
    tête de la tuile) : Opus 5.5 par défaut, Sonnet 5.5 plus rapide, Haiku 5.5 le moins cher, Fable 5.2 le plus
    puissant.</p>
    <p><b>Sans clé d'API, avec ton abonnement Claude</b> (Pro ou gratuit) : passe par Claude Desktop, ci-dessous. Le
    petit bouton Claude avec un <b>?</b>, à côté du titre Rubaro en haut à gauche, l'ouvre d'un clic (sur le PC où il est
    installé) ; la case « Afficher le raccourci Claude Desktop » de ${reglage("claude", "Claude")} le masque.</p>
    <p>Relié à <b>Claude Desktop</b>, installé sur ce PC, Rubaro répond aux questions que tu poses à Claude : « combien
    avons-nous dépensé en courses ce trimestre ? », « quels postes ont le plus augmenté ? ». Pour le relier :
    ${reglage("claude", "Claude")} → « Relier à Claude Desktop » (Claude Desktop doit être fermé pendant l'opération :
    Rubaro propose de le fermer), puis rouvre Claude Desktop.</p>
    <p>Claude ne peut <b>rien modifier</b> dans Rubaro, <b>sauf écrire l'analyse du bilan du mois</b> (page Bilan) et
    <b>enregistrer des crédits</b> (page Crédits) quand tu le lui demandes. Mais <b>ce qu'il lit pour répondre part dans la conversation</b>
    avec Claude : il ne lit que ce que la question demande. Pour arrêter, « Retirer » dans la même rubrique ; désinstaller
    Rubaro le retire aussi.</p>`],
  ["archive", "Sauvegarder et restaurer",
   `<p>Rubaro copie sa base une fois par jour d'utilisation, et avant chaque import, reprise, restauration et mise à jour.
    Dans ${reglage("sauvegardes", "Sauvegardes")}, choisis un dossier lui-même à l'abri (OneDrive, disque externe…) et combien
    de copies garder. « Restaurer… » sur une ligne remet Rubaro dans l'état de cette copie (une sauvegarde de l'état actuel est
    faite juste avant : on peut revenir en arrière).</p>`],
  ["repeat", "Réinstaller ou changer de PC",
   `<p>Installe Rubaro, crée ta personne, puis ${reglage("sauvegardes", "Sauvegardes")} → « Restaurer depuis un fichier… » et
    choisis la dernière sauvegarde (un fichier <code>.db</code> de ton dossier de sauvegardes). Tout revient : journal,
    réglages, personnes. Désinstaller Rubaro ne supprime jamais tes données.</p>`],
  ["download", "Mettre à jour Rubaro",
   `<p>${reglage("mises-a-jour", "Mises à jour")} : « Vérifier maintenant », puis « Installer » sur le PC. Rubaro vérifie
    l'empreinte du fichier téléchargé, fait une sauvegarde, s'installe et se relance tout seul. Le canal bêta donne les
    nouveautés plus tôt.</p>
    <p>Pas besoin d'y penser : quand une version plus récente sort sur ton canal, « Une nouvelle version est
    disponible ! » s'affiche en haut à droite (Rubaro regarde sur GitHub toutes les 3 heures). Clique dessus : la
    fenêtre montre la version et ses nouveautés, et « Installer maintenant » lance la mise à jour sur le PC, après ta
    confirmation. Rien ne s'installe sans ton accord.</p>`],
];

const QUESTIONS = [
  ["Pourquoi « Pécule » à certains endroits ?",
   "C'est l'ancien nom de Rubaro, jusqu'à la version 0.43.1. Il reste là où le changer couperait le lien avec tes données : le dossier des données, celui des sauvegardes (Documents, Pécule, Sauvegardes), le fichier d'installation et le connecteur dans Claude Desktop. Tu n'as rien à refaire."],
  ["Quand quitter le classeur ?",
   "Quand Réglages → Reprise du classeur → « Comparer avec le classeur » est tout vert. La comparaison couvre les cinq lots : le journal, la prévision et les analyses, les cartes et l'épargne, l'eau, l'électricité, la taxe foncière, la fiscalité locale et l'impôt. Reprends une dernière fois le classeur, compare, puis ne saisis plus que dans Rubaro."],
  ["Où sont mes données ?",
   "Sur ce PC seulement, dans le dossier de Rubaro de ta session Windows (%LOCALAPPDATA%\\Pecule), et dans tes sauvegardes. Rien ne part sur internet : les téléphones passent par Tailscale, le réseau privé du foyer. Seule la recherche de mise à jour interroge GitHub, avec le numéro de version. Si tu as relié Claude Desktop ou ajouté une clé d'API, ce que Claude lit pour te répondre part dans votre conversation."],
  ["Mon patrimoine a baissé d'un coup",
   "Depuis la version 0.35.0, le restant dû de tes crédits y entre tout seul, pour tous les mois passés aussi. Si un crédit a payé une maison ou une voiture, ajoute-la dans les biens (page Patrimoine, « Ajouter un bien ou une dette ») : le total redevient juste."],
  ["Je cherche une page, une charge ou une opération",
   "Appuie sur Ctrl + K (ou ⌘ + K sur un Mac), tape quelques lettres, puis Entrée. La recherche trouve les pages, les charges et les revenus par leur libellé, et les opérations du journal."],
  ["Rubaro ne répond plus sur mon téléphone",
   "Vérifie que le PC est allumé (pas en veille), que Rubaro est lancé (son icône près de l'horloge) et que Tailscale est connecté sur les deux appareils. Réglages → Sur ton téléphone dit ce qui manque."],
];

const texteDe = (html) => html.replace(/<[^>]*>/g, " ");

/** Les sujets de l'aide qui parlent de `q` (texte sans accents) ; ceux qui le disent dans leur titre d'abord. */
export function chercher(q) {
  const mots = plier(q).split(/\s+/).filter(Boolean);
  return [...GUIDE.map(([, titre, texte]) => ({ titre: texteDe(titre), texte })), ...QUESTIONS.map(([titre, texte]) => ({ titre, texte }))]
    .map((s) => { const t = plier(s.titre); const tout = `${t} ${plier(texteDe(s.texte))}`;
      return { titre: s.titre, rang: mots.every((m) => t.includes(m)) ? 0 : mots.every((m) => tout.includes(m)) ? 1 : 2 }; })
    .filter((s) => s.rang < 2).sort((a, b) => a.rang - b.rang);
}

/** Le champ de recherche : ne laisse que les sujets trouvés, et ouvre le premier. */
function brancherRecherche(conteneur, sujet) {
  const champ = conteneur.querySelector("#aide-chercher");
  const fiches = [...conteneur.querySelectorAll("details.card")];
  const filtrer = () => {
    const q = champ.value.trim();
    const trouves = new Set(q.length < 2 ? [] : chercher(q).map((s) => s.titre));
    fiches.forEach((f) => { f.hidden = q.length >= 2 && !trouves.has(f.querySelector("summary b").textContent); });
    const visibles = fiches.filter((f) => !f.hidden);
    if (q.length >= 2) fiches.forEach((f) => { f.open = f === visibles[0]; });
    conteneur.querySelector("#aide-compte").textContent = q.length < 2 ? "" : visibles.length
      ? `${visibles.length} sujet${visibles.length > 1 ? "s" : ""}` : "Aucun sujet n'en parle : essaie un autre mot.";
  };
  champ.addEventListener("input", filtrer);
  const voulue = sujet && fiches.find((f) => f.querySelector("summary b").textContent === sujet);
  if (voulue) { fiches.forEach((f) => { f.open = f === voulue; }); setTimeout(() => voulue.scrollIntoView({ block: "start" })); }
}

export async function afficher(conteneur, parametres) {
  conteneur.innerHTML = `<div class="head"><div><h1>Aide</h1>
      <div class="head-sub">Rubaro tient les finances du foyer, sur ce PC. Voici les gestes, pas à pas, puis les questions
      qui reviennent. Claude peut tout lire sans rien modifier, sauf écrire l'analyse du bilan du mois et enregistrer les
      crédits qu'on lui donne.</div></div></div>
    <div class="aide">
      <label class="aide-recherche"><span class="sr-only">Chercher dans l'aide</span>${icone("search")}<input type="search" id="aide-chercher"
        placeholder="Chercher dans l'aide : livret, virement, règle…" autocomplete="off"><small id="aide-compte" aria-live="polite"></small></label>
      <div class="cards aide-guide">${GUIDE.map(([ic, titre, texte], i) => `<details class="card"${i === 0 ? " open" : ""}>
        <summary>${icone(ic)}<b>${titre}</b></summary><div class="aide-texte">${texte}</div></details>`).join("")}</div>
      <h2 class="aide-titre">Questions</h2>
      <div class="cards">${QUESTIONS.map(([q, r]) => `<details class="card"><summary>${icone("help")}<b>${q}</b></summary>
        <div class="aide-texte"><p>${echapper(r)}</p></div></details>`).join("")}</div>
    </div>`;
  brancherRecherche(conteneur, parametres?.query?.get("sujet"));
}
