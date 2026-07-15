# Proyecto 2-1 EL4112 — enlace acústico FDM/4-FSK

El transmisor codifica la imagen RGB oficial de 20×20 píxeles y la frase
`¡Principios de Comunicaciones primavera 2026 EL4112!` como tonos audibles.
El receptor permite elegir cuántas transmisiones grabar, conserva cada WAV y
combina sus energías FSK para reconstruir `rx_image.png` y `rx_text.txt`. Al
decodificar cada grabación genera automáticamente histogramas de intensidad
separados para los canales rojo, verde y azul de la imagen recibida.

La frase oficial sólo está definida en `src/tx.py`, que no se incluye en el ZIP
receptor. TXT transmite primero una cabecera de 1 byte con su longitud; por eso
RX obtiene del audio tanto cuántos bytes leer como cuáles son sus caracteres.

La implementación corresponde a la alternativa **M-FSK/M-PAM** del enunciado:
usa 4-FSK, dura aproximadamente 92,16 s y queda bajo el máximo de 100 s. No es
necesario implementar además la alternativa M-PSK/M-QAM de 150 s.

## Archivos útiles, en orden de importancia

1. `transmisor/transmitir.py`: programa que se ejecuta en el computador TX.
2. `receptor/recibir.py`: programa que graba y/o decodifica en el computador RX.
3. `src/acoustic_fdm_fsk.py`: núcleo de codificación, modulación, sincronización,
   demodulación, reconstrucción y métricas.
4. `src/tx.py`, `src/rx.py` y `src/audio_io.py`: interfaces breves que separan
   las funciones usadas por cada extremo.
5. `data/source_image.png`: imagen oficial; solo la necesita el transmisor y el
   análisis de errores, no la reconstrucción normal del receptor.
6. `scripts/run_loopback_simulation.py`: valida 21 transmisiones simuladas.
7. `scripts/record_real_repetitions.py`: graba las 21 transmisiones acústicas.
8. `scripts/analyze_real_recordings.py`: calcula errores e histogramas reales.
9. `scripts/package_nodes.py`: regenera los ZIP mínimos de TX y RX.
10. `scripts/package_submission.py`: regenera el ZIP general del código.
11. `tests/test_acoustic_fdm_fsk.py`: pruebas automáticas de invariantes.

Los antiguos lanzadores y decodificadores duplicados fueron retirados. El
proyecto requiere Python 3.10 o superior; por eso no usa
`from __future__ import annotations`.

## Instalación

Desde la raíz del proyecto:

```powershell
python -m pip install -r requirements.txt
```

## Primera prueba sin usar micrófono

```powershell
python transmisor\transmitir.py
python receptor\recibir.py decodificar results\real_audio\tx_frame.wav
```

Esta prueba verifica todo el software, pero no prueba el canal físico.

## Prueba acústica con parlante y micrófono

Iniciar primero el receptor:

```powershell
python receptor\recibir.py escuchar --repeticiones 5
```

Mientras indique que está grabando, ejecutar en otra terminal o computador:

```powershell
python transmisor\transmitir.py --reproducir
```

`escuchar` es el subcomando que activa el micrófono y decodifica. La opción
`--repeticiones 5` hace cinco capturas independientes y genera un consenso;
si se omite en una terminal interactiva, el programa pregunta y propone 21.
Una sola toma sigue siendo válida con `--repeticiones 1`.

Después de grabar, `escuchar` decodifica sin pasos adicionales y guarda, junto
con la imagen, `histograma_canal_rojo.png`, `histograma_canal_verde.png` e
`histograma_canal_azul.png`. Si hay varias tomas, los genera para cada resultado
individual y para la imagen final de consenso.

Para calcular tasas e histogramas de error dentro del receptor:

```powershell
python receptor\recibir.py escuchar --repeticiones 21 `
  --imagen-original data\source_image.png `
  --texto-original data\original_text.txt
```

Los JPG de histogramas RGB de U-Cursos son referencias de distribución de
intensidad; no son las imágenes originales ni histogramas de error.

## Verificación y experimento de 21 repeticiones

```powershell
python -m unittest discover -s tests -v
python scripts\run_loopback_simulation.py --repetitions 21
python scripts\record_real_repetitions.py --repetitions 21
python scripts\analyze_real_recordings.py results\real_audio\recordings
```

La simulación no sustituye las 21 transmisiones reales exigidas para estimar
errores e histogramas.

## Paquetes separados

```powershell
python scripts\package_nodes.py
```

Esto crea `distribucion/transmisor_el4112.zip` y
`distribucion/receptor_el4112.zip`. Cada uno contiene su programa, el subconjunto
del núcleo que importa, instrucciones y dependencias; el ZIP transmisor agrega
la imagen fuente.

La guía operativa completa está en `GUIA_EJECUCION.md` y en
`documentacion_latex/03_guia_ejecucion_readme.tex`.
