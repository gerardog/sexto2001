# Recuperación fotográfica

Revisión visual de todas las imágenes; coincidencia de escenas, objetos y epígrafes. No se identifican personas por sus caras ni se verifica su estado de salud. Todas las asociaciones son heurísticas, no nombres de archivo comprobados.

Las 96 entradas originales se conservan sin recomprimir; las miniaturas son derivadas. El inventario JSON registra cada referencia histórica, su estado, confianza, justificación y SHA-256 de cada archivo recibido. Las copias similares se preservan para auditoría. Las fotos no asociadas no se descartan.

Reproducir: `python scripts/recover_photos.py --inputs recuperadas/inputs.json --matches recuperadas/matches.json` (requiere Pillow).
