import base64
import time
import httpx
import cv2
import numpy as np

from app.config import OPENROUTER_API_KEY, OPENROUTER_MODEL, OPENROUTER_BASE_URL


CLASSIFY_PROMPT = (
    "You are an industrial inspector. A green rectangle is drawn on a motorcycle engine photo. "
    "Look at what is inside the green rectangle and classify it:\n"
    "- MOTOR: if it is a metal surface on the engine block with characters stamped/engraved directly into the metal.\n"
    "- ETIQUETA: if it is a paper label, sticker, barcode, cardboard box, packaging, or any printed text.\n"
    "- FONDO: if it is a wall, window, floor, or background object with no engine parts.\n\n"
    "Respond with ONLY one word: MOTOR, ETIQUETA, or FONDO."
)

OCR_PROMPT = (
    "You are reading a serial number stamped on a metal engine plate. "
    "The image shows a close-up of a motorcycle engine block. "
    "There is a green rectangle marking the area with the stamped serial number. "
    "Transcribe the characters EXACTLY as they are engraved or stamped into the metal, "
    "preserving every character: spaces, upper/lowercase, asterisks and symbols. "
    "Do not insert or remove characters. Do not normalize case.\n"
    "Respond with ONLY the serial number characters. Example: 152FMH 26A75691\n"
    "If you cannot read any characters, respond with an empty string."
)

# Llamada ÚNICA que fusiona la clasificación (MOTOR/ETIQUETA/FONDO) con la lectura
# del serial: evita 2 round-trips a OpenRouter y reduce el OCR del motor a la mitad.
COMBINED_MOTOR_PROMPT = (
    "You are an industrial OCR assistant. The image shows a motorcycle engine and may contain "
    "up to 4 panels arranged in a grid (2x2). Each panel is a close-up with a green rectangle. "
    "Transcribe the serial number that is physically stamped/engraved into the metal plate "
    "inside the green rectangle, EXACTLY as it appears: preserve every space, upper/lowercase, "
    "asterisk and symbol, without inserting or removing characters.\n"
    "If a panel shows a paper label, sticker, barcode, or background instead of a metal plate with "
    "a stamped serial number, ignore that panel.\n"
    "Respond with ONLY the serial number characters. Example: 152FMH 26A75691\n"
    "If no panel shows a readable stamped serial number, respond with an empty string."
)


def _image_to_data_url(image_bytes: bytes) -> str:
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


def _crop_with_padding(frame, bbox):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox["x1"], bbox["y1"], bbox["x2"], bbox["y2"]
    bw, bh = x2 - x1, y2 - y1
    pad_x = int(bw * 0.15)
    pad_y = int(bh * 0.15)
    cx1 = max(0, x1 - pad_x)
    cy1 = max(0, y1 - pad_y)
    cx2 = min(w, x2 + pad_x)
    cy2 = min(h, y2 + pad_y)
    crop = frame[cy1:cy2, cx1:cx2].copy()
    cv2.rectangle(crop, (x1 - cx1, y1 - cy1), (x2 - cx1, y2 - cy1), (0, 255, 0), 3)
    return crop


def _cell_fit(crop, side):
    """Encaja un crop en una celda cuadrada blanca de `side`px, escalando a su lado mayor."""
    ch, cw = crop.shape[:2]
    scale = side / max(cw, ch) if max(cw, ch) > 0 else 1.0
    if scale != 1.0:
        crop = cv2.resize(crop, (max(1, int(cw * scale)), max(1, int(ch * scale))),
                          interpolation=cv2.INTER_CUBIC)
    canvas = np.full((side, side, 3), 255, dtype=np.uint8)
    ch, cw = crop.shape[:2]
    y0 = (side - ch) // 2
    x0 = (side - cw) // 2
    canvas[y0:y0 + ch, x0:x0 + cw] = crop
    return canvas


def _prepare_collage_data_url(frames, bbox, cell_side=640):
    """Compone hasta 4 crops del bbox en una grilla (1x1, 1x2 o 2x2) -> una sola imagen."""
    frames = [f for f in frames if f is not None][:4]
    if not frames:
        return None
    cells = [_cell_fit(_crop_with_padding(f, bbox), cell_side) for f in frames]
    if len(cells) == 1:
        grid = cells[0]
    elif len(cells) == 2:
        grid = np.hstack(cells)
    else:
        if len(cells) == 3:
            cells.append(np.full((cell_side, cell_side, 3), 255, dtype=np.uint8))
        row1 = np.hstack(cells[0:2])
        row2 = np.hstack(cells[2:4])
        grid = np.vstack([row1, row2])
    _, buf = cv2.imencode(".jpg", grid, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return _image_to_data_url(buf.tobytes())


def _clean_serial(result: str) -> str:
    clean = result.replace("\r", " ").replace("\n", " ").strip()
    if len(clean) > 30:
        return ""
    if len(set(clean)) <= 2 and len(clean) > 5:
        return ""
    return clean


def _prepare_crop(frame, bbox):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox["x1"], bbox["y1"], bbox["x2"], bbox["y2"]
    bw, bh = x2 - x1, y2 - y1
    pad_x = int(bw * 0.15)
    pad_y = int(bh * 0.15)
    cx1 = max(0, x1 - pad_x)
    cy1 = max(0, y1 - pad_y)
    cx2 = min(w, x2 + pad_x)
    cy2 = min(h, y2 + pad_y)
    crop = frame[cy1:cy2, cx1:cx2].copy()
    cv2.rectangle(crop, (x1 - cx1, y1 - cy1), (x2 - cx1, y2 - cy1), (0, 255, 0), 3)
    ch, cw = crop.shape[:2]
    # Escalar SIEMPRE a lado mayor ~1280: si el ROI viene chico (frame a 640px y
    # el número grabado ocupa pocos px), lo ampliamos para que el LLM lo lea bien.
    target = 1280
    scale = target / max(cw, ch) if max(cw, ch) > 0 else 1.0
    if scale != 1.0:
        crop = cv2.resize(crop, (max(1, int(cw * scale)), max(1, int(ch * scale))),
                          interpolation=cv2.INTER_CUBIC)
    _, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return _image_to_data_url(buf.tobytes())


def _call_model(system_prompt, user_text, data_url, max_tokens=64, retries=1, timeout=20.0):
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    last_exc = None
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    f"{OPENROUTER_BASE_URL}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                return (data["choices"][0]["message"].get("content") or "").strip()
        except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError, httpx.HTTPStatusError) as e:
            last_exc = e
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise last_exc


def classify_bbox(frame: np.ndarray, bbox: dict) -> str:
    if not OPENROUTER_API_KEY:
        return "ETIQUETA"
    data_url = _prepare_crop(frame, bbox)
    result = _call_model(
        CLASSIFY_PROMPT,
        "Classify what is inside the green rectangle: MOTOR, ETIQUETA, or FONDO.",
        data_url,
        max_tokens=16,
    )
    upper = result.upper().strip()
    if "MOTOR" in upper:
        return "MOTOR"
    if "FONDO" in upper:
        return "FONDO"
    return "ETIQUETA"


def read_motor_number(frame: np.ndarray, bbox: dict) -> str:
    if not OPENROUTER_API_KEY:
        return ""
    data_url = _prepare_crop(frame, bbox)
    result = _call_model(
        OCR_PROMPT,
        "Read the serial number stamped on the metal plate inside the green rectangle. "
        "Respond with ONLY the alphanumeric characters.",
        data_url,
        max_tokens=64,
    )
    clean = result.replace("\r", " ").replace("\n", " ").strip()
    if len(clean) > 30:
        return ""
    if len(set(clean)) <= 2 and len(clean) > 5:
        return ""
    return clean


def read_motor_collage(frames, bbox: dict) -> str:
    """Una sola llamada a OpenRouter sobre una grilla de hasta 4 crops del bbox.
    Fusiona clasificación + lectura: lee el serial estampado, o devuelve "" si no hay."""
    if not OPENROUTER_API_KEY:
        return ""
    data_url = _prepare_collage_data_url(frames, bbox)
    if data_url is None:
        return ""
    result = _call_model(
        COMBINED_MOTOR_PROMPT,
        "Read the stamped serial number. Respond with ONLY the alphanumeric characters, "
        "or an empty string if none is readable.",
        data_url,
        max_tokens=64,
    )
    return _clean_serial(result)


def inspect_bbox(frame: np.ndarray, bbox: dict) -> dict:
    motor_number = read_motor_collage([frame], bbox)
    return {
        "is_motor": bool(motor_number),
        "motor_number": motor_number,
        "raw": "MOTOR: " + motor_number if motor_number else "",
    }


def extract_motor_number(frame: np.ndarray, bbox: dict) -> str:
    result = inspect_bbox(frame, bbox)
    return result["motor_number"] if result["is_motor"] else ""


LABEL_OCR_PROMPT = (
    "You are reading a paper label or sticker attached to a motorcycle engine. "
    "The image shows a white or light-gray label with printed text and possibly a barcode. "
    "Transcribe the printed serial text EXACTLY as it appears: preserve every space, "
    "upper/lowercase, asterisk and symbol. Do not insert or remove characters. "
    "Ignore the barcode lines and read only the human-readable characters.\n"
    "Respond with ONLY the text characters. "
    "If you cannot read any characters, respond with an empty string."
)


def read_label_text(frame: np.ndarray, bbox: dict) -> str:
    if not OPENROUTER_API_KEY:
        return ""
    data_url = _prepare_crop(frame, bbox)
    result = _call_model(
        LABEL_OCR_PROMPT,
        "Read all text printed on the label inside the green rectangle.",
        data_url,
        max_tokens=64,
    )
    clean = result.replace("\n", " ").strip()
    if len(clean) > 50:
        return ""
    return clean


LABEL_COLLAGE_PROMPT = (
    "You are reading the identification number printed on a paper label or sticker attached to a "
    "motorcycle engine. The image may contain up to 4 panels arranged in a grid (2x2). Each panel "
    "is a close-up with a green rectangle around the label. Transcribe the serial number printed on "
    "the label inside the green rectangle EXACTLY as it appears, preserving every space, "
    "upper/lowercase, asterisk and symbol, without inserting or removing characters.\n"
    "Ignore barcode lines, logos, or decorative text.\n"
    "Respond with ONLY the serial number characters. Example: 26A75691\n"
    "If no readable printed serial number is present, respond with an empty string."
)


def read_label_collage(frames, bbox: dict) -> str:
    """Igual que el motor: UNA sola llamada a OpenRouter sobre una grilla de hasta 4
    crops del bbox, leyendo el número impreso de la etiqueta (sin barcode)."""
    if not OPENROUTER_API_KEY:
        return ""
    data_url = _prepare_collage_data_url(frames, bbox)
    if data_url is None:
        return ""
    result = _call_model(
        LABEL_COLLAGE_PROMPT,
        "Read the printed serial number on the label exactly as printed. Respond with ONLY the "
        "characters, preserving spaces and case, or an empty string if none is readable.",
        data_url,
        max_tokens=64,
    )
    clean = result.replace("\r", " ").replace("\n", " ").strip()
    if len(clean) > 30:
        return ""
    if len(set(clean)) <= 2 and len(clean) > 5:
        return ""
    return clean


JUDGE_PROMPT = (
    "You are a barcode verification expert. A barcode scanner read this text from a label: '{barcode_text}'. "
    "An OCR system read this text from the same label: '{ocr_text}'. "
    "Look at the image inside the green rectangle. Determine which alphanumeric characters are the actual "
    "content of the barcode (ignoring extra text like model numbers, descriptions, or instructions). "
    "Respond with ONLY the alphanumeric characters that belong to the barcode. "
    "If you cannot determine the barcode content, respond with an empty string."
)


def judge_barcode(frame: np.ndarray, bbox: dict, barcode_text: str, ocr_text: str) -> str:
    if not OPENROUTER_API_KEY:
        return barcode_text
    data_url = _prepare_crop(frame, bbox)
    prompt = JUDGE_PROMPT.format(barcode_text=barcode_text, ocr_text=ocr_text)
    result = _call_model(
        prompt,
        "What is the actual barcode content in this image? Respond with only the characters.",
        data_url,
        max_tokens=64,
    )
    clean = result.replace("\n", " ").strip()
    return clean


def extract_text(image_bytes: bytes) -> str:
    if not OPENROUTER_API_KEY:
        return ""
    data_url = _image_to_data_url(image_bytes)
    return _call_model(
        "You are an OCR assistant. Extract exact alphanumeric characters. "
        "Respond with ONLY the text, nothing else.",
        "Read the text in this image.",
        data_url,
        max_tokens=64,
    )
