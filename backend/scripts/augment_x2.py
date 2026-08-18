import sys, os, random
from pathlib import Path

import cv2
import numpy as np

TARGET = 999
SRC_ROOT = Path(r"C:\Users\usuario\Downloads\filtro")
OUT_ROOT = SRC_ROOT

random.seed(42)
np.random.seed(42)


def _rotate(img, angle):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)


def _brightness(img, factor):
    return np.clip(img.astype(np.float32) * factor, 0, 255).astype(np.uint8)


def _contrast(img, factor):
    mean = img.mean(axis=(0, 1), keepdims=True)
    return np.clip((img.astype(np.float32) - mean) * factor + mean, 0, 255).astype(np.uint8)


def _noise(img, sigma):
    noise = np.random.randn(*img.shape).astype(np.float32) * sigma
    return np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def _blur(img, ksize):
    return cv2.GaussianBlur(img, (ksize, ksize), 0)


def _flip(img):
    return cv2.flip(img, 1)


def _crop_shift(img, max_shift):
    h, w = img.shape[:2]
    dx = random.randint(-max_shift, max_shift)
    dy = random.randint(-max_shift, max_shift)
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)


def _scale_crop(img, factor):
    h, w = img.shape[:2]
    nh, nw = int(h * factor), int(w * factor)
    scaled = cv2.resize(img, (nw, nh))
    if factor < 1:
        ph = (h - nh) // 2
        pw = (w - nw) // 2
        canvas = np.zeros_like(img)
        canvas[ph:ph+nh, pw:pw+nw] = scaled
        return canvas
    return scaled


AUGMENTATIONS = [
    lambda img: _flip(img),
    lambda img: _rotate(img, 5),
    lambda img: _rotate(img, -5),
    lambda img: _rotate(img, 10),
    lambda img: _rotate(img, -10),
    lambda img: _rotate(img, 15),
    lambda img: _rotate(img, -15),
    lambda img: _brightness(img, 0.7),
    lambda img: _brightness(img, 0.8),
    lambda img: _brightness(img, 1.2),
    lambda img: _brightness(img, 1.4),
    lambda img: _contrast(img, 0.7),
    lambda img: _contrast(img, 1.3),
    lambda img: _contrast(img, 1.5),
    lambda img: _noise(img, 10),
    lambda img: _noise(img, 20),
    lambda img: _noise(img, 30),
    lambda img: _blur(img, 3),
    lambda img: _blur(img, 5),
    lambda img: _crop_shift(img, 10),
    lambda img: _crop_shift(img, 20),
    lambda img: _scale_crop(img, 0.85),
    lambda img: _scale_crop(img, 1.15),
    lambda img: _flip(_rotate(img, 5)),
    lambda img: _flip(_rotate(img, -5)),
    lambda img: _flip(_rotate(img, 10)),
    lambda img: _flip(_brightness(img, 0.8)),
    lambda img: _flip(_brightness(img, 1.2)),
    lambda img: _rotate(_brightness(img, 8), 5),
    lambda img: _rotate(_brightness(img, -8), -5),
    lambda img: _noise(_flip(img), 15),
    lambda img: _contrast(_rotate(img, -8), 1.2),
    lambda img: _blur(_flip(_crop_shift(img, 5)), 3),
    lambda img: _noise(_rotate(_flip(img), -5), 12),
    lambda img: _brightness(_contrast(img, 0.85), 0.85),
    lambda img: _brightness(_contrast(img, 1.25), 1.15),
    lambda img: _crop_shift(_rotate(img, 12), 8),
    lambda img: _crop_shift(_rotate(img, -12), 8),
    lambda img: _flip(_scale_crop(img, 0.9)),
    lambda img: _flip(_scale_crop(img, 1.1)),
    lambda img: _noise(img, 8),
    lambda img: _brightness(_flip(_noise(img, 10)), 0.9),
    lambda img: _contrast(_flip(_blur(img, 3)), 1.15),
    lambda img: _rotate(_crop_shift(img, 12), 7),
    lambda img: _rotate(_crop_shift(img, 12), -7),
]

AUG_COUNT = len(AUGMENTATIONS)

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}


def augment_folder(src_name: str, dst_name: str):
    src_dir = SRC_ROOT / src_name
    dst_dir = OUT_ROOT / dst_name
    dst_dir.mkdir(exist_ok=True)

    originals = sorted([f for f in src_dir.iterdir() if f.suffix.lower() in EXTS and f.is_file()])
    print(f"  {src_name}/ → {dst_name}/  ({len(originals)} originales)", file=sys.stderr)

    count = 0
    while count < TARGET:
        for img_path in originals:
            if count >= TARGET:
                break
            img = cv2.imread(str(img_path))
            if img is None:
                continue

            aug_fn = AUGMENTATIONS[count % AUG_COUNT]
            try:
                aug = aug_fn(img)
            except Exception as e:
                print(f"    error en {img_path.name}: {e}", file=sys.stderr)
                continue

            out_name = f"{img_path.stem}_aug{count:04d}{img_path.suffix}"
            cv2.imwrite(str(dst_dir / out_name), aug)
            count += 1

            if count % 200 == 0:
                print(f"    {count}/{TARGET}", file=sys.stderr)

    total = len(list(dst_dir.iterdir()))
    print(f"  {dst_name}/: {total} imágenes", file=sys.stderr)


def main():
    print("Data augmentation ×2", file=sys.stderr)
    print(f"  Target: {TARGET} por carpeta nueva", file=sys.stderr)
    augment_folder("motores", "motores2")
    augment_folder("etiquetas", "etiquetas2")
    print("Listo.", file=sys.stderr)


if __name__ == "__main__":
    main()
