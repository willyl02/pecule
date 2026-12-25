"""Des PDF inventés pour les tests : les mises en page et les libellés imitent les vrais documents, les valeurs sont
inventées. Police à chasse fixe pour garder les colonnes ; les lignes gardent leurs espaces doublés ou collés."""
from __future__ import annotations

from fpdf import FPDF
from fpdf.enums import XPos, YPos


def _latin(texte: str) -> str:
    return texte.replace("’", "'").replace("€", "EUR").replace("▶", ">").replace("•", "-")


def pdf(lignes: list[str], *, chiffre: str | None = None, image_seule: bool = False) -> bytes:
    """Un PDF ; une ligne "\\f" commence une nouvelle page."""
    doc = FPDF()
    doc.set_auto_page_break(auto=True, margin=10)
    doc.set_font("Courier", size=8)
    doc.add_page()
    if image_seule:
        doc.set_fill_color(120, 120, 120)
        doc.rect(20, 20, 120, 80, style="F")
    for ligne in lignes:
        if ligne == "\f":
            doc.add_page()
            continue
        doc.cell(0, 4, _latin(ligne), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if chiffre:
        doc.set_encryption(owner_password="proprietaire-exemple", user_password=chiffre)
    return bytes(doc.output())


# --- factures d'eau : la présentation de 2025 (mots collés) et celle de 2026 (lettres détachées) -------------------
FACTURE_EAU = [
    "  FACTURE du9décembre 2025",
    "  Service de l'assainissement  210,00",
    "  Organismes publics  35,00",
    "  Montant desmensualités:80,00",
    "  Quantité  Prix  Taux  Total",
    "  DU 20/06/2025 AU 22/11/2025>30m³  3  1,3000  3,90  6,20",
    "  Total DISTRIBUTIONDEL'EAU  150,00",
    "  DU 20/06/2025 AU 22/11/2025>30m³  3  1,5000  4,50  10,00",
    "  Total COLLECTEET/OU TRAITEMENTDESEAUX USEES  210,00",
    "  Total ORGANISMESPUBLICS  35,00",
    "  Totalgénéral:  370,00  395,00",
    "N° compteur Diamètrecompteur AncienIndex NouvelIndex Datedurelevé Volume déterminépar",
    "  C00EX000001  15  900  960  22/11/2025  relevé  60  60",
]
FACTURE_EAU_2026 = [
    "  FACTURE du 8 juillet 2026",
    "  P  otabilisation  et  distribution  de  l'eau  150,00  l",
    "  C  ollecte  et  dépollution  des  eaux  usées  240,00  l",
    "  O  rganismes  publics  40,00  l",
    "  Régularisation  sur  facture  précédente  20,00  l",
    "  Service  Assainissement  Période  de  consommation",
    "  Montant  de  la  mensualité : 100,00",
    "  compteur  Ancien  relevé  Nouveaurelevé  Déterminé  par  Date  du  relevé",
    "  C00EX000001  015  mm  960  1010  Relevé  18/05/2026  50  m3",
    "  Sous-total  général  :  420,00  HT  150,00  300,00  450,00",
]

# la même, avec le cadre des prélèvements : le solde, puis les mensualités (l'année {a} se remplace)
FACTURE_EAU_ECHEANCIER = [
    *FACTURE_EAU_2026,
    "  prélevées  sur  Prélèvement  du  solde*",
    "  ci-dessous  :  11/01/{a}  200,00",
    "  Total  ......  :  200,00",
    "  Titulaire  Votre  nouvel  échéancier*",
    *[f"  Réf.  0{m}/0{m}/{{a}}  50,00Montant  de  la  mensualité : 50,00" for m in range(2, 9)],
    "  09/09/{a}  49,96Total  restant  à  prélever : 399,96",
    "  Total  ......  :  399,96",
]

# --- factures d'électricité : heures pleines / heures creuses, un changement de compteur, un avoir ----------------
FACTURE_ELECTRICITE = [
    "  >  FACTURE  D'ÉLECTRICITÉ  DU  02  DÉC.  2026",
    "  Total  hors  TVA  1000,00  €",
    "  TVA  200,00  €",
    "Gestionnaire  du  réseau  Total  TTC  1200,00  €",
    "  Mensualités  réglées  du  05/01/2026  au  05/11/2026  [1]  -1100,00  €",
    "  Abonnement  d'électricité  (HT)  Prix  par  mois  150,00  €",
    "  Index  début  Index  fin",
    "  Consommation  d'électricité  (HT)  de  période  de  période  Différence  Conso  (kWh)  Prix  du  kWh  700,00  €",
    "  Période  du  14/11/25  au  26/01/26  Relevé  Estimé",
    "  Heures  Pleines  1000  1500  500  500  0,1400  70,00  €",
    "  Heures  Creuses  20000  21000  1000  1000  0,1000  100,00  €",
    "  Période  du  27/01/26  au  13/11/26  Estimé  Relevé",
    "  Heures  Pleines  -  Compteur  N°00000000000001  1500  2600  1100  1100  0,1400  154,00  €",
    "  Heures  Creuses  :  2H00-8H00  14H00-16H00  -",
    "  Compteur  N°00000000000001  21000  23000  2000  2000  0,1000  200,00  €",
    "  Services,  prestations  et  frais  annexes  (HT)  0,00  €",
    "  Contributions  et  taxes  liées  à  l’énergie  (HT,  identiques  pour  l'ensemble  des",
    "  fournisseurs)  Conso  (kWh)  €  HT  par  kWh  150,00  €",
    "  TVA  (identique  pour  l'ensemble  des  fournisseurs)  200,00  €",
]
ECHEANCIER_ELECTRICITE = [
    "  >  ECHÉANCIER  D'ÉLECTRICITÉ",
    "  DU  02  DÉC.  2026  N°  000000000000",
    "  Votre prochaine facture vers le 05/12/2027",
    "  Tableau  de  mes  mensualités  -  Electricité",
    "  Dates  de  prélèvement  Montants  TTC",
    *[f"  08  {m}  {{a}}  70,00  €" for m in ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.",
                                                "oct.")],
    "  08  nov.  {a}  65,50  €",
    "  Vers  le  05/12/{a},  vous  recevrez  une  facture  de  solde.",
    "  Votre  budget  sur  la  période  est  estimé  à  765,00  €  TTC",
]
AVOIR_ELECTRICITE = [
    "  >  FACTURE  INTERMÉDIAIRE  DU  06  OCT.  2026",
    "  Électricité et gaz exemple",
    "  Total  TTC  -50,00  €",
    "  Nous avons le plaisir de vous faire bénéficier d'une prime de 50 EUR TTC sur cette facture.",
]

# --- avis de taxe foncière : le tableau n'a pas d'intitulés lisibles, seulement des nombres en colonnes ------------
AVIS_TAXE_FONCIERE = [
    "  AVIS_TF_RG",
    "  DÉPARTEMENT EXEMPLE                                              Somme à payer",
    "                                                                     1 512,00 €",
    "                                  Date limite de paiement : 16/10/2026",
    "Les taxes foncières sont affectées aux collectivités territoriales et l'évolution annuelle de leur montant",
    "Les progressions de ces taux sont les suivantes pour 2026 :",
    "- le taux intercommunal passe de 4,10 % à 4,35 %",
    "  PROP/INDIVIS   PERSONNE A EXEMPLE",
    "      41,20                4,10        0,512",
    "      41,20                4,35        0,515      0,402",
    "       3120                3120         3120       3120",
    "       1285                 136           16         13      1450",
    "       1250                 128           16          -",
    "       1285                 136           16         13      1450",
    "      +2,70               +6,25            0          -",
    "  produit de taxe foncière de 52000 €. Pour plus d'informations, consultez la notice.",
    "                                                     62",
    "                                                   1512",
]

# --- avis d'impôt sur le revenu ------------------------------------------------------------------------------------
AVIS_IMPOT = [
    "Cet avis est établi suite à votre déclaration de revenus effectuée en 2026.",
    "                                        Impôt sur les revenus de 2025",
    "      Déclarant 1 - Nom de naissance : PERSONNE A",
    "      Déclarant 2 - Nom de naissance : PERSONNE B",
    "Détail des revenus                     Déclar. 1      Déclar. 2      Total",
    "Salaires..............................     41250          36840",
    "Heures supplémentaires et jours RTT",
    "non exonérés..........................         0              0",
    "Total des salaires et assimilés            41250          36840",
    "Déduction 10% ou frais réels..........  -   4125     -     3684",
    "Salaires, pensions, rentes nets.......     37125          33156          70281",
    "Revenu brut global....................                                   70281",
    "Revenu imposable......................                                   70281",
    "Impôt sur les revenus soumis au barème                               *    6120",
    "IMPOT NET",
    "Total de l'impôt sur le revenu net....                                    6120",
    "CALCUL DU SOLDE DE VOTRE IMPOT POUR 2025 :",
    "Impôt sur le revenu 2025 dû                                               6120",
    "Retenue à la source prélevée en 2025 par vos verseurs de revenus :   -    5810",
    "Avance perçue sur les réductions et crédits d'impôt :                +       0",
    "Solde d'impôt sur les revenus 2025 :.................                      310",
    "TOTAL DE VOTRE IMPOSITION NETTE RESTANT A PAYER                            310",
    "Revenu fiscal de référence                                               74431",
    "Revenus exonérés                               Déclar. 1      Déclar. 2",
    "Heures supplémentaires et jours RTT..........  Déclarés   2150   2000",
    "Heures supplémentaires et jours RTT..........  Nets       2150   2000",
    "Taux moyen d'imposition...............       8,71%",
    "Taux marginal d'imposition............      30,00%",
]

# --- échéancier du service déchets ---------------------------------------------------------------------------------
ECHEANCIER_DECHETS = [
    "                      ABONNEMENT DECHETS SERVICE",
    "                              ÉCHÉANCIER",
    "   Ville Exemple, le 9 février 2026",
    "   Détail de votre échéancier pour la période de collecte du 01/01/2026 au 30/12/2026",
    "DESIGNATION                    Période de service         Prix unitaire   Quantité    Montant",
    "120_OM (n° puce : 0000X0X000) - Abonnement au service   du 01/01/2026 au 30/12/2026   287,00   -   287,00€",
    "Régularisation 2025",
    ("120_OM (n° puce : 0000X0X000) - Levées supp. au delà du forfait de 24   du 02/01/2025 au 30/12/2025   4,50   9,00"
     "   40,50€"),
    "                                  Net à payer en 10 échéances   327,50€",
    "  L'abonnement au service inclut 24 levées par bac par an proratisées sur la période de facturation.",
    "     Prélèvement automatique                     Echéancier pour l'année 2026",
    "   Echéance n°1 du 16/02/2026 : 32,75 €",
    "                       Détail des levées sur l'année 2026",
    "  Bac 120_OM - n° puce : 0000X0X000 - Nombre de levées : 3",
    "                       Détail des levées sur l'année 2025",
    "  Bac 120_OM - n° puce : 0000X0X000 - Nombre de levées : 33",
]

# --- un document quelconque ----------------------------------------------------------------------------------------
LETTRE_QUELCONQUE = [
    "  Association Exemple : lettre aux adhérents",
    "  Bonjour, voici le programme de la saison : sorties, réunions et assemblée générale.",
    "  Cotisation annuelle : 27,00 € à régler avant le 1er mars 2026.",
]
