import pytest

from pecule import personnes


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)
