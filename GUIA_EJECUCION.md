# Guía directa de ejecución

## 1. Requisitos

- Windows, Linux o macOS con Python 3.10 o superior.
- Parlante para transmitir y micrófono para recibir.
- Para la prueba local, un solo computador puede usar ambos dispositivos.

Instalar desde la raíz:

```powershell
python -m pip install -r requirements.txt
```

## 2. Verificar el software

Ejecutar las pruebas automáticas:

```powershell
python -m unittest discover -s tests -v
```

Ejecutar 21 repeticiones simuladas:

```powershell
python scripts\run_loopback_simulation.py --repetitions 21
```

## 3. Generar el audio transmisor

```powershell
python transmisor\transmitir.py
```

Se crean `results/real_audio/tx_frame.wav` y `tx_metadata.json`. La trama debe
durar cerca de 92,16 s, bajo el límite de 100 s.

## 4. Probar sin canal acústico

Decodificar directamente el WAV generado:

```powershell
python receptor\recibir.py decodificar results\real_audio\tx_frame.wav
```

Comprobar:

- `results/receptor/decoded/rx_image.png`;
- `results/receptor/decoded/histograma_canal_rojo.png`;
- `results/receptor/decoded/histograma_canal_verde.png`;
- `results/receptor/decoded/histograma_canal_azul.png`;
- `results/receptor/decoded/rx_text.txt`;
- `results/receptor/decoded/decode_summary.json`.

## 5. Probar acústicamente con un solo computador

Abrir dos terminales en la raíz. En la primera:

```powershell
python receptor\recibir.py escuchar --repeticiones 5
```

Cuando aparezca `Grabando`, ejecutar en la segunda:

```powershell
python transmisor\transmitir.py --reproducir
```

El micrófono debe oír el parlante físicamente. No usar auriculares. Mantener
volumen moderado, desactivar notificaciones y no hablar durante la transmisión.

Si el controlador de audio no permite dos procesos simultáneos, reproducir
`results/real_audio/tx_frame.wav` con un reproductor normal mientras el receptor
está grabando. Esta sigue siendo una prueba parlante→aire→micrófono local.

## 6. Qué ocurre con varias grabaciones

`escuchar` es un subcomando de `recibir.py`. Con `--repeticiones N` realiza:

- graba cada transmisión desde el micrófono;
- decodifica automáticamente el WAV recién capturado;
- reconstruye la imagen y el texto;
- genera histogramas de intensidad rojo, verde y azul para cada toma;
- genera nuevamente esos histogramas para el consenso final.

1. pregunta `N` si no fue indicado (valor recomendado: 21);
2. graba `rx_01.wav` hasta `rx_NN.wav`, mostrando `1/N`, `2/N`, etc.;
3. decodifica y conserva cada toma por separado;
4. suma las energías FSK normalizadas de las tomas válidas;
5. decide los símbolos del consenso y reconstruye RGB y texto UTF-8;
6. guarda imagen, texto y resumen finales.

No graba cuatro veces ni una vez por canal: R, G, B y TXT viajan
simultáneamente por FDM dentro de la misma señal. El WAV guardado se puede
decodificar otra vez sin volver a grabar:

```powershell
python receptor\recibir.py decodificar results\receptor\rx_recording_repeticiones\rx_01.wav
```

## 7. Campaña real de 21 repeticiones e histogramas

En el receptor:

```powershell
python receptor\recibir.py escuchar --repeticiones 21 `
  --imagen-original data\source_image.png `
  --texto-original data\original_text.txt
```

En cada repetición, iniciar la reproducción del transmisor inmediatamente
después de comenzar la grabación. El receptor crea directamente
`metricas_repeticiones.csv` e `histogramas_error.png`. Como alternativa, el
flujo separado para campañas ya grabadas sigue disponible:

```powershell
python scripts\analyze_real_recordings.py results\real_audio\recordings
```

El análisis separado produce `metrics_real.csv`, `summary_real.json` e histogramas. Los
fallos de sincronización se conservan y cuentan como errores; no deben omitirse.

## 8. Preparar los dos equipos

Regenerar paquetes:

```powershell
python scripts\package_nodes.py
```

- En TX, descomprimir `transmisor_el4112.zip`, instalar
  `transmisor/requirements.txt` y ejecutar `transmisor/transmitir.py`.
- En RX, descomprimir `receptor_el4112.zip`, instalar
  `receptor/requirements.txt` y ejecutar `receptor/recibir.py`.

El receptor no necesita `source_image.png` ni conoce la frase para reconstruir. Para
medir errores sí deben entregarse explícitamente los originales. Sabe por el
protocolo que la imagen es de 20×20 píxeles, pero la longitud TXT viene en una
cabecera de 1 byte transmitida por audio y los caracteres vienen a continuación.

## 9. Qué falta para una entrega final

El código y la simulación pueden verificarse localmente. Para cerrar los datos
experimentales todavía deben existir 21 WAV acústicos reales y sus estadísticas.
También hay que completar nombres de integrantes, condiciones de la sala,
distancia, volumen y resultados reales en el informe/presentación.
