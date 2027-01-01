"""La surveillance : rattachement des prélèvements, charges attendues, écarts de montant, nouveaux libellés, paiements
non ventilés (docs/reference/surveillance.md). « Aujourd'hui » = la date où le journal est à jour. Données inventées."""
import pytest

from pecule import surveillance


@pytest.fixture
def base(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, NULL, 0)")
    return conn


def _charge(conn, libelle, montant, *, jour=None, libelle_bancaire="", periodicite="Mensuel", projection=1,
            premier_mois=None, ordre=0):
    return conn.execute("INSERT INTO charges (libelle, montant, jour, libelle_bancaire, periodicite, projection,"
                        " premier_mois, ordre, categorie) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Logement')",
                        (libelle, montant, jour, libelle_bancaire, periodicite, projection, premier_mois,
                         ordre)).lastrowid


def _op(conn, jour, libelle, montant, *, type_="Dépense", categorie="Divers", compte="Compte courant"):
    return conn.execute("INSERT INTO operations (date, type, libelle, montant, categorie, compte)"
                        " VALUES (?, ?, ?, ?, ?, ?)", (jour, type_, libelle, montant, categorie, compte)).lastrowid


def _montants(rattaches, charge):
    return [(p["date"], p["montant"]) for p in rattaches[charge]]


# ------------------------------------------------------------------------------------------- 1. charges attendues

def test_attendue_rien_ce_mois(base):
    c = _charge(base, "Assurance Exemple", 3000, jour=10, libelle_bancaire="ASSURANCE EXEMPLE")
    p = _charge(base, "Box Exemple", 2500, jour=8, libelle_bancaire="BOX EXEMPLE")
    _op(base, "2026-04-10", "PRLV ASSURANCE EXEMPLE", 3000)
    _op(base, "2026-04-08", "PRLV BOX EXEMPLE", 2500)
    _op(base, "2026-05-08", "PRLV BOX EXEMPLE", 2500)   # prélevée ce mois-ci : pas listée
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    r = surveillance.calculer(base)
    assert r["au"] == "2026-05-20"
    assert r["attendues"] == [{"charge_id": c, "libelle": "Assurance Exemple", "categorie": "Logement",
                               "montant": 3000, "jour": 10, "dernier": "2026-04-10", "motif": "Rien trouvé ce mois-ci"}]
    assert p not in [a["charge_id"] for a in r["attendues"]]


def test_attendue_jour_pas_encore_passe(base):
    _charge(base, "Assurance Exemple", 3000, jour=25, libelle_bancaire="ASSURANCE EXEMPLE")
    _op(base, "2026-04-25", "PRLV ASSURANCE EXEMPLE", 3000)
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    assert surveillance.calculer(base)["attendues"] == []


def test_attendue_le_jour_meme(base):
    _charge(base, "Assurance Exemple", 3000, jour=20, libelle_bancaire="ASSURANCE EXEMPLE")
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    assert [a["jour"] for a in surveillance.calculer(base)["attendues"]] == [20]


def test_attendue_motifs(base):
    sans = _charge(base, "Cantine Exemple", 4000, jour=5)
    avec = _charge(base, "Club Exemple", 1500, jour=5, libelle_bancaire="INTROUVABLE EXEMPLE", ordre=1)
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    motifs = {a["charge_id"]: (a["motif"], a["dernier"]) for a in surveillance.calculer(base)["attendues"]}
    assert motifs == {sans: ("Libellé bancaire à renseigner", None), avec: ("Jamais trouvé au journal", None)}


@pytest.mark.parametrize(("premier_mois", "listee"), [(3, False), (2, True)])
def test_attendue_due_ce_mois_selon_la_periodicite(base, premier_mois, listee):
    _charge(base, "Eau Exemple", 9000, jour=12, periodicite="Trimestriel", premier_mois=premier_mois,
            libelle_bancaire="EAU EXEMPLE")   # 1er mois mars : mars, juin… ; février : février, mai…
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    assert bool(surveillance.calculer(base)["attendues"]) is listee


def test_projection_decochee_ignoree(base):
    _charge(base, "Assurance Exemple", 3000, jour=10, projection=0)
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    assert surveillance.calculer(base)["attendues"] == []


def test_sans_jour_ignoree(base):
    _charge(base, "Assurance Exemple", 3000)
    _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    assert surveillance.calculer(base)["attendues"] == []


def test_jour_31_en_mois_court(base):
    _charge(base, "Loyer Exemple", 80000, jour=31, libelle_bancaire="LOYER EXEMPLE")
    _op(base, "2026-04-30", "CAFE EXEMPLE", 450)
    r = surveillance.calculer(base)
    assert r["au"] == "2026-04-30" and [a["libelle"] for a in r["attendues"]] == ["Loyer Exemple"]


# ------------------------------------------------------------------------------------------------ 0. rattachement

def test_cle_partagee_montant_le_plus_proche(base):
    auto = _charge(base, "Prêt auto", 30000, libelle_bancaire="PRET EXEMPLE")
    travaux = _charge(base, "Prêt travaux", 50000, libelle_bancaire="PRET EXEMPLE", ordre=1)
    _op(base, "2026-05-05", "ECHEANCE PRET EXEMPLE", 31000)
    _op(base, "2026-05-06", "ECHEANCE PRET EXEMPLE", 49000)
    _op(base, "2026-05-06", "VIR PRET EXEMPLE", 49000, type_="Revenu")   # un revenu n'est pas un prélèvement
    r = surveillance.rattacher(base)
    assert _montants(r, auto) == [("2026-05-05", 31000)]
    assert _montants(r, travaux) == [("2026-05-06", 49000)]


def test_cle_partagee_egalite_rang_dans_le_mois(base):
    un = _charge(base, "Forfait 1", 2000, libelle_bancaire="OPERATEUR EXEMPLE")
    deux = _charge(base, "Forfait 2", 2000, libelle_bancaire="OPERATEUR EXEMPLE", ordre=1)
    a1 = _op(base, "2026-04-03", "PRLV OPERATEUR EXEMPLE", 2000)
    a2 = _op(base, "2026-04-03", "PRLV OPERATEUR EXEMPLE", 2000)
    m1 = _op(base, "2026-05-03", "PRLV OPERATEUR EXEMPLE", 2000)
    m2 = _op(base, "2026-05-04", "PRLV OPERATEUR EXEMPLE", 2000)
    r = surveillance.rattacher(base)
    assert [p["id"] for p in r[un]] == [a1, m1]
    assert [p["id"] for p in r[deux]] == [a2, m2]


def test_charge_sans_montant_garde_tout(base):
    sans = _charge(base, "Mutuelle", None, libelle_bancaire="MUTUELLE EXEMPLE")
    option = _charge(base, "Mutuelle option", 1000, libelle_bancaire="MUTUELLE EXEMPLE", ordre=1)
    _op(base, "2026-05-02", "PRLV MUTUELLE EXEMPLE", 1500)
    _op(base, "2026-05-03", "PRLV MUTUELLE EXEMPLE", 1000)
    r = surveillance.rattacher(base)
    assert len(r[sans]) == 2 and len(r[option]) == 2


def test_cle_par_defaut_et_accents(base):
    c = _charge(base, "Énergie Exemple du foyer", 6000)   # clé : « ÉNERGIE EXEM » (12 caractères)
    _op(base, "2026-05-02", "prlv énergie exemple", 6000)
    assert _montants(surveillance.rattacher(base), c) == [("2026-05-02", 6000)]


# --------------------------------------------------------------------------------------------- 2. écarts de montant

def _abonnement(conn, montants, declare=3000):
    c = _charge(conn, "Abonnement Exemple", declare, libelle_bancaire="ABONNEMENT EXEMPLE")
    for i, m in enumerate(montants):
        _op(conn, f"2026-{i + 1:02d}-15", "PRLV ABONNEMENT EXEMPLE", m)
    return c


def test_paliers_plusieurs_montants(base):
    c = _abonnement(base, [3000, 3000, 3000, 3450])
    [e] = surveillance.calculer(base)["ecarts"]
    assert (e["charge_id"], e["motif"], e["paliers"], e["dernier_montant"], e["dernier"]) == (
        c, "Plusieurs montants", [3000, 3450], 3450, "2026-04-15")


def test_un_seul_palier_rien(base):
    _abonnement(base, [3000, 3000, 3100])
    assert surveillance.calculer(base)["ecarts"] == []


@pytest.mark.parametrize(("dernier", "motif", "ecart"), [(3300, None, None), (3330, "Montant en hausse", 0.11),
                                                         (2670, "Montant en baisse", -0.11)])
def test_montant_en_hausse_ou_baisse(base, dernier, motif, ecart):
    _abonnement(base, [dernier] * 3)   # déclaré 30 € ; 33 € : 10 % pile, pas plus
    ecarts = surveillance.calculer(base)["ecarts"]
    if motif is None:
        assert ecarts == []
    else:
        [e] = ecarts
        assert (e["motif"], e["montant"], e["dernier_montant"], e["paliers"]) == (motif, 3000, dernier, [])
        assert e["ecart"] == pytest.approx(ecart)


def test_moins_de_trois_prelevements_rien(base):
    _abonnement(base, [4000, 4000])
    assert surveillance.calculer(base)["ecarts"] == []


# ---------------------------------------------------------------------------------------------- 3. nouveaux libellés

def test_nouveaux_libelles_60_jours(base):
    _op(base, "2026-03-20", "VIEUX MARCHAND EXEMPLE", 1000)        # 61 jours avant le 20/05 : clé ancienne
    _op(base, "2026-05-01", "VIEUX MARCHAND EXEMPLE BIS", 1000)
    nouveau = _op(base, "2026-03-21", "NOUVEAU MARCHAND EXEMPLE", 2000, compte="Carte 1111")   # 60 jours : récent
    _op(base, "2026-04-15", "NOUVEAU MARCHAND EXEMPLE", 2000)
    cafe = _op(base, "2026-05-20", "CAFE EXEMPLE", 450)
    r = surveillance.calculer(base)["nouveaux"]
    assert [l["id"] for l in r] == [cafe, nouveau]
    assert r[1] == {"id": nouveau, "date": "2026-03-21", "libelle": "NOUVEAU MARCHAND EXEMPLE", "montant": 2000,
                    "type": "Dépense", "compte": "Carte 1111", "categorie": "Divers"}


# --------------------------------------------------------------------------------------------- 4. non ventilés

def test_non_ventiles_cumul(base):
    nv = "Paiements non ventilés"
    _op(base, "2024-06-01", "PAYPAL *BOUTIQUE EXEMPLE", 3000, categorie=nv)   # tout le journal, pas l'année
    _op(base, "2026-05-02", "PAYPAL *BOUTIQUE EXEMPLE", 3000, categorie=nv)
    _op(base, "2026-05-03", "RETRAIT DAB EXEMPLE", 2000, categorie=nv)
    _op(base, "2026-05-04", "PAYPAL *LIBRAIRIE EXEMPLE", 2000, categorie=nv)
    _op(base, "2026-05-05", "PAYPAL *BOUTIQUE EXEMPLE", 900, categorie=nv, type_="Revenu")   # pas une dépense
    _op(base, "2026-05-06", "PAYPAL *CLASSEE EXEMPLE", 5000, categorie="Loisirs")
    r = surveillance.calculer(base)["non_ventiles"]
    assert r["total"] == 10000
    assert [(l["cle"], l["nombre"], l["montant"]) for l in r["lignes"]] == [
        ("PAYPAL *BOUTIQUE EXEMPLE", 2, 6000), ("PAYPAL *LIBRAIRIE EXEMPLE", 1, 2000), ("RETRAIT DAB EXEMPLE", 1, 2000)]
    assert [l["part"] for l in r["lignes"]] == pytest.approx([0.6, 0.2, 0.2])
    assert [l["cumul"] for l in r["lignes"]] == pytest.approx([0.6, 0.8, 1.0])


def test_non_ventiles_cle_de_30_caracteres(base):
    nv = "Paiements non ventilés"
    _op(base, "2026-05-02", "PAYPAL *UNE TRES LONGUE BOUTIQUE EXEMPLE 1", 100, categorie=nv)
    _op(base, "2026-05-03", "PAYPAL *UNE TRES LONGUE BOUTIQUE EXEMPLE 2", 100, categorie=nv)
    [l] = surveillance.calculer(base)["non_ventiles"]["lignes"]
    assert (l["cle"], l["nombre"]) == ("PAYPAL *UNE TRES LONGUE BOUTIQ", 2)


# ----------------------------------------------------------------------------------------------- date de référence

def test_reference_derniere_date_du_journal(base):
    _charge(base, "Assurance Exemple", 3000, jour=5, libelle_bancaire="ASSURANCE EXEMPLE")
    _op(base, "2026-02-10", "CAFE EXEMPLE", 450)
    r = surveillance.calculer(base)
    assert r["au"] == "2026-02-10"   # pas la date du jour : un import en retard ne crée pas de fausse alerte
    assert [a["motif"] for a in r["attendues"]] == ["Jamais trouvé au journal"]


def test_surveillance_journal_vide(base):
    _charge(base, "Assurance Exemple", 3000, jour=1)
    assert surveillance.calculer(base) == {"au": None, "attendues": [], "ecarts": [], "nouveaux": [],
                                           "non_ventiles": {"lignes": [], "total": 0}, "virements": []}
