"""Normalización de textos para impresión de etiquetas (criterio DNRPA).

Regla operativa sobre el número grabado en el block:

- Se transcribe literalmente todo carácter ASCII imprimible (0x20-0x7E),
  incluido el asterisco '*' (0x2A).
- Se quitan los espacios en blanco.
- Se omiten los caracteres no ASCII (estrellas decorativas, símbolos, logos),
  SIN reemplazarlos por otro carácter.
- No se balancean ni se inventan caracteres (si hay un solo '*', queda uno).
- No se aplican sustituciones de OCR (O->0, I->1, L->1): eso es solo para
  comparar, nunca para imprimir.
"""

_ASCII_MIN = 0x20
_ASCII_MAX = 0x7E


def normalize_motor(raw: str | None) -> tuple[str, list[str]]:
    """Devuelve (texto_normalizado, caracteres_omitidos).

    Los espacios se descartan en silencio (no se computan). Los caracteres no
    ASCII se devuelven en `omitidos` para poder avisar al operador que se
    excluyeron, pero nunca se sustituyen.
    """
    if not raw:
        return "", []

    kept: list[str] = []
    omitted: list[str] = []

    for ch in str(raw):
        if ch.isspace():
            continue
        code = ord(ch)
        if _ASCII_MIN <= code <= _ASCII_MAX:
            kept.append(ch)
        else:
            omitted.append(ch)

    return "".join(kept), omitted
