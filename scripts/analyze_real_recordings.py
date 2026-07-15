# -*- coding: utf-8 -*-
"""Consolida las grabaciones acústicas reales y genera la estadística final.

Ejemplo:
    python scripts/analyze_real_recordings.py results/real_audio/recordings/*.wav
"""

import argparse
import glob
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analysis import (  # noqa: E402
    compute_error_metrics,
    plot_energy_margins,
    plot_error_histograms,
    plot_source_and_reconstruction,
    plot_source_color_histograms,
    save_metrics_csv,
    save_summary_json,
    summarize_metrics,
)
from src.audio_io import load_wav  # noqa: E402
from src.rx import AcousticFSKConfig, decode_received_audio  # noqa: E402
from src.tx import OFFICIAL_TEXT, build_transmit_frame, load_image_rgb  # noqa: E402


def parse_args() -> argparse.Namespace:
    """Lee las grabaciones y rutas de salida indicadas por línea de comandos."""

    parser = argparse.ArgumentParser(
        description="Decodifica y resume las 21 grabaciones acústicas reales."
    )
    parser.add_argument("recordings", nargs="+", type=Path, help="Archivos WAV recibidos.")
    parser.add_argument("--image", type=Path, default=Path("data/source_image.png"))
    parser.add_argument(
        "--out", type=Path, default=Path("results/real_audio/experiment_21")
    )
    return parser.parse_args()


def failed_metrics(tx, config: AcousticFSKConfig, recording_duration_s: float) -> dict[str, float]:
    """Cuenta una trama no decodificable como error completo y la marca aparte."""

    pixels = config.image_size[0] * config.image_size[1]
    text_chars = len(tx.text)
    text_bits = len(tx.text.encode("utf-8")) * 8
    row: dict[str, float] = {}
    for channel in ("R", "G", "B"):
        row[f"errors_{channel}"] = float(pixels)
        row[f"ser_pixel_{channel}"] = 1.0
        row[f"bit_errors_{channel}"] = float(pixels * 8)
        row[f"bit_error_rate_{channel}"] = 1.0
        row[f"symbol_errors_{channel}"] = float(tx.active_symbol_counts[channel])
        row[f"symbol_error_rate_{channel}"] = 1.0
    row.update(
        {
            "errors_pixel_any": float(pixels),
            "pixel_error_rate_image": 1.0,
            "text_symbol_errors": float(tx.active_symbol_counts["TXT"]),
            "text_symbol_error_rate": 1.0,
            "text_character_errors": float(text_chars),
            "text_character_error_rate": 1.0,
            "text_bit_errors": float(text_bits),
            "text_bit_error_rate": 1.0,
            "text_ok": 0.0,
            "info_bits": float(tx.info_bits),
            "tx_duration_s": float(tx.frame_duration_s),
            "recording_duration_s": float(recording_duration_s),
            "effective_bps": float(tx.info_bits / tx.frame_duration_s),
            "payload_bps": float(
                tx.info_bits / (tx.n_slots * config.slot_samples / config.fs)
            ),
            "preamble_score": 0.0,
            "end_marker_score": 0.0,
            "effective_slot_samples": float(config.slot_samples),
        }
    )
    return row


def main() -> int:
    """Decodifica los WAV reales y genera métricas y gráficos consolidados."""

    args = parse_args()
    expanded: list[Path] = []
    for item in args.recordings:
        if item.is_dir():
            expanded.extend(item.glob("*.wav"))
        elif any(token in str(item) for token in ("*", "?", "[")):
            expanded.extend(Path(match) for match in glob.glob(str(item)))
        else:
            expanded.append(item)
    paths = sorted({path.resolve() for path in expanded})
    if not paths:
        raise FileNotFoundError("No se encontraron grabaciones WAV en las rutas indicadas.")
    missing = [path for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("No existen: " + ", ".join(str(path) for path in missing))

    config = AcousticFSKConfig()
    image = load_image_rgb(args.image, config)
    tx = build_transmit_frame(image, OFFICIAL_TEXT, config)
    args.out.mkdir(parents=True, exist_ok=True)
    decoded_dir = args.out / "decoded"
    decoded_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    last_success = None
    for rep, wav_path in enumerate(paths, start=1):
        recording_duration = 0.0
        try:
            fs, audio = load_wav(wav_path)
            recording_duration = len(audio) / fs
            if fs != config.fs:
                raise ValueError(f"fs={fs} Hz; se requieren {config.fs} Hz")
            rx = decode_received_audio(audio, config)
            row = compute_error_metrics(
                tx, rx, config, received_duration_s=recording_duration
            )
            row.update(
                {
                    "rep": float(rep),
                    "recording": wav_path.name,
                    "decode_ok": 1.0,
                    "frame_error": float(row["text_ok"] == 0 or row["errors_pixel_any"] > 0),
                    "failure": "",
                }
            )
            Image.fromarray(rx.image, "RGB").save(decoded_dir / f"rep_{rep:02d}_image.png")
            (decoded_dir / f"rep_{rep:02d}_text.txt").write_text(rx.text, encoding="utf-8")
            last_success = rx
            print(
                f"[{rep:02d}/{len(paths):02d}] OK {wav_path.name}: "
                f"pix={int(row['errors_pixel_any'])}, chars={int(row['text_character_errors'])}"
            )
        except Exception as exc:  # registra fallos de sincronía/formato sin ocultarlos
            row = failed_metrics(tx, config, recording_duration)
            row.update(
                {
                    "rep": float(rep),
                    "recording": wav_path.name,
                    "decode_ok": 0.0,
                    "frame_error": 1.0,
                    "failure": f"{type(exc).__name__}: {exc}",
                }
            )
            print(f"[{rep:02d}/{len(paths):02d}] FALLA {wav_path.name}: {row['failure']}")
        rows.append(row)

    save_metrics_csv(args.out / "metrics_real.csv", rows)
    plot_error_histograms(args.out / "error_histograms_real.png", rows)
    plot_source_color_histograms(args.out / "source_color_histograms.png", tx.image)
    summary = summarize_metrics(rows)
    summary.update(
        {
            "recordings": float(len(rows)),
            "successful_decodes": float(sum(row["decode_ok"] for row in rows)),
            "failed_decodes": float(sum(1.0 - row["decode_ok"] for row in rows)),
            "frame_error_rate": float(sum(row["frame_error"] for row in rows) / len(rows)),
            "results_type": "real_acoustic_measurements",
        }
    )
    save_summary_json(args.out / "summary_real.json", summary)

    if last_success is not None:
        plot_source_and_reconstruction(
            args.out / "reconstruction_last_success.png", tx.image, last_success.image
        )
        plot_energy_margins(args.out / "energy_margins_last_success.png", last_success, tx)

    print(f"Resumen real: {args.out / 'summary_real.json'}")
    print(f"Métricas por repetición: {args.out / 'metrics_real.csv'}")
    if len(rows) != 21:
        print(f"ADVERTENCIA: se analizaron {len(rows)} grabaciones; el objetivo exacto es 21.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
