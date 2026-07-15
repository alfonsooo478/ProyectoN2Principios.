# -*- coding: utf-8 -*-
"""Construye el ZIP documentado de código fuente sin cachés ni resultados pesados."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "entrega_codigo_proyecto2.zip"
INCLUDE = (
    "src",
    "scripts",
    "tests",
    "data",
    "transmisor",
    "receptor",
    "documentacion_latex",
)
ROOT_FILES = (
    "README.md",
    "GUIA_EJECUCION.md",
    "requirements.txt",
    "histogrammacanalrojo.jpg",
    "histogrammacanalverde.jpg",
    "histogrammacanalazul.jpg",
)


def wanted(path: Path) -> bool:
    """Filtra archivos temporales, cachés y WAV pesados del ZIP de código."""

    return (
        path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix.lower()
        not in {
            ".pyc",
            ".wav",
            ".aux",
            ".log",
            ".out",
            ".toc",
            ".fdb_latexmk",
            ".fls",
        }
        and not path.name.startswith("~$")
    )


def main() -> int:
    """Empaqueta código, entradas, pruebas y programas separados de TX/RX."""

    files = [ROOT / name for name in ROOT_FILES]
    for folder in INCLUDE:
        files.extend(path for path in (ROOT / folder).rglob("*") if wanted(path))
    files = sorted({path for path in files if wanted(path)})
    with ZipFile(TARGET, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    print(f"ZIP: {TARGET}")
    print(f"Archivos: {len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
