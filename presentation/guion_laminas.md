# Guion — Proyecto 2-1 EL4112

## Lámina 1 — Objetivo y decisión de diseño

- Enlace SISO real: parlante → aire → micrófono.
- Imagen RGB 20×20 + frase UTF‑8 exacta.
- Restricción: ≤100 s.
- Solución: cuatro subbandas FDM con 4‑FSK no coherente.

Mensaje oral: el paralelismo FDM es parte central del cumplimiento, no una
serialización disfrazada.

## Lámina 2 — Cadena completa

```text
RGB/TXT → bits → Gray 4-FSK → suma FDM → chirp inicial/final
        → canal acústico → correlación → ajuste de drift
        → FFT por slot → energía máxima → imagen/texto/métricas
```

Explicar que cada slot contiene simultáneamente un tono por canal activo.

## Lámina 3 — Parámetros y presupuesto temporal

| Parámetro | Valor |
|---|---:|
| Fs | 44100 Hz |
| Símbolo activo / guarda | 50 ms / ~6 ms |
| Slots | 1600 |
| Carga útil | 10024 bits |
| Duración WAV | 92,1645 s |
| Margen al límite | 7,8355 s |
| Tasa útil | 108,762 bit/s |

## Lámina 4 — Plan FDM y condiciones teóricas

| Canal | Tonos [Hz] |
|---|---|
| R | 760, 1040, 1320, 1600 |
| G | 2520, 2800, 3080, 3360 |
| B | 4360, 4640, 4920, 5200 |
| TXT | 6560, 6840, 7120, 7400 |

- `1/Ts=20 Hz`; separación de tonos = 280 Hz = 14/Ts.
- Nyquist = 22050 Hz; tono de datos máximo = 7400 Hz.
- Guardas entre subbandas: 920, 1000 y 1360 Hz.

Visual: `results/loopback_sim/tx_spectrogram.png`.

## Lámina 5 — Receptor robusto

- Correlación normalizada con chirp ascendente.
- Chirp descendente final para estimar muestras/slot y drift.
- FFT de 4096 puntos; energía en tres bins por tono candidato.
- Decisión no coherente y margen `Emax/E2` como confianza.
- Fallo de sincronía se registra; no se oculta.

Visual: `results/loopback_sim/energy_margins.png`.

## Lámina 6 — Integridad de la imagen y métricas

- PNG oficial 20×20, sin remuestreo.
- 9600 bits de imagen + 424 bits de texto UTF‑8.
- Imagen: error de píxel, BER por color y SER 4‑FSK.
- Texto: error de carácter, BER crudo y SER 4‑FSK.
- Los histogramas de u‑cursos validan intensidades de la fuente, no errores del enlace.

Visual: `results/loopback_sim/reconstruction.png` y
`results/loopback_sim/source_color_histograms.png`.

## Lámina 7 — Resultados y honestidad experimental

**Simulación reproducible, 21 corridas:** 0 errores de píxel y carácter con
AWGN 34 dB, reverberación, offset y drift ±25 ppm.

**Medición acústica real:** completar desde
`results/real_audio/experiment_21/summary_real.json`:

- corridas/fallos: _pendiente_;
- error medio de píxel: _pendiente_;
- error medio de caracteres, BER y SER 4-FSK: _pendiente_;
- tasa de error de trama: _pendiente_.

Visual final: sustituir el histograma simulado por
`error_histograms_real.png` cuando existan las 21 grabaciones.

## Lámina 8 — Discusión y conclusiones

- FDM transmite RGB y texto en paralelo.
- 4‑FSK no coherente evita recuperación de fase.
- Marcador final reduce acumulación de error de reloj.
- El diseño cumple tiempo, Nyquist y separación ortogonal.
- Quedan 7,84 s: aumentar el símbolo a 60 ms no es una opción válida.
- La conclusión física depende de las mediciones reales entre dos computadores.
