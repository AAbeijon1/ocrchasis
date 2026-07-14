import sys, os, random
from pathlib import Path

import cv2
import numpy as np

TARGET = 500
SRC = Path(r"C:\Users\usuario\Downloads\filtro")
FOLDERS = ["motores", "etiquetas"]
EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}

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


def _scale(img, factor):
    h, w = img.shape[:2]
    nh, nw = int(h * factor), int(w * factor)
    scaled = cv2.resize(img, (nw, nh))
    if factor < 1:
        ph = (h - nh) // 2
        pw = (w - nw) // 2
        canvas = np.zeros_like(img)
        canvas[ph:ph+nh, pw:pw+nw] = scaled
        return canvas
    else:
        return scaled


def _shear(img, shear_x):
    h, w = img.shape[:2]
    M = np.float32([[1, shear_x, 0], [0, 1, 0]])
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)


AUGMENTATIONS = [
    lambda img: _flip(img),
    lambda img: _rotate(img, 5),
    lambda img: _rotate(img, -5),
    lambda img: _rotate(img, 10),
    lambda img: _rotate(img, -10),
    lambda img: _brightness(img, 0.8),
    lambda img: _brightness(img, 1.2),
    lambda img: _contrast(img, 0.8),
    lambda img: _contrast(img, 1.3),
    lambda img: _noise(img, 15),
    lambda img: _noise(img, 30),
    lambda img: _blur(img, 3),
    lambda img: _crop_shift(img, 10),
    lambda img: _crop_shift(img, 20),
    lambda img: _flip(_rotate(img, 5)),
    lambda img: _flip(_rotate(img, -5)),
    lambda img: _brightness(_flip(img), 0.85),
    lambda img: _brightness(_rotate(img, 8), 1.15),
    lambda img: _noise(_flip(img), 20),
    lambda img: _contrast(_rotate(img, -8), 1.2),
]

AUG_COUNT = len(AUGMENTATIONS)


def augment_folder(folder: str):
    src_dir = SRC / folder
    images = sorted([f for f in src_dir.iterdir() if f.suffix.lower() in EXTS and f.is_file()])

    existing = len(images)
    if existing >= TARGET:
        print(f"  {folder}/ ya tiene {existing} imágenes (>= {TARGET}), se saltea", file=sys.stderr)
        return

    needed = TARGET - existing
    print(f"  {folder}/: {existing} originales, faltan {needed}", file=sys.stderr)

    count = 0
    while count < needed:
        for img_path in images:
            if count >= needed:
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

            stem = img_path.stem
            ext = img_path.suffix
            out_name = f"{stem}_aug{count:03d}{ext}"
            out_path = src_dir / out_name
            cv2.imwrite(str(out_path), aug)
            count += 1

            if count % 50 == 0:
                print(f"    generadas {count}/{needed}", file=sys.stderr)

    total = len(list(src_dir.iterdir()))
    print(f"  {folder}/: total final = {total}", file=sys.stderr)


def main():
    print("Data augmentation", file=sys.stderr)
    print(f"  Target: {TARGET} por carpeta", file=sys.stderr)
    for folder in FOLDERS:
        augment_folder(folder)
    print("Listo.", file=sys.stderr)


if __name__ == "__main__":
    main()
