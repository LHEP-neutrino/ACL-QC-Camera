"""
Configure the fixed analysis region for TPB coating QC.

Run this script whenever the camera position, zoom,
image resolution or sample holder geometry changes.

Usage:
    python configure_camera.py
    python configure_camera.py path/to/image.JPG
"""

import argparse
import json
from pathlib import Path
from tkinter import Tk, filedialog

import matplotlib.pyplot as plt
from matplotlib.widgets import RectangleSelector

from tools.image_processing import load_image, crop_image


CONFIG_PATH = Path(__file__).resolve().parent / "settings" / "camera_config.local.json"


def select_image():
    """Open a file selection dialog."""

    root = Tk()
    root.withdraw()

    try:
        image_path = filedialog.askopenfilename(
            title="Select a reference photograph",
            filetypes=[
                ("Images", "*.jpg *.jpeg *.JPG *.JPEG *.png *.PNG"),
                ("All files", "*"),
            ],
        )
    finally:
        root.destroy()

    return image_path


def select_roi(rgb):
    """Interactively select a rectangular analysis region."""

    height, width = rgb.shape[:2]

    selection = {
        "roi": None,
        "confirmed": False,
    }

    fig, ax = plt.subplots(figsize=(12, 8))

    ax.imshow(rgb)
    ax.set_title(
        "Select the coated foil\n"
        "Drag a rectangle, press Enter to confirm or Esc to cancel"
    )

    ax.set_xlabel("Horizontal pixel")
    ax.set_ylabel("Vertical pixel")

    def on_select(click, release):

        xmin, xmax = sorted([click.xdata, release.xdata])
        ymin, ymax = sorted([click.ydata, release.ydata])

        x_min = max(0, round(xmin))
        x_max = min(width, round(xmax))
        y_min = max(0, round(ymin))
        y_max = min(height, round(ymax))

        selection["roi"] = (
            x_min, y_min, x_max, y_max
        )

        print(f"Selected ROI: {selection['roi']}")

    def on_key(event):

        if event.key == "enter":

            if selection["roi"] is None:
                print("Please select a region first.")
                return

            selection["confirmed"] = True
            plt.close(fig)

        elif event.key == "escape":
            plt.close(fig)

    selector = RectangleSelector(
        ax,
        on_select,
        useblit=True,
        button=[1],
        minspanx=5,
        minspany=5,
        spancoords="pixels",
        interactive=True,
        props={
            "facecolor": "none",
            "edgecolor": "lime",
            "linewidth": 1.5,
        },
    )

    fig.canvas.mpl_connect("key_press_event", on_key)

    plt.tight_layout()
    plt.show()

    if selection["confirmed"]:
        return selection["roi"]

    return None


def save_configuration(image_path, rgb, roi):
    """Save the camera geometry and selected analysis region."""

    height, width = rgb.shape[:2]

    config = {
        "reference_image": Path(image_path).name,
        "image_width": width,
        "image_height": height,
        "acl_roi": {
            "x_min": roi[0],
            "y_min": roi[1],
            "x_max": roi[2],
            "y_max": roi[3],
        },
    }

    with CONFIG_PATH.open("w") as file:
        json.dump(config, file, indent=4)

    print(f"\nConfiguration saved to:\n{CONFIG_PATH}")


def main():

    parser = argparse.ArgumentParser(
        description="Configure the ACL image analysis region."
    )

    parser.add_argument(
        "image",
        nargs="?",
        help="Path to a reference photograph.",
    )

    args = parser.parse_args()

    image_path = args.image or select_image()

    if not image_path:
        print("No image selected. Exiting.")
        return

    rgb = load_image(image_path)

    print(f"Image: {image_path}")
    print(f"Resolution: {rgb.shape[1]} x {rgb.shape[0]}")

    roi = select_roi(rgb)

    if roi is None:
        print("Selection cancelled. Configuration unchanged.")
        return

    cropped = crop_image(rgb, roi)

    save_configuration(image_path, rgb, roi)

    print(
        f"Analysis region: "
        f"{cropped.shape[1]} x {cropped.shape[0]} pixels"
    )

    print("Camera configuration complete.")


if __name__ == "__main__":
    main()
