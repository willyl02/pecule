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
AVOIR_ELECTRICITE = [
    "  >  FACTURE  INTERMÉDIAIRE  DU  06  OCT.  2026",
    "  Électricité et gaz exemple",
    "  Total  TTC  -50,00  €",
    "  Nous avons le plaisir de vous faire bénéficier d'une prime de 50 EUR TTC sur cette facture.",
]
