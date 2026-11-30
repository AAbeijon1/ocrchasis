import os
from dotenv import load_dotenv

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if not os.path.exists(os.path.join(_PROJECT_ROOT, "frontend")):
    _PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_env_path = os.path.join(_PROJECT_ROOT, ".env")
load_dotenv(_env_path)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/motor_inspection",
)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "qwen/qwen3-vl-30b-a3b-instruct")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

# Always resolve to absolute paths so volumes map reliably in Docker
_DATA_DIR = os.environ.get("DATA_DIR", os.path.join(_PROJECT_ROOT, "data"))
UPLOAD_DIR = os.path.abspath(os.getenv("UPLOAD_DIR", os.path.join(_DATA_DIR, "uploads")))
OUTPUT_DIR = os.path.abspath(os.getenv("OUTPUT_DIR", os.path.join(_DATA_DIR, "outputs")))
MODEL_PATH = os.path.abspath(os.getenv("MODEL_PATH", os.path.join(_PROJECT_ROOT, "model.pt")))
FRONTEND_DIR = os.path.abspath(os.path.join(_PROJECT_ROOT, "frontend", "dist"))
DETECTION_CONFIDENCE = float(os.getenv("DETECTION_CONFIDENCE", "0.20"))
OCR_MIN_CONFIDENCE = float(os.getenv("OCR_MIN_CONFIDENCE", "0.05"))
STREAM_FRAME_INTERVAL = float(os.getenv("STREAM_FRAME_INTERVAL", "2.0"))
PORT = int(os.getenv("PORT", "8000"))

# Motor de inspección en tiempo real
MOTOR_CONFIDENCE = float(os.getenv("MOTOR_CONFIDENCE", "0.15"))
MOTOR_CONFIRM_FRAMES = int(os.getenv("MOTOR_CONFIRM_FRAMES", "1"))
ETIQUETA_CONFIRM_FRAMES = int(os.getenv("ETIQUETA_CONFIRM_FRAMES", "1"))
ETIQUETA_CONFIDENCE = float(os.getenv("ETIQUETA_CONFIDENCE", "0.15"))
COOLDOWN_SEC = float(os.getenv("COOLDOWN_SEC", "2.0"))

# Impresora Zebra (ZPL por TCP raw, puerto 9100)
ZEBRA_HOST = os.getenv("ZEBRA_HOST", "localhost")
ZEBRA_PORT = int(os.getenv("ZEBRA_PORT", "9100"))
# Medidas reales del rollo (medidas a mano por el usuario):
#  ancho 5,35cm | alto 2,5cm | gap (área no imprimible) 0,29cm
ZEBRA_LABEL_W_MM = float(os.getenv("ZEBRA_LABEL_W_MM", "53.5"))
ZEBRA_LABEL_H_MM = float(os.getenv("ZEBRA_LABEL_H_MM", "25"))
# Gap (hueco) entre etiquetas del rollo en mm. El pitch real (avance por etiqueta)
# es alto + gap = 25 + 2,9 = 27,9mm. ^LL se setea a ese pitch para que cada
# impresión avance una etiqueta completa y no se acumule el desfase.
ZEBRA_GAP_MM = float(os.getenv("ZEBRA_GAP_MM", "2.9"))
# Media: "continuous" (avanza ^LL exacto, sin depender del sensor => más confiable
# con el desfase) o "gap" (usa sensor de gap). Default continuous + ^LL=pitch.
ZEBRA_MEDIA_TYPE = os.getenv("ZEBRA_MEDIA_TYPE", "continuous")
# Calibrar el sensor de gap (^~JC). Default OFF: con continuous+^LL=pitch no hace
# falta. Activarlo solo si se usa media "gap".
ZEBRA_CALIBRATE = os.getenv("ZEBRA_CALIBRATE", "false").lower() in ("1", "true", "yes")
# Ancho de módulo del código de barras (dots). Menor = código más angosto y con
# más "quiet zone" a los lados para que el lector lo detecte. 1..3 (default 2).
ZEBRA_BARCODE_MODULE = max(1, min(3, int(os.getenv("ZEBRA_BARCODE_MODULE", "2"))))
