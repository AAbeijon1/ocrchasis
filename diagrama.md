# DIAGRAMA DE ARQUITECTURA - MOTOR INSPECTION (REGLAS DE ORO)

> **Versión:** `v2.0-refactor`
> **Incluye:** Backend refactorizado en 6 routers + 4 services (<250 líneas c/u), frontend refactorizado en hooks + componentes, process_worker <200 líneas, limpieza automática de procesos previos en puerto, worker_helpers extraído

```
========================================================================================================
                                   MOTOR INSPECTION - ARQUITECTURA COMPLETA
========================================================================================================

                                    ┌──────────────────────────────────┐
                                    │          USUARIO                │
                                    │  (Web / App Android / Cámara)   │
                                    └──────────┬───────────────────────┘
                                               │
                          ┌────────────────────┼────────────────────┐
                          │                    │                    │
                    Subir foto          Subir video        Cámara en vivo
                          │                    │                    │
                          ▼                    ▼                    ▼
               ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
               │  POST /inspect   │  │POST /process-    │  │POST /stream/start│
               │  (sincrónico)    │  │video (asíncrono) │  │ (streaming vivo) │
               └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘
                        │                     │                     │
                        ▼                     ▼                     ▼
                ╔══════════════════════════════════════════════════════════════╗
                  ║               FASTAPI - main.py (puerto 8005)              ║
                 ║  - Middleware: CORS, RequestLogMiddleware                   ║
                 ║  - Sirve /uploads, /outputs                               ║
                 ║  - Sirve / (frontend dist) solo si existe (modo prod)     ║
                 ║  - Startup: retry DB (10 intentos x 2s), crea tablas      ║
                 ║  - Log de entradas previas en OUTPUT_DIR (persistencia)    ║
                 ║  - Validación: warning si OPENROUTER_API_KEY vacía         ║
                 ║  - Endpoints: /api/v1/* via 6 routers                      ║
                ╚══════════════════════════════════════════════════════════════╝
                    │            │           │         │          │         │
                    ▼            ▼           ▼         ▼          ▼         ▼
             ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
             │ inspect  │ │ process  │ │ sessions │ │ results  │ │ streams  │ │  label   │
             │ (216 ln) │ │  (49 ln) │ │(117 ln)  │ │(226 ln)  │ │  (40 ln) │ │ (55 ln)  │
             │/inspect  │ │/process  │ │/sessions │ │/results  │ │/stream/* │ │/label/   │
             │/inspect- │ │-video    │ │/session  │ │/validate │ │          │ │ generate │
             │  label   │ │/poll     │ │/save     │ │/clear    │ │          │ │          │
             └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └──────────┘ └──────────┘
                  │            │            │            │
                  ▼            ▼            ▼            ▼
                  ╔════════════════════════════════════════════════════════════════╗
                  ║                    SERVICIOS COMPARTIDOS                      ║
                  ║                                                              ║
                  ║  router_helpers.py (126 ln) — is_video, build_image_url,     ║
                  ║    get_detections, compute_match_info, draw_annotations,     ║
                  ║    save_record_to_db, process_window                          ║
                  ║                                                              ║
                  ║  process_queue.py (149 ln) — PROCESS_QUEUE, queue worker,    ║
                  ║    _process_worker (lanza subprocess), get_active_process    ║
                  ║                                                              ║
                  ║  worker_helpers.py (87 ln) — log, iou, nms, is_video,        ║
                  ║    inspect_bbox, read_label, draw_detections, compute_match, ║
                  ║    match_from_detections, format_combined_text, save_output  ║
                  ╚═══════════════════════════════════════════════════════════════╝
                                │                    │                    │
                                ▼                    ▼                    ▼
                     ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
                     │  process_worker  │  │ video_processor  │  │  yolo_detector   │
                     │  (subprocess)    │  │ (streaming)      │  │ (thread-safe)    │
                     │  ~187 líneas     │  │                  │  │                  │
                     └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘
                              │                     │                     │
                              ▼                     ▼                     ▼
                     ╔════════════════════════════════════════════════════════╗
                     ║              PROCESAMIENTO CENTRAL                    ║
                     ║                                                      ║
                     ║  1. YOLO Detector   (yolo_detector.py)               ║
                     ║  2. OpenRouter OCR  (openrouter_ocr.py)              ║
                     ║  3. Barcode reader  (barcode_service.py)             ║
                     ╚════════════════════════════════════════════════════════╝
                                               │
                                               ▼
                    ┌─────────────────────────────────────────────────────┐
                     │              POSTGRESQL                                    │
                     │  - inspection_records (inspecciones individuales)           │
                     │  - validation_sessions (sesiones label+motor agrupadas)     │
                     │  (database.py + models.py)                                 │
                    └─────────────────────────────────────────────────────┘

========================================================================================================
                         FLUJO DETALLADO: DETECCIÓN DE MOTOR
========================================================================================================

  ┌──────────┐
  │  ENTRADA  │  IMAGEN o VIDEO (frame)
  │           │
  └─────┬─────┘
        │
        ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║        YOLO_DETECTOR.PY - DETECCIÓN DE OBJETOS                ║
  ╚══════════════════════════════════════════════════════════════════╝
        │
        │  Modelo: YOLOv8 (model.pt) - clases entrenadas: nmotor, netiqueta
        │  Confianza mínima global: DETECTION_CONFIDENCE = 0.20
        │  (thread-safe con threading.local())
        │
        ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  detect(image, class_conf=None)                             │
  │                                                             │
  │  1. model(image, conf=DETECTION_CONFIDENCE, verbose=False)  │
  │  2. Por cada detección:                                     │
  │     - Extrae: x1, y1, x2, y2, label, confidence             │
  │     - Si class_conf[label] existe y conf < umbral → SKIP    │
  │     - Crea BoundingBox Pydantic                             │
  │  3. Retorna lista[BoundingBox]                              │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║     FILTROS POST-DETECCIÓN (en process_worker.py)              ║
  ╚══════════════════════════════════════════════════════════════════╝
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  NMS (Non-Maximum Suppression) - iou_thresh=0.5            │
  │                                                             │
  │  1. Agrupa por clase                                        │
  │  2. Ordena por confianza descendente                        │
  │  3. Por cada box, si IoU con alguno ya aceptado < 0.5 → OK  │
  │     Si IoU >= 0.5 con alguno mejor → descarta (duplicado)   │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  FILTROS ESPECÍFICOS POR CLASE                              │
  │                                                             │
  │  ┌─ ¿label == "nmotor"? ─┐                                  │
  │  │       │                │                                 │
  │  │       ▼ SI             │                                 │
  │  │  ┌──────────────┐     │                                 │
  │  │  │ bw < 40  ?   │──SI→│  SKIP (muy pequeño)             │
  │  │  │ bh < 40  ?   │     │                                 │
  │  │  └──────┬───────┘     │                                 │
  │  │         │ NO          │                                 │
  │  │         ▼             │                                 │
  │  │  ┌──────────────┐     │                                 │
  │  │  │ area < 5000? │──SI→│  SKIP (área muy pequeña)        │
  │  │  └──────┬───────┘     │                                 │
  │  │         │ NO          │                                 │
  │  │         ▼             │                                 │
  │  │  ┌──────────────┐     │                                 │
  │  │  │ ratio > 5 ?  │──SI→│  SKIP (aspect ratio extremo)    │
  │  │  │ (bw/bh)      │     │                                 │
  │  │  └──────┬───────┘     │                                 │
  │  │         │ NO          │                                 │
  │  │         ▼             │                                 │
  │  │    [ACEPTADO]         │                                 │
  │  │                       │                                 │
  │  ├─ ¿label == "netiqueta"?                                  │
  │  │       │                                                  │
  │  │       ▼ SI                                               │
  │  │  ┌──────────────┐                                        │
  │  │  │ bw < 20  ?   │──SI→  SKIP (muy pequeño)              │
  │  │  │ bh < 20  ?   │                                        │
  │  │  └──────┬───────┘                                        │
  │  │         │ NO                                             │
  │  │         ▼                                                │
  │  │  ┌──────────────────┐                                    │
  │  │  │ brillo promedio   │                                    │
  │  │  │ < 80 (oscura)?   │──SI→  SKIP (no es etiqueta)       │
  │  │  └──────┬───────────┘                                    │
  │  │         │ NO                                             │
  │  │         ▼                                                │
  │  │    [ACEPTADO]  (fondo blanco/gris = etiqueta válida)     │
  │  │                                                          │
  │  └─ otro label ──→ [ACEPTADO sin filtros]                  │
  │         │                                                   │
  │         ▼                                                   │
  │    [ACEPTADO sin filtros]                                   │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║     SELECCIÓN DEL MEJOR CANDIDATO nmotor                       ║
  ╚══════════════════════════════════════════════════════════════════╝
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  De todas las detecciones nmotor filtradas:                 │
  │  → Selecciona la de MAYOR confianza (max confidence)        │
  │                                                             │
  │  NOTA: Si no hay nmotor → se detiene aquí (sin resultado)   │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║     DECISIÓN: ¿HACER OCR O NO?                                ║
  ╚══════════════════════════════════════════════════════════════════╝
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  ¿best.confidence >= OCR_MIN_CONFIDENCE (0.05)?             │
  │                                                             │
  │       │                            │                        │
  │       │ SI                         │ NO                     │
  │       ▼                            ▼                        │
  │  [HACER OCR]                  [SKIP OCR]                     │
  │                               is_motor = False              │
  │                               ocr_text = ""                 │
  │                               ────── ▶ FRAME NO VÁLIDO      │
  │                               (sin texto OCR)               │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║        OPENROUTER_OCR.PY - CLASIFICACIÓN + LECTURA            ║
  ╚══════════════════════════════════════════════════════════════════╝
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  PREPARACIÓN DEL CROP                                      │
  │                                                             │
  │  1. Toma bbox del nmotor                                    │
  │  2. Aplica padding 15% (pad_x = bw * 0.15)                  │
  │  3. Recorta la imagen (con bordes clamp)                    │
  │  4. Dibuja rectángulo verde en el crop                      │
  │  5. Redimensiona si max(h,w) > 1280 (mantiene aspecto)      │
  │  6. Codifica a JPEG calidad 90                              │
  │  7. Convierte a data URL (base64)                           │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  PASO 1: CLASIFICACIÓN (classify_bbox)                     │
  │                                                             │
  │  Prompt: "Clasifica lo que hay dentro del rectángulo       │
  │           verde: MOTOR, ETIQUETA o FONDO"                   │
  │                                                             │
  │  Modelo: qwen/qwen3-vl-30b-a3b-instruct (OpenRouter)       │
  │  Temperatura: 0  │  Max tokens: 16                          │
  │                                                             │
  │       │                │                │                   │
  │       ▼                ▼                ▼                   │
  │   ┌──────┐       ┌──────────┐      ┌───────┐               │
  │   │MOTOR │       │ETIQUETA  │      │ FONDO │               │
  │   └──┬───┘       └────┬─────┘      └───┬───┘               │
  │      │                │                │                    │
  │      ▼                ▼                ▼                    │
  │  Continúa        is_motor=False   is_motor=False            │
  │  al paso 2       ocr_text=""       ocr_text=""              │
  │                   ──▶ FRAME INVÁLIDO ──▶ FRAME INVÁLIDO    │
  │                                                             │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  PASO 2: LECTURA DEL SERIAL (read_motor_number)            │
  │                                                             │
  │  Prompt: "Lee el serial number estampado en la placa       │
  │           metálica dentro del rectángulo verde"             │
  │                                                             │
  │  Temperatura: 0  │  Max tokens: 64                         │
  │                                                             │
  │  POST-PROCESAMIENTO:                                       │
  │  - Reemplaza \n por espacios                                │
  │  - Si len > 30 → vacío (texto muy largo = basura)          │
  │  - Si chars únicos <= 2 y len > 5 → vacío (ruido repetitivo│
  │  - Si solo dígitos → vacío (no es serial alfanumérico)     │
  │                                                             │
  │       │                          │                          │
  │       │ texto válido            │ vacío / inválido          │
  │       ▼                          ▼                          │
  │  is_motor=True               is_motor=True                  │
  │  ocr_text=serial             ocr_text=""                    │
  │  ──▶ FRAME VÁLIDO            ──▶ FRAME SIN TEXTO           │
  │                                                             │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  PASO 3: LECTURA DE ETIQUETA (read_label_text)             │
  │  (Ejecutado en /inspect y process_worker)                  │
  │                                                             │
  │  Prompt: "Lee el texto impreso en la etiqueta / sticker    │
  │           pegada en el motor"                               │
  │  Temperatura: 0  │  Max tokens: 64                         │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ╔══════════════════════════════════════════════════════════════════╗
  ║     POST-PROCESAMIENTO Y ALMACENAMIENTO                        ║
  ╚══════════════════════════════════════════════════════════════════╝
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  ¿FRAME VÁLIDO? (oc_text != "")                             │
  │       │                            │                        │
  │       │ SI                         │ NO                     │
  │       ▼                            ▼                        │
  │  [GUARDAR FRAME]             [DESCARTAR FRAME]              │
  │  - Dibuja bbox verde                                         │
  │  - Texto OCR en amarillo                                    │
  │  - Guarda frame_{n}.jpg                                    │
  │  - Escribe en opencv.txt                                    │
  │  - Agrega a lista de resultados                             │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  GUARDAR EN BASE DE DATOS (inspection_records)             │
  │                                                             │
  │  - id (UUID)         - timestamp                            │
  │  - source             - stream_id (nullable)                │
  │  - image_path / json_path                                   │
  │  - detections_json    - chasis_text (OCR result)            │
  │  - label_text         - match_status (chasis vs label)      │
  │  - confidence         - processing_time_ms                  │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  RESPUESTA AL FRONTEND                                      │
  │                                                             │
  │  {                                                          │
  │    success: true,                                           │
  │    data: { id, timestamp, source, image_url,                │
  │            detections: [{class_name, bbox, ocr_text}],      │
  │            chasis_text, match_status,                       │
  │            confidence, processing_time_ms }                 │
  │  }                                                          │
  └─────────────────────────────────────────────────────────────┘

========================================================================================================
                         FLUJO ESPECÍFICO: VIDEO (ASÍNCRONO)
========================================================================================================

  ┌────────────┐
  │ VIDEO MP4  │
  └──────┬─────┘
         │
         ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  POST /process-video                                        │
  │                                                             │
  │  1. Guarda video en uploads/{process_id}{ext}               │
  │  2. Crea out_dir = outputs/{filename}_{timestamp}           │
  │  3. Crea registro en _active_processes (en memoria)         │
  │  4. Encola en PROCESS_QUEUE                                 │
  │  5. Responde inmediatamente con process_id                  │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  QUEUE WORKER (thread daemon)                               │
  │                                                             │
  │  Toma items de la cola y los delega a:                      │
  │  → subprocess: process_worker.py                            │
  │    (proceso separado para no bloquear la API)               │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  PROCESS_WORKER.PY (subprocess independiente)              │
  │                                                             │
  │  1. Abre video con OpenCV                                   │
  │  2. Obtiene fps y total_frames                              │
  │  3. SAMPLING: toma 1 frame por segundo (frame_interval=fps) │
  │                                                             │
  │  4. VENTANAS TEMPORALES (window_size = fps * 3):           │
  │     Divide los frames sampleados en ventanas de 3 segundos │
  │     ┌─────┬─────┬─────┬─────┬─────┬─────┬─────┐            │
  │     │ W0  │ W1  │ W2  │ W3  │ W4  │ W5  │ ... │            │
  │     │ 3s  │ 3s  │ 3s  │ 3s  │ 3s  │ 3s  │     │            │
  │     └─────┴─────┴─────┴─────┴─────┴─────┴─────┘            │
  │                                                             │
  │  5. Por cada ventana:                                       │
  │     - Corre YOLO en todos los frames de la ventana          │
  │     - Si hay nmotor, guarda el de MAYOR confianza           │
  │     - Corre OCR en ese mejor frame                          │
  │     - Si no es motor real → FALSE POSITIVE → descarta       │
  │     - Si es motor válido → guarda frame                     │
  │                                                             │
  │  6. Devuelve JSON con frames detectados                     │
  └─────────────────────────┬───────────────────────────────────┘
                            │
                            ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  POLLING (cada 2s desde el frontend)                       │
  │                                                             │
  │  GET /process/{process_id}/poll                             │
  │  → Verifica si el worker terminó                            │
  │  → Devuelve frames disponibles parcialmente                 │
  │  → done=true cuando el worker terminó                       │
  └─────────────────────────────────────────────────────────────┘

========================================================================================================
                         FLUJO ESPECÍFICO: STREAMING EN VIVO
========================================================================================================

  ┌──────────────┐
  │ Cámara IP /  │
  │ RTSP / Video │
  └──────┬───────┘
         │
         ▼
  ┌─────────────────────────────────────────────────────────────┐
  │  POST /stream/start  { source: "rtsp://...", interval: 2 } │
  │                                                             │
  │  → Crea stream_id                                          │
  │  → Lanza thread (daemon) que:                               │
  │      1. Abre cv2.VideoCapture(source)                       │
  │      2. Bucle infinito:                                     │
  │         - Lee frame                                         │
  │         - Corre YOLO detect                                 │
  │         - Para cada detección: corre OCR (extract_text)    │
  │           NOTA: usa extract_text() sobre el crop PIL,      │
  │           NO inspect_bbox() (sin clasificación MOTOR/       │
  │           ETIQUETA/FONDO)                                   │
  │         - Guarda resultado en _active_streams[latest]       │
  │         - Sleep(interval)                                   │
  │      3. Si status=stopping, sale del bucle                  │
  └─────────────────────────────────────────────────────────────┘

========================================================================================================
                          FLUJO DE VALIDACIÓN DE ETIQUETA vs MOTOR
========================================================================================================

  El flujo es BIDIRECCIONAL: funciona detectando primero etiqueta o primero motor.

  ┌──────────────────────────────────────────────────────────────────────────────────────────────┐
  │                                                                                              │
  │   ¿Qué detectó process-video?                                                                │
  │                                                                                              │
  │        netiqueta                          nmotor                                             │
  │          │                                  │                                                │
  │          ▼                                  ▼                                                │
  │   ┌──────────────┐                  ┌──────────────┐                                        │
  │   │ FLUJO NORMAL │                  │ FLUJO INVERSO│                                        │
  │   └──────┬───────┘                  └──────┬───────┘                                        │
  │          │                                  │                                                │
  │          ▼                                  ▼                                                │
  │    Llama /inspect-label              Guarda motorFirstText                                   │
  │    → barcode + OCR label             → isReverse = true                                      │
  │    → labelRecordId                   → motorFirstRecordId                                    │
  │    → labelImageUrl                   → motorFirstImageUrl                                    │
  │          │                                  │                                                │
  │          ▼                                  ▼                                                │
  │   ┌──────────────┐                  ┌──────────────────┐                                    │
  │   │ PIDE SUBIR   │                  │  PIDE SUBIR      │                                    │
  │   │ MOTOR        │                  │  ETIQUETA        │                                    │
  │   └──────┬───────┘                  └──────┬───────────┘                                    │
  │          │                                  │                                                │
  │          ▼                                  ▼                                                │
  │   POST /inspect                    POST /inspect-label                                        │
  │   → OCR del motor                  → barcode + OCR label                                     │
  │   → motorText                      → labelText                                               │
  │          │                                  │                                                │
  │          ▼                                  ▼                                                │
  │   Compara barcodeText/etiquetaText    Compara labelText                                      │
  │   vs motorText                       vs motorFirstText                                       │
  │          │                                  │                                                │
  │          └─────────────┬────────────────────┘                                                │
  │                        ▼                                                                      │
  │                 POST /session/save                                                            │
  │                 (crea ValidationSession con label_id + motor_id)                              │
  │                        │                                                                      │
  │                        ▼                                                                      │
  │                 Muestra resultado OK/NG                                                       │
  │                 Botón 👁 → split-screen ETIQUETA | MOTOR                                     │
  │                                                                                              │
  └──────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────┐
  │ Las imágenes se muestran siempre en ambas mitades:          │
  │  - Si clickea etiqueta → ETIQUETA propia + MOTOR linkeado  │
  │  - Si clickea motor    → MOTOR propio + ETIQUETA linkeada  │
  │  (usando matched_label_image_url / matched_motor_image_url │
  │   desde la ValidationSession)                               │
  └─────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────┐
  │ Botón 👁 "VISUALIZAR" → modal split-screen:                │
  │   ┌───────────────────┬───────────────────┐                │
  │   │    ETIQUETA       │      MOTOR        │                │
  │   │   (imagen)        │    (imagen)       │                │
  │   └───────────────────┴───────────────────┘                │
  │   El usuario verifica visualmente si detectó bien           │
  └─────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────┐
  │ Si NO COINCIDE → botón 🖨 IMPRIMIR:                        │
  │                                                             │
  │  1. Click "IMPRIMIR"                                        │
  │  2. Modal: "¿Desea imprimir una etiqueta con el            │
  │     número de motor?"                                       │
  │  3. OK → POST /api/v1/label/generate                       │
  │     { motor_text, barcode_text }                            │
  │  4. Devuelve PDF con:                                       │
  │     ┌─────────────────────────────┐                        │
  │     │   ETIQUETA DE MOTOR        │                        │
  │     │   fecha                     │                        │
  │     │   NÚMERO DE MOTOR (grande) │                        │
  │     │   ███████████████████████   │  ← Code128 barcode     │
  │     │   (número abajo)           │                        │
  │     └─────────────────────────────┘                        │
  │  5. Se descarga automáticamente                             │
  └─────────────────────────────────────────────────────────────┘

========================================================================================================
                         REGLAS DE ORO - VALIDACIONES CLAVE
========================================================================================================

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 1: CONFIANZA MÍNIMA DE DETECCIÓN                                                   │
  │                                                                                            │
  │   DETECTION_CONFIDENCE = 0.20  →  YOLO ignora detecciones con confianza menor a 20%        │
  │                                                                                            │
  │   class_conf={"netiqueta": 0.20} → Para netiqueta se exige 20% de confianza (endpoint      │
  │   /inspect). Esto evita falsos positivos en etiquetas.                                     │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 2: UMBRAL DE OCR                                                                    │
  │                                                                                            │
  │   OCR_MIN_CONFIDENCE = 0.05  → Solo se ejecuta el OCR si la detección nmotor tiene         │
  │   confianza >= 5%. Por debajo se asume que es un falso positivo y se omite.                │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 3: FILTROS FÍSICOS DEL DETECTADO nmotor (process_worker.py)                         │
  │                                                                                            │
  │   ┌──────────────┐    ┌───────────────┐    ┌──────────────────┐                           │
  │   │ bw >= 40 px  │    │ bh >= 40 px   │    │ area >= 5000 px  │                           │
  │   │ (ancho mín)  │    │ (alto mínimo) │    │ (área mínima)    │                           │
  │   └──────────────┘    └───────────────┘    └──────────────────┘                           │
  │   ┌──────────────────┐                                                                     │
  │   │ aspect ratio <=5 │  max(bw,bh)/min(bw,bh) <= 5  (evita detecciones muy alargadas)    │
  │   └──────────────────┘                                                                     │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 4: CLASIFICACIÓN POR IA (OpenRouter)                                                │
  │                                                                                            │
  │   El modelo de visión clasifica el contenido del bbox en 3 categorías:                     │
  │   - MOTOR    → superficie metálica con caracteres estampados → CONTINÚA                    │
  │   - ETIQUETA → sticker, papel, código de barras           → DESCARTA (no es motor)         │
  │   - FONDO    → pared, ventana, fondo                      → DESCARTA (no es motor)         │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 5: POST-PROCESAMIENTO DE OCR                                                        │
  │                                                                                            │
  │   Si el OCR devuelve texto:                                                                │
  │   - Longitud > 30 caracteres → DESCARTA (texto basura)                                     │
  │   - Conjunto de caracteres únicos <= 2 y largo > 5 → DESCARTA (ruido repetitivo)           │
  │   - Solo dígitos numéricos → DESCARTA (serial debe ser alfanumérico)                       │
  │   - Si pasa todos los filtros → SE ACEPTA COMO SERIAL VÁLIDO                               │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 6: FALSE POSITIVE DETECTION (solo en video)                                         │
  │                                                                                            │
  │   Si el OCR se ejecutó (conf >= 0.05) pero la clasificación no es MOTOR:                   │
  │   → Se marca como FALSE POSITIVE                                                            │
  │   → El frame NO se guarda                                                                  │
  │   → Se registra en log como "Window X: FALSE POSITIVE, skipping frame"                     │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 7: MATCH CHASIS vs ETIQUETA (la "Regla de Oro" final)                              │
  │                                                                                            │
  │   Si se detectaron tanto nmotor (chasis) como netiqueta:                                   │
  │   → Compara: chasis_text.strip() == netiqueta_text.strip()                                 │
  │   → Si coinciden → match_status = true  (OK)                                               │
  │   → Si no coinciden → match_status = false (NG)                                            │
  │   → Si falta alguno → match_status = None (sin determinar)                                 │
  │                                                                                            │
  │   En el frontend se muestra OK (verde) o NG (rojo) con efecto glow.                       │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌────────────────────────────────────────────────────────────────────────────────────────────┐
  │  REGLA 8: PERSISTENCIA DE DATOS EN DOCKER                                                  │
  │                                                                                            │
  │   Para que el historial sobreviva a reinicios del contenedor:                              │
  │   → DATA_DIR=/app/data → base única de datos persistentes                                  │
  │   → UPLOAD_DIR y OUTPUT_DIR son SIEMPRE rutas absolutas                                   │
  │   → Volúmenes named en docker-compose: uploads_data, outputs_data                          │
  │   → main.py: retry loop (10 intentos x 2s) para DB startup                                │
  │   → restart: unless-stopped en ambos servicios                                             │
  │   → NO usar docker compose down -v (borra volúmenes)                                       │
  └────────────────────────────────────────────────────────────────────────────────────────────┘

========================================================================================================
                         MAPA DE ARCHIVOS Y SUS RESPONSABILIDADES
========================================================================================================

  ┌──────────────────────────────────────────────────────────────────────────────────────────────────────┐
  │  RAÍZ DEL PROYECTO                                                                                  │
  ├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │                                                                                                      │
  │  .gitignore               → Exclusiones para git (evita subir .env, __pycache__, node_modules, *.pt) │
  │  .env                     → Variables de entorno (DB, OpenRouter API key, modelo, umbrales)          │
  │  model.pt                 → Modelo YOLOv8 entrenado (clases: nmotor, netiqueta)                      │
  │  docker-compose.yml       → Orquestación: app + postgres, restart unless-stopped, volumenes datos   │
  │  Dockerfile               → Multi-stage build: frontend (node) + backend (python)                    │
  │  start.bat                → Script de inicio (backend + frontend en una terminal)                    │
  │                                                                                                      │
  ├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │  BACKEND (backend/)                                                                                  │
  ├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │                                                                                                      │
  │  .env.example             → Plantilla con placeholders para crear el .env raíz                       │
  │  requirements.txt         → Dependencias Python (fastapi, ultralytics, opencv, httpx, etc.)          │
  │                                                                                                      │
  │  app/                                                                                                │
  │  ├── __init__.py          → Package vacío                                                            │
  │  ├── main.py              → FastAPI app: servidor, middlewares, CORS, archivos estáticos, startup    │
  │  ├── config.py            → Config: carga .env raíz, DATA_DIR, paths absolutos (UPLOAD_DIR,          │
  │  │                          OUTPUT_DIR), umbrales DETECTION_CONFIDENCE, OCR_MIN_CONFIDENCE             │
  │  ├── database.py          → Engine SQLAlchemy, SessionLocal, get_db(), Base declarativa              │
  │  ├── models.py            → InspectionRecord + ValidationSession (SQLAlchemy models)                │                                                      │
  │  ├── schemas.py           → Pydantic schemas: BoundingBox, DetectionResult, InspectionResult, etc.  │
  │  ├── process_worker.py    → Worker subprocess (~187 ln): NMS, filtros, ventanas, OCR                │
  │  │                                                                                                   │
  │  ├── routers/                        → 6 routers separados (<250 ln c/u)                             │
  │  │   ├── inspect.py   (216 ln)      → POST /inspect, /inspect-label                                 │
  │  │   ├── process.py   (49 ln)       → POST /process-video, GET /process/{id}/poll                   │
  │  │   ├── sessions.py  (117 ln)      → POST /session/save, GET /sessions/report                      │
  │  │   ├── results.py   (226 ln)      → GET /results, GET /results/{id}, POST /results/clear,         │
  │  │   │                                  POST /validate, GET /debug/test-detect                      │
  │  │   ├── streams.py   (40 ln)       → POST /stream/start, POST /stream/{id}/stop,                   │
  │  │   │                                  GET /stream/{id}/latest, GET /streams                       │
  │  │   └── label.py     (55 ln)       → POST /label/generate (PDF con Code128)                        │
  │  │                                                                                                   │
  │  ├── services/                                                                                       │
  │  │   ├── router_helpers.py (126 ln) → is_video, build_image_url, get_detections,                     │
  │  │   │                                  compute_match_info, draw_annotations,                        │
  │  │   │                                  save_record_to_db, process_window                            │
  │  │   ├── process_queue.py (149 ln)  → PROCESS_QUEUE, queue worker, subprocess launch,               │
  │  │   │                                  get_active_process, create_process_info                      │
  │  │   ├── worker_helpers.py (87 ln)  → log, iou, nms, is_video, inspect_bbox, read_label,            │
  │  │   │                                  draw_detections, compute_match, match_from_detections,       │
  │  │   │                                  format_combined_text, save_output                            │
  │  │   ├── yolo_detector.py           → YOLO thread-safe + detect()                                   │
  │  │   ├── openrouter_ocr.py          → classify_bbox, read_motor_number, read_label_text,            │
  │  │   │                                  judge_barcode, extract_text                                 │
  │  │   ├── barcode_service.py         → leer_barcode (pyzbar + OpenCV)                                │
  │  │   └── video_processor.py         → Stream worker, start/stop/list streams                        │
  │                                                                                                      │
  │  scripts/                           → Scripts utilitarios (ejecución manual)                         │
  │  ├── __init__.py                    → Package vacío                                                  │
  │  ├── scan_nmotor.py                 → Escanea carpeta de imágenes buscando nmotor                    │
  │  ├── analyze_confidence.py          → Analiza confianzas del modelo en múltiples carpetas            │
  │  ├── test_detect.py                 → Test unificado: YOLO + OCR sobre imagen o video                │
  │  │   Uso: python scripts/test_detect.py <ruta> [--conf 0.20] [--ocr]                                │
  │  └── test_compare.py                → Compara detección por path vs cv2.imread (consistencia)        │
  │                                                                                                      │
  │  tests/                              → Tests automatizados                                           │
  │  └── fixtures/                       → Archivos de test (imágenes, videos)                           │
  │      ├── test.jpg                                                                                    │
  │      ├── test3.mp4                                                                                   │
  │      └── GOPR2241_1fps.mp4                                                                          │
  │                                                                                                      │
  ├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │  FRONTEND (frontend/)                                                                                │
  ├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │                                                                                                      │
  │  .env                      → VITE_API_URL (IP del backend en desarrollo)                             │
  │  .env.example              → Plantilla con placeholders para crear frontend/.env                     │
  │  index.html                → HTML entry point (Motor Inspection HMI)                                 │
  │  package.json              → Dependencias: React 18, Vite 6, Tailwind, Axios, Capacitor              │
  │  vite.config.js            → Vite config: proxy /api, /uploads, /outputs → backend:8005             │
  │  tailwind.config.js        → Tema oscuro: colores dragon (panel, surface, ok-bright, ng-bright)     │
  │  postcss.config.js         → PostCSS con Tailwind y Autoprefixer                                     │
  │  capacitor.config.json     → Config Capacitor: appId=com.LaEmilia.motorinspection                    │
  │                                                                                                      │
  │  src/                                                                                                │
  │  ├── main.jsx              → Entry point React                                                       │
  │  ├── index.css             → Tailwind directives + scrollbar styling                                 │
  │  ├── config.js             → API_BASE = VITE_API_URL || window.location.origin                       │
  │  ├── App.jsx               → Componente principal (~179 ln): orquesta hooks + componentes           │
  │  ├── hooks/                                                                                          │
  │  │   ├── useProcess.js     → file upload, polling, results management                               │
  │  │   ├── useValidation.js  → validation state machine, compare, save, print label                   │
  │  │   └── useSessions.js    → fetchSessions, refreshing state                                        │
  │  └── components/                                                                                     │
  │      ├── ControlPanel.jsx  → TopBar: selector archivos, cámara, RESET                               │
  │      ├── ImageViewer.jsx   → Canvas con detecciones dibujadas (bbox + OCR character grid)           │
  │      ├── ValidateDialog.jsx → Diálogo de validación cruzada entre OCR y búsqueda en historial      │
  │      ├── ReportTable.jsx   → Tabla reporte: fecha, texto, match, RECARGAR, lupa en imágenes        │
  │      ├── BarcodeLoading.jsx → Spinner "SCANEANDO ETIQUETA..."                                      │
  │      ├── ValidationPrompt.jsx → Modal cámara/archivo para validación                                │
  │      ├── ValidationProcessing.jsx → Spinner "VALIDANDO..."                                         │
  │      ├── ValidationResult.jsx → Modal OK/NG con imágenes, imprimir, reintentar                     │
  │      ├── PrintConfirm.jsx → Confirmación "¿Imprimir etiqueta?"                                      │
  │      ├── ComparisonModal.jsx → Split-screen ETIQUETA | MOTOR                                        │
  │      ├── DesktopLayout.jsx → Layout side-by-side para pantalla grande                              │
  │      └── MobileLayout.jsx  → Layout tabs para móvil                                                 │
  │                                                                                                      │
  │  dist/                     → Frontend compilado (build Vite)                                         │
  │  android/                  → Proyecto Capacitor Android                                              │
  │                                                                                                      │
  └──────────────────────────────────────────────────────────────────────────────────────────────────────┘

========================================================================================================
                         CAPA DE CONFIGURACIÓN (.env)
========================================================================================================

  El proyecto utiliza un archivo .env en la raíz para toda la configuración sensible
  o variable entre entornos. No se hardcodean API keys ni rutas absolutas.

  ┌───────────────────────────────────────────────────────────────────────────────────────────────┐
  │  .env (RAÍZ DEL PROYECTO)       → Cargado por backend/app/config.py via load_dotenv()        │
  │                                                                                               │
  │    DATA_DIR                     → Base de datos (default: data/) → se resuelve en paths       │
  │    DATABASE_URL                 → Conexión a PostgreSQL                                       │
  │    OPENROUTER_API_KEY           → API key para OCR por visión (NO hardcodeada)                │
  │    OPENROUTER_MODEL             → Modelo de visión (default: qwen/qwen3-vl-30b-a3b-instruct) │
  │    MODEL_PATH                   → Ruta al modelo YOLO (siempre absoluta)                      │
  │    DETECTION_CONFIDENCE         → Umbral global de confianza (0.20)                           │
  │    OCR_MIN_CONFIDENCE           → Umbral mínimo para ejecutar OCR (0.05)                      │
  │    UPLOAD_DIR / OUTPUT_DIR      → Siempre absolutos (resueltos sobre DATA_DIR por defecto)    │
  │    STREAM_FRAME_INTERVAL        → Intervalo entre frames en streaming (2.0s)                  │
  │                                                                                               │
  │  frontend/.env (FRONTEND)       → Cargado por Vite en desarrollo                             │
  │                                                                                               │
  │    VITE_API_URL                 → URL del backend (ej: http://localhost:8000)             │
  │                                                                                               │
  │  backend/.env.example           → Plantilla documentada para crear el .env raíz               │
  │  frontend/.env.example          → Plantilla documentada para crear frontend/.env              │
  └───────────────────────────────────────────────────────────────────────────────────────────────┘

========================================================================================================
                         NOTAS DE SEGURIDAD Y BUENAS PRÁCTICAS
========================================================================================================

   - La API key de OpenRouter se lee SOLO desde .env, nunca hardcodeada en código
   - El .env está en .gitignore para evitar commits accidentales
   - Si OPENROUTER_API_KEY está vacía, el OCR se deshabilita silenciosamente (no crashea)
   - config.py usa load_dotenv() con ruta explícita al .env raíz (sin ambigüedad)
   - El frontend usa VITE_API_URL con fallback a window.location.origin (mismo origen)
   -
   - **WORKFLOW: Actualización de código**
   -
   -   Cada vez que se soliciten cambios, se editan los archivos y se suben
   -   al repositorio remoto configurado en git.
   -   Las credenciales del repositorio se gestionan fuera del código (gestor de credenciales / git credential helper).
   -   Luego, deploy en Docker: git pull && docker compose up -d --build
   -
   - **DESARROLLO LOCAL (start.bat)**
   -
   -   Para probar cambios localmente antes de deployar:
   -   1. PostgreSQL portátil en %USERPROFILE%\srv\pgsql (incluido en el proyecto)
   -      - Ejecutar: start_pg.bat  (inicia PostgreSQL si no está corriendo)
   -      - Puerto: 5432, usuario: postgres, password: postgres
   -      - Base de datos: motor_inspection (se crea automáticamente al conectar)
   -   2. Ejecutar: .\start.bat
   -      - Mata procesos previos en el puerto (netstat + taskkill)
   -      - Corre limpiar.bat (limpia uploads, outputs, DB)
   -      - Usa Python del hermes venv explícitamente
   -      - Arranca backend en http://localhost:8005
   -      - Arranca frontend (Vite) en http://localhost:5173
   -   3. Alternativa con Docker: docker compose up -d db y luego .\start.bat
```
