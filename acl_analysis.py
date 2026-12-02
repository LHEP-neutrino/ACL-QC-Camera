"""
TPB coating quality control for ArCLight (ACL).

Analyse a single UV photograph or a folder of photographs.
All images must have all four UV LED strips switched on.

Usage:
    python analyse_acl.py
    python analyse_acl.py path/to/image.JPG
    python analyse_acl.py path/to/folder
    python analyse_acl.py path/to/folder --no-show
"""

from tools.session_management import (
    run_continuous_session,
    refresh_measurement_register,
)

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from tools.image_processing import(
    load_image,
    crop_image,
    lightness,
    calculate_statistics,
    cell_means,
)

from configure_camera import select_image

from tools.measurement_tracking import (
    ask_sample_details,
    create_measurement_metadata,
    create_measurement_directory,
    save_measurement_metadata,
    create_exploratory_directory,
)

# ============================================================
# 1. File paths and settings
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent
SETTINGS_DIR = PROJECT_DIR / "settings"

CAMERA_CONFIG = SETTINGS_DIR / "camera_config.local.json"
CALIBRATION_FILE = SETTINGS_DIR / "acl_calibration.json"
RESULTS_DIR = PROJECT_DIR / "results"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}

CLIPPING_LIMIT = 10.0  # percent, as in notebook section 11


# ============================================================
# 2. Load configuration
# ============================================================

def load_configuration(path):
    """Load a JSON configuration file."""

    with Path(path).open("r") as file:
        return json.load(file)


def get_roi(config):
    """Extract the stored ROI coordinates."""

    roi = config["acl_roi"]

    return (
        roi["x_min"],
        roi["y_min"],
        roi["x_max"],
        roi["y_max"],
    )


# ============================================================
# 3. Light yield estimation
# ============================================================

def estimate_light_yield(mean_L, calibration):
    """Estimate LY using the original all-on ODR regression."""

    return (
        calibration["slope"] * mean_L
        + calibration["intercept"]
    )


# ============================================================
# 4. Analyse one photograph
# ============================================================

def analyse_image(image_path, config, calibration):
    """Perform the full-resolution ACL image analysis."""

    rgb = load_image(image_path)
    height, width = rgb.shape[:2]

    # Check that the photograph matches the camera configuration
    expected_size = (
        config["image_width"],
        config["image_height"],
    )

    if (width, height) != expected_size:
        raise ValueError(
            f"Image resolution is {width} x {height}, "
            f"but configuration expects "
            f"{expected_size[0]} x {expected_size[1]}."
        )

    # Crop using the fixed analysis region
    roi = get_roi(config)
    rgb_crop = crop_image(rgb, roi)

    # Full-resolution Lightness calculation
    L = lightness(rgb_crop)

    # Calculate all image statistics
    stats = calculate_statistics(rgb_crop, L)

    mean_L = stats["mean_L"]

    # Estimate light yield
    ly = estimate_light_yield(mean_L, calibration)

    # Check whether extrapolation is required
    in_range = (
        calibration["lightness_min"]
        <= mean_L
        <= calibration["lightness_max"]
    )

    warnings = []

    if not in_range:
        warnings.append(
            "Lightness outside calibrated range"
        )

    if stats["blue_saturation_percent"] > CLIPPING_LIMIT:
        warnings.append(
            "More than 10% of pixels near blue-channel saturation"
        )

    if ly < 0:
        warnings.append(
            "Negative regression estimate: not physically meaningful"
        )

    # Store measurement information and results
    result = {
        "image": Path(image_path).name,
        "image_path": str(Path(image_path).resolve()),
        "analysis_time": datetime.now().isoformat(
            timespec="seconds"
        ),
        "image_width": width,
        "image_height": height,
        "roi_x_min": roi[0],
        "roi_y_min": roi[1],
        "roi_x_max": roi[2],
        "roi_y_max": roi[3],
        **stats,
        "mean_RGB": (
            stats["mean_R"]
            + stats["mean_G"]
            + stats["mean_B"]
        ) / 3,
        "estimated_LY_ADC": ly,
        "estimated_LY_million_ADC": ly / 1e6,
        "calibration_residual_std_ADC":
            calibration["residual_std"],
        "calibration_version": calibration["version"],
        "calibration_status": calibration["status"],
        "within_calibration_range": in_range,
        "warnings": "; ".join(warnings),
    }

    return rgb_crop, L, result


# ============================================================
# 5. Generate the QC figure
# ============================================================

def create_report(
    rgb,
    L,
    result,
    output_path,
    show=True,
    grid=False,
):
    """Create and save the standardized QC report."""

    fig, axes = plt.subplots(
        2, 2,
        figsize=(13, 9),
        layout="constrained",
    )

    # Panel 1: Original cropped RGB image
    ax = axes[0, 0]

    ax.imshow(rgb)
    ax.set_title("Cropped UV photograph")
    ax.axis("off")

    # Panel 2: Lightness map
    ax = axes[0, 1]

    if grid:
        L_plot = cell_means(L, (10, 16))
        map_title = "Lightness map (10 x 16 grid)"
    else:
        L_plot = L
        map_title = "Full-resolution Lightness map"

    im = ax.imshow(
        L_plot,
        cmap="inferno",
        vmin=0,
        vmax=100,
        interpolation="nearest",
    )

    ax.set_title(map_title)
    ax.axis("off")

    fig.colorbar(
        im,
        ax=ax,
        label="HSL Lightness (0-100)",
        shrink=0.85,
    )

    # Panel 3: Lightness distribution
    ax = axes[1, 0]

    # Same binning as notebook section 11
    bins = np.arange(0, 101, 1)
    counts, edges = np.histogram(L, bins=bins)

    fractions = counts / counts.sum()

    ax.stairs(
        fractions,
        edges,
        color="tab:blue",
        fill=True,
        alpha=0.45,
    )

    ax.axvline(
        result["mean_L"],
        color="tab:red",
        linestyle="--",
        label=f"Mean = {result['mean_L']:.2f}",
    )

    ax.axvline(
        result["median_L"],
        color="black",
        linestyle=":",
        label=f"Median = {result['median_L']:.2f}",
    )

    ax.set_xlim(0, 100)
    ax.set_xlabel("HSL Lightness")
    ax.set_ylabel("Fraction of pixels per Lightness unit")
    ax.set_title("Per-pixel Lightness distribution")
    ax.grid(alpha=0.3)
    ax.legend()

    # Panel 4: Numerical results
    ax = axes[1, 1]
    ax.axis("off")

    summary = (
        f"Mean Lightness: {result['mean_L']:.2f}\n"
        f"Estimated LY: "
        f"{result['estimated_LY_million_ADC']:.2f} "
        f"x 10^6 ADC\n"
        f"Calibration residual spread: "
        f"{result['calibration_residual_std_ADC'] / 1e6:.1f} "
        f"x 10^6 ADC\n\n"
        f"Median Lightness: {result['median_L']:.2f}\n"
        f"Spatial standard deviation: {result['std_L']:.2f}\n"
        f"5th percentile: {result['p05_L']:.2f}\n\n"
        f"Mean R: {result['mean_R']:.2f}\n"
        f"Mean G: {result['mean_G']:.2f}\n"
        f"Mean B: {result['mean_B']:.2f}\n"
        f"Blue >= 250: "
        f"{result['blue_saturation_percent']:.2f}%\n\n"
        f"LY calibration: {result['calibration_status']}"
    )

    ax.text(
        0.05, 0.98,
        summary,
        transform=ax.transAxes,
        va="top",
        fontsize=12,
        linespacing=1.5,
    )

        # Include the sample serial number when available
    serial_number = result.get("serial_number")

    if serial_number:
        report_title = (
            f"ACL coating QC - {serial_number}\n"
            f"{result['image']}"
        )
    else:
        report_title = (
            f"ACL coating QC - {result['image']}"
        )

    if result.get("measurement_mode") == "exploratory":
        report_title += "\nExploratory measurement"

    fig.suptitle(
        report_title,
        fontsize=16,
        fontweight="bold",
    )

    if result["warnings"]:
        fig.supxlabel(
            "Warning: " + result["warnings"],
            color="darkorange",
            fontsize=10,
            wrap=True,
        )

    fig.savefig(output_path, dpi=200)

    if show:
        plt.show()

    plt.close(fig)


# ============================================================
# 6. Terminal output
# ============================================================

def print_results(result):
    """Display the main results in the terminal."""

    print("\n" + "=" * 55)
    print(f"Image: {result['image']}")
    print("=" * 55)

    print(f"Mean Lightness: {result['mean_L']:.2f}")

    print(
        f"Estimated LY: "
        f"{result['estimated_LY_million_ADC']:.2f}"
        f" x 10^6 ADC (provisional)"
    )

    print(
        f"Calibration residual spread: "
        f"{result['calibration_residual_std_ADC'] / 1e6:.1f}"
        f" x 10^6 ADC"
    )

    print(f"Spatial std: {result['std_L']:.2f}")

    print(
        f"Blue >= 250: "
        f"{result['blue_saturation_percent']:.2f}%"
    )

    if result["warnings"]:
        print(f"Warning: {result['warnings']}")

    print("=" * 55)


# ============================================================
# 7. Single-image and batch processing
# ============================================================

def process_input(
    input_path,
    args,
    config,
    calibration,
):
    """Process an individual photograph or a folder of photographs."""

    input_path = Path(input_path).expanduser().resolve()

    # --------------------------------------------------------
    # Determine which images to process
    # --------------------------------------------------------

    if input_path.is_file():

        images = [input_path]

    elif input_path.is_dir():

        images = sorted(
            path for path in input_path.iterdir()
            if path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
        )

    else:

        raise ValueError(f"Input not found: {input_path}")

    if not images:
        raise ValueError("No supported images found.")

    # --------------------------------------------------------
    # Sample identification and output directory
    # --------------------------------------------------------

    metadata = None

    if args.exploratory:

        output_dir = create_exploratory_directory("ACL")

        print("Exploratory mode: no sample registration.")

    elif input_path.is_file():

        sample_details = ask_sample_details(
            input_path,
            "ACL",
        )

        if sample_details is None:

            print("Measurement cancelled.")

            return "cancelled"

        metadata = create_measurement_metadata(
            image_path=input_path,
            detector_type="ACL",
            serial_number=sample_details["serial_number"],
            notes=sample_details["notes"],
        )

        output_dir = create_measurement_directory(metadata)

        save_measurement_metadata(metadata, output_dir)

    else:

        # Preserve existing batch-processing behaviour
        timestamp = datetime.now().strftime(
            "%Y-%m-%d_%H-%M-%S_%f"
        )

        output_dir = RESULTS_DIR / timestamp

        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    print(f"Found {len(images)} image(s).")

    # --------------------------------------------------------
    # Process images
    # --------------------------------------------------------

    all_results = []
    failures = []

    for image_path in images:

        try:

            rgb, L, result = analyse_image(
                image_path,
                config,
                calibration,
            )

            # Attach registered measurement metadata
            if metadata is not None:

                result = {
                    **metadata,
                    **result,
                }

            if args.exploratory:

                result["measurement_mode"] = "exploratory"

            print_results(result)

            create_report(
                rgb,
                L,
                result,
                output_dir / f"{image_path.name}_QC.png",
                show=not args.no_show and len(images) == 1,
                grid=args.grid,
            )

            all_results.append(result)

        except Exception as error:

            print(
                f"Error processing "
                f"{image_path.name}: {error}"
            )

            failures.append({
                "image": image_path.name,
                "error": str(error),
            })

    # --------------------------------------------------------
    # Save numerical results
    # --------------------------------------------------------

    if all_results:

        df = pd.DataFrame(all_results)

        df.to_csv(
            output_dir / "acl_results.csv",
            index=False,
        )

    if failures:

        pd.DataFrame(failures).to_csv(
            output_dir / "failed_images.csv",
            index=False,
        )

    # --------------------------------------------------------
    # Save configurations used for traceability
    # --------------------------------------------------------

    for name, data in [
        ("camera_config.json", config),
        ("acl_calibration.json", calibration),
    ]:

        with (output_dir / name).open("w") as file:

            json.dump(
                data,
                file,
                indent=4,
            )

    # --------------------------------------------------------
    # Print measurement summary
    # --------------------------------------------------------

    print(
        f"\nSuccessfully processed "
        f"{len(all_results)} of {len(images)} images."
    )

    print(f"Results saved to:\n{output_dir}")

    if failures:

        return "failed"

    # --------------------------------------------------------
    # Automatically update the measurement register
    # --------------------------------------------------------

    if metadata is not None:

        refresh_measurement_register()

    return "success"


def main():

    parser = argparse.ArgumentParser(
        description="Analyse ACL UV photographs."
    )

    parser.add_argument(
        "input",
        nargs="?",
        help="Path to an image or folder.",
    )

    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Save figures without opening plot windows.",
    )

    parser.add_argument(
        "--grid",
        action="store_true",
        help="Display a 10 x 16 pixelated Lightness map.",
    )

    parser.add_argument(
        "--exploratory",
        action="store_true",
        help="Analyse images without registering sample serial numbers.",
    )

    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Process successive photographs in one session.",
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # Validate command-line arguments
    # --------------------------------------------------------

    if args.continuous and args.input is not None:

        parser.error(
            "Continuous mode uses interactive image selection. "
            "Do not provide an input path."
        )

    # --------------------------------------------------------
    # Load camera configuration and calibration
    # --------------------------------------------------------

    if not CAMERA_CONFIG.exists():

        parser.error(
            "Camera configuration not found. "
            "Run configure_camera.py first."
        )

    config = load_configuration(CAMERA_CONFIG)
    calibration = load_configuration(CALIBRATION_FILE)

    # --------------------------------------------------------
    # Continuous measurement mode
    # --------------------------------------------------------

    if args.continuous:

        if args.exploratory:

            print("Starting exploratory ACL session.")

        else:

            print("Starting registered ACL session.")

        def process_measurement(image_path):

            return process_input(
                image_path,
                args,
                config,
                calibration,
            )

        summary = run_continuous_session(
            select_image=select_image,
            process_measurement=process_measurement,
        )

        if summary["failed"]:
            raise SystemExit(1)

        return

    # --------------------------------------------------------
    # Normal single or batch measurement mode
    # --------------------------------------------------------

    input_path = args.input or select_image()

    if not input_path:

        print("No image selected.")

        return

    try:

        status = process_input(
            input_path,
            args,
            config,
            calibration,
        )

    except ValueError as error:

        parser.error(str(error))

    if status == "failed":

        raise SystemExit(1)


if __name__ == "__main__":
    main()
