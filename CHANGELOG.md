# Historique des versions

## 0.45.0 — La banque à tes heures

- **Réglages → Connexion à la banque** : choisis les heures des lectures automatiques, en plus de leur nombre (1, 2 ou 3 par jour).
  D'origine : 7 h, 13 h et 19 h. Rubaro ne lit plus la nuit ; s'il était fermé à l'heure choisie, il lit dès que tu l'ouvres.
- **Rapprochement bancaire** : une opération déjà passée par la banque mais datée de demain est bien dans son solde. La 0.43.0 disait
  le contraire, d'où un faux écart. Si tu avais calé ce jour-là, clique une dernière fois sur « Caler sur la banque ».

## 0.44.0 — Pécule devient Rubaro

- **Nouveau nom** : l'application s'appelle maintenant Rubaro, dans toutes ses pages, sa fenêtre, ses messages et ses raccourcis Windows.
- **Nouveau logo** : la pièce d'or porte un R.
- **Rien à refaire** : tes données, tes sauvegardes, ta banque, tes téléphones et Claude restent reliés. Le dossier des données et le
  fichier d'installation gardent l'ancien nom, pour que les mises à jour continuent.

## 0.43.1 — Le pointage s'efface

- **Journal** : quand ta banque est reliée, le pointage n'est plus affiché (coches, filtre, « Tout pointer », sélection), puisque Pécule vérifie
  le solde tout seul. Rien n'est effacé : il revient avec « Les relevés d'abord » ou sans banque.

## 0.43.0 — Plus rien à valider

- **Rapprochement bancaire** : quand ta banque est reliée, la tuile compare toute seule son solde et celui du journal. Plus de solde à
  saisir ni à valider. En cas d'écart, « Caler sur la banque » corrige le point de départ.
- **Comptes** : une opération déjà transmise par la banque mais datée de demain n'est plus retirée du solde. Elle est montrée à part.
- **Projection du mois** : cette opération de demain y compte désormais. Avant, elle en était absente.
- **Projection du mois** : « À venir » se replie avec un chevron. Replié d'origine, il retient ton choix.
- **Excédent ou déficit** : la légende se lit aussi en mode sombre, comme les flèches des légendes trop longues.

## 0.42.0 — Des alertes à ta mesure

- **Réglages → Alertes** : choisis jusqu'à quand un découvert prévu te prévient, et ce que « À traiter », la cloche et les bandeaux
  signalent. Chaque personne a ses choix.
- **Découvert prévu** : d'origine, seuls le mois en cours et le suivant comptent. Avant, le Tableau de bord regardait douze mois.
- **Tableau de bord** : un bouton « Bulletins de paie » dans la barre d'imports (PDF ou archive .zip).
- Ton nom n'est plus affiché deux fois : il reste en bas du menu.

## 0.41.0 — Choisir ligne par ligne

- **Récurrences détectées** : un choix par ligne, « Appliquer », « Pas maintenant » ou « Ne plus proposer ». Ce que tu refuses reste
  listé en bas, pour changer d'avis.
- **Journal : « Tout pointer »** pointe les opérations que tes filtres montrent, toutes pages comprises. Les autres ne bougent pas.
- **Fiches de paie** : une deuxième présentation est lue, celle à colonnes « À déduire » et « À payer ». Un versement à part dans le mois
  (un intéressement) s'ajoute à la fiche du mois.

## 0.40.0 — La banque d'abord

- **Tes soldes sont ceux de la banque**, partout : Comptes, Tableau de bord, projection, patrimoine, livrets reliés. Plus besoin
  d'attendre un relevé.
- **Ses opérations comptent tout de suite** dans le Journal (étiquette « banque »), les dépenses, les budgets et les virements notés. Un achat
  seulement annoncé attend d'être débité.
- **Tes relevés complètent** : à l'import, leur ligne prend la place de celle de la banque et dit quelle carte a payé, donc qui a acheté quoi.
  Rien ne compte deux fois, et ton classement fait à la main reste.
- **La date et l'heure de la dernière lecture**, en haut à droite, à côté de celle des relevés.
- **Deux réglages** dans Connexion à la banque : « La banque d'abord » ou « Les relevés d'abord » (comme avant), et le rythme de
  lecture (trois fois par jour, une fois, ou seulement à la main).
- **Pécule apprend les libellés** : quand la banque et le relevé n'écrivent pas une opération pareil, il retient la correspondance, pour
  reconnaître tes charges dès la lecture suivante.
- **Le rappel d'import** ne réclame plus les relevés d'un compte lu à la banque, seulement ceux des cartes.

## 0.39.0 — Ta banque d'un coup d'œil

- **Un témoin à droite du logo de ta banque** : vert, tout va bien ; orange, à regarder ; rouge, l'accès est fini. La souris dit pourquoi,
  un clic ouvre les Réglages.
- **Un bouton pour lire la banque**, juste à côté, depuis n'importe quelle page, avec le nombre de lectures qui restent. La loi en permet
  quatre par 24 heures : Pécule en fait trois au plus tout seul et t'en garde toujours une.
- **Tes virements notés passent à « Vu à la banque »** dès qu'elle les annonce, sans attendre le relevé. Ils quittent alors « À vérifier »
  et les virements attendus. Le relevé importé les classe ensuite, sans rien compter deux fois.
- **Sur la page d'un livret** : ses virements en cours, et son solde avec ceux que la banque a déjà passés.

## 0.38.0 — Tes fiches de paie

- **Fiches de paie** (Mon budget) : dépose tes PDF, ou toute l'archive .zip de ton coffre-fort d'un coup. Pécule reconnaît la personne et le
  mois, garde les chiffres et oublie les fichiers. Une page par personne et par année.
- **Où part ton salaire** : chaque mois, ce qui arrive sur le compte, les cotisations et l'impôt prélevé.
- **Pourquoi ce mois est différent** : un clic sur un mois montre le détail de la fiche et ce qui explique l'écart avec la précédente.
- **D'où vient l'argent** : salaire de base, heures sup, primes, participation, absences, paniers, face à l'année d'avant.
- **Les primes de l'année**, leur mois et leur montant, et ton salaire de base **d'une année à l'autre**.
- **Reçu au journal** : Pécule retrouve dans tes relevés le virement de chaque fiche.
- **Une addition qui ne tombe pas juste** est signalée « à vérifier ».
- **Corrigé** : pendant que tu relies ta banque, un passage du clair au sombre pouvait cacher sa réponse jusqu'au prochain chargement de la page.

## 0.37.0 — Ta banque, lue chaque jour

- **Relier ta banque** (Réglages → Connexion à la banque) : un guide en cinq étapes, une seule fois. Pécule lit ensuite le solde et les
  dernières opérations trois fois par jour, ou quand tu cliques « Lire maintenant ». Lecture seule : rien ne peut être payé ni déplacé.
- **Pas encore sur tes relevés** (Comptes) : les achats que la banque connaît déjà et que tes CSV n'ont pas encore apportés. Ils ne
  comptent dans aucun calcul, et chaque ligne s'en va quand tu importes le relevé.
- **Qui achète quoi ne change pas** : ce sont toujours les relevés de carte qui le disent, continue de les importer.
- **Le solde de la banque** s'affiche à côté de celui de Pécule, dans Comptes et dans le Rapprochement bancaire, avec « tout concorde » ou
  l'écart quand la comparaison est sûre.
- **Un accès qui finit** : « À traiter » prévient deux semaines avant, et un clic le renouvelle sans rien refaire.
- **Ta clé reste sur ton PC**, protégée par ta session Windows, hors de la base et des sauvegardes.

## 0.36.0 — Un menu rangé par thèmes

- **Six thèmes, chacun sa couleur** : Au quotidien, Mes comptes, Mon budget, Crédits, Comprendre, Maison et impôts. Un clic ouvre ou ferme
  un thème, et Pécule s'en souvient sur cet appareil.
- **Tu sais toujours où tu es** : la page affichée ouvre son thème toute seule, et une ligne en haut le dit (« Mon budget › Charges »).
- **Tes comptes et tes livrets** se déplient un par un, avec la petite flèche à côté de Comptes et d'Épargne.
- **Un nombre sur un thème fermé** dit ce qui attend dedans, par exemple les opérations à classer.
- **Trois pages changent de nom** : Surveillance devient « À vérifier », Fiscalité devient « Impôts », et la Synthèse des crédits devient
  « Vue d'ensemble ». La recherche (Ctrl + K) connaît aussi les anciens noms.
- **Le patrimoine a sa page**, dans Mes comptes : il quitte Épargne.
- **Sur téléphone** : des lignes plus hautes, et toucher à côté du menu le ferme.
- **Fiches de paie** est au menu avec « bientôt » : la page arrive dans une prochaine version.
- **Corrigé** : changer de page pendant qu'une autre chargeait pouvait afficher « Cette page n'a pas pu s'afficher » à la place de la
  nouvelle.

## 0.35.0 — Ce qui t'attend, ce qui a changé, et où va ton patrimoine

- **Rappels et « À traiter »** : une nouvelle page, et une cloche en haut qui compte ce qui t'attend (relevé en retard, opérations à classer,
  charge qui a augmenté, abonnement pas noté, découvert prévu…). Tu y notes tes dates et les garanties de tes achats, et tu peux mettre le
  tout dans l'agenda de ton téléphone.
- **À classer** : une opération à la fois, avec trois propositions tirées de ce que tu as déjà classé.
- **Comparer** : un mois, une année ou des dates face à une autre période, par catégorie ou par commerce.
- **Ton patrimoine compte tes crédits** : leur restant dû y entre tout seul, le total baisse donc avec cette version. Ajoute dans les biens la
  maison ou la voiture qu'ils ont payée. Si tu avais saisi une dette à la main, Pécule demande d'abord si c'est un de tes crédits.
- **Où va le patrimoine** (Épargne) : les 1 à 20 ans qui viennent en trois scénarios, à partir de ce que tu mets vraiment de côté.
- **Les dépenses, jour après jour** et **La frise du mois** : deux tuiles de la page Graphiques.
- **Importer les fichiers d'une autre banque** : OFX, QIF, CAMT.053, CSV ou Excel. Pécule reconnaît les colonnes et demande à quel compte va
  le fichier.
- **Masquer les montants** : l'œil en haut de la page, ou la touche M.
- **Plus vite** : raccourcis clavier (touche ?), barre du bas sur téléphone, recherche dans l'aide, dates dans les filtres du Journal.
- **Une dépense en temps de travail** : donne ton salaire dans Réglages → Affichage, puis ouvre une dépense du Journal.
- **Claude** sait comparer deux périodes, lire tes rappels et projeter le patrimoine.
- **Une page que tu as composée toi-même** ne change pas : ajoute les nouvelles tuiles avec « Modifier la vue ».

## 0.34.1 — Virements : « Pas celle-ci »

- **Écarter une proposition** : à côté de « C'est celle-ci », « Pas celle-ci » retire la ligne proposée pour ce virement. Elle ne revient
  plus, le virement attend toujours la bonne, et « Annuler » rattrape un mauvais clic.
- **Un paiement PayPal** n'est plus proposé pour un virement entre tes comptes et tes livrets.

## 0.34.0 — Tes livrets, au centime près avec ta banque

- **Importer les relevés des livrets** : dans Épargne, « Importer les relevés de la banque » prend le CSV de chaque livret, plusieurs à la
  fois. Tu dis une fois à quel livret va chaque numéro, Pécule s'en souvient. Sur leur période, les mouvements de la banque remplacent ceux
  du journal, qui ne voit pas les virements d'un livret à l'autre. Relire un fichier ne double rien.
- **Saisir le solde affiché par la banque, avec sa date** : clique le solde estimé d'un livret. Pécule repart de ce solde. Saisi début
  janvier, il donne aussi le solde au 31 décembre et les intérêts réellement versés.
- **Le solde relevé au 31 décembre** ouvre maintenant l'année suivante.
- **Page Importer** : le relevé d'un livret ne peut plus partir dans le journal du compte courant.

## 0.33.1 — Un crédit remboursé d'avance se solde vraiment

- **Remboursement anticipé sur une réserve** : noté sur un crédit renouvelable payé par des achats en plusieurs fois, il était gardé mais ne
  changeait rien au calcul. Il baisse maintenant ces achats, donc le restant dû, la dernière échéance, la charge et la Prévision.
- **Solder un crédit** : nouveau choix dans « Remboursement anticipé », avec ou sans un dernier prélèvement encore prévu. Pour ceux déjà
  notés, Pécule pose la question dans la fiche du crédit.
- **Charges** : une charge dont le crédit se termine dit « plus qu'un prélèvement, puis soldé », avec un bouton pour la retirer ensuite. Un
  bloc sous le tableau montre les crédits soldés, bientôt soldés, ou sans charge à leur nom.
- **La frise des crédits** : chaque barre porte sa date de fin, les noms ne sont plus coupés, un crédit soldé reste affiché six mois, et un
  crédit sans date de début part du premier prélèvement vu au journal.
- **Une charge retirée à la fin du crédit** revient d'elle-même si le crédit n'est finalement pas soldé.
- **Comptes et virements** (bêta 0.33.0b1) : la page Comptes, et les virements notés d'avance, guettés au relevé.

## 0.33.0b1 — Tes comptes dans le menu, et les virements guettés au relevé

- **Comptes** : une nouvelle page liste tes comptes et tes cartes, hors livrets d'épargne, chacun avec sa page (solde, courbe, derniers
  mouvements). Ils sont aussi dans le menu, sous « Comptes ».
- **Nouveau virement** : note un virement entre deux comptes, ou entre un compte et un livret. Il reste en surveillance jusqu'à ce que sa
  ligne arrive dans un relevé, puis Pécule le valide et le classe : le solde du livret suit, et un virement entre deux comptes ne compte
  ni en dépense ni en revenu.
- **En cas de doute** : une ligne du même montant qui ne ressemble pas à un virement t'est proposée ; « Pas celle-ci » annule un mauvais choix.

## 0.32.1 — Un prélèvement mal nommé par la banque retrouve sa charge

- **Import** : la banque confond parfois deux abonnements proches dans son libellé simplifié. Quand le libellé complet désigne une
  autre de tes charges, au bon montant, Pécule prend le bon nom et le bon classement. La charge n'est plus annoncée « pas encore
  prélevée » à tort.
- **Lignes déjà importées** : redépose le même relevé, Pécule corrige leur libellé sans rien ajouter en double.

## 0.32.0 — Les mêmes livrets dans Épargne et dans les Réglages

- **Réglages → Comptes** montre maintenant tes livrets, sous les comptes. Ce sont ceux de la page Épargne : ajouté, modifié ou
  supprimé d'un côté, un livret l'est aussi de l'autre.
- Un ancien compte de nature « Épargne » sans opération le dit : il n'est relié à aucun livret et peut être supprimé. Cette nature
  n'est plus proposée pour un nouveau compte.

## 0.31.0 — « Ma banque » en un clic

- **Rapprochement bancaire** (Tableau de bord) : « Ma banque » ouvre le site de ta banque dans ton navigateur, pour comparer ton
  solde. L'adresse se donne une fois, dans Réglages → Logo et site de la banque ; chaque personne a la sienne.

## 0.30.0 — Le solde théorique validé en un clic

- **Rapprochement bancaire** (Tableau de bord) : à côté du solde théorique, « Valider » le reprend comme solde du relevé et
  l'enregistre. Plus besoin de le retaper quand c'est bien celui de ta banque.

## 0.29.1 — Importer depuis le Tableau de bord, sans « Failed to fetch »

- **Barre d'imports du Tableau de bord** : les fichiers partent au moment même où tu les choisis, puis la page Importer s'ouvre
  sur leur aperçu. Si un autre programme (un antivirus, un dossier synchronisé) tient encore les fichiers, Pécule réessaie
  tout seul pendant quelques secondes. Pareil sur la page Importer et pour « Lire un PDF ».
- **Si l'envoi ne passe vraiment pas**, un message en français dit pourquoi et quoi faire. Sur la page Importer, « Réessayer »
  reprend les mêmes fichiers sans avoir à les choisir à nouveau.
- **Affichage** : une page quittée pendant qu'elle se charge ne se redessine plus par-dessus la suivante, et une tuile ajoutée
  juste après « Modifier la vue » apparaît toujours.

## 0.29.0 — L'échéancier d'électricité lu dans son PDF

- **« Lire un PDF »** reconnaît l'échéancier d'électricité reçu à part de la facture : les dates et les montants sont lus, il
  reste à vérifier la charge fixe à remplacer.

## 0.28.0 — L'échéancier d'électricité, et le solde des crédits au moment de la prime

- **Échéancier** (Électricité et Eau) : un nouveau bouton pour saisir les mensualités reçues à part de la facture : mensualité,
  jour, premier mois, nombre, et le solde s'il y en a un. La charge fixe suit alors ces prélèvements, comme pour l'eau. Aussi
  proposé en enregistrant une facture d'électricité.
- **Facture d'électricité en PDF** : les mensualités réglées sont lues, et le solde (à payer ou en ta faveur) s'affiche.
- **« Que faire de cette prime ? »** : pour une prime à venir, chaque crédit montre ce qu'il en restera ce mois-là, à côté du
  solde d'aujourd'hui. Le calcul partait déjà du solde futur ; l'écran le dit maintenant.

## 0.27.0 — L'échéancier de la facture d'eau dans les charges

- **Facture d'eau** : « Lire un PDF » lit aussi l'échéancier (le prélèvement du solde, puis chaque mensualité) et propose de
  mettre à jour la charge fixe correspondante. Elle garde son ancien montant jusqu'à la première échéance, puis suit les
  dates et les montants exacts ; les mois sans prélèvement ne comptent rien.
- Projection, prévision, calendrier, surveillance et résumé d'import suivent cet échéancier ; le coût annuel de la charge est
  la somme de ses prélèvements de l'année.
- **Charges** : une étiquette « échéancier » montre les prélèvements prévus. Changer le montant ou le rythme à la main
  l'abandonne.

## 0.26.0 — Le logo de ta banque

- **Logo de la banque** (Réglages) : importe une image (PNG carré de préférence), donne-lui un nom ; elle s'affiche en haut du
  menu, à côté de « Pécule ». Plusieurs logos possibles, chacun choisit le sien. Ils suivent les sauvegardes.
- Le raccourci **Claude Desktop** passe en bas du menu, à gauche du bouton clair / sombre.

## 0.25.0 — La cagnotte des dépenses prévues

- La cagnotte ne sert plus qu'à **ce que tu prévois toi-même** : révision de la voiture, vacances, travaux, cadeaux… Les charges
  annuelles en sortent : elles partent du compte courant.
- Chaque dépense montre ce qui est **déjà de côté** pour elle, et se modifie d'un clic. **C'est payé** : une dépense annuelle passe à
  l'année suivante, les autres quittent la liste.
- Une dépense peut être prévue dans deux ou trois ans : le calcul et les mois affichés vont jusqu'à elle.
- « Que faire de cette prime ? » compte ces dépenses-là à la place des charges annuelles.

## 0.24.0 — La cagnotte, en clair

- **Cagnotte des charges annuelles** (Charges), retravaillée : la réponse en une phrase (« Mets tant par mois jusqu'en…, puis
  tant »), la prochaine facture, et le détail mois par mois de ce qui entre, sort et reste.
- **Plus de réglages** : chaque mois ou sur les primes ; une part d'un livret plutôt que tout son solde ; ton propre versement,
  avec une alerte s'il ne suffit pas ; les charges à compter ou non.
- **Dépenses prévues** : ajoute à la cagnotte Noël, les vacances ou une révision, chaque année ou une seule fois.
- **Répartition par catégorie** (Charges) est une tuile comme les autres : largeur, hauteur, titre, et copie sur le Tableau de
  bord. Elle ne s'étire plus à la hauteur de sa voisine ; « Les douze plus lourdes » passe sur deux colonnes.

## 0.23.0 — Dont prime

- **Dont prime** : dans la grille d'un salaire irrégulier (Revenus), écris sous chaque mois la part qui est une prime, même
  à peu près. La cagnotte et « Que faire de cette prime ? » prennent ton montant ; sans rien, Pécule l'estime comme avant et
  le dit.
- « Que faire de cette prime ? » rappelle que c'est une simulation : rien n'est enregistré. Il propose aussi les primes
  quand il n'y a aucune charge annuelle.
- La cagnotte des charges annuelles explique en une phrase ce qu'elle est.

## 0.22.0 — Anticiper, partager, faire le bilan

**Anticiper**
- **Budgets du mois en direct** (Budget) : dépensé, reste et jours restants pour chaque catégorie, avec une alerte quand
  le rythme ne tiendra pas. Le crayon change le budget, ici et dans la Prévision.
- **Cagnotte des charges annuelles** (Charges) : combien garder, chaque mois ou sur chaque prime, pour payer les charges
  qui ne tombent pas tous les mois.
- **« Que faire de cette prime ? »** (Épargne) : la même somme dans la cagnotte, dans un crédit (lequel) ou sur un livret,
  avec ce que chaque choix rapporte.

**Comprendre**
- **Qui achète quoi** (Budget) : dis à qui est chaque carte, et vois les dépenses de chacun par catégorie.
- **Bilan de l'année** (Bilan → « Bilan de l'année ») : deux pages A4 à imprimer, comparées aux mêmes mois de l'année d'avant.
- **Partager une opération** entre plusieurs catégories (Journal → crayon → « Partager »). Réimporter le relevé ne crée
  pas de doublon et la charge reste reconnue.

**Importer**
- Un **résumé après chaque import** : ce qui a changé, les prélèvements qui ont bougé, ce qui manque, ce qui reste à classer.
- Un **rappel** quand un relevé a plus de 10 jours de retard (réglable, ou jamais, dans Importer).

Claude lit aussi les budgets du mois, la cagnotte, qui achète quoi et le bilan de l'année (31 outils).

## 0.21.0 — Prêt pour 2027, et des chiffres plus justes

**Changer d'année**
- Une nouvelle année reprend les budgets de la Prévision et les montants du mois des salaires irréguliers (primes) de
  l'année d'avant, au lieu de repartir de zéro. Le bouton **Préparer 2027** les copie pour de bon ; ils s'ajustent
  ensuite sans toucher à 2026. Une année à venir part du solde prévu fin décembre.
- « Reste à vivre moyen » compte les revenus encore attendus dans l'année : il n'est plus négatif en janvier.

**Projection du mois**
- Un prélèvement ou un salaire en retard reste attendu ; en avance, il n'est plus compté deux fois.
- Chaque compte a la date de son propre relevé : un relevé de carte plus récent ne fait plus oublier les charges du compte.
- Les crédits qu'aucune charge ne paie, les échéances sans jour et ce qu'il reste des budgets du mois comptent. La fin de
  mois est donc souvent plus basse qu'avant ; le reste à vivre du mois, lui, ne retire pas les budgets.

**Des chiffres plus justes**
- Mois en cours : solde et taux d'épargne **prévus**, avec ce qui est encore attendu, à la place d'un taux sans sens tant
  que le salaire n'est pas importé.
- La Prévision et la Projection du mois donnent le même solde à la fin du mois en cours (sauf un revenu réglé à la main
  dans la Prévision et absent de Revenus).
- Taux d'épargne : l'argent versé sur un livret est de l'épargne, plus une dépense (Tableau de bord, Bilan).
- Récurrences détectées : les charges annuelles et semestrielles, et celles dont la référence change à chaque fois.
- En plusieurs fois : la première échéance prend les centimes, le total tombe juste.

## 0.20.1 — « En plusieurs fois » rejoint les crédits

- La page Échelonnés devient **En plusieurs fois** et passe du groupe Récurrent au groupe **Crédits** du menu, après
  « Organismes et cartes » : un paiement en plusieurs fois est un petit crédit à durée fixe. Rien d'autre ne change
  (adresse de la page, prévision, calendrier, taux de charges fixes) ; l'aide suit.

## 0.20.0 — Trois lectures du taux de charges

- Taux de charges fixes : à côté du chiffre, un sélecteur **Lissé · Hors primes · Pire mois**. « Hors primes » écarte
  les mois de prime et donne le taux réel des autres mois : ce qui y tombe vraiment (charges annuelles comprises quand
  elles y sont prélevées) face à ce qu'ils rapportent. « Pire mois » montre le mois le plus serré de l'année. La jauge,
  le niveau, la phrase et le pointillé du graphique suivent la lecture choisie ; un trait sur la jauge garde la place du
  taux lissé. Le choix est retenu d'un affichage à l'autre.

## 0.19.0 — Le taux de charges mois par mois

- Taux de charges fixes : sous la jauge, **mois par mois** sur l'année, une barre par mois avec le taux réel du mois
  (ce qui tombe vraiment ce mois-là : une charge annuelle en entier le mois de son prélèvement, les mensualités, les
  échéances des paiements en plusieurs fois, divisé par les revenus du mois), colorée selon les repères 50 % / 70 %.
  Le taux lissé sur l'année est en pointillé, et la tuile nomme le mois le plus chargé.

## 0.18.0 — Le mois médian des revenus

- Taux de charges fixes : les revenus sont désormais ceux d'un **mois ordinaire**, le mois médian de l'année (la
  moitié des mois rapporte moins, l'autre plus), calculé mois par mois avec les montants prévus des salaires
  irréguliers. Les gros mois (primes, treizième mois) ne gonflent plus le calcul ; la tuile rappelle la moyenne et les
  mois de pic écartés. Réglage de la tuile (roue crantée) « Revenus pris en compte » pour revenir à la moyenne de
  l'année (total ÷ 12).

## 0.17.0 — Taux de charges fixes

- Nouvelle tuile **Taux de charges fixes**, en tête de la page Charges et à ajouter au Tableau de bord : la part des
  revenus prise chaque mois par toutes les dépenses fixes (charges récurrentes hors pause, crédits, paiements en
  plusieurs fois), tout ramené au mois (une charge annuelle compte pour un douzième), face aux revenus récurrents
  ramenés au mois. Jauge avec repères à 50 % et 70 %, détail par groupe (crédits, logement, impôts…), et à part les
  versements vers l'épargne. Un crédit qu'aucune charge ne paie compte pour sa mensualité ; un crédit payé par une
  charge n'est compté qu'une fois.

## 0.16.0 — Crédits et tableau de bord

- Crédits : bouton **Simuler** sur chaque crédit, « et si je remboursais X € en avance ? » : nouvelle date de fin et
  intérêts économisés en gardant la mensualité, ou nouvelle mensualité en gardant la fin. Rien n'est enregistré ;
  « Noter ce remboursement anticipé » ouvre la fiche déjà remplie.
- Crédits : nouvelle carte **Fins de crédit et argent libéré** (mois par mois, les crédits qui se terminent et ce
  qu'ils libèrent, avec le cumul et un lien vers la Prévision de l'année), à ajouter aussi au Tableau de bord.
- Crédits : **taux d'endettement** dans la Synthèse (mensualités ÷ revenus récurrents, repère de 35 %).
- Crédits : un **anneau** par prêt (capital remboursé, intérêts payés estimés, restant dû, intérêts à venir) ; une
  réserve presque épuisée (disponible sous 20 % du plafond) est signalée, et ses utilisations s'alignent sur une frise.
- Tableau de bord : sur téléphone, **glisser du doigt** sur une tuile change de mois.
- Tableau de bord : en gris, le même mois **il y a un an** (Projection du mois, Revenus, dépenses et solde du compte,
  Excédent ou déficit) ; la roue crantée le masque.
- Tableau de bord : **bandeau de découvert à venir** si le solde projeté passe sous zéro d'ici douze mois, avec un
  bouton qui amène la Projection sur ce mois.
- Tableau de bord : bouton **synchroniser** (maillon) à côté des flèches : les tuiles qui glissent changent de mois
  ensemble.

## 0.15.0 — Glisser de mois en mois

- **Projection du mois** : des flèches ‹ › en haut de la tuile changent de mois. Un mois passé est tout réel ; un mois
  à venir (jusqu'à douze mois devant) part du solde prévu en fin du mois d'avant, avec les revenus récurrents, les
  charges et une nouvelle ligne « Dépenses courantes prévues » (les budgets de la Prévision, répartis jour par jour).
  « Aujourd'hui » revient au mois en cours.
- **Revenus, dépenses et solde du compte** et **Excédent ou déficit** : les mêmes flèches font glisser les douze mois
  d'un mois à la fois, vers le passé ou jusqu'à douze mois devant. Les mois à venir sont projetés, sous une bande
  « Prévision », barres estompées et solde en pointillé.
- Correctif : la roue crantée de la tuile « Projection du mois » restait au-dessus de la carte, décalée.

## 0.14.1 — 2026-12-20

- Crédits : dans les graphiques « Restant dû » et « Mensualités par mois », masquer un type de crédit en cliquant sur la
  légende **resserre l'axe du temps** sur les crédits qui restent (chaque graphique suit sa propre légende). Sans le
  long crédit immobilier, les marches des petits crédits se lisent en pleine largeur.
- La dernière date du graphique des mensualités n'est plus coupée.

## 0.14.0 — 2026-12-20

- Crédits : une **réserve** (crédit renouvelable, carte de crédit) a, sous la barre du plafond utilisé, une **barre verte
  de ce qui est remboursé** : depuis la dernière utilisation, le capital emprunté donné dans la fiche, ou à défaut le
  restant dû de la banque ; pour une réserve remboursée par ses achats en plusieurs fois, sur l'ensemble de ses achats.
- Bouton **J'utilise ma réserve** : date, montant utilisé, et la mensualité choisie ou une durée de remboursement
  (l'aperçu donne l'autre). Une réserve avec sa propre mensualité ajoute le montant à ce qui reste dû et prend la
  nouvelle mensualité ; la dernière utilisation s'annule. Une réserve remboursée par ses achats en plusieurs fois en
  reçoit un nouveau. La charge mensuelle qui paie la réserve prend la nouvelle mensualité (case à décocher).
- Une réserve remboursée **reste ouverte** ; sa charge, si « Retirer à la fin du crédit » est cochée, passe en pause
  (« crédit terminé ») et revient d'elle-même à la prochaine utilisation.
- Bouton **Ajouter une réserve** en haut des pages de crédits (en premier sur « Organismes et cartes »).

## 0.13.0 — 2026-12-20

- Crédits : la carte « Mes crédits » a un second graphique, **Mensualités par mois**, empilé par type de crédit : la
  pile descend d'une marche à chaque crédit qui se termine. Le mois en cours compte la mensualité de chaque crédit en
  cours, même quand la banque a donné le restant dû après l'échéance du mois.
- Chaque crédit (et chaque achat en plusieurs fois) a un bouton **Remboursement anticipé** : date, montant et effet
  (réduire la durée, ou réduire la mensualité jusqu'à la même fin). Le restant dû, la dernière échéance, la mensualité,
  les intérêts restants et les graphiques en tiennent compte. Un remboursement daté d'avant le « restant dû au » est
  déjà dans le chiffre de la banque et ne change rien au calcul.
- Option **Surveiller l'opération** : à chaque import de relevé, Pécule cherche la sortie d'argent du même montant
  (jusqu'à 7 % de plus pour les indemnités), de 10 jours avant à 2 mois après la date. Le compte rendu de l'import
  l'annonce, la fiche du crédit affiche « retrouvé le … » avec l'opération, ou « pas retrouvé » passé deux mois.
- Le connecteur Claude lit aussi les remboursements anticipés et les mensualités mois par mois.

## 0.12.4 — 2026-12-20

- Crédits : « Modifier » ouvrait une fenêtre en erreur (« Failed to execute 'showModal' … ») après un premier
  enregistrement ou un passage sur une autre page de crédits, avec un message par page déjà affichée. Corrigé : on peut
  renommer un crédit autant de fois qu'on veut.
- Dans la fiche d'un crédit, la liste « Achat en plusieurs fois sur » ne dépasse plus de sa case.

## 0.12.3 — 2026-12-20

- Charges : une charge qui paie un crédit (prêt, renouvelable, achat en plusieurs fois, carte) affiche **le nombre
  d'échéances restantes** et la date de la dernière.
- Nouvelle case **« Retirer à la fin du crédit »** dans ces charges : la prévision et le calendrier s'arrêtent à la
  dernière échéance, et quand le crédit est soldé la charge passe d'elle-même dans « En pause », marquée « crédit
  terminé ». Rien n'est effacé : on peut la supprimer ou la réactiver.

## 0.12.2 — 2026-12-20

- Charges : **mettre une charge en pause** au lieu de la supprimer (un abonnement arrêté qu'on reprendra peut-être).
  Elle passe, grisée, dans le bloc « En pause » sous le tableau et ne compte plus nulle part : totaux, synthèse,
  projection, prévision, calendrier, surveillance, contrôle doublon. Ses réglages restent ; **Réactiver** la remet en
  service telle quelle. Si un prélèvement revient au journal après la pause, la ligne le signale.

## 0.12.1 — 2026-12-20

- Charges : une charge qui paie un crédit (immobilier, prêt, renouvelable, achat en plusieurs fois, carte) a un lien
  **« crédit : … »** qui ouvre directement la fiche du crédit. Le lien se fait tout seul, par les prélèvements que la
  charge et le crédit retrouvent dans le journal (au montant le plus proche quand deux crédits ont le même libellé),
  sinon par le libellé bancaire ou la référence du crédit.
- Chaque fiche de crédit renvoie à sa charge.

## 0.12.0 — 2026-12-20

- Crédits : **deux crédits du même organisme** (même libellé de prélèvement) ne se partagent plus leurs échéances :
  chaque prélèvement va au crédit dont la mensualité est la plus proche de son montant. Un crédit renouvelable payé par
  ses achats en plusieurs fois reprend leurs prélèvements.
- Les Crédits deviennent une rubrique du menu : une **Synthèse** et trois pages, **Immobilier**, **Conso banque** (les
  crédits à la consommation de la banque) et **Organismes et cartes** (organismes de crédit, cartes de magasin).
  Pécule range chaque crédit d'après son prêteur ou son libellé ; « Rubrique » dans sa fiche le déplace.
- La Synthèse : « Mes crédits » empilé par type, **la répartition** (anneaux du restant dû et des mensualités par
  type, avec le tableau), **la frise** de chaque crédit de son début à sa dernière échéance, une carte par rubrique et
  le tableau de tous les crédits. Les deux nouvelles cartes peuvent aller sur le Tableau de bord.
- Types de crédit plus fins : prêt auto ou moto, prêt travaux, prêt étudiant, autre.
- Connecteur Claude : `credits` lit les crédits, et **`enregistrer_credits`** permet à Claude Desktop de les saisir
  (d'après des captures de l'espace client, par exemple), comme l'import d'un fichier.

## 0.11.0 — 2026-12-20

- Nouvelle section **Crédits**, rangée par type : crédits immobiliers, prêts personnels, crédits renouvelables
  (avec leurs achats en plusieurs fois) et cartes de crédit.
- Chaque crédit montre son restant dû estimé aujourd'hui, sa mensualité, son taux, sa dernière échéance, les intérêts
  qu'il reste à payer, ce qui est remboursé (ou le plafond utilisé), tout le contrat, et **le graphique de ce qu'il
  reste à rembourser** mois par mois jusqu'à la fin.
- **Raccord au journal** : avec le libellé bancaire du prélèvement, les échéances payées sont retrouvées dans les
  opérations et chaque crédit dit si celle du mois est passée ; sans libellé, Pécule propose les prélèvements du même
  montant.
- La carte « Mes crédits » : le total restant dû, les mensualités, les intérêts restants, le mois où tout est
  remboursé et la projection de tous les crédits ensemble. Elle peut aussi aller sur le Tableau de bord.
- **Importer un fichier** (.json) ajoute ses crédits d'un coup ; le réimporter les met à jour, sans doublon.

## 0.10.7 — 2026-12-19

- Chaque tuile a sa **roue crantée**, en haut à droite : titre, réglages propres, largeur et hauteur, sans passer par
  « Modifier la vue ».
- Les sections Graphiques, Budget, Charges, Tendances, Bilan, Épargne et Prévision ont leur **« Modifier la vue »**,
  comme le Tableau de bord : déplacer, élargir, rehausser, régler, retirer, ajouter une carte de n'importe quelle page
  ou une tuile libre, revenir à la vue d'origine. Chaque section garde sa composition, par personne.
- « Le socle par catégorie », « Dépenses identifiées » et « Pareto » peuvent aussi être posées sur le Tableau de bord.

## 0.10.6 — 2026-12-19

- Tableau de bord : la liste « à venir » de la Projection du mois retrouve ses colonnes et ses libellés reviennent à la
  ligne (la mention « à venir » du tableau des douze mois, en 0.10.3, lui avait pris son nom de style).
- Tests plus rapides : en parallèle, sous Linux à chaque envoi, sous Windows à la publication.

## 0.10.5 — 2026-12-19

- Graphiques : deux réglages pour le **solde du compte jour par jour** de la tuile « Le rythme de l'année » : le solde
  négatif d'une autre couleur (ou non), et la limite du découvert autorisé du compte en pointillé (ou non).

## 0.10.4 — 2026-12-19

- Graphiques : « Le rythme de l'année » gagne une troisième section, le **solde du compte jour par jour** : le solde
  réel du compte suivi en fin de chaque journée, un point par jour sur toute l'année (les jours pas encore relevés
  restent vides), avec le point bas de l'année marqué. On y voit les creux entre deux salaires. La section suit la
  carte quand elle est copiée sur le Tableau de bord.

## 0.10.3 — 2026-12-19

- Tableau de bord et Graphiques : les **revenus à venir**. Tant que le journal n'est pas importé jusqu'à la fin du
  mois, les salaires attendus manquaient : ils s'affichent maintenant d'une couleur à part (vert), empilés sur les
  revenus de « Revenus, dépenses et solde du compte » et du « Rythme de l'année », derrière la barre du mois dans
  « Excédent ou déficit », et en « + … à venir » dans « Les douze mois ». Ce sont les revenus récurrents encore
  attendus après la dernière date du journal, jusqu'au mois en cours, salaires irréguliers compris ; un revenu dont le
  libellé bancaire est déjà au journal ce mois-là n'est plus compté. Le solde du compte gagne, en pointillé, le solde
  projeté en fin du mois en cours (celui de la Projection du mois).
- Chacune de ces tuiles a un réglage « Revenus à venir » (roue crantée) pour les montrer ou les masquer.

## 0.10.2 — 2026-12-19

- Revenus : les **salaires irréguliers**. Ouvre un revenu et coche « Montant différent selon le mois (salaire
  irrégulier) » : une grille des douze mois apparaît, avec ce que le journal a réellement reçu pour les mois déjà
  finis. Tape les mois à venir (une prime, un treizième mois) ; un mois vide garde le montant habituel, 0 : rien ce
  mois-là. Le total annuel du revenu, la projection du mois et la Prévision suivent ces montants : le poste de la
  catégorie (Salaires…) se calcule mois par mois au lieu d'un réglage unique. Le choix de l'année prépare l'année
  suivante.
- Revenus : un **libellé bancaire** (un mot du virement, le nom de l'employeur) pour retrouver un revenu dans le
  journal. Deux salaires rangés dans la même catégorie : Pécule devine le mot propre à chacun d'après les montants.

## 0.10.1 — 2026-12-18

- Import : la banque a renommé ses exports (`operations_<numéro>_…` pour le compte, `facturettes_<NNNN>_…` pour
  une carte). Pécule les reconnaît, et lit désormais le nom avec souplesse pour la prochaine fois : les deux dates
  JJMMAAAA, le numéro, et un mot comme « carte », « facturettes » ou « CB » pour une carte ; sans ce mot, les lignes
  tranchent (que des paiements par carte sous un numéro à quatre chiffres : une carte). Un relevé renommé va sur le
  même compte qu'avant.

## 0.10.0 — 2026-12-18

- Épargne : les **projets d'épargne**. « Ajouter un projet » : un nom, le montant à réunir et, si tu veux, une
  échéance. Pécule montre où tu en es (barre de progression), ce qu'il reste et combien mettre de côté par mois pour
  tenir l'échéance. Rattaché à un livret, un projet prend sa part du solde du livret (plusieurs projets d'un même
  livret se servent dans leur ordre, la flèche change l'ordre) et Pécule estime quand il sera atteint au rythme du
  livret : « dans les temps » ou « en retard ». Sans livret, ce qui est de côté se saisit. La carte se copie sur le
  Tableau de bord.
- Prévision : la rubrique **Et si…** essaie une hypothèse sans toucher à la prévision (une charge qui s'arrête, une
  hausse de salaire, une grosse dépense…) : une sortie ou une rentrée par mois, sur une période ou une seule fois.
  Les tuiles comparent le solde au 31 décembre, la marge la plus faible et le reste avant le découvert ; le graphique
  gagne une courbe « Et si ». Une hypothèse décochée ne compte plus ; les hypothèses sont gardées par année.
- Claude (Desktop et la tuile « Demander à Claude ») lit les projets d'épargne (outil projets_epargne) et les
  hypothèses « Et si… » avec la prévision.
- Correctif : dans Épargne, « Modifier » ou « Supprimer » d'un bien du patrimoine pouvait ouvrir aussi la
  modification d'un livret.

## 0.9.4 — 2026-12-12

- Un raccourci Claude Desktop à côté du titre Pécule, en haut à gauche (un petit bouton Claude avec un « ? ») : un
  clic ouvre Claude Desktop pour lui poser tes questions avec ton abonnement Claude, sans clé d'API. Il n'apparaît que
  sur le PC où Claude Desktop est installé ; la case « Afficher le raccourci Claude Desktop » de Réglages → Claude le
  masque (chaque personne choisit).
- La tuile « Demander à Claude » sans clé d'API propose aussi Claude Desktop : « Ouvrir Claude Desktop » s'il est
  déjà relié à Pécule, sinon « Relier Pécule à Claude Desktop ».

## 0.9.3 — 2026-12-11

- Tableau de bord : la tuile « Demander à Claude », en tête, est une messagerie comme celle du coach de Foulée.
  Pose tes questions sur votre épargne, vos revenus, vos dépenses, vos imports… : Claude va chercher les chiffres dans
  Pécule (les mêmes outils que Claude Desktop, en lecture seule) et répond. Chaque personne a sa conversation ;
  « Nouvelle conversation » l'efface. Le modèle utilisé s'affiche en tête de la tuile.
- Réglages → Claude → « Claude dans Pécule » : la clé d'API Claude (depuis le PC ; rangée hors de la base, elle ne
  part pas dans les sauvegardes, et l'écran n'en montre que la fin), le modèle (Opus 5.5 par défaut, Sonnet 5.5,
  Haiku 5.5 ou Fable 5.2, avec leur prix) et la fréquence de l'analyse du bilan : jamais d'elle-même, dès qu'un mois
  complet est importé, ou chaque mois à partir du jour choisi. « Faire l'analyse maintenant » la demande tout de suite.
- Les Tableaux de bord déjà composés reçoivent la tuile en tête ; « Retirer » dans « Modifier la vue » l'enlève.

## 0.9.2 — 2026-12-11

- « Une nouvelle version est disponible ! » en haut à droite, comme dans Foulée, dès qu'une version plus récente
  sort sur le canal choisi (stable ou bêta). Pécule ne demande à GitHub que toutes les 3 heures (30 minutes après un
  échec) ; « Vérifier maintenant » dans les Réglages met l'alerte à jour aussitôt.
- Un clic ouvre une fenêtre : la version, sa date, ses nouveautés, et « Installer maintenant » sur le PC où Pécule est
  installé (après confirmation, avec la progression ; Échap ne ferme pas la fenêtre pendant l'installation), ou
  « Voir dans les Réglages ». Depuis le téléphone, la fenêtre dit d'installer depuis le PC.

## 0.9.1 — 2026-12-11

- Tableau de bord : la hauteur d'une tuile se règle au dixième de rangée (de 0,5 à 8, ou « Auto ») ; depuis
  « Auto », + et − partent de la hauteur qu'elle a à l'écran.
- La roue crantée a sa partie « Taille », comme dans Foulée : la largeur en % de la page et la hauteur à taper au
  dixième (avec − et +), ou « Auto ».
- Une barre d'imports tout en haut du Tableau de bord : « Relevés CSV », « PayPal », « Facture d'eau », « Facture
  d'électricité », « Impôts et taxes » ouvrent le choix des fichiers, puis Importer en montre l'aperçu (rien n'est
  importé avant « Importer », un PDF pré-remplit le formulaire de sa page). On peut aussi y déposer ses fichiers.

## 0.9.0 — 2026-12-11

Lot 9 « Mes tuiles ».

- Tableau de bord : en « Modifier la vue », chaque tuile a sa barre d'outils : la déplacer (← →, ou en la glissant
  sur ordinateur), choisir sa largeur (25, 33, 50, 66, 75 ou 100 %) et sa hauteur (automatique, ou de 1 à 8 rangées ;
  le contenu défile), la régler avec la roue crantée, la retirer. Une même carte peut être posée plusieurs fois.
- La roue crantée donne un titre à la tuile ; pour « Indicateurs de l'année », elle choisit aussi les chiffres
  affichés et leur ordre.
- Deux tuiles libres : « Courbe ou barres » suit de 1 à 5 éléments période par période (une catégorie, une
  sous-catégorie, une charge, les opérations dont le libellé contient un texte, le solde d'un livret, ou les revenus,
  les dépenses, le solde, l'épargne versée) ; « Chiffre » donne un total sur le mois, le mois dernier, l'année ou
  12 mois, comparé à la même période un an plus tôt. Un élément disparu est signalé, les autres restent dessinés.
- Réglages → Affichage → Apparence : un style pour le thème clair (Pécule, Sable, Ciel, Contraste) et un pour le
  sombre (Pécule, Ardoise, Encre, Braise), ou un style personnalisé à quatre couleurs, vérifié pour rester lisible
  (texte, accent, revenus et dépenses, couleurs des graphiques). Il remplace la couleur d'accentuation du lot 7,
  gardée tant qu'aucun style n'est choisi. Le style choisi s'affiche dès l'ouverture, sans éclair.
- Une vue enregistrée avec la 0.8 est reprise telle quelle.

## 0.8.0 — 2026-12-11

Lot 8 « Lire les PDF ».

- « Lire un PDF » dans Eau, Électricité et chaque onglet de Fiscalité, et dans la zone de dépôt d'Importer : Pécule
  lit une facture d'eau ou d'électricité, un avis de taxe foncière, un avis d'impôt sur le revenu ou l'échéancier du
  service déchets, et pré-remplit le formulaire de la bonne page (chaque champ lu marqué, ceux qui manquent signalés,
  les contrôles en tête). Rien n'est enregistré avant « Enregistrer » ; l'action notée dit « lue dans un PDF ».
- Un document déjà saisi (même facture, ou même année) s'ouvre en modification ; un document inconnu, un PDF sans
  texte, protégé ou de plus de 10 Mo est signalé, une facture d'avoir n'a rien à enregistrer.
- Le PDF est lu en mémoire et n'est jamais gardé.
- L'Aide décrit le tout ; l'installateur vérifie que la lecture des PDF marche.

## 0.7.0 — 2026-12-11

Lot 7 « À ma façon ».

- Tableau de bord : « Modifier la vue » le compose à partir de 21 cartes, les siennes et des copies de cartes
  d'autres pages (le rythme de l'année, les 12 postes les plus lourds, le calendrier du mois, l'analyse de Claude, le
  schéma des flux, le patrimoine…), qui restent dans leur page ; ajouter, monter, descendre, retirer, revenir à la
  vue d'origine. Une vue par personne, gardée aussitôt.
- Réglages → Affichage : cinq palettes de couleurs (Pécule, Océan, Forêt, Crépuscule, Contraste élevé) et six
  couleurs d'accentuation, vérifiées en clair et en sombre (daltonisme compris) ; un choix par personne.
- Les pages Graphiques, Budget, Charges, Tendances, Bilan, Épargne et Prévision dessinent leurs vues par les mêmes
  cartes ; la page Budget ne déborde plus sur téléphone pendant un redimensionnement.

## 0.6.0 — 2026-12-11

Lot 6 « Voir clair ».

- Tableau de bord : « Reste à vivre ce mois-ci », en tête : ce qu'on peut encore dépenser d'ici la fin du mois, et
  par jour, en gardant le solde voulu sur le compte (réglable sur place) ; daté du dernier relevé.
- Charges : le calendrier du mois, jour par jour (charges, échelonnés, revenus, débits des cartes), le fond qui fonce
  avec les sorties, le point bas du mois en cours, le détail d'un jour ; en liste sur téléphone.
- Tendances : la règle 50/30/20 mois par mois.
- Épargne : le patrimoine mois par mois (comptes, livrets, biens et dettes saisis), ses tuiles et son graphique.
- Bilan du mois, nouvelle page de « Comprendre » : les chiffres face à « d'habitude », ce qui a bougé, besoins /
  envies / épargne, les plus grosses dépenses, le patrimoine, et en tête l'analyse écrite par Claude.
- Claude : 24 outils (bilan_du_mois, patrimoine, et enregistrer_analyse, sa seule écriture : le texte de l'analyse
  du mois) et une commande « Bilan du mois ».
- L'Aide décrit le tout.

## 0.5.5 — 2026-12-07

- Une charge peut alimenter un livret (« Livret alimenté » dans son formulaire) : l'argent de poche viré chaque mois
  sur le livret d'un enfant, par exemple. Ses prélèvements, reconnus au journal par son libellé bancaire, comptent
  comme des versements du livret, quelle que soit leur catégorie ; le contrôle d'attribution ne regarde toujours que
  les catégories d'épargne.
- Le tableau de bord du livret montre ces versements prévus et la date du prochain ; la projection part au moins de
  leur montant mensuel. Dans Charges, la ligne porte l'étiquette du livret, qui y mène.

## 0.5.4 — 2026-12-07

- Chaque livret a son tableau de bord : le solde estimé, le projeté au 31 décembre, le taux, ce qu'il reste avant le
  plafond ; la projection des dix années suivantes (courbe et tableau) au rythme des douze derniers mois ou à un
  versement mensuel simulé, avec l'année où le plafond serait atteint ; les derniers mouvements.
- On l'ouvre en cliquant le nom du livret dans Épargne, ou par son entrée, décalée sous « Épargne », dans le bandeau
  latéral.

## 0.5.3 — 2026-12-07

- Épargne : un livret peut recevoir un nom usuel (il remplace le titulaire en tête de ligne) et un plafond de
  versements. Le type propose le plafond réglementaire (Livret A, LDDS, LEP, Livret Jeune, CEL, PEL), à corriger
  pour un livret de banque ; sous le solde estimé, la page dit ce qu'il reste avant le plafond ou de combien il est
  dépassé.
- Plus de livret bloqué faute de sous-catégorie : « Nouvelle sous-catégorie » la crée en même temps que le livret
  (chaque livret garde la sienne, c'est elle qui lui attribue les virements), par exemple pour un deuxième Livret A.

## 0.5.2 — 2026-12-07

- Épargne : un livret a maintenant un type (Livret A, LDDS, LEP, Livret Jeune, livret enfant, compte sur livret, CEL,
  PEL, compte courant, autre) et un taux propre facultatif ; sans taux propre, il suit le taux du Livret A des
  Hypothèses. Le titulaire se choisit parmi les personnes du foyer et les titulaires déjà utilisés, ou se tape (le
  livret d'un enfant). Un sous-total « Par titulaire » apparaît dès qu'il y a deux titulaires.
- Les champs texte du formulaire des livrets ont le même style que les autres.

## 0.5.1 — 2026-12-07

- Épargne : le solde d'un livret à une date. En cours d'année, on saisit le solde que donne la banque un jour donné ;
  Pécule en déduit le solde au 1er janvier avec les versements et les retraits du journal, puis la suite (intérêts,
  années suivantes) repart en automatique. Les soldes saisis se retirent d'un clic. L'Aide l'explique.

## 0.5.0 — 2026-12-05

- L'eau et l'électricité : chaque facture enchaînée sur l'index de la précédente, son volume, son total calculé
  face au total imprimé, puis les factures projetées (même période de l'année précédente, revalorisée) ; en ce
  moment, les hypothèses saisissables sur place, l'année par année face à ce que le journal a prélevé, et deux
  graphiques.
- La taxe foncière : base, taux et cotisation de chaque collectivité, frais de gestion, total face à l'avis, et les
  années projetées.
- La fiscalité locale : ce que coûte le logement (taxe foncière et service déchets), la facture déchets, les levées
  de bac, la simulation d'une sortie de bac en moins et le coût qu'aurait eu la TEOM.
- L'impôt sur le revenu : l'historique des avis, trois contrôles qui refont chaque avis à partir de ses lignes, le
  crédit pour frais de garde, l'exonération des heures supplémentaires et ce que disent ces années.
- Claude lit aussi l'eau, l'électricité et la fiscalité.
- La reprise du classeur reprend les factures, les avis de taxe foncière, les années de déchets et les avis
  d'impôt ; la comparaison vérifie ces cinq feuilles.
- Le menu est complet : plus aucune page « en construction ». L'Aide décrit les nouvelles pages et quand quitter le
  classeur.

## 0.4.0 — 2026-12-05

- Les cartes à débit différé : la synthèse par carte, le rapprochement des achats avec les prélèvements mois par
  mois, et les achats par mois, par catégorie et par sous-catégorie.
- Le relevé PayPal : chaque opération avec sa nature, et le prélèvement bancaire retrouvé dans le journal.
- La surveillance : les charges attendues pas encore prélevées, les écarts de montant, les libellés jamais vus et
  les paiements non ventilés, avec « Créer une règle ».
- L'épargne : les livrets, leurs versements, retraits et intérêts projetés, le solde relevé et le contrôle
  d'attribution ; l'épargne estimée au tableau de bord.
- Claude lit aussi les cartes, PayPal, la surveillance et l'épargne.
- La reprise du classeur reprend aussi les livrets d'épargne, et la comparaison vérifie les cartes et l'épargne.
- L'Aide décrit les nouvelles pages.

## 0.3.1 — 2026-12-04

- La page Analyse s'affiche même quand un bloqueur de publicité est installé dans le navigateur (il bloquait son
  script, dont le nom ressemble à celui d'un traceur).
- Une page qui ne se charge pas le dit, avec la raison, au lieu de se dire « en cours de construction ».

## 0.3.0 — 2026-12-04

- L'analyse : chaque catégorie mois par mois avec sa courbe, la carte de chaleur et le détail d'une catégorie
  par sous-catégorie.
- Les tendances : le Pareto des postes de dépense, la moyenne mobile sur trois mois avec les mois en alerte,
  et la règle 50/30/20.
- L'explorateur : une sélection d'opérations (période, catégorie, compte…) et ce qu'elle pèse, face à l'année
  précédente.
- Le budget : d'où vient l'argent et où il va, en un schéma de flux, chaque catégorie rangée dans son bloc.
- Les graphiques : l'année en sept graphiques, des revenus au solde.
- Claude Desktop peut lire Pécule pour répondre à tes questions, en lecture seule : Réglages → Claude.
- L'Aide décrit les cinq nouvelles pages et le lien avec Claude.

## 0.2.0 — 2026-12-04

- Le tableau de bord : l'année en vision budget, mois par mois, le rapprochement d'un compte avec son relevé
  et la projection du mois (point bas, découvert).
- La prévision : les douze mois poste par poste, en réel ou en simulation, avec la saisie case par case.
- Les charges et les revenus récurrents : coût sur l'année, contrôle des doublons, et les récurrences
  détectées dans le journal, à reprendre d'un clic.
- Les paiements échelonnés, avec l'aperçu des échéances.
- La recherche Ctrl+K trouve aussi les charges et les revenus ; l'Aide décrit les cinq nouvelles pages.
- La reprise du classeur reprend aussi la prévision, les charges, les revenus et les échelonnés, et la
  comparaison les vérifie.

## 0.1.0 — le socle

- Le socle : installation, menu, personnes et Tailscale, sauvegardes, référentiels, journal, import des
  relevés, reprise du classeur et comparaison, accès depuis le téléphone par Tailscale.
- L'installateur Windows (Pecule-Setup.exe) et les mises à jour depuis Réglages → Mises à jour.
- L'Aide : installer, le téléphone et la seconde personne, importer (et les trous), reprendre le classeur,
  sauvegarder, restaurer, réinstaller, mettre à jour ; ce qui arrive avec les lots 2 à 5.
- Le parcours complet testé de bout en bout dans un navigateur, en largeur PC et téléphone.
