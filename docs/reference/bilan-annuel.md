# Bilan de l'année et « Qui achète quoi »

Page propre à Pécule (0.22.0), sans équivalent dans le classeur.

## 1. Le bilan de l'année (`pecule/bilan_annuel.py`)

Vision budget, arrêté au dernier relevé.

- **Comparaison** : la même période de l'année d'avant (au 30 novembre, onze mois contre onze mois), seulement si le journal
  commence au plus tard le 31 janvier de cette année-là. Une fin de mois se compare à une fin de mois.
- **Mis de côté** : revenus − dépenses, les versements d'épargne comptés comme gardés ([tableau-de-bord.md](tableau-de-bord.md)).
- **Meilleur mois, plus serré** : par le solde, parmi les mois entièrement relevés.
- **Plus gros achats** : sans les charges reconnues ([surveillance.md](surveillance.md)) ni l'épargne. Un achat en plusieurs
  fois compte une fois, pour ce qui en a été payé dans l'année ; une opération partagée compte entière.
- **Prélèvements qui ont bougé** : le dernier de l'année face au dernier d'avant l'année (à défaut, au premier de
  l'année), au-delà de 1 € et de 2 %.
- **Patrimoine** : de la fin de l'année d'avant (à défaut, du premier mois connu) au dernier relevé.
- **Crédits** : les échéances et remboursements anticipés retrouvés au journal dans l'année ; le reste dû est celui
  d'aujourd'hui, même pour une année passée.

L'impression (`@media print` dans `app.css`) masque le menu et les boutons et force les couleurs claires.

## 2. Qui achète quoi (`pecule/qui_achete.py`)

Chaque compte ou carte a un titulaire (`comptes.titulaire_id`) ou aucun : il est alors **commun**. Une dépense va au
titulaire du compte qui la porte. Les versements d'épargne n'y sont pas, le règlement groupé d'une carte non plus (hors
budget) : seuls ses achats comptent.

Exemple inventé : carte 1111 à Personne A, carte 2222 à Personne B, compte joint commun → un loyer prélevé sur le compte
joint est commun, un cinéma payé avec la carte 2222 est à Personne B.
