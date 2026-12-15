"""Criterio unificado de validación MOTOR vs ETIQUETA.

El MOTOR es la fuente de verdad: el texto de la etiqueta debe ser EXACTAMENTE
igual al número del motor, carácter por carácter.

Son significativos:
  - espacios internos (uno de más o de menos => NG)
  - mayúsculas/minúsculas
  - asteriscos y cualquier otro símbolo
  - cualquier carácter extra o faltante

Solo se recortan los espacios/saltos externos (artefacto de OCR/borde); el
contenido interno se compara tal cual.
"""

from difflib import SequenceMatcher


def compute_match(motor_text, etiqueta_text) -> dict:
    """Compara el motor (fuente de verdad) contra la etiqueta de forma exacta.

    Devuelve: {"match": bool|None, "similarity": float, "matched_token": str|None}
      - match=True   -> ambos textos son idénticos (tras recortar extremos).
      - match=False  -> cualquier diferencia (espacio, mayúscula, símbolo, etc.).
      - match=None   -> falta alguno de los dos textos (no evaluable).
      - similarity   -> 1.0 si es idéntico; si no, ratio de similitud informativo.
    """
    a = str(motor_text).strip() if motor_text is not None else ""
    b = str(etiqueta_text).strip() if etiqueta_text is not None else ""
    if not a or not b:
        return {"match": None, "similarity": 0.0, "matched_token": None}
    if a == b:
        return {"match": True, "similarity": 1.0, "matched_token": b}
    sim = round(SequenceMatcher(None, a, b).ratio(), 4)
    return {"match": False, "similarity": sim, "matched_token": None}


def coverage(motor_text, etiqueta_text) -> float:
    """Compatibilidad: similitud exacta (1.0 solo si coinciden)."""
    return compute_match(motor_text, etiqueta_text)["similarity"]
