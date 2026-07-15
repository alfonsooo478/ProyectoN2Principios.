# -*- coding: utf-8 -*-
"""Ejecuta el loopback simulado completo del Proyecto 2 EL4112."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analysis import (  # noqa: E402
    run_simulated_repetitions,
    summarize_metrics,
    write_run_artifacts,
)
from src.tx import (  # noqa: E402
    AcousticFSKConfig,
    OFFICIAL_TEXT,
    build_transmit_frame,
    load_image_rgb,
)


def parse_args() -> argparse.Namespace:
    """Lee parámetros reproducibles del canal simulado y sus rutas."""

    parser = argparse.ArgumentParser(
        description="Loopback FDM/M-FSK con ruido, reverberacion y drift de reloj."
    )
    parser.add_argument("--image", type=Path, default=Path("data/source_image.png"))
    parser.add_argument("--out", type=Path, default=Path("results/loopback_sim"))
    parser.add_argument("--repetitions", type=int, default=21)
    parser.add_argument("--snr-db", type=float, default=34.0)
    parser.add_argument("--drift-ppm", type=float, default=25.0)
    parser.add_argument("--seed", type=int, default=4112)
    return parser.parse_args()


def main() -> int:
    """Ejecuta las repeticiones simuladas y guarda todos los artefactos."""

    args = parse_args()
    config = AcousticFSKConfig()
    image = load_image_rgb(args.image, config)
    tx = build_transmit_frame(image, OFFICIAL_TEXT, config)

    rows, rx = run_simulated_repetitions(
        tx,
        config,
        repetitions=args.repetitions,
        seed=args.seed,
        snr_db=args.snr_db,
        drift_ppm_abs=args.drift_ppm,
    )
    paths = write_run_artifacts(args.out, tx, rx, rows, config)
    summary = summarize_metrics(rows)

    config_payload = asdict(config)
    config_payload["transmitted_text"] = OFFICIAL_TEXT
    config_payload["frequencies_hz"] = {
        key: list(value) for key, value in config.frequencies_hz.items()
    }
    with (args.out / "config.json").open("w", encoding="utf-8") as f:
        json.dump(config_payload, f, ensure_ascii=False, indent=2)

    max_pixel_errors = max(row["errors_pixel_any"] for row in rows)
    max_text_character_errors = max(row["text_character_errors"] for row in rows)
    perfect = max_pixel_errors == 0 and max_text_character_errors == 0

    print("=== Proyecto 2 EL4112: loopback simulado ===")
    print(f"Imagen usada: {args.image}")
    print(f"Repeticiones: {args.repetitions}")
    print(f"Duracion trama TX: {tx.frame_duration_s:.2f} s")
    print(f"Bits utiles transmitidos: {tx.info_bits}")
    print(f"Tasa efectiva nominal: {tx.info_bits / tx.frame_duration_s:.2f} bit/s")
    print(f"Tasa efectiva nominal media: {summary['effective_bps_mean']:.2f} bit/s")
    print(f"Error maximo imagen (pixeles): {max_pixel_errors:.0f}")
    print(f"Error maximo texto (caracteres): {max_text_character_errors:.0f}")
    print(f"Texto RX ultima repeticion: {rx.text}")
    print(f"Reconstruccion perfecta en todas las repeticiones: {perfect}")
    print("Artefactos guardados:")
    for name, path in paths.items():
        print(f"  {name}: {path}")
    print(f"  config: {args.out / 'config.json'}")
    return 0 if perfect else 2


if __name__ == "__main__":
    raise SystemExit(main())
