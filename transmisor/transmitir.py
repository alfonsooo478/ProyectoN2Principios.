# -*- coding: utf-8 -*-
"""Codifica la imagen y el texto oficiales como una trama acústica FDM/4-FSK.

Este es el único programa que debe ejecutar el computador transmisor. Genera
un WAV reproducible y, con ``--reproducir``, lo envía por el parlante.
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.audio_io import play_audio, save_wav  # noqa: E402
from src.tx import (  # noqa: E402
    AcousticFSKConfig,
    OFFICIAL_TEXT,
    build_transmit_frame,
    load_image_rgb,
)


def parse_args() -> argparse.Namespace:
    """Lee la imagen, las rutas de salida y si se usará el parlante."""

    parser = argparse.ArgumentParser(
        description="Codifica imagen y texto en audio audible FDM/4-FSK."
    )
    parser.add_argument("--imagen", type=Path, default=Path("data/source_image.png"))
    parser.add_argument(
        "--wav", type=Path, default=Path("results/real_audio/tx_frame.wav")
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=Path("results/real_audio/tx_metadata.json"),
    )
    parser.add_argument(
        "--reproducir",
        action="store_true",
        help="Reproduce la trama por el parlante después de guardarla.",
    )
    return parser.parse_args()


def main() -> int:
    """Construye la trama, guarda el WAV y opcionalmente lo reproduce."""

    args = parse_args()
    config = AcousticFSKConfig()

    # 1. Carga exactamente la imagen RGB de 20 x 20 solicitada.
    image = load_image_rgb(args.imagen, config)

    # 2. Convierte los canales R, G, B y el texto en tonos 4-FSK simultáneos.
    tx = build_transmit_frame(image, OFFICIAL_TEXT, config)

    # 3. Guarda el audio y los parámetros necesarios para documentar la prueba.
    save_wav(args.wav, tx.audio, config.fs)
    metadata = {
        "text": OFFICIAL_TEXT,
        "config": asdict(config),
        "n_slots": tx.n_slots,
        "info_bits": tx.info_bits,
        "frame_duration_s": tx.frame_duration_s,
        "effective_bps": tx.info_bits / tx.frame_duration_s,
        "bit_lengths": tx.bit_lengths,
        "active_symbol_counts": tx.active_symbol_counts,
    }
    metadata["config"]["frequencies_hz"] = {
        channel: list(frequencies)
        for channel, frequencies in config.frequencies_hz.items()
    }
    args.metadata.parent.mkdir(parents=True, exist_ok=True)
    args.metadata.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Audio transmisor: {args.wav}")
    print(f"Duración: {tx.frame_duration_s:.4f} s de un máximo de 100 s")
    print(f"Información útil: {tx.info_bits} bits")
    print(f"Tasa efectiva: {tx.info_bits / tx.frame_duration_s:.3f} bit/s")

    # 4. El parlante convierte el WAV en la señal acústica que oye el receptor.
    if args.reproducir:
        print("Reproduciendo. El receptor debe estar grabando ahora...")
        play_audio(tx.audio, config.fs)
    else:
        print("WAV generado. Use --reproducir para enviarlo por el parlante.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
