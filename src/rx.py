"""Interfaz pública del receptor offline FDM/4-FSK."""

from .acoustic_fdm_fsk import (
    AcousticFSKConfig,
    combine_rx_results,
    RxResult,
    SyncInfo,
    decode_received_audio,
    detect_fsk_symbols_fft,
    find_marker,
    fsk_symbols_to_bits,
    normalized_marker_correlation,
    reconstruct_image_from_bits,
    synchronize_frame,
)

__all__ = [
    "AcousticFSKConfig",
    "combine_rx_results",
    "RxResult",
    "SyncInfo",
    "decode_received_audio",
    "detect_fsk_symbols_fft",
    "find_marker",
    "fsk_symbols_to_bits",
    "normalized_marker_correlation",
    "reconstruct_image_from_bits",
    "synchronize_frame",
]
