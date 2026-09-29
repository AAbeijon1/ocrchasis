"""Criterio unificado de validación MOTOR vs ETIQUETA.

El MOTOR es la fuente de verdad: se exige que el número de motor normalizado
esté 100% contenido en el texto de la etiqueta. Un solo carácter distinto
(301264 vs 301265) corresponde a otra pieza y debe dar NG.

Normalización:
  - mayúsculas
  - sustitución de caracteres ambiguos de OCR: O->0, I->1, L->1
  - separar por no-alfanuméricos y descartar palabras de encabezado ruidosas
    (ETIQUETA, MOTOR, CHASIS, SERIAL, NUMERO, ...)
"""

import re

_AMBIGUOUS = str.maketrans({
    "O": "0",
    "I": "1",
    "L": "1",
})

_NOISE_WORDS = {
    "ETIQUETA", "MOTOR", "CHASIS", "SERIAL", "NUMERO", "NRO",
    "CODIGO", "COD", "BARCODE", "MODELO", "OK", "NG",
}


def normalize(text) -> str:
    """Normaliza un texto para comparación (fuente de verdad = MOTOR)."""
    if not text:
        return ""
    s = str(text).upper().translate(_AMBIGUOUS)
    tokens = re.split(r"[^A-Z0-9]+", s)
    kept = [t for t in tokens if t and t not in _NOISE_WORDS]
    return "".join(kept)


def _lcs(a: str, b: str) -> str:
    """Longest Common Substring contiguo (para métrica de cobertura informativa)."""
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    best, end = 0, 0
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
                if dp[i][j] > best:
                    best = dp[i][j]
                    end = i
    return a[end - best:end]


def compute_match(motor_text, etiqueta_text) -> dict:
    """Criterio homogéneo de validación.

    Devuelve: {"match": bool|None, "similarity": float, "matched_token": str|None}
      - match=True   -> el motor normalizado está 100% dentro de la etiqueta.
      - match=False  -> no coincide (otra pieza).
      - match=None   -> falta alguno de los dos textos (no evaluable).
      - similarity   -> cobertura del motor: 1.0 si está completo; si no, el
                        largo del fragmento común / largo del motor.
    """
    a = normalize(motor_text)     # motor = fuente de verdad
    b = normalize(etiqueta_text)
    if not a or not b:
        return {"match": None, "similarity": 0.0, "matched_token": None}
    if a in b:
        return {"match": True, "similarity": 1.0, "matched_token": a}
    lcs = _lcs(a, b)
    sim = round(len(lcs) / len(a), 4) if a else 0.0
    return {"match": False, "similarity": sim, "matched_token": lcs or None}


def coverage(motor_text, etiqueta_text) -> float:
    """Cobertura del motor dentro de la etiqueta (0..1)."""
    return compute_match(motor_text, etiqueta_text)["similarity"]