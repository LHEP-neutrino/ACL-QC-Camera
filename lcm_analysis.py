"""Exploratory LCM QC: select three loop ROIs and inspect a Lightness threshold.

Run: python lcm_analysis.py [image.JPG]
Requires image_processing.py and configure_camera.py from the ACL tools.
"""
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


def save_report(rgb, regions, threshold, rows, output,
                loop_serials, module_serial):
    fig, axes = plt.subplots(2, 3, figsize=(13,8), layout='constrained')
    axes[0,0].imshow(rgb, extent=(0,rgb.shape[1],rgb.shape[0],0))
    for i,(x0,y0,x1,y1) in enumerate(regions):
        axes[0,0].add_patch(Rectangle((x0,y0),x1-x0,y1-y0,fill=False,edgecolor=COLORS[i],linewidth=2))
        axes[0,0].text(x0,y0,f'Loop {i+1}',color=COLORS[i],bbox={'facecolor':'black','alpha':.6})
    axes[0,0].text(
        x0, y0, loop_serials[i],
        color=COLORS[i],
        bbox={'facecolor':'black', 'alpha':.6}
    )
    axes[0,1].imshow(lightness(rgb),cmap='inferno',vmin=0,vmax=100); axes[0,1].set_title('Lightness (0–100)'); axes[0,1].axis('off')
    ax=axes[0,2]
    for i, roi in enumerate(regions):
        L = lightness(crop_image(rgb, roi))
        counts, edges = np.histogram(L, bins=np.arange(101))

        ax.stairs(
            counts / counts.sum(),
            edges,
            label=loop_serials[i]
        )

        # Display the threshold mask
        axes[1, i].imshow(
            L >= threshold,
            cmap='gray',
            vmin=0,
            vmax=1
        )
        axes[1, i].axis('off')

        # Retrieve the statistics for this loop
        row = rows[i]
        mean = row['filtered_mean_L']
        label = f'{mean:.2f}' if mean is not None else 'N/A'

        # Display the serial number and statistics
        axes[1, i].set_title(
            f'{loop_serials[i]}: raw L={row["raw_mean_L"]:.2f}\n'
            f'Filtered L={label}, '
            f'retained={row["retained_percent"]:.1f}%'
        )
    ax.axvline(threshold,color='black',linestyle='--',label=f'Threshold {threshold:g}'); ax.set(xlabel='HSL Lightness',ylabel='Fraction per bin',xlim=(0,100)); ax.legend(fontsize=8)
    mod=rows[-1]; mean=mod['filtered_mean_L']; label=f'{mean:.2f}' if mean is not None else 'N/A'
    fig.suptitle(
        f'LCM coating QC - {module_serial}\n'
        f'Module raw L={mod["raw_mean_L"]:.2f}, '
        f'filtered L={label}, '
        f'retained={mod["retained_percent"]:.1f}%\n'
        'No LY calibration; threshold is exploratory'
    )
    fig.savefig(output,dpi=160); plt.close(fig)


def main():

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', nargs='?')
    parser.add_argument('--threshold', type=float, default=5.)

    args = parser.parse_args()

    if not 0 <= args.threshold <= 100:
        parser.error('Threshold must be between 0 and 100.')

    # --------------------------------------------------------
    # Select photograph
    # --------------------------------------------------------

    path = args.image or select_image()

    if not path:
        print('No image selected.')
        return

    path = Path(path).expanduser().resolve()
    rgb = load_image(path)

    # --------------------------------------------------------
    # Manual sample identification
    # --------------------------------------------------------

    sample_details = ask_sample_details(path, "LCM")

    if sample_details is None:
        print('Measurement cancelled.')
        return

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
        print('Region selection cancelled.')
        return

    # --------------------------------------------------------
    # Interactive threshold selection
    # --------------------------------------------------------

    threshold = explore_threshold(
        rgb,
        regions,
        args.threshold,
        loop_serials,
    )

    if threshold is None:
        print('Threshold selection cancelled.')
        return

    # --------------------------------------------------------
    # Calculate full-resolution statistics
    # --------------------------------------------------------

    rows = analyse_regions(rgb, regions, threshold)

    # --------------------------------------------------------
    # Measurement metadata and output directory
    # --------------------------------------------------------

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
    # Associate results with individual serial numbers
    # --------------------------------------------------------

    for i, row in enumerate(rows):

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
        "module_serial_number": module_serial,
        "loop_serial_numbers": loop_mapping,
        "regions": regions,
        "threshold_L": threshold,
    }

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

        print(
            f'{row["serial_number"]}: '
            f'raw L={row["raw_mean_L"]:.2f}, '
            f'filtered L={label}, '
            f'retained={row["retained_percent"]:.1f}%'
        )

    print(f'\nResults saved to: {output}')

if __name__=='__main__':
    main()
