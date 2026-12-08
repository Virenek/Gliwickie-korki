"""Statystyki obrazu (jasność, pHash) i wykrywanie zmiany kadru (SSIM względem obrazu referencyjnego)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

_SSIM_SIZE = (320, 180)
_C1 = (0.01 * 255) ** 2
_C2 = (0.03 * 255) ** 2


def decode_jpeg(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("nie da się zdekodować obrazu")
    return img


def to_gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def brightness(img: np.ndarray) -> float:
    """Średnia luminancja 0..255."""
    return float(to_gray(img).mean())


def phash(img: np.ndarray) -> str:
    """64-bitowy hash percepcyjny (DCT 32×32 → 8×8), zapis hex."""
    small = cv2.resize(to_gray(img), (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].flatten()
    bits = low > np.median(low[1:])
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Średnie SSIM dwóch obrazów po sprowadzeniu do szarości i 320×180."""
    x = cv2.resize(to_gray(a), _SSIM_SIZE, interpolation=cv2.INTER_AREA).astype(np.float64)
    y = cv2.resize(to_gray(b), _SSIM_SIZE, interpolation=cv2.INTER_AREA).astype(np.float64)
    blur = lambda m: cv2.GaussianBlur(m, (11, 11), 1.5)  # noqa: E731
    mu_x, mu_y = blur(x), blur(y)
    sxx = blur(x * x) - mu_x**2
    syy = blur(y * y) - mu_y**2
    sxy = blur(x * y) - mu_x * mu_y
    num = (2 * mu_x * mu_y + _C1) * (2 * sxy + _C2)
    den = (mu_x**2 + mu_y**2 + _C1) * (sxx + syy + _C2)
    return float((num / den).mean())


def edges(img: np.ndarray) -> np.ndarray:
    """Mapa krawędzi (moduł gradientu Sobela) znormalizowana do 0..255: mało zależna od jasności sceny."""
    g = cv2.resize(to_gray(img), _SSIM_SIZE, interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(g, (3, 3), 0).astype(np.float32)
    mag = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    top = float(np.percentile(mag, 99))
    if top <= 0:
        return np.zeros_like(mag, dtype=np.uint8)
    return np.clip(mag * (255.0 / top), 0, 255).astype(np.uint8)


def view_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """SSIM map krawędzi: wysokie przy tym samym kadrze niezależnie od pory dnia, niskie po obrocie kamery."""
    return ssim(edges(a), edges(b))


def reference_path(reference_dir: Path, camera_id: str) -> Path:
    return reference_dir / f"{camera_id}.jpg"


def check_view(img: np.ndarray, reference_dir: Path, camera_id: str, min_ssim: float) -> bool | None:
    """True/False gdy jest obraz referencyjny (zapisywany przy definiowaniu stref, M4); None gdy go nie ma."""
    ref_file = reference_path(reference_dir, camera_id)
    if not ref_file.exists():
        return None
    ref = decode_jpeg(ref_file.read_bytes())
    return view_similarity(img, ref) >= min_ssim
