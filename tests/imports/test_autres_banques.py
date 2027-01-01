"""Un relevé d'une autre banque jusqu'au journal : le compte qui le reçoit, les doublons, ce qui est retenu."""
import pytest

from pecule import journal, referentiels
from pecule.imports import pipeline
from pecule.imports.pipeline import choisir, executer, preparer

ENTETE = "Date;Libellé;Montant\n"
NOVEMBRE = ("nov.csv", (ENTETE + "14/11/2026;MARCHE EXEMPLE;-42,10\n14/11/2026;CAFE EXEMPLE;-2,00\n28/11/2026;VIR PERSONNE A;1000,00\n").encode())


@pytest.fixture(autouse=True)
def sans_copie(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline.sauvegardes, "sauvegarder", lambda *a: tmp_path / "copie.db")


@pytest.fixture
def comptes(conn):
    def creer(nom, numero=None, nature="courant"):
        return referentiels.enregistrer_compte(conn, None, id=None, nom=nom, nature=nature, numero_compte=numero,
                                               numero_carte=None, decouvert=0)
    return creer


def journal_de(conn, compte):
    return [tuple(r) for r in conn.execute("SELECT date, libelle, type, montant FROM operations WHERE compte = ? ORDER BY id", (compte,))]


def test_le_seul_compte_est_propose_puis_il_faut_choisir(conn, comptes):
    a = comptes("Compte A")
    vu = preparer(conn, [NOVEMBRE])
    f = vu.fichiers[0]
    assert (f.compte, f.destination, f.modifiable, f.nouvelles, f.format) == ("Compte A", f"compte:{a}", True, 3, "CSV")
    assert [e["montant"] for e in f.exemples] == [100000, -4210, -200]
    assert {d["nom"] for d in vu.destinations} == {"Compte A"}
    executer(conn, None, vu.id)
    autre = ("x.csv", b"Date;Intitule;Debit;Credit\n01/12/2026;AUTRE EXEMPLE;5,00;\n")
    vu = preparer(conn, [autre])                      # le compte a déjà ses relevés : peut-être une autre banque
    assert vu.fichiers[0].question and vu.fichiers[0].compte is None and vu.fichiers[0].nouvelles == 0
    with pytest.raises(ValueError, match="Choisis d'abord"):
        executer(conn, None, vu.id)


def test_nouveau_compte_et_choix_retenu(conn, comptes):
    comptes("Compte A", "00000000001")
    vu = preparer(conn, [NOVEMBRE, ("dec.csv", (ENTETE + "02/12/2026;CAFE EXEMPLE;-2,00\n").encode())])
    vu = choisir(conn, vu.id, {"0.0": {"destination": "nouveau:Compte B"}, "1.0": {"destination": "nouveau:Compte B"}})
    assert [f.compte for f in vu.fichiers] == ["Compte B"] * 2
    assert conn.execute("SELECT count(*) FROM comptes").fetchone()[0] == 1              # l'aperçu n'écrit rien
    executer(conn, None, vu.id)
    assert len(journal_de(conn, "Compte B")) == 4 and not journal_de(conn, "Compte A")
    vu = preparer(conn, [("jan.csv", (ENTETE + "05/01/2027;CAFE EXEMPLE;-2,00\n").encode())])
    assert (vu.fichiers[0].compte, vu.fichiers[0].statut, vu.fichiers[0].nouvelles) == ("Compte B", "ECART", 1)
    assert journal.derniere_date_du_compte(conn, "Compte B") == "2026-12-02"


def test_le_numero_du_fichier_trouve_son_compte(conn, comptes):
    comptes("Compte A", "00000000001")
    comptes("Compte B", "FR76 0000 0000 0000 0000 0091 234")
    vu = preparer(conn, [("x.csv", b"Date;Libelle;Montant;Numero de compte\n01/12/2026;A;-1,00;00000000001\n"
                                   b"01/12/2026;B;-2,00;00000000912\n")])
    assert {(f.source, f.compte) for f in vu.fichiers} == {("Compte 00000000001", "Compte A"), ("Compte 00000000912", "Compte B")}


def test_pas_de_doublon_d_un_format_a_l_autre(conn, comptes):
    comptes("Compte A")
    executer(conn, None, preparer(conn, [NOVEMBRE]).id)
    ofx = ("<OFX><STMTRS><CURDEF>EUR<BANKTRANLIST><DTSTART>20261101<DTEND>20261205"
           + "".join(f"<STMTTRN><TRNTYPE>OTHER<DTPOSTED>{d}<TRNAMT>{m}<FITID>{i}<NAME>{n}</STMTTRN>" for i, (d, m, n) in enumerate((
               ("20261114", "-42.10", "CB MARCHE"), ("20261114", "-2.00", "CB CAFE"), ("20261114", "-2.00", "CB CAFE"),
               ("20261128", "1000.00", "VIREMENT"), ("20261202", "-7.00", "CB NOUVEAU")))) + "</BANKTRANLIST></STMTRS></OFX>")
    a = conn.execute("SELECT id FROM comptes").fetchone()[0]
    for attendu in ((2, 3), (0, 5)):                  # un second café, et décembre ; puis plus rien
        vu = preparer(conn, [("releve.ofx", ofx.encode())])
        vu = choisir(conn, vu.id, {"0.0": {"destination": f"compte:{a}"}})
        assert (vu.fichiers[0].nouvelles, vu.fichiers[0].connues) == attendu
        executer(conn, None, vu.id)
    assert len(journal_de(conn, "Compte A")) == 5


def test_montants_a_l_envers(conn, comptes):
    """Certains relevés de carte écrivent les achats en positif : un clic les retourne, et c'est retenu."""
    comptes("Carte B", nature="courant")
    carte = lambda jour: ("carte.csv", f"Date;Marchand;Montant\n{jour};MARCHE EXEMPLE;42,10\n{jour};CAFE EXEMPLE;2,00\n".encode())
    vu = preparer(conn, [carte("14/11/2026")])
    assert vu.fichiers[0].signe_douteux and not vu.fichiers[0].inverse
    vu = choisir(conn, vu.id, {"0.0": {"inverse": True}})
    assert [e["montant"] for e in vu.fichiers[0].exemples] == [-4210, -200] and not vu.fichiers[0].signe_douteux
    executer(conn, None, vu.id)
    assert {l[2] for l in journal_de(conn, "Carte B")} == {"Dépense"}
    suivant = preparer(conn, [carte("14/12/2026")]).fichiers[0]
    assert (suivant.compte, suivant.inverse, suivant.exemples[0]["montant"]) == ("Carte B", True, -4210)


def test_vers_un_livret(conn, comptes):
    comptes("Compte A")
    livret = conn.execute("INSERT INTO livrets (titulaire, categorie, sous_categorie) VALUES ('Personne A', 'Épargne', 'Livret')").lastrowid
    vu = preparer(conn, [NOVEMBRE])
    vu = choisir(conn, vu.id, {"0.0": {"destination": f"livret:{livret}"}})
    assert (vu.fichiers[0].genre, vu.fichiers[0].nouvelles) == ("livret", 3)
    executer(conn, None, vu.id)
    assert not journal_de(conn, "Compte A")
    assert conn.execute("SELECT count(*) FROM livrets_mouvements WHERE livret_id = ?", (livret,)).fetchone()[0] == 3
    with pytest.raises(ValueError, match="n'existe plus"):
        choisir(conn, preparer(conn, [NOVEMBRE]).id, {"0.0": {"destination": "compte:999"}})
