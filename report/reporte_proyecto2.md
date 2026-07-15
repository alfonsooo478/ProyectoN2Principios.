# Proyecto No. 2-1 — EL4112

## Transmisión inalámbrica digital de imagen y texto mediante portadoras audibles

**Curso:** Principios de Comunicaciones, otoño 2026  
**Integrantes:** _completar_  
**Sistema:** enlace SISO acústico, FDM de cuatro canales y 4‑FSK no coherente  
**Información:** imagen RGB oficial de 20×20 píxeles y frase UTF‑8  
**Frase:** `¡Principios de Comunicaciones primavera 2026 EL4112!`

> **Estado de validación.** El transmisor, receptor y análisis estadístico están
> implementados. Los números de la Sección 6 corresponden a 21 corridas de un
> canal **simulado** con ruido, reverberación y desajuste de reloj. Antes de la
> entrega deben sustituirse o complementarse con 21 grabaciones
> **acústicas reales** entre dos computadores; el procedimiento y el script están
> en la Sección 7. No se presentan simulaciones como mediciones físicas.

## 1. Objetivo y arquitectura

El objetivo es transmitir en menos de 100 s una imagen RGB de 20×20 píxeles y
la frase indicada entre dos computadores, usando parlante, aire y micrófono como
canal inalámbrico. La información se reparte realmente en cuatro subbandas FDM:
R, G, B y texto. Cada subbanda emplea 4‑FSK, por lo que transporta dos bits por
símbolo. La reconstrucción se efectúa offline desde un archivo WAV.

```text
Imagen 20×20 RGB ─┬─ R: bytes→bits→4-FSK ─┐
                  ├─ G: bytes→bits→4-FSK ─┤
                  └─ B: bytes→bits→4-FSK ─┼─ suma FDM ─ chirps ─ parlante
Texto UTF-8 ──────── TXT: bits→4-FSK ─────┘

micrófono ─ WAV ─ correlación ─ estimación de drift ─ FFT por slot
          ─ decisión de energía ─ bits ─ imagen + texto + métricas
```

## 2. Marco teórico: modulación y demodulación

### 2.1 4‑FSK y codificación Gray

En M‑FSK cada símbolo selecciona una de M frecuencias. Para M=4:

```text
k = log2(M) = 2 bits/símbolo
s_m(t) = A·cos(2πf_m t),  0 ≤ t < Ts,  m∈{0,1,2,3}
```

Los pares binarios se asignan a tonos en orden Gray (`00→0`, `01→1`,
`11→2`, `10→3`). Así, tonos adyacentes representan palabras que difieren en un
bit, aunque la métrica principal sigue siendo la energía detectada por tono.

La parte activa dura `Ts=50 ms`; por tanto, la separación ortogonal básica es
`1/Ts=20 Hz`. Los tonos consecutivos están separados 280 Hz, es decir,
`280/20=14`, un múltiplo entero de `1/Ts`. Esta separación excede ampliamente
la resolución necesaria y da margen frente a reverberación y desviaciones de
frecuencia.

### 2.2 Multiplexación FDM y Nyquist

En cada slot se suman hasta cuatro senoidales, una por flujo activo. No se
serializan los colores en un canal único. Las frecuencias son:

| Canal | Tonos 4‑FSK [Hz] | Guarda a la banda siguiente |
|---|---|---:|
| R | 760, 1040, 1320, 1600 | 920 Hz |
| G | 2520, 2800, 3080, 3360 | 1000 Hz |
| B | 4360, 4640, 4920, 5200 | 1360 Hz |
| TXT | 6560, 6840, 7120, 7400 | — |

Con `Fs=44100 Hz`, la frecuencia de Nyquist es 22050 Hz. El tono de datos más
alto es 7400 Hz y el chirp llega a 8600 Hz, ambos muy por debajo de Nyquist. Las
guardas espectrales reducen interferencia entre subbandas; la validez definitiva
de la banda 600–8600 Hz debe comprobarse con la respuesta del parlante y del
micrófono usados.

### 2.3 Detección no coherente

El receptor no estima fase. Para cada slot aplica una ventana y una FFT; para
cada tono candidato suma la energía de tres bins alrededor de su frecuencia:

```text
E_m = Σ |R[k]|²,  k alrededor de f_m
m̂ = arg max_m E_m
```

La diferencia en dB entre la mayor y la segunda mayor energía se conserva como
indicador de confianza. Esta detección es apropiada para un canal acústico con
ecos, respuesta en frecuencia irregular y fase difícil de seguir.

### 2.4 Sincronización y desajuste de relojes

La trama comienza con un chirp ascendente de 0,80 s. El receptor obtiene su
posición mediante correlación cruzada normalizada. Un chirp descendente de 0,45
s marca el final. La distancia entre ambos permite estimar el número efectivo de
muestras por slot y corregir el error acumulativo producido por relojes de audio
distintos. Si el marcador no supera el umbral, la corrida se registra como fallo;
no se reemplaza silenciosamente por datos supuestamente válidos.

## 3. Parámetros de diseño

| Parámetro | Valor |
|---|---:|
| Frecuencia de muestreo | 44100 Hz |
| Modulación por subbanda | 4‑FSK no coherente |
| Bits por símbolo | 2 |
| Duración activa | 50 ms = 2205 muestras |
| Guarda temporal | 6 ms ≈ 265 muestras |
| Slot implementado | 2470 muestras ≈ 56,009 ms |
| Slots de payload | 1600 |
| Chirp inicial | 600→8600 Hz, 0,80 s |
| Chirp final | 8600→600 Hz, 0,45 s |
| Separación marcador/payload | 0,30 s a cada lado |
| Silencio inicial/final en el WAV | 0,35 s a cada lado |
| Umbral de correlación inicial | 0,22 |
| FFT de detección | 4096 puntos |
| Fracción analizada de cada slot | 0,82 |
| Ventana de tono TX | Tukey, α=0,22 |
| Ventana de análisis RX | Tukey, α=0,18 |
| Amplitud pico normalizada | 0,88 |

La imagen aporta `20·20·3·8 = 9600 bits`. La frase ocupa 53 bytes en UTF‑8
porque `¡` usa dos bytes, por lo que aporta 424 bits. La carga útil total es
10024 bits. Cada color requiere 1600 símbolos; el texto usa 212 y su subbanda
queda en silencio después de terminar.

El payload dura `1600·2470/44100 = 89,6145 s`. Sumando preámbulo, chirp final,
guardas de marcador y silencios, el WAV dura `92,1645 s`, por debajo del máximo
de 100 s con un margen de `7,8355 s`. La pequeña diferencia respecto de sumar
50 ms + 6 ms se debe al redondeo de la guarda a un número entero de muestras.

## 4. Implementación

Los datos se transforman de bytes a bits con orden MSB primero. Los tres planos
de color conservan el orden de filas del PNG. La imagen se carga únicamente si
mide exactamente 20×20: el programa no crea una imagen sustituta ni remuestrea
una captura del PDF. La fuente se conserva como `data/source_image.png` y tiene
SHA‑256 `e6943c2d8c199e21e58a751f877f9d5a6d49fb5ebed767b047b92426f008972a`.

Los histogramas entregados por u‑cursos sirven para verificar visualmente la
distribución de intensidades de la **fuente** R/G/B; no son histogramas de error
del enlace. El programa genera una comparación reproducible en
`results/loopback_sim/source_color_histograms.png`.

Archivos principales:

- `transmisor/transmitir.py`: codifica la imagen y el texto y reproduce el WAV.
- `receptor/recibir.py`: graba el audio, reconstruye imagen y texto, y genera
  automáticamente histogramas de intensidad R, G y B de la imagen recibida.
- `src/acoustic_fdm_fsk.py`: Tx, Rx, sincronización, canal simulado y métricas.
- `scripts/record_real_repetitions.py`: captura 21 WAV independientes.
- `scripts/analyze_real_recordings.py`: decodifica la serie y consolida errores.
- `scripts/run_loopback_simulation.py`: validación reproducible en simulación.
- `tests/test_acoustic_fdm_fsk.py`: invariantes, tiempo y loopback sin ruido.

El código fuente, las pruebas, las dependencias y su guía de ejecución se
entregan documentados en `entrega_codigo_proyecto2.zip`. También se generan ZIP
mínimos separados para el computador transmisor y el receptor.

## 5. Tasa y métricas de error

La tasa útil sobre la trama completa es:

```text
Rb,efectiva = 10024 bits / 92,1645 s = 108,762 bit/s
```

Durante el payload, la tasa útil promedio es 111,86 bit/s. Cada subbanda activa
tiene una tasa física de aproximadamente `2/0,056009 = 35,71 bit/s`; al inicio
las cuatro operan en paralelo.

Se informan métricas distintas para evitar ambigüedad:

- **Imagen:** píxeles erróneos por canal, píxeles RGB con cualquier error, BER
  por color y SER de los símbolos 4‑FSK.
- **Texto:** caracteres incorrectos (métrica pedida), BER sobre los bits
  detectados y SER de los 212 símbolos 4‑FSK.
- **Trama:** fallo de sincronización/decodificación y tasa de error de trama.

Para textos corruptos, el BER se calcula directamente con los bits recibidos.
No se re‑codifica el string mostrado, pues un byte UTF‑8 inválido puede producir
el carácter de reemplazo y distorsionar el conteo.

## 6. Resultados de verificación simulada (21 corridas)

El canal de depuración incluye AWGN con SNR nominal de 34 dB, una respuesta
impulsiva con reflexiones, zumbido de 60 Hz, ganancia aleatoria, offset inicial y
drift uniforme de hasta ±25 ppm. Con semilla 4112 se obtuvo:

| Métrica simulada | Resultado |
|---|---:|
| Corridas | 21 |
| Error medio/máximo de píxel RGB | 0 / 0 |
| Error medio por canal R/G/B | 0 / 0 / 0 |
| Error de caracteres del texto | 0 |
| BER del texto | 0 |
| SER 4-FSK del texto | 0 |
| Tasa útil de trama | 108,762 bit/s |
| Correlación media del preámbulo | ≈0,934 |
| Correlación media del marcador final | ≈0,943 |
| Slot efectivo medio | ≈2470 muestras |

![Reconstrucción simulada](../results/loopback_sim/reconstruction.png)

![Histogramas simulados de error](../results/loopback_sim/error_histograms.png)

Un histograma concentrado completamente en cero solo demuestra que este nivel
del simulador no produjo errores; no estima por sí solo el rendimiento del
enlace físico.

## 7. Experimento acústico real requerido

En el transmisor:

```powershell
python transmisor\transmitir.py --reproducir
```

Para una prueba individual, iniciar antes el receptor con
`python receptor\recibir.py escuchar --repeticiones 1`. Para capturar, combinar
y medir las 21 transmisiones directamente en el receptor:

```powershell
python receptor\recibir.py escuchar --repeticiones 21 `
  --imagen-original IMAGEN_20X20.jpg --texto-original MENSAJE.txt
```

También se mantiene el flujo separado para las 21 mediciones:

En el receptor, después de comprobar nivel y ausencia de clipping:

```powershell
python scripts\record_real_repetitions.py --repetitions 21
python scripts\analyze_real_recordings.py results\real_audio\recordings
```

El segundo comando produce `metrics_real.csv`, `summary_real.json`, histogramas
de errores, reconstrucción de la última corrida válida y conteo explícito de
fallos. Una corrida que no sincroniza se cuenta conservadoramente como trama
fallida; no se elimina de la estadística.

Completar antes de entregar:

| Métrica acústica real | Resultado medido |
|---|---:|
| Grabaciones analizadas | _pendiente (21)_ |
| Fallos de decodificación | _pendiente_ |
| Tasa de error de píxel RGB media | _pendiente_ |
| Error de caracteres medio | _pendiente_ |
| BER de texto media | _pendiente_ |
| SER 4-FSK de texto media | _pendiente_ |
| Tasa de error de trama | _pendiente_ |
| Distancia y condiciones de sala | _pendiente_ |

## 8. Discusión

El diseño privilegia robustez sobre velocidad. La gran separación entre tonos,
las guardas entre bandas y la detección no coherente reducen sensibilidad a fase
y crosstalk. El marcador final evita que un pequeño error de reloj desplace las
ventanas al final de los 1600 slots. El precio es una duración cercana al límite:
solo quedan 7,84 s de margen, por lo que aumentar `Ts` a 60 ms haría que la trama
supere los 100 s. Si la sala real presenta errores, conviene primero ajustar
volumen, distancia, orientación, ecualización o guarda sin incrementar la
duración; otra alternativa requiere rediseñar M o codificación y volver a medir.

El canal de texto finaliza mucho antes que los colores. Mantenerlo en silencio
evita transmitir símbolos de relleno innecesarios, aunque la duración total sigue
determinada por los 3200 bits de cada plano RGB. No se agregó FEC para conservar
una cadena fácil de explicar; un CRC por canal sería una extensión útil para
distinguir reconstrucciones válidas de corrupciones no evidentes.

## 9. Conclusiones

Se implementó un enlace SISO acústico que cumple la arquitectura solicitada:
cuatro canales FDM simultáneos, 4‑FSK, imagen oficial 20×20, frase exacta y trama
de 92,1645 s. El receptor sincroniza, compensa drift y decide por energía FFT.
Las pruebas automáticas y 21 simulaciones reproducibles verifican la cadena
digital, pero la conclusión experimental final depende de las 21 transmisiones
entre parlante y micrófono reales. Esas mediciones deben incorporarse en la tabla
de la Sección 7 y en las láminas de resultados antes de presentar.
