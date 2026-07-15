"""Interfaz pública del transmisor FDM/4-FSK."""

# La carga oficial vive sólo en el lado TX. El ZIP receptor no incluye este
# archivo y obtiene tanto la longitud como los caracteres desde el audio.
OFFICIAL_TEXT = "¡Principios de Comunicaciones primavera 2026 EL4112!"

from .acoustic_fdm_fsk import (
    AcousticFSKConfig,
    TxBundle,
    bits_to_fsk_symbols,
    build_payload_layout,
    build_transmit_frame,
    image_to_channel_bits,
    load_image_rgb,
    synthesize_payload,
)

__all__ = [
    "OFFICIAL_TEXT",
    "AcousticFSKConfig",
    "TxBundle",
    "bits_to_fsk_symbols",
    "build_payload_layout",
    "build_transmit_frame",
    "image_to_channel_bits",
    "load_image_rgb",
    "synthesize_payload",
]
