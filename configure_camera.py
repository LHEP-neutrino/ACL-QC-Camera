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
from matplotlib.widgets import RectangleSelector, Button
from matplotlib.patches import Rectangle

from tools.image_processing import load_image, crop_image


CONFIG_PATH = Path(__file__).resolve().parent / "settings" / "camera_config.local.json"


def select_image(initial_dir=None):
    """Open a file selection dialog."""

    root = Tk()
    root.withdraw()

    try:

        options = {
            "title": "Select a photograph",
            "filetypes": [
                ("Images", "*.jpg *.jpeg *.JPG *.JPEG *.png *.PNG"),
                ("All files", "*"),
            ],
        }

        if initial_dir is not None:
            options["initialdir"] = str(initial_dir)

        image_path = filedialog.askopenfilename(
            **options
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


def preview_configuration(rgb):
    """Preview the saved ROI and optionally request reconfiguration."""

    # --------------------------------------------------------
    # Load existing configuration
    # --------------------------------------------------------

    if not CONFIG_PATH.is_file():

        print("No saved camera configuration found.")
        print("Opening ROI configuration.")

        return "redefine"

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = json.load(file)

    height, width = rgb.shape[:2]

    expected_width = config["image_width"]
    expected_height = config["image_height"]

    # --------------------------------------------------------
    # Validate image resolution
    # --------------------------------------------------------

    if (width, height) != (expected_width, expected_height):

        print("\nWARNING: Image resolution mismatch.")
        print(f"Expected: {expected_width} x {expected_height}")
        print(f"Actual:   {width} x {height}")
        print("The saved ROI cannot safely be applied.")

        resolution_matches = False

    else:

        resolution_matches = True

    # Default action when closing the window
    action = {"value": "close"}

    # --------------------------------------------------------
    # Create preview figure
    # --------------------------------------------------------

    fig, axes = plt.subplots(
        1, 2,
        figsize=(14, 7),
    )

    # Reserve space at the bottom for the buttons
    fig.subplots_adjust(
        left=0.03,
        right=0.97,
        top=0.82,
        bottom=0.16,
        wspace=0.06,
    )

    axes[0].imshow(
        rgb,
        extent=(0, width, height, 0),
    )

    axes[0].set_anchor("N")
    axes[0].axis("off")

    # --------------------------------------------------------
    # Display saved ROI if resolution matches
    # --------------------------------------------------------

    if resolution_matches:

        roi_config = config["acl_roi"]

        roi = (
            roi_config["x_min"],
            roi_config["y_min"],
            roi_config["x_max"],
            roi_config["y_max"],
        )

        x_min, y_min, x_max, y_max = roi

        cropped = crop_image(rgb, roi)

        axes[0].add_patch(
            Rectangle(
                (x_min, y_min),
                x_max - x_min,
                y_max - y_min,
                fill=False,
                edgecolor="lime",
                linewidth=2,
            )
        )

        axes[0].set_title(
            f"Original photograph with saved ROI\n"
            f"{width} x {height} pixels"
        )

        axes[1].imshow(cropped)

        axes[1].set_title(
            f"Cropped analysis region\n"
            f"{cropped.shape[1]} x "
            f"{cropped.shape[0]} pixels"
        )

        print("\nSaved camera configuration:")
        print(f"Reference image: {config['reference_image']}")
        print(f"Image resolution: {width} x {height}")
        print(f"Saved ROI: {roi}")
        print(
            f"Analysis region: "
            f"{cropped.shape[1]} x "
            f"{cropped.shape[0]} pixels"
        )

        subtitle = "Inspect the saved analysis region"

    else:

        # Do not apply an incompatible ROI
        axes[0].set_title(
            f"Original photograph\n"
            f"{width} x {height} pixels"
        )

        axes[1].text(
            0.5, 0.5,
            "IMAGE RESOLUTION MISMATCH\n\n"
            f"Expected: {expected_width} x {expected_height}\n"
            f"Actual: {width} x {height}\n\n"
            "The saved ROI cannot be applied safely.\n"
            "Redefine the ROI to continue.",
            transform=axes[1].transAxes,
            ha="center",
            va="center",
            fontsize=13,
            color="firebrick",
        )

        subtitle = "Warning: image resolution mismatch"

    axes[1].set_anchor("N")
    axes[1].axis("off")

    fig.suptitle(
        f"ACL camera configuration preview\n{subtitle}",
        fontsize=14,
        fontweight="bold",
    )

    # --------------------------------------------------------
    # Buttons
    # --------------------------------------------------------

    close_ax = fig.add_axes(
        [0.28, 0.035, 0.20, 0.06]
    )

    redefine_ax = fig.add_axes(
        [0.52, 0.035, 0.20, 0.06]
    )

    close_button = Button(
        close_ax,
        "Close preview",
        color="#eeeeee",
        hovercolor="#dddddd",
    )

    redefine_button = Button(
        redefine_ax,
        "Redefine ROI",
        color="#dcebdc",
        hovercolor="#c2dfc2",
    )

    def on_close(event):

        action["value"] = "close"
        plt.close(fig)

    def on_redefine(event):

        action["value"] = "redefine"
        plt.close(fig)

    def on_key(event):

        if event.key == "escape":
            on_close(event)

    close_button.on_clicked(on_close)
    redefine_button.on_clicked(on_redefine)

    fig.canvas.mpl_connect("key_press_event", on_key)

    plt.show()
    plt.close(fig)

    return action["value"]


def main():

    parser = argparse.ArgumentParser(
        description="Configure the ACL image analysis region."
    )

    parser.add_argument(
        "image",
        nargs="?",
        help="Path to a reference photograph.",
    )

    parser.add_argument(
        "--preview",
        action="store_true",
        help="Preview or optionally redefine the saved ROI.",
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # Select reference photograph
    # --------------------------------------------------------

    image_path = args.image or select_image()

    if not image_path:
        print("No image selected. Exiting.")
        return

    rgb = load_image(image_path)

    print(f"Image: {image_path}")
    print(f"Resolution: {rgb.shape[1]} x {rgb.shape[0]}")

    # --------------------------------------------------------
    # Camera configuration workflow
    # --------------------------------------------------------

    if args.preview:

        while True:

            action = preview_configuration(rgb)

            if action != "redefine":
                print("\nPreview closed.")
                return

            print("\nRedefining analysis region.")

            roi = select_roi(rgb)

            if roi is None:

                print(
                    "Selection cancelled. "
                    "Configuration unchanged."
                )

                # Return to the existing preview, if available
                if CONFIG_PATH.is_file():
                    continue

                return

            cropped = crop_image(rgb, roi)

            save_configuration(image_path, rgb, roi)

            print(
                f"Analysis region: "
                f"{cropped.shape[1]} x "
                f"{cropped.shape[0]} pixels"
            )

            print("Camera configuration updated.")

            # Return to the preview with the new configuration

    else:

        # Preserve the original direct configuration workflow
        roi = select_roi(rgb)

        if roi is None:
            print("Selection cancelled. Configuration unchanged.")
            return

        cropped = crop_image(rgb, roi)

        save_configuration(image_path, rgb, roi)

        print(
            f"Analysis region: "
            f"{cropped.shape[1]} x "
            f"{cropped.shape[0]} pixels"
        )

        print("Camera configuration complete.")


if __name__ == "__main__":
    main()
