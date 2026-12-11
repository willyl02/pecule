"""Vérifie que le Python installé de Pécule lit le texte d'un PDF (pypdf présent et fonctionnel).

    python pdf_check.py

Écrit en mémoire un PDF minimal d'une ligne, le lit avec `pecule.pdf.texte.extraire` et sort en erreur si le texte
ne revient pas. Rien n'est écrit sur le disque.
"""
from __future__ import annotations

import sys

PHRASE = "Pecule lit ce PDF de controle"


def pdf_minimal(phrase: str) -> bytes:
    """Un PDF d'une page avec une ligne en Helvetica, table des renvois comprise."""
    flux = f"BT /F1 14 Tf 72 720 Td ({phrase}) Tj ET".encode("latin-1")
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(flux)).encode() + b" >>\nstream\n" + flux + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    sortie, positions = bytearray(b"%PDF-1.4\n"), []
    for n, corps in enumerate(objets, start=1):
        positions.append(len(sortie))
        sortie += f"{n} 0 obj\n".encode() + corps + b"\nendobj\n"
    renvois = len(sortie)
    sortie += f"xref\n0 {len(objets) + 1}\n0000000000 65535 f \n".encode()
    sortie += b"".join(f"{p:010d} 00000 n \n".encode() for p in positions)
    sortie += f"trailer\n<< /Size {len(objets) + 1} /Root 1 0 R >>\nstartxref\n{renvois}\n%%EOF\n".encode()
    return bytes(sortie)


def main() -> int:
    import pypdf

    from pecule.pdf.texte import extraire

    texte = extraire(pdf_minimal(PHRASE))
    if PHRASE not in " ".join(texte.split()):
        print(f"texte inattendu : {texte!r}", file=sys.stderr)
        return 1
    print(f"lecture des PDF : pypdf {pypdf.__version__} lit le texte")
    return 0


if __name__ == "__main__":
    sys.exit(main())
