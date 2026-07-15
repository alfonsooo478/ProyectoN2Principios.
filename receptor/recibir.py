# -*- coding: utf-8 -*-
"""Graba una transmisión FDM/4-FSK y reconstruye su imagen y su texto.

Este es el único programa que debe ejecutar el computador receptor. Puede
grabar y decodificar en una sola operación o procesar un WAV ya existente.
"""

import argparse
import csv
import json
import sys
from itertools import zip_longest
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.audio_io import load_wav, record_audio, save_wav  # noqa: E402
from src.rx import (  # noqa: E402
    AcousticFSKConfig,
    combine_rx_results,
    decode_received_audio,
)


DEFAULT_WAV = Path("results/receptor/rx_recording.wav")
DEFAULT_OUT = Path("results/receptor/decoded")


def save_color_histograms(image: np.ndarray, out_dir: Path) -> list[Path]:
    """Guarda un histograma de intensidades por cada canal RGB recibido."""

    channel_specs = (
        (0, "rojo", "#ff0000"),
        (1, "verde", "#008000"),
        (2, "azul", "#0000ff"),
    )
    height, width = image.shape[:2]
    bins = np.linspace(-0.5, 255.5, 21)
    paths = []
    for channel_index, channel_name, color in channel_specs:
        path = out_dir / f"histograma_canal_{channel_name}.png"
        fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
        ax.hist(
            image[..., channel_index].ravel(),
            bins=bins,
            color=color,
            edgecolor="black",
        )
        ax.set_title(
            f"Histograma de canal {channel_name} para imagen recibida "
            f"de {width}x{height}"
        )
        ax.set_xlabel("Valor del pixel")
        ax.set_ylabel("Frecuencia")
        ax.set_xlim(-1, 256)
        fig.savefig(path, dpi=180)
        plt.close(fig)
        paths.append(path)
    return paths


def add_recording_options(parser: argparse.ArgumentParser) -> None:
    """Añade las opciones comunes de captura desde el micrófono."""

    parser.add_argument("--wav", type=Path, default=DEFAULT_WAV)
    parser.add_argument(
        "--duracion",
        type=float,
        default=105.0,
        help="Segundos de grabación; 105 s deja margen para iniciar el transmisor.",
    )


def parse_args() -> argparse.Namespace:
    """Define los modos escuchar, grabar y decodificar."""

    parser = argparse.ArgumentParser(
        description="Graba y decodifica audio audible FDM/4-FSK."
    )
    commands = parser.add_subparsers(dest="command")

    listen = commands.add_parser(
        "escuchar", help="Graba desde el micrófono y decodifica al terminar."
    )
    add_recording_options(listen)
    listen.add_argument("--salida", type=Path, default=DEFAULT_OUT)
    listen.add_argument(
        "--repeticiones",
        type=int,
        default=None,
        help="Cantidad de transmisiones a grabar (recomendado: 21).",
    )
    listen.add_argument(
        "--imagen-original",
        type=Path,
        default=Path("data/source_image.png"),
        help="Imagen original 20x20 para medir error (incluida en el ZIP).",
    )
    listen.add_argument(
        "--texto-original",
        type=Path,
        default=Path("data/original_text.txt"),
        help="TXT original para medir error (incluido en el ZIP).",
    )

    record = commands.add_parser("grabar", help="Solo guarda el audio del micrófono.")
    add_recording_options(record)

    decode = commands.add_parser("decodificar", help="Decodifica un WAV ya grabado.")
    decode.add_argument("wav", type=Path)
    decode.add_argument("--salida", type=Path, default=DEFAULT_OUT)
    return parser.parse_args()


def record_wav(path: Path, duration_s: float, config: AcousticFSKConfig) -> None:
    """Captura audio mono a 44,1 kHz y lo guarda como WAV PCM."""

    if duration_s <= 0:
        raise ValueError("La duración de grabación debe ser positiva.")
    print(f"Grabando {duration_s:.1f} s. Reproduzca el transmisor ahora...")
    audio = record_audio(duration_s, config.fs)
    save_wav(path, audio, config.fs)
    print(f"Grabación guardada: {path}")


def save_rx(rx, out_dir: Path, fs: int, recording_duration_s: float, *, attempts=1) -> None:
    """Guarda una reconstruccion individual o el consenso de varias tomas."""

    out_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rx.image, "RGB").save(out_dir / "rx_image.png")
    histogram_paths = save_color_histograms(rx.image, out_dir)
    (out_dir / "rx_text.txt").write_text(rx.text, encoding="utf-8")
    config = AcousticFSKConfig()
    info_bits = 3 * config.image_size[0] * config.image_size[1] * 8 + 8 + len(rx.text.encode("utf-8")) * 8
    frame_duration = (
        config.pre_silence + config.preamble_duration + 2 * config.marker_gap
        + config.nominal_payload_slots * config.slot_samples / config.fs
        + config.end_marker_duration + config.post_silence
    )
    summary = {
        "rx_text": rx.text,
        "sample_rate_hz": fs,
        "recording_duration_s": recording_duration_s,
        "combined_recordings": attempts,
        "information_bits": info_bits,
        "transmission_duration_s": frame_duration,
        "effective_bps": info_bits / frame_duration,
        "preamble_score": rx.sync.preamble_score,
        "end_marker_score": rx.sync.end_marker_score,
        "effective_slot_samples": rx.sync.effective_slot_samples,
        "color_histograms": [path.name for path in histogram_paths],
    }
    (out_dir / "decode_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def decode_wav(path: Path, out_dir: Path, config: AcousticFSKConfig):
    """Detecta los tonos del WAV y guarda la imagen, el texto y la sincronía."""

    fs, audio = load_wav(path)
    if fs != config.fs:
        raise ValueError(
            f"El WAV usa {fs} Hz y el receptor requiere {config.fs} Hz."
        )

    # El receptor encuentra el preámbulo y clasifica cada tono por energía FFT.
    rx = decode_received_audio(audio, config)
    save_rx(rx, out_dir, fs, len(audio) / fs)
    print(f"Imagen reconstruida: {out_dir / 'rx_image.png'}")
    print(f"Histogramas RGB: {out_dir / 'histograma_canal_[rojo|verde|azul].png'}")
    print(f"Texto reconstruido: {out_dir / 'rx_text.txt'}")
    print(f"Contenido: {rx.text}")
    return rx


def save_experiment_metrics(out_dir: Path, results, image_path: Path | None, text_path: Path | None) -> None:
    """Calcula tasas e histogramas cuando se entregan los originales."""

    if image_path is None and text_path is None:
        print("Sin originales: se genero consenso, pero no una tasa de error verificable.")
        return
    original_image = None
    if image_path is not None:
        original_image = np.asarray(Image.open(image_path).convert("RGB"), dtype=np.uint8)
        if original_image.shape != results[0].image.shape:
            raise ValueError("La imagen original debe ser RGB de 20x20 pixeles.")
    original_text = text_path.read_text(encoding="utf-8").rstrip("\r\n") if text_path else None
    rows = []
    for index, rx in enumerate(results, 1):
        row = {"repeticion": index}
        if original_image is not None:
            pixel_errors = int(np.any(original_image != rx.image, axis=2).sum())
            row.update(errores_pixel=pixel_errors, tasa_error_pixel=pixel_errors / original_image.shape[0] / original_image.shape[1])
        if original_text is not None:
            errors = sum(a != b for a, b in zip_longest(original_text, rx.text, fillvalue=None))
            row.update(errores_texto=errors, tasa_error_simbolo=errors / max(len(original_text), len(rx.text), 1))
        rows.append(row)
    keys = list(rows[0])
    with (out_dir / "metricas_repeticiones.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    histogram_keys = [(key, title) for key, title in (
        ("errores_pixel", "Errores de pixel por transmision"),
        ("errores_texto", "Errores de simbolo de texto por transmision"),
    ) if key in rows[0]]
    fig, axes = plt.subplots(1, len(histogram_keys), figsize=(5 * len(histogram_keys), 4), squeeze=False)
    for ax, (key, title) in zip(axes.ravel(), histogram_keys):
        values = [row[key] for row in rows]
        ax.hist(values, bins=max(1, min(10, len(set(values)))), edgecolor="black")
        ax.set(title=title, xlabel="cantidad de errores", ylabel="frecuencia")
    fig.tight_layout()
    fig.savefig(out_dir / "histogramas_error.png", dpi=180)
    plt.close(fig)
    print(f"Metricas: {out_dir / 'metricas_repeticiones.csv'}")
    print(f"Histogramas de error: {out_dir / 'histogramas_error.png'}")


def main() -> int:
    """Ejecuta la captura, la decodificación o ambas según el subcomando."""

    args = parse_args()
    config = AcousticFSKConfig()
    command = args.command or "escuchar"

    if command == "escuchar":
        wav = getattr(args, "wav", DEFAULT_WAV)
        duration = getattr(args, "duracion", 105.0)
        out_dir = getattr(args, "salida", DEFAULT_OUT)
        repetitions = args.repeticiones
        if repetitions is None:
            if sys.stdin.isatty():
                answer = input("Cantidad de transmisiones a grabar [21]: ").strip()
                repetitions = int(answer) if answer else 21
            else:
                repetitions = 1
        if repetitions < 1:
            raise ValueError("--repeticiones debe ser al menos 1.")
        decoded = []
        total_duration = 0.0
        recordings_dir = wav.parent / f"{wav.stem}_repeticiones"
        recordings_dir.mkdir(parents=True, exist_ok=True)
        for rep in range(1, repetitions + 1):
            if rep > 1 and sys.stdin.isatty():
                input(f"Prepare la transmision {rep}/{repetitions} y presione Enter...")
            current_wav = recordings_dir / f"rx_{rep:02d}.wav"
            print(f"\n=== Grabacion {rep}/{repetitions}: {duration:.1f} s ===")
            record_wav(current_wav, duration, config)
            try:
                rx = decode_wav(current_wav, out_dir / "individuales" / f"rep_{rep:02d}", config)
                decoded.append(rx)
                total_duration += duration
            except Exception as exc:
                print(f"ADVERTENCIA: la repeticion {rep} no pudo decodificarse: {exc}")
        if not decoded:
            raise RuntimeError("Ninguna grabacion pudo decodificarse.")
        consensus = combine_rx_results(decoded, config)
        save_rx(consensus, out_dir, config.fs, total_duration, attempts=len(decoded))
        save_experiment_metrics(out_dir, decoded, args.imagen_original, args.texto_original)
        print(f"\nConsenso final con {len(decoded)}/{repetitions} tomas validas: {out_dir / 'rx_image.png'}")
        print(f"Histogramas RGB del consenso: {out_dir / 'histograma_canal_[rojo|verde|azul].png'}")
        print(f"Texto final: {consensus.text}")
    elif command == "grabar":
        record_wav(args.wav, args.duracion, config)
    elif command == "decodificar":
        decode_wav(args.wav, args.salida, config)
    else:
        raise ValueError(f"Modo no reconocido: {command}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
