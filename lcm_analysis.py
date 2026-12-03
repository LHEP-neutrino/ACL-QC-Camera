"""Exploratory LCM QC: select three loop ROIs and inspect a Lightness threshold.

Run: python lcm_analysis.py [image.JPG]
Requires image_processing.py and configure_camera.py from the ACL tools.
"""
from tools.session_management import (
    run_continuous_session,
    refresh_measurement_register,
)

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.widgets import RectangleSelector, Slider, Button
import numpy as np
import pandas as pd

from tools.image_processing import load_image, crop_image, lightness, calculate_statistics
from configure_camera import select_image

from tools.measurement_tracking import (
    ask_sample_details,
    create_measurement_metadata,
    create_measurement_directory,
    save_measurement_metadata,
    create_exploratory_directory,
)

COLORS = ('lime', 'gold', 'cyan')


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def select_regions(rgb, loop_serials):
    """Select three non-overlapping rectangles, confirming each with Enter."""
    height, width = rgb.shape[:2]
    fig, ax = plt.subplots(figsize=(12, 8))
    ax.imshow(rgb, extent=(0, width, height, 0))
    regions = []
    state = {'cancelled': False, 'selected': False}
    ax.set_title(
        f'Draw {loop_serials[0]}, then press Enter. Esc cancels.'
    )

    def on_select(click, release):
        state['selected'] = True

    def on_key(event):
        if event.key == 'escape':
            state['cancelled'] = True
            plt.close(fig)
        elif event.key == 'enter':
            if not state['selected']:
                return
            x0, x1, y0, y1 = selector.extents
            roi = (max(0, round(x0)), max(0, round(y0)),
                   min(width, round(x1)), min(height, round(y1)))
            if roi[2] <= roi[0] or roi[3] <= roi[1]:
                return
            if any(overlaps(roi, old) for old in regions):
                ax.set_title('Regions overlap. Redraw the current loop.')
                fig.canvas.draw_idle()
                return
            idx = len(regions)
            regions.append(roi)
            x0, y0, x1, y1 = roi
            ax.add_patch(Rectangle((x0, y0), x1-x0, y1-y0,
                                   fill=False, edgecolor=COLORS[idx], linewidth=2))
            ax.text(x0, y0, loop_serials[idx], color=COLORS[idx],
                    bbox={'facecolor':'black', 'alpha':0.6})
            selector.clear()
            state['selected'] = False
            if len(regions) == 3:
                plt.close(fig)
            else:
                ax.set_title(
                    f'Draw {loop_serials[idx+1]}, then press Enter. Esc cancels.'
                )
                fig.canvas.draw_idle()

    selector = RectangleSelector(ax, on_select, button=[1],
                                 interactive=True, minspanx=5, minspany=5,
                                 spancoords='pixels', useblit=False,
                                 props={'facecolor':'none','edgecolor':'white'})
    selector.clear()
    fig.canvas.mpl_connect('key_press_event', on_key)
    plt.show()
    return regions if len(regions) == 3 and not state['cancelled'] else None


def region_statistics(rgb, L, threshold):
    """Return raw and filtered statistics; handle empty masks explicitly."""
    raw = calculate_statistics(rgb, L)
    mask = L >= threshold
    filtered = calculate_statistics(rgb, L, mask) if mask.any() else {}
    return {**{f'raw_{k}':v for k,v in raw.items()},
            **{f'filtered_{k}':filtered.get(k) for k in raw},
            'retained_pixels': int(mask.sum()),
            'retained_percent': float(100 * mask.mean()),
            'threshold_L': float(threshold)}


def analyse_regions(rgb, regions, threshold):
    crops = [crop_image(rgb, r) for r in regions]
    maps = [lightness(c) for c in crops]
    rows = []
    for i, (c, L, roi) in enumerate(zip(crops, maps, regions), 1):
        rows.append({'region':f'Loop {i}', 'roi':json.dumps(roi),
                     **region_statistics(c, L, threshold)})
    # Pool actual selected pixels, not an unweighted average of loop means.
    pooled = np.concatenate([c.reshape(-1,3) for c in crops])[None,:,:]
    pooled_L = np.concatenate([L.ravel() for L in maps])[None,:]
    rows.append({'region':'Module', 'roi':json.dumps(regions),
                 **region_statistics(pooled, pooled_L, threshold)})
    return rows


def explore_threshold(rgb, regions, initial, loop_serials):
    """Live preview uses downsampled display; final calculations use all pixels."""
    crops = [crop_image(rgb, r) for r in regions]
    maps = [lightness(c) for c in crops]
    # Lightness has discrete values for 8-bit RGB. Sorted values allow fast
    # exact means/counts at any slider threshold without rescanning images.
    sorted_L = [np.sort(L.ravel()) for L in maps]
    totals = [np.concatenate(([0.], np.cumsum(a, dtype=np.float64))) for a in sorted_L]
    fig, axes = plt.subplots(2, 3, figsize=(13, 8))
    fig.subplots_adjust(bottom=.22, top=.9, hspace=.35)
    fig.suptitle('LCM threshold exploration — adjust slider, then Save selection')
    artists = []
    for i, (c,L) in enumerate(zip(crops,maps)):
        step = max(1, int(np.ceil(max(L.shape)/900)))
        preview = L[::step,::step]
        axes[0,i].imshow(c[::step,::step])
        axes[0,i].set_title(loop_serials[i])
        axes[0,i].axis('off')
        artists.append((axes[1,i].imshow(preview >= initial, cmap='gray', vmin=0,vmax=1), preview))
        axes[1,i].axis('off')
    slider = Slider(fig.add_axes([.16,.12,.66,.035]), 'Min. L', 0, 100, valinit=initial, valstep=.5)
    save = Button(fig.add_axes([.72,.035,.22,.055]), 'Save selection')
    state = {'saved':False}

    def update(value):
        for i, ((artist, preview), a, sums) in enumerate(zip(artists, sorted_L, totals)):
            k = int(np.searchsorted(a, value, side='left'))
            n = len(a)-k
            mean = f'{(sums[-1]-sums[k])/n:.2f}' if n else 'N/A'
            artist.set_data(preview >= value)
            axes[1,i].set_title(f'Filtered L: {mean}\nRetained: {100*n/len(a):.1f}%')
        fig.canvas.draw_idle()

    def confirm(event):
        state['saved'] = True
        plt.close(fig)

    slider.on_changed(update); save.on_clicked(confirm)
    update(initial)
    plt.show()
    return float(slider.val) if state['saved'] else None


def save_report(
    rgb,
    regions,
    threshold,
    rows,
    output,
    loop_serials,
    module_serial,
):
    """Generate the standardized LCM QC report."""

    # --------------------------------------------------------
    # Figure layout and colours
    # --------------------------------------------------------

    fig = plt.figure(
        figsize=(15, 10),
        layout='constrained',
    )

    gs = fig.add_gridspec(
        nrows=5,
        ncols=3,
        height_ratios=[4.0, 0.3, 1.6, 1.3, 1.3],
    )

    overlay_colors = ('deepskyblue', 'orange', 'lime')
    plot_colors = ('tab:blue', 'tab:orange', 'tab:green')

    # --------------------------------------------------------
    # Panel 1: Original photograph with selected regions
    # --------------------------------------------------------

    ax_rgb = fig.add_subplot(gs[0, 0])

    height, width = rgb.shape[:2]

    ax_rgb.imshow(
        rgb,
        extent=(0, width, height, 0),
    )

    for i, (x0, y0, x1, y1) in enumerate(regions):

        ax_rgb.add_patch(
            Rectangle(
                (x0, y0),
                x1 - x0,
                y1 - y0,
                fill=False,
                edgecolor=overlay_colors[i],
                linewidth=2,
            )
        )

        ax_rgb.annotate(
            loop_serials[i],
            xy=(x0, y0),
            xytext=(5, -5),
            textcoords='offset points',
            ha='left',
            va='top',
            color=overlay_colors[i],
            fontsize=11,
            bbox={
                'facecolor': 'black',
                'alpha': 0.7,
                'edgecolor': 'none',
            },
        )

    ax_rgb.set_title('Selected regions', fontsize=13)
    ax_rgb.set_anchor('N')
    ax_rgb.axis('off')

    # --------------------------------------------------------
    # Panel 2: Unfiltered Lightness map
    # --------------------------------------------------------

    ax_lightness = fig.add_subplot(gs[0, 1])

    im = ax_lightness.imshow(
        lightness(rgb),
        extent=(0, width, height, 0),
        cmap='jet',
        vmin=0,
        vmax=100,
        interpolation='nearest',
    )

    ax_lightness.set_title(
        'Unfiltered Lightness map',
        fontsize=13,
    )

    ax_lightness.set_anchor('N')
    ax_lightness.axis('off')

    # Shared colour scale for all Lightness maps
    ax_colorbar = fig.add_subplot(gs[1, 1])

    fig.colorbar(
        im,
        cax=ax_colorbar,
        orientation='horizontal',
        label='HSL Lightness',
        ticks=np.arange(0, 101, 20),
    )

    # --------------------------------------------------------
    # Panel 3: Normalized Lightness distributions
    # --------------------------------------------------------

    ax_hist = fig.add_subplot(gs[0, 2])

    # Store crops and masks for the lower panels
    crops = []
    masks = []

    for i, roi in enumerate(regions):

        crop = crop_image(rgb, roi)
        L = lightness(crop)
        mask = L >= threshold

        crops.append(crop)
        masks.append(mask)

        counts, edges = np.histogram(
            L,
            bins=np.arange(101),
        )

        ax_hist.stairs(
            counts / counts.sum(),
            edges,
            label=loop_serials[i],
            color=plot_colors[i],
            linewidth=1.5,
        )

    ax_hist.axvline(
        threshold,
        color='black',
        linestyle='--',
        linewidth=1.5,
        label=f'Threshold {threshold:g}',
    )

    ax_hist.set(
        xlabel='HSL Lightness',
        ylabel='Fraction per bin',
        xlim=(0, 100),
    )

    ax_hist.set_title(
    'Unfiltered Lightness distribution',
    fontsize=13,
    )

    # Match the aspect ratio of the overview photographs
    ax_hist.set_box_aspect(height / width)
    ax_hist.set_anchor('N')

    ax_hist.legend(fontsize=9)
    ax_hist.grid(alpha=0.2)

    # --------------------------------------------------------
    # Panel 4: Numerical measurement summary
    # --------------------------------------------------------

    ax_table = fig.add_subplot(gs[2, :])
    ax_table.axis('off')

    table_data = []

    for i, row in enumerate(rows):

        if i < 3:
            serial = loop_serials[i]
        else:
            serial = f'Module ({module_serial})'

        filtered_mean = row['filtered_mean_L']

        filtered_label = (
            f'{filtered_mean:.2f}'
            if filtered_mean is not None
            else 'N/A'
        )

        table_data.append([
            serial,
            f'{row["raw_mean_L"]:.2f}',
            filtered_label,
            f'{row["retained_percent"]:.1f}%',
        ])

    column_labels = [
        'Serial number',
        'Raw mean L',
        'Filtered mean L',
        'Retained pixels',
    ]

    table = ax_table.table(
        cellText=table_data,
        colLabels=column_labels,
        cellLoc='center',
        colLoc='center',
        colWidths=[0.34, 0.22, 0.22, 0.22],
        bbox=[0.10, 0.02, 0.80, 0.85],
    )

    table.auto_set_font_size(False)
    table.set_fontsize(11)

    # Format table cells
    for (r, c), cell in table.get_celld().items():

        cell.set_edgecolor('#cccccc')
        cell.set_linewidth(0.6)

        # Header
        if r == 0:

            cell.set_facecolor('#e6e6e6')
            cell.set_text_props(weight='bold')

        # Individual loop measurements
        elif r in (1, 2, 3):

            cell.set_facecolor('white')

            if c == 0:
                cell.set_text_props(
                    color=plot_colors[r - 1],
                    weight='bold',
                )

        # Combined module measurement
        elif r == 4:

            cell.set_facecolor('#f0f0f0')
            cell.set_text_props(weight='bold')

    ax_table.set_title(
        'Measurement summary',
        fontsize=13,
        fontweight='bold',
        pad=4,
    )

    # --------------------------------------------------------
    # Row 4: Binary threshold masks
    # --------------------------------------------------------

    for i, mask in enumerate(masks):

        ax_mask = fig.add_subplot(gs[3, i])

        ax_mask.imshow(
            mask,
            cmap='gray',
            vmin=0,
            vmax=1,
            interpolation='nearest',
        )

        ax_mask.set_title(
            f'{loop_serials[i]} - Threshold mask\n'
            f'Retained: {rows[i]["retained_percent"]:.1f}%',
            fontsize=11,
            color=plot_colors[i],
        )

        ax_mask.set_anchor('N')
        ax_mask.axis('off')

    # --------------------------------------------------------
    # Row 5: Filtered Lightness maps
    # --------------------------------------------------------

    # Use the same colour scale as the unfiltered map.
    # Rejected pixels are displayed in black.
    filtered_cmap = plt.get_cmap('jet').copy()
    filtered_cmap.set_bad(color='black')

    for i, (crop, mask) in enumerate(zip(crops, masks)):

        # Calculate Lightness from the original RGB crop
        L = lightness(crop)

        # Mask rejected pixels without modifying retained values
        filtered_L = np.ma.masked_where(~mask, L)

        ax_filtered = fig.add_subplot(gs[4, i])

        ax_filtered.imshow(
            filtered_L,
            cmap=filtered_cmap,
            vmin=0,
            vmax=100,
            interpolation='nearest',
        )

        ax_filtered.set_title(
            f'{loop_serials[i]} - Filtered Lightness map',
            fontsize=11,
            color=plot_colors[i],
        )

        ax_filtered.set_anchor('N')
        ax_filtered.axis('off')

    # --------------------------------------------------------
    # Overall figure title
    # --------------------------------------------------------

    fig.suptitle(
        f'LCM coating QC - {module_serial}\n'
        f'Lightness threshold: {threshold:g} | '
        'No LY calibration; threshold is exploratory',
        fontsize=15,
        fontweight='bold',
    )

    # --------------------------------------------------------
    # Save report
    # --------------------------------------------------------

    fig.savefig(
        output,
        dpi=200,
        facecolor='white',
        bbox_inches='tight',
    )

    plt.close(fig)

def process_input(path, args, session_state):
    """Process an individual LCM photograph."""

    path = Path(path).expanduser().resolve()
    rgb = load_image(path)

    # --------------------------------------------------------
    # Sample identification
    # --------------------------------------------------------

    if args.exploratory:

        print("Exploratory mode: no sample registration.")

        module_serial = "Exploratory measurement"

        loop_serials = [
            "Loop 1",
            "Loop 2",
            "Loop 3",
        ]

        loop_mapping = None

    else:

        sample_details = ask_sample_details(path, "LCM")

        if sample_details is None:
            print("Measurement cancelled.")
            return "cancelled"

        module_serial = sample_details["serial_number"]

        loop_mapping = sample_details["loop_serial_numbers"]

        loop_serials = [
            loop_mapping["loop_1"],
            loop_mapping["loop_2"],
            loop_mapping["loop_3"],
        ]

    # --------------------------------------------------------
    # Interactive region selection
    # --------------------------------------------------------

    regions = select_regions(rgb, loop_serials)

    if regions is None:
        print("Region selection cancelled.")
        return "cancelled"

    # --------------------------------------------------------
    # Interactive threshold selection
    # --------------------------------------------------------

    initial_threshold = session_state["threshold"]

    print(f"Initial Lightness threshold: {initial_threshold:g}")

    threshold = explore_threshold(
        rgb,
        regions,
        initial_threshold,
        loop_serials,
    )

    if threshold is None:
        print("Threshold selection cancelled.")
        return "cancelled"

    # --------------------------------------------------------
    # Calculate full-resolution statistics
    # --------------------------------------------------------

    rows = analyse_regions(rgb, regions, threshold)

    # --------------------------------------------------------
    # Measurement metadata and output directory
    # --------------------------------------------------------

    metadata = None

    if args.exploratory:

        output = create_exploratory_directory("LCM")

    else:

        metadata = create_measurement_metadata(
            image_path=path,
            detector_type="LCM",
            serial_number=module_serial,
            notes=sample_details["notes"],
            loop_serial_numbers=loop_mapping,
        )

        output = create_measurement_directory(metadata)

        save_measurement_metadata(metadata, output)

    # --------------------------------------------------------
    # Associate results with measurement information
    # --------------------------------------------------------

    for i, row in enumerate(rows):

        if args.exploratory:

            row.update({
                "detector_type": "LCM",
                "measurement_mode": "exploratory",
                "measurement_id": output.name,
                "image": path.name,
                "image_path": str(path),
            })

        else:

            row.update({
                "detector_type": "LCM",
                "module_serial_number": module_serial,
                "serial_number": (
                    loop_serials[i]
                    if i < 3
                    else module_serial
                ),
                "measurement_id": metadata["measurement_id"],
                "analysis_timestamp": metadata["analysis_timestamp"],
                "image": path.name,
                "image_path": str(path),
                "notes": metadata["notes"],
            })

    # --------------------------------------------------------
    # Save numerical results
    # --------------------------------------------------------

    pd.DataFrame(rows).to_csv(
        output / "lcm_results.csv",
        index=False,
    )

    # --------------------------------------------------------
    # Save analysis configuration
    # --------------------------------------------------------

    configuration = {
        "image": str(path),
        "image_width": rgb.shape[1],
        "image_height": rgb.shape[0],
        "regions": regions,
        "threshold_L": threshold,
    }

    if args.exploratory:

        configuration["measurement_mode"] = "exploratory"

    else:

        configuration.update({
            "module_serial_number": module_serial,
            "loop_serial_numbers": loop_mapping,
        })

    (output / "lcm_config.json").write_text(
        json.dumps(configuration, indent=4),
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Generate QC report
    # --------------------------------------------------------

    save_report(
        rgb,
        regions,
        threshold,
        rows,
        output / "lcm_report.png",
        loop_serials,
        module_serial,
    )

    # --------------------------------------------------------
    # Print results
    # --------------------------------------------------------

    print(f"\nModule: {module_serial}\n")

    for row in rows:

        mean = row["filtered_mean_L"]

        label = (
            f"{mean:.2f}"
            if mean is not None
            else "N/A"
        )

        name = row.get("serial_number", row["region"])

        print(
            f'{name}: '
            f'raw mean L={row["raw_mean_L"]:.2f}, '
            f'filtered mean L={label}, '
            f'retained={row["retained_percent"]:.1f}%'
        )

    print(f"\nResults saved to: {output}")

    # --------------------------------------------------------
    # Remember the threshold for the next measurement
    # --------------------------------------------------------

    session_state["threshold"] = float(threshold)

    # --------------------------------------------------------
    # Automatically update the measurement register
    # --------------------------------------------------------

    if metadata is not None:

        refresh_measurement_register()

    return "success"


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "image",
        nargs="?",
        help="Path to an LCM photograph.",
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=5.,
        help="Initial Lightness threshold (0-100).",
    )

    parser.add_argument(
        "--exploratory",
        action="store_true",
        help="Analyse an image without registering sample serial numbers.",
    )

    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Process successive LCM photographs in one session.",
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # Validate command-line arguments
    # --------------------------------------------------------

    if not 0 <= args.threshold <= 100:

        parser.error(
            "Threshold must be between 0 and 100."
        )

    if args.continuous and args.image is not None:

        parser.error(
            "Continuous mode uses interactive image selection. "
            "Do not provide an image path."
        )

    # --------------------------------------------------------
    # Initialize session settings
    # --------------------------------------------------------

    session_state = {
        "threshold": args.threshold,
    }

    # --------------------------------------------------------
    # Continuous measurement mode
    # --------------------------------------------------------

    if args.continuous:

        if args.exploratory:

            print("Starting exploratory LCM session.")

        else:

            print("Starting registered LCM session.")

        def process_measurement(image_path):

            return process_input(
                image_path,
                args,
                session_state,
            )

        summary = run_continuous_session(
            select_image=select_image,
            process_measurement=process_measurement,
        )

        if summary["failed"]:
            raise SystemExit(1)

        return

    # --------------------------------------------------------
    # Normal single-measurement mode
    # --------------------------------------------------------

    path = args.image or select_image()

    if not path:

        print("No image selected.")
        return

    try:

        status = process_input(
            path,
            args,
            session_state,
        )

    except Exception as error:

        print(f"\nMeasurement failed: {error}")

        raise SystemExit(1)

    if status == "failed":

        raise SystemExit(1)


if __name__ == "__main__":
    main()