"""Normalización de textos para impresión de etiquetas (criterio exacto).

La etiqueta impresa debe ser EXACTAMENTE igual al chasis del motor:

- Se conservan los espacios internos tal cual (si el motor no tiene espacio,
  no se agrega; si lo tiene, se mantiene).
- Se conservan mayúsculas y minúsculas.
- Se conserva todo carácter ASCII imprimible (0x20-0x7E), incluido '*'.
- Se omiten únicamente los caracteres no ASCII (símbolos decorativos, logos),
  SIN reemplazarlos por otro carácter.
- Se recortan únicamente los espacios/saltos externos; los tabs/saltos de
  línea internos (artefactos de OCR) se omiten.
- No se aplican sustituciones de OCR (O->0, I->1, L->1): eso rompería la
  igualdad exacta con el motor.
"""

_ASCII_MIN = 0x20
_ASCII_MAX = 0x7E


def normalize_motor(raw: str | None) -> tuple[str, list[str]]:
    """Devuelve (texto_normalizado, caracteres_omitidos).

    Conserva espacios internos, mayúsculas/minúsculas y símbolos ASCII.
    Los caracteres no ASCII se devuelven en `omitidos` para poder avisar al
    operador que se excluyeron, pero nunca se sustituyen.
    """
    if not raw:
        return "", []

    kept: list[str] = []
    omitted: list[str] = []

    for ch in str(raw).strip():
        code = ord(ch)
        if _ASCII_MIN <= code <= _ASCII_MAX:
            kept.append(ch)
        elif ch in "\t\r\n":
            continue
        else:
            omitted.append(ch)

    return "".join(kept), omitted
