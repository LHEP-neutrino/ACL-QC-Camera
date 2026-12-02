"""
Shared image-processing functions for TPB coating quality control
of ND-LAr light detection modules (ACL and LCM).

Lightness calculation based on tpb_lightness_analysis.ipynb.
"""

from pathlib import Path

import numpy as np
from PIL import Image


# ============================================================
# 1. Image loading
# ============================================================

def load_image(image_path: str | Path) -> np.ndarray:
    """Load an image as an 8-bit RGB NumPy array."""

    with Image.open(image_path) as img:
        return np.array(img.convert("RGB"))


# ============================================================
# 2. Image cropping
# ============================================================

def crop_image(
    rgb: np.ndarray,
    roi: tuple[int, int, int, int],
) -> np.ndarray:
    """
    Crop an RGB image to a rectangular region of interest.

    ROI format: (x_min, y_min, x_max, y_max)
    Coordinates are given in pixels.
    """

    x_min, y_min, x_max, y_max = roi
    height, width = rgb.shape[:2]

    if not (
        0 <= x_min < x_max <= width
        and 0 <= y_min < y_max <= height
    ):
        raise ValueError(
            f"Invalid ROI {roi} for image size {width} x {height}."
        )

    return rgb[y_min:y_max, x_min:x_max]


# ============================================================
# 3. HSL Lightness
# ============================================================

def lightness(rgb: np.ndarray) -> np.ndarray:
    """
    Calculate HSL Lightness for every pixel.

    Input:  RGB array with values between 0 and 255.
    Output: 2D Lightness array with values between 0 and 100.

    Identical calculation to the exploratory notebook.
    """

    arr = rgb[..., :3].astype(np.float32) / 255.0

    return (arr.max(axis=-1) + arr.min(axis=-1)) / 2 * 100


# ============================================================
# 4. Image statistics
# ============================================================

def calculate_statistics(
    rgb: np.ndarray,
    L: np.ndarray,
    mask: np.ndarray | None = None,
) -> dict:
    """
    Calculate Lightness and RGB statistics.

    An optional boolean mask restricts the analysis to selected
    pixels, for example the fibres of an LCM loop.
    """

    if rgb.shape[:2] != L.shape:
        raise ValueError("RGB image and Lightness map must match.")

    total_pixels = L.size

    if mask is not None:
        if mask.shape != L.shape or mask.dtype != np.bool_:
            raise ValueError("Mask must be boolean and match the image.")

        rgb_pixels = rgb[mask]
        L_pixels = L[mask]

    else:
        rgb_pixels = rgb.reshape(-1, 3)
        L_pixels = L.ravel()

    if L_pixels.size == 0:
        raise ValueError("No pixels remaining for analysis.")

    mean_L = float(np.mean(L_pixels, dtype=np.float64))
    std_L = float(np.std(L_pixels, dtype=np.float64))

    return {
        "mean_L": mean_L,
        "median_L": float(np.median(L_pixels)),
        "std_L": std_L,
        "cv_L_percent": 100 * std_L / mean_L if mean_L > 0 else None,
        "p05_L": float(np.percentile(L_pixels, 5)),
        "p95_L": float(np.percentile(L_pixels, 95)),
        "mean_R": float(np.mean(rgb_pixels[:, 0])),
        "mean_G": float(np.mean(rgb_pixels[:, 1])),
        "mean_B": float(np.mean(rgb_pixels[:, 2])),
        "blue_saturation_percent": float(
            100 * np.mean(rgb_pixels[:, 2] >= 250)
        ),
        "total_pixels": int(total_pixels),
        "analysed_pixels": int(L_pixels.size),
        "retained_pixels_percent": float(
            100 * L_pixels.size / total_pixels
        ),
    }


# ============================================================
# 5. Optional pixelation
# ============================================================

def cell_means(
    arr: np.ndarray,
    shape: tuple[int, int] = (10, 16),
) -> np.ndarray:
    """
    Divide a 2D array into a grid of approximately equal cells
    and calculate the mean of each cell.

    Intended for visualization and comparison to scanner data.
    Does not affect the full-resolution statistics.
    """

    n_rows, n_cols = shape
    height, width = arr.shape

    if not (1 <= n_rows <= height and 1 <= n_cols <= width):
        raise ValueError("Grid dimensions incompatible with image.")

    row_edges = np.linspace(0, height, n_rows + 1).astype(int)
    col_edges = np.linspace(0, width, n_cols + 1).astype(int)

    grid = np.zeros(shape, dtype=np.float64)

    for i in range(n_rows):
        for j in range(n_cols):
            cell = arr[
                row_edges[i]:row_edges[i + 1],
                col_edges[j]:col_edges[j + 1],
            ]
            grid[i, j] = cell.mean()

    return grid
