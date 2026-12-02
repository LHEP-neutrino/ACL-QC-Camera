from tools.image_processing import (
    load_image,
    crop_image,
    lightness,
    calculate_statistics,
)
from configure_camera import select_image

image_path = select_image()

if image_path:
    rgb = load_image(image_path)

    # Original notebook ROI to verify
    roi = (48, 87, 4776, 3125)

    rgb_crop = crop_image(rgb, roi)
    L = lightness(rgb_crop)

    stats = calculate_statistics(rgb_crop, L)

    print(f"Calculated mean L: {stats['mean_L']:.6f}")
    print("Notebook mean L:   30.79")
    print(f"Difference:       {stats['mean_L'] - 30.79:.6f}")