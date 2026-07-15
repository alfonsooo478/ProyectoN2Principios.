# -*- coding: utf-8 -*-
"""Graba una serie de transmisiones acústicas reales en WAV independientes."""

import argparse
import sys
import time
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.audio_io import record_audio, save_wav  # noqa: E402
from src.rx import AcousticFSKConfig  # noqa: E402


def parse_args() -> argparse.Namespace:
    """Lee cantidad, duración, pausas y carpeta de las grabaciones reales."""

    parser = argparse.ArgumentParser(description="Graba las 21 repeticiones del experimento real.")
    parser.add_argument("--out", type=Path, default=Path("results/real_audio/recordings"))
    parser.add_argument("--repetitions", type=int, default=21)
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument(
        "--auto",
        action="store_true",
        help="No espera Enter entre repeticiones; deja una pausa fija.",
    )
    parser.add_argument("--pause", type=float, default=5.0, help="Pausa en modo --auto.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Permite reemplazar WAV existentes de forma explícita.",
    )
    return parser.parse_args()


def main() -> int:
    """Graba cada repetición real y la conserva como un WAV independiente."""

    args = parse_args()
    if args.repetitions < 1:
        raise ValueError("--repetitions debe ser al menos 1")
    if args.pause < 0:
        raise ValueError("--pause no puede ser negativa")
    config = AcousticFSKConfig()
    duration = args.duration
    if duration is None:
        duration = (
            config.pre_silence
            + config.preamble_duration
            + 2 * config.marker_gap
            + config.nominal_payload_slots * config.slot_samples / config.fs
            + config.end_marker_duration
            + config.post_silence
            + 3.0
        )
    if duration <= 0:
        raise ValueError("--duration debe ser positiva")
    args.out.mkdir(parents=True, exist_ok=True)
    targets = [args.out / f"rx_{rep:02d}.wav" for rep in range(1, args.repetitions + 1)]
    existing = [path for path in targets if path.exists()]
    if existing and not args.overwrite:
        raise FileExistsError(
            "Ya existen grabaciones que serían reemplazadas: "
            + ", ".join(path.name for path in existing)
            + ". Use otra carpeta o agregue --overwrite de forma consciente."
        )

    print(f"Se grabarán {args.repetitions} WAV de {duration:.2f} s a {config.fs} Hz.")
    print("Inicie la reproducción TX inmediatamente después de comenzar cada grabación.")
    for rep in range(1, args.repetitions + 1):
        if args.auto:
            if rep > 1:
                print(f"Pausa de {args.pause:.1f} s...")
                time.sleep(args.pause)
        else:
            input(f"Repetición {rep:02d}: prepare el transmisor y presione Enter para grabar...")
        print(f"Grabando repetición {rep:02d}/{args.repetitions:02d}...")
        audio = record_audio(duration, config.fs)
        peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
        clipped_percent = float(np.mean(np.abs(audio) >= 0.999) * 100.0) if len(audio) else 0.0
        print(f"Nivel pico: {peak:.3f}; muestras saturadas: {clipped_percent:.4f}%")
        if clipped_percent > 0:
            print("ADVERTENCIA: hay clipping; reduzca el volumen antes de continuar.")
        target = targets[rep - 1]
        save_wav(target, audio, config.fs)
        print(f"Guardado: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
