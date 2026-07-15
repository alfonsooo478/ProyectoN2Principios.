# -*- coding: utf-8 -*-
"""Pruebas mínimas de invariantes y loopback del enlace."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import wavfile

from src.acoustic_fdm_fsk import (
    AcousticFSKConfig,
    build_transmit_frame,
    compute_error_metrics,
    decode_received_audio,
    fsk_symbols_to_bits,
    load_image_rgb,
    load_wav,
    run_simulated_repetitions,
    summarize_metrics,
)
from src.tx import OFFICIAL_TEXT


class AcousticFDMFSKTests(unittest.TestCase):
    def test_official_configuration_meets_time_and_nyquist(self) -> None:
        """Verifica carga útil, límite de tiempo y condición de Nyquist."""

        config = AcousticFSKConfig()
        config.validate()
        image = np.zeros((20, 20, 3), dtype=np.uint8)
        tx = build_transmit_frame(image, OFFICIAL_TEXT, config)
        self.assertLessEqual(tx.frame_duration_s, 100.0)
        self.assertEqual(tx.info_bits, 10024)
        self.assertLess(config.chirp_high_hz, config.fs / 2)

    def test_small_noiseless_roundtrip_and_raw_utf8_ber(self) -> None:
        """Comprueba reconstrucción exacta y BER UTF-8 en loopback limpio."""

        config = AcousticFSKConfig(image_size=(2, 2))
        text = "¡"
        image = np.array(
            [[[0, 1, 2], [3, 4, 5]], [[250, 251, 252], [253, 254, 255]]],
            dtype=np.uint8,
        )
        tx = build_transmit_frame(image, text, config)
        rx = decode_received_audio(
            tx.audio,
            config,
            bit_lengths=tx.bit_lengths,
            symbol_counts=tx.active_symbol_counts,
            n_slots=tx.n_slots,
        )
        metrics = compute_error_metrics(tx, rx, config)
        np.testing.assert_array_equal(rx.image, image)
        self.assertEqual(rx.text, text)
        self.assertEqual(metrics["text_bit_errors"], 0.0)
        self.assertEqual(metrics["text_character_errors"], 0.0)

    def test_receiver_learns_text_length_and_content_from_audio(self) -> None:
        """Prueba textos variables sin guardar frase ni longitud en RX."""

        config = AcousticFSKConfig(image_size=(4, 4))
        self.assertFalse(hasattr(config, "text"))
        image = np.zeros((4, 4, 3), dtype=np.uint8)
        for text in ("mensaje uno", "otro texto"):
            with self.subTest(text=text):
                tx = build_transmit_frame(image, text, config)
                rx = decode_received_audio(tx.audio, config)
                self.assertEqual(rx.text, text)

    def test_image_loader_rejects_resampling_and_missing_files(self) -> None:
        """Confirma que la carga rechaza imágenes ausentes o de tamaño incorrecto."""

        config = AcousticFSKConfig()
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = Path(temp_dir) / "missing.png"
            with self.assertRaises(FileNotFoundError):
                load_image_rgb(missing, config)
            wrong = Path(temp_dir) / "wrong.png"
            Image.fromarray(np.zeros((44, 44, 3), dtype=np.uint8), "RGB").save(wrong)
            with self.assertRaises(ValueError):
                load_image_rgb(wrong, config)

    def test_stereo_pcm_wav_is_mixed_and_normalized(self) -> None:
        """Verifica que un WAV PCM estéreo se convierta a mono en escala flotante."""

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "stereo.wav"
            stereo = np.full((16, 2), 16_384, dtype=np.int16)
            wavfile.write(path, 44_100, stereo)
            fs, audio = load_wav(path)
        self.assertEqual(fs, 44_100)
        self.assertEqual(audio.dtype, np.float32)
        np.testing.assert_allclose(audio, 0.5, atol=1e-6)

    def test_transmitter_rejects_incompatible_image_metadata(self) -> None:
        """Impide transmitir una imagen que no coincide con la configuración."""

        config = AcousticFSKConfig()
        wrong_image = np.zeros((2, 2, 3), dtype=np.uint8)
        with self.assertRaises(ValueError):
            build_transmit_frame(wrong_image, OFFICIAL_TEXT, config)
        wrong_dtype = np.zeros((20, 20, 3), dtype=np.float32)
        with self.assertRaises(TypeError):
            build_transmit_frame(wrong_dtype, OFFICIAL_TEXT, config)

    def test_layout_and_decoder_reject_invalid_edge_cases(self) -> None:
        """Cubre textos largos y símbolos fuera del alfabeto 4-FSK."""

        config = AcousticFSKConfig(image_size=(1, 1))
        self.assertEqual(config.nominal_payload_slots, 4)
        with self.assertRaises(ValueError):
            build_transmit_frame(
                np.zeros((1, 1, 3), dtype=np.uint8), "x" * 20, config
            )
        with self.assertRaises(ValueError):
            fsk_symbols_to_bits(np.array([-1, 0], dtype=np.int16), config)
        with self.assertRaises(ValueError):
            fsk_symbols_to_bits(np.array([0, 4], dtype=np.int16), config)

    def test_empty_text_has_finite_zero_error_rates(self) -> None:
        """Define tasas nulas, no NaN, cuando el flujo de texto está vacío."""

        config = AcousticFSKConfig(image_size=(1, 1))
        image = np.zeros((1, 1, 3), dtype=np.uint8)
        tx = build_transmit_frame(image, "", config)
        rx = decode_received_audio(
            tx.audio,
            config,
            bit_lengths=tx.bit_lengths,
            symbol_counts=tx.active_symbol_counts,
            n_slots=tx.n_slots,
        )
        metrics = compute_error_metrics(tx, rx, config)
        self.assertEqual(metrics["text_symbol_error_rate"], 0.0)
        self.assertEqual(metrics["text_bit_error_rate"], 0.0)
        self.assertTrue(np.isfinite(metrics["text_character_error_rate"]))

    def test_summary_exposes_required_error_rates(self) -> None:
        """Confirma que el resumen publique BER, SER y error de trama."""

        config = AcousticFSKConfig(image_size=(2, 2))
        image = np.zeros((2, 2, 3), dtype=np.uint8)
        tx = build_transmit_frame(image, "OK", config)
        rx = decode_received_audio(
            tx.audio,
            config,
            bit_lengths=tx.bit_lengths,
            symbol_counts=tx.active_symbol_counts,
            n_slots=tx.n_slots,
        )
        summary = summarize_metrics([compute_error_metrics(tx, rx, config)])
        for key in (
            "bit_error_rate_R_mean",
            "symbol_error_rate_R_mean",
            "text_symbol_error_rate_mean",
            "text_character_error_rate_mean",
            "frame_error_mean",
            "frame_error_rate",
        ):
            self.assertIn(key, summary)
            self.assertEqual(summary[key], 0.0)

    def test_simulation_rejects_zero_repetitions(self) -> None:
        """Rechaza una campaña simulada sin ninguna repetición."""

        config = AcousticFSKConfig(image_size=(2, 2))
        tx = build_transmit_frame(
            np.zeros((2, 2, 3), dtype=np.uint8), "OK", config
        )
        with self.assertRaises(ValueError):
            run_simulated_repetitions(tx, config, repetitions=0)

    def test_configuration_rejects_unsafe_parameters(self) -> None:
        """Valida límites físicos antes de sintetizar o grabar una trama."""

        base = AcousticFSKConfig()
        invalid_configs = (
            replace(base, fs=0),
            replace(base, preamble_duration=0),
            replace(base, guard_duration=-0.1),
            replace(base, amplitude=1.1),
            replace(base, analysis_fraction=0),
            replace(base, marker_threshold=1.1),
            replace(base, image_size=(0, 20)),
            replace(base, fft_size=128),
            replace(base, chirp_low_hz=9_000, chirp_high_hz=8_000),
            replace(base, frequencies_hz={"R": base.frequencies_hz["R"]}),
        )
        for config in invalid_configs:
            with self.subTest(config=config):
                with self.assertRaises((TypeError, ValueError)):
                    config.validate()


if __name__ == "__main__":
    unittest.main()
