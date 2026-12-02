# Camera-based TPB Coating QC

Tools for evaluating TPB coating quality and uniformity on ACLs and LCMs using UV photographs.

**Work in progress — this branch is intended for experimental testing and feedback.**

## Installation

Python 3.11 is recommended. Install the dependencies, preferably in a virtual environment:

```bash
python -m pip install -r requirements.txt
```

Tkinter is also required for the graphical interfaces.

Run all commands from the repository root.

## ACL analysis

First, define the global crop using a representative photograph:

```bash
python configure_camera.py
```

Select the coated region and press Enter to save the configuration. This only needs to be repeated if the camera geometry or zoom changes.

To analyse a photograph:

```bash
python acl_analysis.py
```

Select the image and enter the sample serial number (ACL or DSG). The script calculates the HSL Lightness statistics, estimates the LY and generates a QC report.

Batch processing is also supported:

```bash
python acl_analysis.py /path/to/folder --no-show
```

Batch processing currently does not require serial numbers.

**Only use photographs with all four UV LED strips switched on.**

## LCM analysis

```bash
python lcm_analysis.py
```

- Select a photograph and enter the three individual loop numbers.
- Draw the three corresponding regions, confirming each with Enter.
- Adjust the Lightness threshold using the interactive slider.
- Inspect the masks and statistics, then click Save selection.

Both filtered and unfiltered statistics are saved, together with the retained pixel fractions.

## Results

Individual measurements are saved under:

```
results/ACL/<serial_number>/<measurement_id>/
results/LCM/<module_identifier>/<measurement_id>/
```

Each measurement contains a QC figure, CSV results, measurement metadata and the settings used for the analysis. Repeated measurements do not overwrite previous results.

## Repository structure

| Directory | Contents |
|---|---|
| `tools/` | Shared analysis and measurement tracking functions |
| `settings/` | Camera configuration and calibration parameters |
| `research/` | Original exploratory analysis notebook |
| `validation/` | Numerical tests and reference validation |
| `results/` | Locally generated results |

## Current limitations

- The ACL LY calibration is provisional and has not been validated for the updated setup or unlaminated foils.
- The LCM analysis has not yet been tested on actual LCM photographs. Please experiment with the region selection and threshold settings.
- No LCM LY calibration or automatic coating acceptance criteria are implemented.
- Measurement tracking and the operational workflow are still under development.

Feedback and suggestions are welcome.