"""L'application s'appelle Rubaro ; l'ancien nom ne reste que là où le changer couperait le lien avec les données."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def test_l_ancien_nom_ne_s_affiche_plus():
    permis = {"sauvegardes.py", "aide.js"}   # le dossier des sauvegardes, et la question qui l'explique
    restes = [str(p.relative_to(RACINE)) for p in (RACINE / "pecule").rglob("*")
              if p.suffix in {".py", ".js", ".html", ".css", ".webmanifest"} and p.name not in permis
              and "pécule" in p.read_text(encoding="utf-8").lower()]
    assert restes == []


def test_une_version_d_avant_trouve_encore_l_installateur_et_perd_ses_raccourcis():
    iss = (RACINE / "packaging" / "pecule.iss").read_text(encoding="utf-8-sig")
    assert "OutputBaseFilename=Pecule-Setup-{#AppVersion}" in iss and "AppName=Rubaro" in iss
    assert "{7EECBD26-469B-439B-96EC-266FF685A910}" in iss and r"DefaultDirName={localappdata}\Programs\Pecule" in iss
    for dossier in ("autoprograms", "autodesktop"):
        assert f'Type: files; Name: "{{{dossier}}}\\Pécule.lnk"' in iss and f'Name: "{{{dossier}}}\\Rubaro"' in iss
