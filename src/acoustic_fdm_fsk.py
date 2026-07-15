# -*- coding: utf-8 -*-
"""Sistema FDM/M-FSK no coherente para transmision acustica digital.

El modulo implementa el transmisor, un canal acustico simulado, el receptor
offline y las metricas pedidas para el Proyecto 2 de EL4112.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Mapping, Optional, Tuple
import csv
import json
from itertools import zip_longest

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy import fft
from scipy.io import wavfile
from scipy.signal import chirp, fftconvolve, spectrogram, windows


CHANNELS: Tuple[str, ...] = ("R", "G", "B", "TXT")
COLOR_CHANNELS: Tuple[str, ...] = ("R", "G", "B")
TEXT_LENGTH_HEADER_BYTES = 1
GRAY_TO_TONE = np.array([0, 1, 3, 2], dtype=np.int16)
TONE_TO_GRAY = np.empty_like(GRAY_TO_TONE)
TONE_TO_GRAY[GRAY_TO_TONE] = np.arange(len(GRAY_TO_TONE), dtype=np.int16)


# ---------------------------------------------------------------------------
# CONFIGURACIÓN Y RESULTADOS COMPARTIDOS POR TRANSMISOR Y RECEPTOR
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AcousticFSKConfig:
    """Parametros del enlace acustico FDM/M-FSK.

    Todos los parametros criticos estan centralizados aqui para facilitar los
    ajustes empiricos con parlante y microfono reales.
    """

    fs: int = 44_100
    M: int = 4
    symbol_duration: float = 0.050
    guard_duration: float = 0.006
    pre_silence: float = 0.35
    post_silence: float = 0.35
    marker_gap: float = 0.30
    preamble_duration: float = 0.80
    end_marker_duration: float = 0.45
    chirp_low_hz: float = 600.0
    chirp_high_hz: float = 8_600.0
    amplitude: float = 0.88
    analysis_fraction: float = 0.82
    marker_threshold: float = 0.22
    fft_size: int = 4096
    image_size: Tuple[int, int] = (20, 20)
    frequencies_hz: Mapping[str, Tuple[float, ...]] = field(
        default_factory=lambda: {
            "R": (760.0, 1_040.0, 1_320.0, 1_600.0),
            "G": (2_520.0, 2_800.0, 3_080.0, 3_360.0),
            "B": (4_360.0, 4_640.0, 4_920.0, 5_200.0),
            "TXT": (6_560.0, 6_840.0, 7_120.0, 7_400.0),
        }
    )

    @property
    def bits_per_symbol(self) -> int:
        """Devuelve los bits representados por cada símbolo M-FSK."""

        return int(np.log2(self.M))

    @property
    def active_samples(self) -> int:
        """Calcula las muestras útiles de tono en cada símbolo."""

        return int(round(self.symbol_duration * self.fs))

    @property
    def guard_samples(self) -> int:
        """Calcula las muestras de guarda temporal de cada slot."""

        return int(round(self.guard_duration * self.fs))

    @property
    def slot_samples(self) -> int:
        """Devuelve las muestras totales de un slot, incluida la guarda."""

        return self.active_samples + self.guard_samples

    @property
    def nominal_payload_slots(self) -> int:
        """Calcula los slots fijos a partir de un plano RGB completo."""

        image_bits = self.image_size[0] * self.image_size[1] * 8
        return int(np.ceil(image_bits / self.bits_per_symbol))

    def validate(self) -> None:
        """Valida consistencia física y numérica de los parámetros."""

        if self.M != 4:
            raise ValueError("Esta implementacion usa M=4 y mapeo Gray de 2 bits.")
        if not isinstance(self.fs, (int, np.integer)) or self.fs <= 0:
            raise ValueError("fs debe ser un entero positivo.")
        durations = {
            "symbol_duration": self.symbol_duration,
            "guard_duration": self.guard_duration,
            "pre_silence": self.pre_silence,
            "post_silence": self.post_silence,
            "marker_gap": self.marker_gap,
            "preamble_duration": self.preamble_duration,
            "end_marker_duration": self.end_marker_duration,
        }
        if not all(np.isfinite(value) for value in durations.values()):
            raise ValueError("Todas las duraciones deben ser finitas.")
        if self.symbol_duration <= 0 or self.preamble_duration <= 0 or self.end_marker_duration <= 0:
            raise ValueError("Símbolo y marcadores deben tener duración positiva.")
        if any(
            durations[name] < 0
            for name in ("guard_duration", "pre_silence", "post_silence", "marker_gap")
        ):
            raise ValueError("Guardas, separaciones y silencios no pueden ser negativos.")
        if not 0 < self.amplitude <= 1:
            raise ValueError("amplitude debe pertenecer al intervalo (0, 1].")
        if not 0 < self.analysis_fraction <= 1:
            raise ValueError("analysis_fraction debe pertenecer al intervalo (0, 1].")
        if not 0 < self.marker_threshold <= 1:
            raise ValueError("marker_threshold debe pertenecer al intervalo (0, 1].")
        if (
            len(self.image_size) != 2
            or any(not isinstance(value, (int, np.integer)) for value in self.image_size)
            or any(value <= 0 for value in self.image_size)
        ):
            raise ValueError("image_size debe contener ancho y alto enteros positivos.")
        if not isinstance(self.fft_size, (int, np.integer)) or self.fft_size <= 0:
            raise ValueError("fft_size debe ser un entero positivo.")
        if self.fft_size < self.active_samples:
            raise ValueError("fft_size debe ser mayor o igual que active_samples.")
        nyquist = self.fs / 2.0
        if not np.isfinite(self.chirp_low_hz) or not np.isfinite(self.chirp_high_hz):
            raise ValueError("Las frecuencias del chirp deben ser finitas.")
        if not 0 < self.chirp_low_hz < self.chirp_high_hz < nyquist:
            raise ValueError("El chirp debe ser creciente y quedar estrictamente bajo Nyquist.")

        occupied_tones: list[float] = []
        orthogonal_spacing_hz = 1.0 / self.symbol_duration
        for channel in CHANNELS:
            if channel not in self.frequencies_hz:
                raise ValueError(f"Falta definir la subbanda {channel}.")
            freqs = tuple(float(f) for f in self.frequencies_hz[channel])
            if len(freqs) != self.M:
                raise ValueError(f"El canal {channel} debe tener {self.M} tonos.")
            if not all(np.isfinite(freq) for freq in freqs):
                raise ValueError(f"Los tonos de {channel} deben ser finitos.")
            if tuple(sorted(freqs)) != freqs or len(set(freqs)) != len(freqs):
                raise ValueError(f"Los tonos de {channel} deben ser crecientes y no repetidos.")
            if min(freqs) < 500 or max(freqs) > 9_000:
                raise ValueError(f"El canal {channel} queda fuera de 500-9000 Hz.")
            if max(freqs) >= nyquist:
                raise ValueError(f"El canal {channel} viola Nyquist para fs={self.fs} Hz.")
            for spacing in np.diff(freqs):
                multiple = spacing / orthogonal_spacing_hz
                if not np.isclose(multiple, round(multiple), atol=1e-8):
                    raise ValueError(
                        f"Separacion no ortogonal en {channel}: {spacing:g} Hz no es multiplo "
                        f"de 1/Ts={orthogonal_spacing_hz:g} Hz."
                    )
            occupied_tones.extend(freqs)
        if len(set(occupied_tones)) != len(occupied_tones):
            raise ValueError("No se pueden reutilizar tonos entre canales FDM.")


@dataclass
class TxBundle:
    """Resultado del transmisor."""

    audio: np.ndarray
    image: np.ndarray
    text: str
    symbol_streams: Dict[str, np.ndarray]
    active_symbol_counts: Dict[str, int]
    bit_lengths: Dict[str, int]
    n_slots: int
    info_bits: int
    frame_duration_s: float


@dataclass
class SyncInfo:
    """Informacion de sincronizacion estimada por el receptor."""

    preamble_start: int
    preamble_score: float
    payload_start: int
    end_marker_start: Optional[int]
    end_marker_score: Optional[float]
    effective_slot_samples: float


@dataclass
class RxResult:
    """Resultado decodificado por el receptor."""

    image: np.ndarray
    text: str
    symbol_streams: Dict[str, np.ndarray]
    bit_streams: Dict[str, np.ndarray]
    energies: Dict[str, np.ndarray]
    sync: SyncInfo


# ---------------------------------------------------------------------------
# CONVERSIONES BINARIAS COMPARTIDAS
# ---------------------------------------------------------------------------


def samples(seconds: float, fs: int) -> int:
    """Convierte segundos a muestras enteras."""

    return int(round(seconds * fs))


def load_image_rgb(path: Path, config: AcousticFSKConfig) -> np.ndarray:
    """Carga la imagen oficial RGB sin inventarla ni remuestrearla.

    El enunciado exige los píxeles originales 20x20. Generar un patrón sustituto
    o redimensionar una captura del PDF alteraría sus valores y las métricas.
    """

    if not path.exists():
        raise FileNotFoundError(
            f"No existe la imagen oficial: {path}. Copie el PNG 20x20 de u-cursos; "
            "el programa no genera ni reconstruye píxeles de reemplazo."
        )

    image = Image.open(path).convert("RGB")
    expected_size = config.image_size
    if image.size != expected_size:
        raise ValueError(
            f"La imagen debe medir exactamente {expected_size[0]}x{expected_size[1]} píxeles; "
            f"{path} mide {image.size[0]}x{image.size[1]}."
        )
    return np.asarray(image, dtype=np.uint8)


def bytes_to_bits(data: bytes) -> np.ndarray:
    """Convierte bytes a un arreglo de bits uint8."""

    if len(data) == 0:
        return np.zeros(0, dtype=np.uint8)
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8))


def bits_to_bytes(bits: np.ndarray) -> bytes:
    """Convierte un arreglo de bits a bytes, truncando al ultimo byte completo."""

    usable = (len(bits) // 8) * 8
    if usable == 0:
        return b""
    return np.packbits(bits[:usable].astype(np.uint8)).tobytes()


def bits_to_fsk_symbols(bits: np.ndarray, config: AcousticFSKConfig) -> np.ndarray:
    """Empaqueta bits en simbolos M-FSK usando orden Gray sobre los tonos."""

    bps = config.bits_per_symbol
    pad = (-len(bits)) % bps
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, dtype=np.uint8)])
    groups = bits.reshape(-1, bps)
    binary_symbols = groups.dot(1 << np.arange(bps - 1, -1, -1))
    return GRAY_TO_TONE[binary_symbols].astype(np.int16)


def fsk_symbols_to_bits(symbols: np.ndarray, config: AcousticFSKConfig) -> np.ndarray:
    """Demapea indices de tono FSK a bits usando el inverso del mapeo Gray."""

    bps = config.bits_per_symbol
    tone_symbols = np.asarray(symbols, dtype=np.int16)
    if np.any((tone_symbols < 0) | (tone_symbols >= len(TONE_TO_GRAY))):
        raise ValueError("Los símbolos FSK deben ser índices de tono entre 0 y 3.")
    binary_symbols = TONE_TO_GRAY[tone_symbols]
    out = np.zeros((len(binary_symbols), bps), dtype=np.uint8)
    for bit_index in range(bps):
        shift = bps - 1 - bit_index
        out[:, bit_index] = (binary_symbols >> shift) & 1
    return out.reshape(-1)


def image_to_channel_bits(image: np.ndarray) -> Dict[str, np.ndarray]:
    """Separa una imagen RGB en bits independientes por canal de color."""

    if image.ndim != 3 or image.shape[-1] != 3:
        raise ValueError("La imagen debe tener forma (alto, ancho, 3).")
    bits: Dict[str, np.ndarray] = {}
    for idx, channel in enumerate(COLOR_CHANNELS):
        bits[channel] = np.unpackbits(image[..., idx].reshape(-1))
    return bits


def reconstruct_image_from_bits(
    bits_by_channel: Mapping[str, np.ndarray],
    config: AcousticFSKConfig,
) -> np.ndarray:
    """Reconstruye la imagen RGB 20x20 desde los bits decodificados."""

    width, height = config.image_size
    n_pixels = width * height
    image = np.zeros((height, width, 3), dtype=np.uint8)
    for idx, channel in enumerate(COLOR_CHANNELS):
        needed = n_pixels * 8
        bits = np.asarray(bits_by_channel[channel][:needed], dtype=np.uint8)
        if len(bits) < needed:
            bits = np.pad(bits, (0, needed - len(bits)))
        values = np.packbits(bits).reshape(height, width)
        image[..., idx] = values
    return image


def build_payload_layout(
    image: np.ndarray,
    text: str,
    config: AcousticFSKConfig,
) -> Tuple[Dict[str, np.ndarray], Dict[str, int], Dict[str, int], int, int]:
    """Construye RGB y un flujo TXT precedido por su longitud en bytes."""

    bit_streams = image_to_channel_bits(image)
    text_bytes = text.encode("utf-8")
    max_header_value = 2 ** (8 * TEXT_LENGTH_HEADER_BYTES) - 1
    if len(text_bytes) > max_header_value:
        raise ValueError(
            f"El texto UTF-8 supera los {max_header_value} bytes de la cabecera."
        )
    text_header = len(text_bytes).to_bytes(TEXT_LENGTH_HEADER_BYTES, "big")
    bit_streams["TXT"] = bytes_to_bits(text_header + text_bytes)

    raw_symbols: Dict[str, np.ndarray] = {}
    bit_lengths: Dict[str, int] = {}
    symbol_counts: Dict[str, int] = {}
    for channel in CHANNELS:
        bit_lengths[channel] = (
            len(text_bytes) * 8 if channel == "TXT" else int(len(bit_streams[channel]))
        )
        symbols = bits_to_fsk_symbols(bit_streams[channel], config)
        raw_symbols[channel] = symbols
        symbol_counts[channel] = int(len(symbols))

    n_slots = max(symbol_counts[channel] for channel in COLOR_CHANNELS)
    if symbol_counts["TXT"] > n_slots:
        capacity = n_slots * config.bits_per_symbol // 8 - TEXT_LENGTH_HEADER_BYTES
        raise ValueError(
            "El texto no cabe en los slots fijados por la imagen; "
            f"máximo disponible: {capacity} bytes UTF-8."
        )
    symbol_streams: Dict[str, np.ndarray] = {}
    for channel, symbols in raw_symbols.items():
        padded = np.full(n_slots, -1, dtype=np.int16)
        padded[: len(symbols)] = symbols
        symbol_streams[channel] = padded

    # La cabecera de longitud es overhead del protocolo, no información útil.
    info_bits = sum(bit_lengths.values())
    return symbol_streams, symbol_counts, bit_lengths, n_slots, info_bits


def generate_marker(
    config: AcousticFSKConfig,
    *,
    duration_s: Optional[float] = None,
    reverse: bool = False,
) -> np.ndarray:
    """Genera chirp de sincronizacion con ventana Tukey."""

    duration = config.preamble_duration if duration_s is None else duration_s
    n = samples(duration, config.fs)
    t = np.arange(n, dtype=np.float64) / config.fs
    f0, f1 = config.chirp_low_hz, config.chirp_high_hz
    if reverse:
        f0, f1 = f1, f0
    marker = chirp(t, f0=f0, f1=f1, t1=duration, method="linear")
    marker *= windows.tukey(n, alpha=0.18)
    rms = np.sqrt(np.mean(marker**2))
    return (marker / rms).astype(np.float32)


# ---------------------------------------------------------------------------
# TRANSMISOR: IMAGEN/TEXTO -> SÍMBOLOS -> AUDIO FDM/4-FSK
# ---------------------------------------------------------------------------


def _tone_tables(config: AcousticFSKConfig) -> Dict[str, np.ndarray]:
    """Precalcula las formas de onda de cada tono para un simbolo activo."""

    active_n = config.active_samples
    t = np.arange(active_n, dtype=np.float64) / config.fs
    window = windows.tukey(active_n, alpha=0.22)
    tables: Dict[str, np.ndarray] = {}
    for channel in CHANNELS:
        tones = []
        for freq in config.frequencies_hz[channel]:
            tones.append(np.sin(2 * np.pi * freq * t) * window)
        tables[channel] = np.asarray(tones, dtype=np.float32)
    return tables


def synthesize_payload(
    symbol_streams: Mapping[str, np.ndarray],
    n_slots: int,
    config: AcousticFSKConfig,
) -> np.ndarray:
    """Sintetiza el payload FDM sumando un tono por sub-banda activa."""

    tone_tables = _tone_tables(config)
    active_n = config.active_samples
    slot_n = config.slot_samples
    payload = np.zeros(n_slots * slot_n, dtype=np.float32)

    for slot in range(n_slots):
        offset = slot * slot_n
        segment = np.zeros(active_n, dtype=np.float32)
        active_channels = 0
        for channel in CHANNELS:
            tone_index = int(symbol_streams[channel][slot])
            if tone_index >= 0:
                segment += tone_tables[channel][tone_index]
                active_channels += 1
        if active_channels:
            payload[offset : offset + active_n] = segment / active_channels
    return payload


def normalize_audio(audio: np.ndarray, amplitude: float = 0.9) -> np.ndarray:
    """Normaliza audio evitando clipping."""

    audio = np.asarray(audio, dtype=np.float32)
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak == 0.0:
        return audio
    return (amplitude * audio / peak).astype(np.float32)


def build_transmit_frame(
    image: np.ndarray,
    text: str,
    config: AcousticFSKConfig,
) -> TxBundle:
    """Genera la trama completa: silencio, preambulo, payload y marcador final."""

    config.validate()
    image = np.asarray(image)
    expected_shape = (config.image_size[1], config.image_size[0], 3)
    if image.shape != expected_shape:
        raise ValueError(
            f"La imagen debe tener forma {expected_shape}; se recibió {image.shape}."
        )
    if image.dtype != np.uint8:
        raise TypeError("La imagen debe usar valores RGB uint8.")
    symbol_streams, symbol_counts, bit_lengths, n_slots, info_bits = build_payload_layout(
        image, text, config
    )
    payload = synthesize_payload(symbol_streams, n_slots, config)
    preamble = generate_marker(config, duration_s=config.preamble_duration, reverse=False)
    end_marker = generate_marker(config, duration_s=config.end_marker_duration, reverse=True)
    gap = np.zeros(samples(config.marker_gap, config.fs), dtype=np.float32)
    pre_silence = np.zeros(samples(config.pre_silence, config.fs), dtype=np.float32)
    post_silence = np.zeros(samples(config.post_silence, config.fs), dtype=np.float32)

    audio = np.concatenate([pre_silence, preamble, gap, payload, gap, end_marker, post_silence])
    audio = normalize_audio(audio, config.amplitude)
    return TxBundle(
        audio=audio,
        image=image,
        text=text,
        symbol_streams={k: v.copy() for k, v in symbol_streams.items()},
        active_symbol_counts=symbol_counts,
        bit_lengths=bit_lengths,
        n_slots=n_slots,
        info_bits=info_bits,
        frame_duration_s=len(audio) / config.fs,
    )


# ---------------------------------------------------------------------------
# ENTRADA/SALIDA DE AUDIO COMPARTIDA
# ---------------------------------------------------------------------------


def save_wav(path: Path, audio: np.ndarray, fs: int) -> None:
    """Guarda audio mono como WAV PCM de 16 bits."""

    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    wavfile.write(path, fs, (clipped * 32767).astype(np.int16))


def load_wav(path: Path) -> Tuple[int, np.ndarray]:
    """Lee un WAV y devuelve audio mono normalizado en float32."""

    fs, data = wavfile.read(path)
    if np.issubdtype(data.dtype, np.integer):
        limits = np.iinfo(data.dtype)
        data = data.astype(np.float32)
        if limits.min == 0:
            midpoint = float(limits.max + 1) / 2.0
            data = (data - midpoint) / midpoint
        else:
            scale = float(max(abs(limits.min), limits.max))
            data = data / scale
    else:
        data = data.astype(np.float32)
    if data.ndim > 1:
        data = data.mean(axis=1, dtype=np.float32)
    return fs, data


def play_audio(audio: np.ndarray, fs: int) -> None:
    """Reproduce audio con sounddevice si la dependencia esta instalada."""

    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ImportError(
            "Falta instalar sounddevice. Instalar con: pip install sounddevice"
        ) from exc
    sd.play(audio, fs)
    sd.wait()


def record_audio(duration_s: float, fs: int, channels: int = 1) -> np.ndarray:
    """Graba audio con sounddevice y retorna una senal mono float32."""

    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ImportError(
            "Falta instalar sounddevice. Instalar con: pip install sounddevice"
        ) from exc
    recording = sd.rec(int(round(duration_s * fs)), samplerate=fs, channels=channels)
    sd.wait()
    if recording.ndim > 1:
        recording = recording.mean(axis=1)
    return recording.astype(np.float32)


def playrec_audio(audio: np.ndarray, fs: int, extra_record_s: float = 1.0) -> np.ndarray:
    """Ejecuta loopback real con sounddevice.playrec."""

    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ImportError(
            "Falta instalar sounddevice. Instalar con: pip install sounddevice"
        ) from exc
    padded = np.concatenate([audio, np.zeros(samples(extra_record_s, fs), dtype=np.float32)])
    recording = sd.playrec(padded, samplerate=fs, channels=1)
    sd.wait()
    return recording[:, 0].astype(np.float32)


# ---------------------------------------------------------------------------
# CANAL ACÚSTICO SIMULADO, USADO SOLO PARA VALIDACIÓN
# ---------------------------------------------------------------------------


def simple_reverb_ir(fs: int, tail_s: float = 0.28) -> np.ndarray:
    """Crea una respuesta impulsiva simple con reflexiones tempranas."""

    n = samples(tail_s, fs) + 1
    ir = np.zeros(n, dtype=np.float32)
    delays_ms = (0.0, 11.5, 27.0, 48.0, 83.0, 132.0, 211.0)
    gains = (1.0, 0.28, -0.20, 0.14, -0.10, 0.07, 0.045)
    for delay_ms, gain in zip(delays_ms, gains):
        idx = min(n - 1, samples(delay_ms / 1000.0, fs))
        ir[idx] += gain

    decay = np.exp(-np.arange(n) / (0.12 * fs))
    ir *= decay.astype(np.float32)
    ir /= max(np.sqrt(np.sum(ir**2)), 1e-12)
    return ir


def apply_sample_clock_drift(audio: np.ndarray, drift_ppm: float) -> np.ndarray:
    """Simula drift de reloj mediante remuestreo por interpolacion lineal."""

    if abs(drift_ppm) < 1e-9:
        return audio.astype(np.float32, copy=True)
    ratio = 1.0 + drift_ppm * 1e-6
    new_len = max(1, int(round(len(audio) * ratio)))
    old_positions = np.arange(new_len, dtype=np.float64) / ratio
    source_positions = np.arange(len(audio), dtype=np.float64)
    drifted = np.interp(old_positions, source_positions, audio, left=0.0, right=0.0)
    return drifted.astype(np.float32)


def simulated_acoustic_channel(
    audio: np.ndarray,
    config: AcousticFSKConfig,
    *,
    snr_db: float = 30.0,
    drift_ppm: float = 0.0,
    start_offset_s: float = 0.12,
    gain: float = 0.8,
    reverb: bool = True,
    hum_amplitude: float = 0.002,
    rng: Optional[np.random.Generator] = None,
) -> np.ndarray:
    """Canal acustico simulado con offset temporal, reverberacion y ruido.

    El ruido se ajusta a una SNR aproximada medida respecto de la potencia de la
    senal despues de reverberacion y ganancia.
    """

    if rng is None:
        rng = np.random.default_rng()

    y = np.asarray(audio, dtype=np.float32)
    if reverb:
        ir = simple_reverb_ir(config.fs)
        y = fftconvolve(y, ir, mode="full")[: len(y)].astype(np.float32)
    y = apply_sample_clock_drift(y, drift_ppm)
    y *= gain

    if hum_amplitude > 0:
        t = np.arange(len(y), dtype=np.float64) / config.fs
        y = y + hum_amplitude * np.sin(2 * np.pi * 60.0 * t)

    signal_power = float(np.mean(y**2)) + 1e-12
    noise_power = signal_power / (10 ** (snr_db / 10.0))
    noise = rng.normal(scale=np.sqrt(noise_power), size=len(y)).astype(np.float32)
    y = y + noise

    offset = np.zeros(samples(start_offset_s, config.fs), dtype=np.float32)
    return np.concatenate([offset, y]).astype(np.float32)


# ---------------------------------------------------------------------------
# RECEPTOR: AUDIO -> SINCRONÍA -> SÍMBOLOS -> IMAGEN/TEXTO
# ---------------------------------------------------------------------------


def normalized_marker_correlation(audio: np.ndarray, marker: np.ndarray) -> np.ndarray:
    """Calcula correlacion normalizada de energia para deteccion de marcador."""

    x = np.asarray(audio, dtype=np.float32)
    m = np.asarray(marker, dtype=np.float32)
    if len(x) < len(m):
        raise ValueError("Audio demasiado corto para el marcador.")

    corr = fftconvolve(x, m[::-1], mode="valid")
    energy = fftconvolve(x**2, np.ones(len(m), dtype=np.float32), mode="valid")
    denom = np.sqrt(np.maximum(energy, 1e-12) * float(np.sum(m**2)))
    return corr / denom


def find_marker(
    audio: np.ndarray,
    marker: np.ndarray,
    *,
    threshold: float,
    search_start: int = 0,
    search_end: Optional[int] = None,
) -> Tuple[int, float]:
    """Detecta un marcador por correlacion cruzada normalizada."""

    if search_end is None or search_end > len(audio):
        search_end = len(audio)
    search_start = max(0, search_start)
    if search_end - search_start < len(marker):
        raise ValueError("Ventana de busqueda demasiado corta para el marcador.")

    corr = normalized_marker_correlation(audio[search_start:search_end], marker)
    local_index = int(np.argmax(corr))
    score = float(corr[local_index])
    if score < threshold:
        raise RuntimeError(
            f"No se detecto el marcador: score={score:.3f}, umbral={threshold:.3f}."
        )
    return search_start + local_index, score


def synchronize_frame(
    rx_audio: np.ndarray,
    config: AcousticFSKConfig,
    n_slots: int,
) -> SyncInfo:
    """Detecta inicio y fin de trama y estima duracion efectiva del simbolo."""

    preamble = generate_marker(config, duration_s=config.preamble_duration, reverse=False)
    end_marker = generate_marker(config, duration_s=config.end_marker_duration, reverse=True)
    pre_start, pre_score = find_marker(
        rx_audio,
        preamble,
        threshold=config.marker_threshold,
    )

    gap_n = samples(config.marker_gap, config.fs)
    payload_start = pre_start + len(preamble) + gap_n
    nominal_payload = n_slots * config.slot_samples
    end_len = len(end_marker)
    search_start = payload_start + int(0.965 * nominal_payload)
    search_end = payload_start + int(1.035 * nominal_payload) + 2 * gap_n + end_len
    search_start = min(max(payload_start, search_start), max(payload_start, len(rx_audio) - end_len))
    search_end = min(len(rx_audio), max(search_start + end_len, search_end))

    end_start: Optional[int] = None
    end_score: Optional[float] = None
    effective_slot = float(config.slot_samples)
    try:
        end_start, end_score = find_marker(
            rx_audio,
            end_marker,
            threshold=max(0.16, config.marker_threshold * 0.72),
            search_start=search_start,
            search_end=search_end,
        )
        payload_end = end_start - gap_n
        effective_slot = (payload_end - payload_start) / float(n_slots)
        if not (0.90 * config.slot_samples <= effective_slot <= 1.10 * config.slot_samples):
            effective_slot = float(config.slot_samples)
    except (RuntimeError, ValueError):
        end_start = None
        end_score = None

    return SyncInfo(
        preamble_start=pre_start,
        preamble_score=pre_score,
        payload_start=payload_start,
        end_marker_start=end_start,
        end_marker_score=end_score,
        effective_slot_samples=effective_slot,
    )


def _extract_symbol_segments(
    audio: np.ndarray,
    sync: SyncInfo,
    n_slots: int,
    config: AcousticFSKConfig,
) -> np.ndarray:
    """Extrae una matriz [slot, muestras] con la parte activa de cada simbolo."""

    active_eff = int(round(sync.effective_slot_samples * config.analysis_fraction))
    active_eff = max(256, min(active_eff, int(round(sync.effective_slot_samples))))
    start_margin = int(round((config.symbol_duration / (config.symbol_duration + config.guard_duration))
                             * sync.effective_slot_samples))
    start_margin = max(0, int(round((start_margin - active_eff) / 2.0)))

    segments = np.zeros((n_slots, active_eff), dtype=np.float32)
    for slot in range(n_slots):
        start = sync.payload_start + int(round(slot * sync.effective_slot_samples)) + start_margin
        end = start + active_eff
        if start < 0:
            source_start = 0
            dest_start = -start
        else:
            source_start = start
            dest_start = 0
        source_end = min(end, len(audio))
        if source_end > source_start and dest_start < active_eff:
            copy_len = min(source_end - source_start, active_eff - dest_start)
            segments[slot, dest_start : dest_start + copy_len] = audio[
                source_start : source_start + copy_len
            ]
    return segments


def detect_fsk_symbols_fft(
    rx_audio: np.ndarray,
    sync: SyncInfo,
    n_slots: int,
    config: AcousticFSKConfig,
) -> Tuple[Dict[str, np.ndarray], Dict[str, np.ndarray]]:
    """Detecta simbolos M-FSK por maxima energia en bins FFT.

    La fase de los tonos no se estima: para cada ventana de simbolo se calcula
    la energia alrededor de cada frecuencia candidata y se elige el maximo.
    """

    segments = _extract_symbol_segments(rx_audio, sync, n_slots, config)
    segments -= segments.mean(axis=1, keepdims=True)
    win = windows.tukey(segments.shape[1], alpha=0.18).astype(np.float32)
    spectrum = fft.rfft(segments * win[None, :], n=config.fft_size, axis=1)

    decoded: Dict[str, np.ndarray] = {}
    energies: Dict[str, np.ndarray] = {}
    freqs_axis = fft.rfftfreq(config.fft_size, d=1.0 / config.fs)

    for channel in CHANNELS:
        channel_energies = np.zeros((n_slots, config.M), dtype=np.float64)
        for tone_idx, freq in enumerate(config.frequencies_hz[channel]):
            center = int(np.argmin(np.abs(freqs_axis - freq)))
            lo = max(0, center - 1)
            hi = min(spectrum.shape[1], center + 2)
            channel_energies[:, tone_idx] = np.sum(np.abs(spectrum[:, lo:hi]) ** 2, axis=1)
        decoded[channel] = np.argmax(channel_energies, axis=1).astype(np.int16)
        energies[channel] = channel_energies
    return decoded, energies


def expected_layout_from_config(config: AcousticFSKConfig) -> Tuple[Dict[str, int], Dict[str, int], int]:
    """Obtiene el layout RGB; la longitud TXT se leerá desde el audio."""

    width, height = config.image_size
    image_bits = width * height * 8
    n_slots = int(np.ceil(image_bits / config.bits_per_symbol))
    bit_lengths = {"R": image_bits, "G": image_bits, "B": image_bits, "TXT": 0}
    symbol_counts = {
        "R": n_slots,
        "G": n_slots,
        "B": n_slots,
        "TXT": n_slots,
    }
    return bit_lengths, symbol_counts, n_slots


def decode_received_audio(
    rx_audio: np.ndarray,
    config: AcousticFSKConfig,
    *,
    bit_lengths: Optional[Mapping[str, int]] = None,
    symbol_counts: Optional[Mapping[str, int]] = None,
    n_slots: Optional[int] = None,
) -> RxResult:
    """Decodifica una grabacion offline y reconstruye imagen y texto."""

    if bit_lengths is None or symbol_counts is None or n_slots is None:
        default_bits, default_symbols, default_slots = expected_layout_from_config(config)
        bit_lengths = default_bits if bit_lengths is None else bit_lengths
        symbol_counts = default_symbols if symbol_counts is None else symbol_counts
        n_slots = default_slots if n_slots is None else n_slots

    rx = np.asarray(rx_audio, dtype=np.float32)
    rx = rx - float(np.mean(rx))
    peak = float(np.max(np.abs(rx))) if len(rx) else 0.0
    if peak > 0:
        rx = rx / peak

    sync = synchronize_frame(rx, config, n_slots)
    decoded_symbols, energies = detect_fsk_symbols_fft(rx, sync, n_slots, config)

    bits_by_channel: Dict[str, np.ndarray] = {}
    for channel in COLOR_CHANNELS:
        count = int(symbol_counts[channel])
        bits = fsk_symbols_to_bits(decoded_symbols[channel][:count], config)
        bits_by_channel[channel] = bits[: int(bit_lengths[channel])]
    image = reconstruct_image_from_bits(bits_by_channel, config)

    # TXT comienza con una cabecera transmitida. Así RX no conoce previamente
    # ni la frase ni su longitud: ambas se recuperan desde los tonos recibidos.
    transmitted_text_bits = fsk_symbols_to_bits(
        decoded_symbols["TXT"][:n_slots], config
    )
    header_bits = TEXT_LENGTH_HEADER_BYTES * 8
    header = bits_to_bytes(transmitted_text_bits[:header_bits])
    if len(header) != TEXT_LENGTH_HEADER_BYTES:
        raise RuntimeError("No fue posible recuperar la cabecera de texto.")
    text_length_bytes = int.from_bytes(header, "big")
    text_end = header_bits + text_length_bytes * 8
    if text_end > len(transmitted_text_bits):
        raise RuntimeError(
            "La longitud TXT indicada por el audio excede la capacidad de la trama."
        )
    text_bits = transmitted_text_bits[header_bits:text_end]
    bits_by_channel["TXT"] = text_bits
    text_bytes = bits_to_bytes(text_bits)
    text = text_bytes.decode("utf-8", errors="replace")

    return RxResult(
        image=image,
        text=text,
        symbol_streams=decoded_symbols,
        bit_streams=bits_by_channel,
        energies=energies,
        sync=sync,
    )


def combine_rx_results(results: Iterable[RxResult], config: AcousticFSKConfig) -> RxResult:
    """Combina varias recepciones mediante suma normalizada de energias FSK.

    Cada toma se normaliza por slot y canal para que una grabacion con mayor
    volumen no domine al resto. La decision final usa toda la evidencia
    espectral disponible, no solo un voto duro sobre los simbolos detectados.
    """

    received = list(results)
    if not received:
        raise ValueError("Se requiere al menos una recepcion decodificada.")
    n_slots = config.nominal_payload_slots
    combined_energies: Dict[str, np.ndarray] = {}
    combined_symbols: Dict[str, np.ndarray] = {}
    for channel in CHANNELS:
        accumulator = np.zeros((n_slots, config.M), dtype=np.float64)
        for result in received:
            energy = np.asarray(result.energies[channel][:n_slots], dtype=np.float64)
            if energy.shape != accumulator.shape:
                raise ValueError("Las recepciones no tienen el mismo layout FSK.")
            scale = np.sum(energy, axis=1, keepdims=True)
            accumulator += energy / np.maximum(scale, np.finfo(float).tiny)
        combined_energies[channel] = accumulator
        combined_symbols[channel] = np.argmax(accumulator, axis=1).astype(np.int16)

    image_bits = config.image_size[0] * config.image_size[1] * 8
    bits_by_channel = {
        channel: fsk_symbols_to_bits(combined_symbols[channel], config)[:image_bits]
        for channel in COLOR_CHANNELS
    }
    image = reconstruct_image_from_bits(bits_by_channel, config)
    transmitted_text_bits = fsk_symbols_to_bits(combined_symbols["TXT"], config)
    header_bits = TEXT_LENGTH_HEADER_BYTES * 8
    header = bits_to_bytes(transmitted_text_bits[:header_bits])
    text_length_bytes = int.from_bytes(header, "big")
    text_end = header_bits + text_length_bytes * 8
    if text_end > len(transmitted_text_bits):
        raise RuntimeError("El consenso TXT produjo una longitud fuera de la trama.")
    text_bits = transmitted_text_bits[header_bits:text_end]
    bits_by_channel["TXT"] = text_bits
    text = bits_to_bytes(text_bits).decode("utf-8", errors="replace")

    best_sync = max(received, key=lambda result: result.sync.preamble_score).sync
    return RxResult(
        image=image,
        text=text,
        symbol_streams=combined_symbols,
        bit_streams=bits_by_channel,
        energies=combined_energies,
        sync=best_sync,
    )


# ---------------------------------------------------------------------------
# MÉTRICAS, REPETICIONES Y GRÁFICOS DEL EXPERIMENTO
# ---------------------------------------------------------------------------


def compute_error_metrics(
    tx: TxBundle,
    rx: RxResult,
    config: AcousticFSKConfig,
    *,
    received_duration_s: Optional[float] = None,
) -> Dict[str, float]:
    """Calcula tasas de error de imagen, texto y tasa efectiva de bits."""

    metrics: Dict[str, float] = {}
    color_errors = {}
    tx_bits_by_channel = image_to_channel_bits(tx.image)
    for idx, channel in enumerate(COLOR_CHANNELS):
        errors = tx.image[..., idx] != rx.image[..., idx]
        color_errors[channel] = int(np.sum(errors))
        metrics[f"errors_{channel}"] = float(color_errors[channel])
        metrics[f"ser_pixel_{channel}"] = float(np.mean(errors))
        bit_errors = tx_bits_by_channel[channel] != rx.bit_streams[channel]
        metrics[f"bit_errors_{channel}"] = float(np.sum(bit_errors))
        metrics[f"bit_error_rate_{channel}"] = float(np.mean(bit_errors))

    pixel_errors = np.any(tx.image != rx.image, axis=2)
    metrics["errors_pixel_any"] = float(np.sum(pixel_errors))
    metrics["pixel_error_rate_image"] = float(np.mean(pixel_errors))

    for channel in COLOR_CHANNELS:
        count = tx.active_symbol_counts[channel]
        symbol_errors = tx.symbol_streams[channel][:count] != rx.symbol_streams[channel][:count]
        metrics[f"symbol_errors_{channel}"] = float(np.sum(symbol_errors))
        metrics[f"symbol_error_rate_{channel}"] = float(np.mean(symbol_errors))

    txt_count = tx.active_symbol_counts["TXT"]
    txt_symbol_errors = tx.symbol_streams["TXT"][:txt_count] != rx.symbol_streams["TXT"][:txt_count]
    tx_text_bits = bytes_to_bits(tx.text.encode("utf-8"))
    # El BER se calcula sobre los bits detectados, no re-codificando el string
    # UTF-8. Un byte corrupto puede convertirse en U+FFFD y cambiar el largo.
    rx_text_bits = np.asarray(rx.bit_streams["TXT"][: len(tx_text_bits)], dtype=np.uint8)
    if len(rx_text_bits) < len(tx_text_bits):
        rx_text_bits = np.pad(rx_text_bits, (0, len(tx_text_bits) - len(rx_text_bits)))
    text_bit_errors = tx_text_bits != rx_text_bits[: len(tx_text_bits)]

    metrics["text_symbol_errors"] = float(np.sum(txt_symbol_errors))
    metrics["text_symbol_error_rate"] = (
        float(np.mean(txt_symbol_errors)) if len(txt_symbol_errors) else 0.0
    )
    character_errors = sum(
        expected != received
        for expected, received in zip_longest(tx.text, rx.text, fillvalue=None)
    )
    metrics["text_character_errors"] = float(character_errors)
    metrics["text_character_error_rate"] = float(character_errors / max(len(tx.text), len(rx.text), 1))
    metrics["text_bit_errors"] = float(np.sum(text_bit_errors))
    metrics["text_bit_error_rate"] = (
        float(np.mean(text_bit_errors)) if len(text_bit_errors) else 0.0
    )
    metrics["text_ok"] = float(tx.text == rx.text)
    metrics["frame_error"] = float(
        metrics["errors_pixel_any"] > 0 or metrics["text_ok"] == 0
    )

    metrics["info_bits"] = float(tx.info_bits)
    metrics["tx_duration_s"] = float(tx.frame_duration_s)
    metrics["recording_duration_s"] = float(
        tx.frame_duration_s if received_duration_s is None else received_duration_s
    )
    metrics["effective_bps"] = float(tx.info_bits / tx.frame_duration_s)
    metrics["payload_bps"] = float(
        tx.info_bits / (tx.n_slots * config.slot_samples / config.fs)
    )
    metrics["preamble_score"] = float(rx.sync.preamble_score)
    metrics["end_marker_score"] = float(rx.sync.end_marker_score or 0.0)
    metrics["effective_slot_samples"] = float(rx.sync.effective_slot_samples)
    return metrics


def run_simulated_repetitions(
    tx: TxBundle,
    config: AcousticFSKConfig,
    *,
    repetitions: int = 21,
    seed: int = 4112,
    snr_db: float = 30.0,
    drift_ppm_abs: float = 35.0,
) -> Tuple[list[Dict[str, float]], RxResult]:
    """Automatiza repeticiones de canal simulado y receptor offline."""

    if repetitions < 1:
        raise ValueError("repetitions debe ser al menos 1.")
    rng = np.random.default_rng(seed)
    rows: list[Dict[str, float]] = []
    last_rx: Optional[RxResult] = None
    for rep in range(repetitions):
        drift = float(rng.uniform(-drift_ppm_abs, drift_ppm_abs))
        offset = float(rng.uniform(0.05, 0.28))
        gain = float(rng.uniform(0.45, 1.0))
        hum = float(rng.uniform(0.0, 0.003))
        rx_audio = simulated_acoustic_channel(
            tx.audio,
            config,
            snr_db=snr_db,
            drift_ppm=drift,
            start_offset_s=offset,
            gain=gain,
            reverb=True,
            hum_amplitude=hum,
            rng=rng,
        )
        rx = decode_received_audio(
            rx_audio,
            config,
            bit_lengths=tx.bit_lengths,
            symbol_counts=tx.active_symbol_counts,
            n_slots=tx.n_slots,
        )
        row = compute_error_metrics(tx, rx, config, received_duration_s=len(rx_audio) / config.fs)
        row.update({"rep": float(rep + 1), "drift_ppm": drift, "offset_s": offset, "gain": gain})
        rows.append(row)
        last_rx = rx

    assert last_rx is not None
    return rows, last_rx


def save_metrics_csv(path: Path, rows: Iterable[Mapping[str, float]]) -> None:
    """Guarda las metricas de repeticiones en CSV."""

    rows = list(rows)
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def summarize_metrics(rows: Iterable[Mapping[str, float]]) -> Dict[str, float]:
    """Resume metricas promedio y maximas de las repeticiones."""

    rows = list(rows)
    if not rows:
        return {}
    keys = [
        "errors_R",
        "errors_G",
        "errors_B",
        "errors_pixel_any",
        "pixel_error_rate_image",
        "ser_pixel_R",
        "ser_pixel_G",
        "ser_pixel_B",
        "bit_error_rate_R",
        "bit_error_rate_G",
        "bit_error_rate_B",
        "symbol_error_rate_R",
        "symbol_error_rate_G",
        "symbol_error_rate_B",
        "text_symbol_errors",
        "text_symbol_error_rate",
        "text_character_errors",
        "text_character_error_rate",
        "text_bit_errors",
        "text_bit_error_rate",
        "frame_error",
        "effective_bps",
        "recording_duration_s",
        "preamble_score",
        "end_marker_score",
        "effective_slot_samples",
    ]
    summary: Dict[str, float] = {"repetitions": float(len(rows))}
    for key in keys:
        values = np.asarray([row[key] for row in rows], dtype=float)
        summary[f"{key}_mean"] = float(np.mean(values))
        summary[f"{key}_max"] = float(np.max(values))
        summary[f"{key}_min"] = float(np.min(values))
    summary["frame_error_rate"] = summary["frame_error_mean"]
    return summary


def save_summary_json(path: Path, summary: Mapping[str, float]) -> None:
    """Guarda un resumen en JSON legible."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)


def plot_source_and_reconstruction(path: Path, tx_image: np.ndarray, rx_image: np.ndarray) -> None:
    """Grafica imagen transmitida, recibida y mapa de errores."""

    path.parent.mkdir(parents=True, exist_ok=True)
    error_map = np.any(tx_image != rx_image, axis=2)
    fig, axes = plt.subplots(1, 3, figsize=(9, 3), constrained_layout=True)
    axes[0].imshow(tx_image, interpolation="nearest")
    axes[0].set_title("Imagen TX")
    axes[1].imshow(rx_image, interpolation="nearest")
    axes[1].set_title("Imagen RX")
    axes[2].imshow(error_map, cmap="magma", interpolation="nearest")
    axes[2].set_title("Pixeles con error")
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_error_histograms(path: Path, rows: Iterable[Mapping[str, float]]) -> None:
    """Genera histogramas de error de píxel, carácter y símbolo FSK."""

    rows = list(rows)
    if not rows:
        raise ValueError("Se requiere al menos una fila para graficar histogramas.")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 3, figsize=(11, 6), constrained_layout=True)
    specs = [
        ("errors_R", "Errores canal R"),
        ("errors_G", "Errores canal G"),
        ("errors_B", "Errores canal B"),
        ("errors_pixel_any", "Píxeles RGB con error"),
        ("text_character_errors", "Caracteres de texto con error"),
        ("text_symbol_errors", "Símbolos TXT 4-FSK con error"),
    ]
    for ax, (key, title) in zip(axes.ravel(), specs):
        values = np.asarray([row[key] for row in rows], dtype=float)
        bins = np.arange(values.min() - 0.5, values.max() + 1.5, 1.0)
        if len(bins) < 2:
            bins = np.array([-0.5, 0.5])
        ax.hist(values, bins=bins, edgecolor="black", color="#4C78A8")
        ax.set_title(title)
        ax.set_xlabel("errores por repeticion")
        ax.set_ylabel("frecuencia")
        ax.xaxis.get_major_locator().set_params(integer=True)
        ax.text(
            0.98,
            0.94,
            f"n={len(values)}\nmedia={np.mean(values):.2f}",
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=9,
            bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.85},
        )
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_source_color_histograms(path: Path, image: np.ndarray) -> None:
    """Grafica histogramas de intensidades para validar el PNG oficial 20x20.

    Estos histogramas describen la distribución de valores de la fuente; no son
    histogramas de error de transmisión.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    colors = {"R": "#D62728", "G": "#2CA02C", "B": "#1F77B4"}
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.2), constrained_layout=True)
    bins = np.linspace(-0.5, 255.5, 21)
    for idx, (ax, channel) in enumerate(zip(axes, COLOR_CHANNELS)):
        ax.hist(image[..., idx].ravel(), bins=bins, color=colors[channel], edgecolor="black")
        ax.set_title(f"Canal {channel}")
        ax.set_xlabel("valor de píxel")
        ax.set_ylabel("frecuencia")
        ax.set_xlim(-1, 256)
    fig.suptitle("Imagen fuente oficial 20×20: histogramas de intensidad")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_spectrogram(path: Path, audio: np.ndarray, config: AcousticFSKConfig, max_seconds: float = 8.0) -> None:
    """Grafica espectrograma de los primeros segundos de la senal transmitida."""

    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(audio), samples(max_seconds, config.fs))
    f, t, sxx = spectrogram(
        audio[:n],
        fs=config.fs,
        window="hann",
        nperseg=1024,
        noverlap=768,
        scaling="spectrum",
    )
    fig, ax = plt.subplots(figsize=(9, 4), constrained_layout=True)
    mesh = ax.pcolormesh(t, f, 10 * np.log10(sxx + 1e-12), shading="auto", cmap="viridis")
    ax.set_ylim(0, 9_000)
    ax.set_xlabel("tiempo [s]")
    ax.set_ylabel("frecuencia [Hz]")
    ax.set_title("Espectrograma de la trama transmitida")
    fig.colorbar(mesh, ax=ax, label="dB")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def plot_energy_margins(path: Path, rx: RxResult, tx: TxBundle) -> None:
    """Grafica margen entre energia maxima y segunda maxima por canal."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(8, 6), constrained_layout=True)
    for ax, channel in zip(axes.ravel(), CHANNELS):
        count = tx.active_symbol_counts[channel]
        energies = rx.energies[channel][:count]
        sorted_e = np.sort(energies, axis=1)
        margins_db = 10 * np.log10((sorted_e[:, -1] + 1e-12) / (sorted_e[:, -2] + 1e-12))
        ax.hist(margins_db, bins=30, color="#59A14F", edgecolor="black")
        ax.set_title(f"Margen energia {channel}")
        ax.set_xlabel("max/2do max [dB]")
        ax.set_ylabel("simbolos")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def write_run_artifacts(
    output_dir: Path,
    tx: TxBundle,
    rx: RxResult,
    rows: Iterable[Mapping[str, float]],
    config: AcousticFSKConfig,
) -> Dict[str, Path]:
    """Guarda WAV, imagenes, graficos y metricas de una corrida."""

    output_dir.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    paths = {
        "tx_wav": output_dir / "tx_frame.wav",
        "reconstruction": output_dir / "reconstruction.png",
        "histograms": output_dir / "error_histograms.png",
        "spectrogram": output_dir / "tx_spectrogram.png",
        "energy_margins": output_dir / "energy_margins.png",
        "metrics_csv": output_dir / "metrics_repetitions.csv",
        "summary_json": output_dir / "summary.json",
        "rx_image": output_dir / "rx_image.png",
        "source_histograms": output_dir / "source_color_histograms.png",
    }
    save_wav(paths["tx_wav"], tx.audio, config.fs)
    Image.fromarray(rx.image, "RGB").save(paths["rx_image"])
    plot_source_and_reconstruction(paths["reconstruction"], tx.image, rx.image)
    plot_error_histograms(paths["histograms"], rows)
    plot_spectrogram(paths["spectrogram"], tx.audio, config)
    plot_energy_margins(paths["energy_margins"], rx, tx)
    plot_source_color_histograms(paths["source_histograms"], tx.image)
    save_metrics_csv(paths["metrics_csv"], rows)
    save_summary_json(paths["summary_json"], summarize_metrics(rows))
    return paths
