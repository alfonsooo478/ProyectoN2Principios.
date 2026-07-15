# Computador transmisor

Este equipo **codifica** la imagen y el texto, genera los tonos FDM/4-FSK y
los reproduce por el parlante. No reconstruye la información recibida.

Requiere Python 3.10 o superior. El ZIP ya incluye el núcleo compartido y la
imagen oficial `data/source_image.png`.

Instalación:

```powershell
python -m pip install -r transmisor\requirements.txt
```

Generar el WAV sin reproducirlo:

```powershell
python transmisor\transmitir.py
```

Transmitirlo por el parlante:

```powershell
python transmisor\transmitir.py --reproducir
```

Antes de usar `--reproducir`, el receptor debe haber comenzado a grabar.
La salida esperada dura cerca de 92,16 s y transporta 10024 bits útiles.
