"""
Basic numerical tests for the shared QC functions.

Run with:
    python test_qc_utils.py
"""

import numpy as np

from tools.image_processing import (
    lightness,
    crop_image,
    calculate_statistics,
    cell_means,
)


# Test 1: HSL Lightness calculation

rgb = np.array([
    [
        [0, 0, 0],
        [255, 255, 255],
        [0, 0, 255],
        [20, 60, 180],
        [100, 100, 100],
    ]
], dtype=np.uint8)

expected = np.array([
    [0, 100, 50, 100 * 100 / 255, 100 * 100 / 255]
])

L = lightness(rgb)

np.testing.assert_allclose(L, expected, atol=1e-5)

print("PASS: HSL Lightness")


# Test 2: Cropping

image = np.zeros((100, 200, 3), dtype=np.uint8)

cropped = crop_image(image, (20, 10, 180, 90))

assert cropped.shape == (80, 160, 3)

print("PASS: Image cropping")


# Test 3: Statistics

stats = calculate_statistics(rgb, L)

np.testing.assert_allclose(stats["mean_L"], expected.mean())

assert stats["total_pixels"] == 5
assert stats["analysed_pixels"] == 5
assert stats["retained_pixels_percent"] == 100
assert stats["blue_saturation_percent"] == 40

print("PASS: Image statistics")


# Test 4: Background filtering

mask = L >= 5

stats = calculate_statistics(rgb, L, mask=mask)

assert stats["analysed_pixels"] == 4
assert stats["retained_pixels_percent"] == 80

np.testing.assert_allclose(
    stats["mean_L"],
    expected[expected >= 5].mean(),
)

print("PASS: Background masking")


# Test 5: Grid-based pixelation

arr = np.ones((100, 160)) * 42

grid = cell_means(arr, (10, 16))

assert grid.shape == (10, 16)
np.testing.assert_allclose(grid, 42)

print("PASS: Pixelation")


print("\nAll tests passed successfully.")
