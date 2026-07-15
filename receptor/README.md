# Computador receptor

Este equipo escucha el audio por el micrófono, detecta los tonos 4-FSK y
reconstruye `rx_image.png` y `rx_text.txt`.

Cada decodificacion tambien genera tres histogramas de intensidad de la imagen
recibida: `histograma_canal_rojo.png`, `histograma_canal_verde.png` e
`histograma_canal_azul.png`. En el modo de repeticiones se guardan tanto para
cada toma individual como para la imagen final de consenso.

Requiere Python 3.10 o superior. No necesita la imagen original para
reconstruir: obtiene los valores RGB y los caracteres desde el WAV grabado.
Tampoco contiene la frase oficial: lee primero una cabecera TXT de 1 byte que
indica la longitud y después decodifica esa cantidad de bytes desde los tonos.

Instalación:

```powershell
python -m pip install -r receptor\requirements.txt
```

Grabar y decodificar automáticamente:

```powershell
python receptor\recibir.py escuchar
```

El programa pregunta antes cuántas transmisiones se grabarán (Enter acepta las
21 recomendadas). También puede indicarse sin pregunta:

```powershell
python receptor\recibir.py escuchar --repeticiones 5
```

Se muestra el avance `1/5`, `2/5`, etc.; cada toma queda en un WAV separado y
la salida final combina las energías FSK normalizadas de todas las tomas
válidas. Esto suele ser más robusto que elegir una toma o votar píxeles finales.

Para obtener las tasas e histogramas de error reales se necesitan los
originales (sin ellos no existe una referencia con la cual comparar). Como el
ZIP ya los incluye en `data`, basta ejecutar y responder 21:

```powershell
python receptor\recibir.py escuchar
```

El comando equivalente, escrito completamente, es:

```powershell
python receptor\recibir.py escuchar --repeticiones 21 `
  --imagen-original data\source_image.png `
  --texto-original data\original_text.txt
```

Esto crea `metricas_repeticiones.csv` e `histogramas_error.png`. Se acepta JPG
si mide exactamente 20×20; no se redimensiona porque eso cambiaría los píxeles.
Los tres JPG de histogramas RGB entregados en U-Cursos describen intensidades
de la fuente y no sustituyen los histogramas de errores de las ≈21 pruebas.
El ZIP receptor incluye esos tres JPG y también las referencias originales en
`data` únicamente para evaluar errores; la reconstrucción no consulta esos
archivos.

Durante el mensaje `Grabando...`, iniciar la reproducción en el transmisor.
También se puede separar el proceso:

```powershell
python receptor\recibir.py grabar
python receptor\recibir.py decodificar results\receptor\rx_recording.wav
```

La grabación predeterminada dura 105 s; el límite de 100 s corresponde a la
trama transmitida, que dura aproximadamente 92,16 s.

Una sola grabación completa contiene simultáneamente R, G, B y TXT. El WAV se
conserva y puede volver a procesarse con `decodificar` sin usar otra vez el
micrófono; una nueva toma sólo es necesaria si la captura quedó incompleta,
saturada o demasiado ruidosa.
