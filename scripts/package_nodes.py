# -*- coding: utf-8 -*-
"""Genera paquetes independientes para los computadores TX y RX."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "distribucion"
COMMON = (
    Path("src/__init__.py"),
    Path("src/acoustic_fdm_fsk.py"),
    Path("src/audio_io.py"),
)
PACKAGES = {
    "transmisor_el4112.zip": COMMON
    + (
        Path("src/tx.py"),
        Path("transmisor/transmitir.py"),
        Path("transmisor/README.md"),
        Path("transmisor/requirements.txt"),
        Path("data/source_image.png"),
    ),
    "receptor_el4112.zip": COMMON
    + (
        Path("src/rx.py"),
        Path("receptor/recibir.py"),
        Path("receptor/README.md"),
        Path("receptor/requirements.txt"),
        Path("data/source_image.png"),
        Path("data/original_text.txt"),
        Path("histogrammacanalrojo.jpg"),
        Path("histogrammacanalverde.jpg"),
        Path("histogrammacanalazul.jpg"),
    ),
}


def main() -> int:
    """Comprime solo los archivos necesarios para cada extremo del enlace."""

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for archive_name, relative_paths in PACKAGES.items():
        archive_path = OUTPUT / archive_name
        with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            for relative_path in relative_paths:
                source = ROOT / relative_path
                if not source.is_file():
                    raise FileNotFoundError(f"Falta el archivo requerido: {source}")
                archive.write(source, relative_path.as_posix())
        print(f"Paquete creado: {archive_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
