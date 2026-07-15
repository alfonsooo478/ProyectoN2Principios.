# Plan narrativo de la presentación EL4112

## Audiencia y objetivo

Profesor, auxiliares y compañeros con formación en comunicaciones. La exposición
debe demostrar cumplimiento técnico, explicar decisiones y separar claramente
la validación simulada de la medición acústica todavía pendiente.

## Arco narrativo

Partir del problema y la restricción de 100 s; mostrar el paralelismo FDM; probar
que los parámetros satisfacen ortogonalidad, Nyquist y tiempo; explicar la
sincronización/demodulación; definir métricas; cerrar con evidencia, límites y el
paso experimental real.

## Láminas

1. Portada: objetivo, 4 canales y cifras clave.
2. Cadena completa: flujo Tx→canal→Rx con objetos editables.
3. Presupuesto temporal: métricas y barra apilada editable.
4. Plan espectral: tabla editable y espectrograma técnico.
5. Receptor: sincronización, drift y evidencia de márgenes de energía.
6. Integridad de datos: imagen oficial, reconstrucción y métricas separadas.
7. Resultados: 21 simulaciones, advertencia de medición real pendiente y campos a reemplazar.
8. Conclusiones: cumplimiento, compromisos y siguiente paso experimental.

## Fuentes

- Enunciado local `Proyecto_No._2-1_EL4112_otoA_o_2026.pdf`.
- Configuración y métricas producidas por `src/acoustic_fdm_fsk.py`.
- `results/loopback_sim/summary.json` y `metrics_repetitions.csv`.
- PNG oficial `data/source_image.png` y gráficos generados localmente.

## Sistema visual

Formato 16:9. Fondo azul petróleo oscuro, acentos cian/verde, amarillo y coral;
tipografía Poppins/Lato; paneles blancos de alto contraste; motivos de ondas y
bandas espectrales. Las imágenes técnicas se usan como evidencia, no como fondo
decorativo dominante.

## Plan de imágenes y recursos

No se requiere generación de imágenes: se dispone de la imagen oficial, el
espectrograma, reconstrucción, histogramas y márgenes de energía. Los diagramas
y la barra de tiempo se construyen con formas y texto editables; las figuras
científicas complejas se incrustan como artefactos de medición con sus títulos
y ejes originales.

## Editabilidad

Títulos, cifras, tablas, etiquetas, bloques y notas del expositor serán objetos
editables. Las figuras rasterizadas se limitan a resultados científicos ya
generados. La lámina 7 deja campos visibles y editables para reemplazar por las
21 mediciones acústicas reales.
