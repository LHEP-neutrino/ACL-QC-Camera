# Camera-based TPB Coating QC

Tools for evaluating TPB coating quality and uniformity on ArCLights (ACLs) and Light Collection Modules (LCMs) using UV photographs.

**Work in progress — intended for experimental testing and feedback. The scientific methodology and calibrations are still under development.**

## Installation

Python 3.11 is recommended. Install the dependencies, preferably in a virtual environment:

```bash
python -m pip install -r requirements.txt
```

Tkinter is also required for the graphical interfaces.

Run all commands from the repository root.

## Camera setup

**Only use photographs taken with all four UV LED strips switched on and consistent camera settings.**

For ACL analysis, first define the global analysis region using a representative photograph:

```bash
python configure_camera.py
```

Select the coated region and press Enter to save the configuration or Escape to cancel.

To inspect the existing configuration:

```bash
python configure_camera.py --preview
```

The preview displays the original photograph with the saved ROI and the resulting crop. The ROI can also be redefined directly from the preview window.

Reconfigure the ROI whenever the camera position, zoom, image resolution or sample holder geometry changes.

The LCM analysis does not require a global ROI configuration.

## ACL analysis

```bash
python acl_analysis.py
```

Select a photograph and enter the sample serial number (ACL or DSG).

The script calculates HSL Lightness statistics, estimates the LY using the provisional calibration and generates a QC report.

## LCM analysis

```bash
python lcm_analysis.py
```

1. Select a photograph and enter the three individual loop numbers.
2. Select the three corresponding regions, confirming each with Enter.
3. Adjust the Lightness threshold using the interactive slider.
4. Inspect the masks and statistics, then click Save selection.

Both unfiltered and filtered statistics are saved, together with the retained pixel fractions.

The report includes the original photograph, unfiltered Lightness map, normalized Lightness distributions, numerical results, threshold masks and filtered Lightness maps.

## Additional analysis modes

### Continuous measurements

Process successive photographs without restarting the script:

```bash
python acl_analysis.py --continuous
python lcm_analysis.py --continuous
```

The previous photograph directory is remembered throughout the session. For LCMs, the last successfully used threshold is also remembered.

### Exploratory analysis

Analyse photographs without registering serial numbers:

```bash
python acl_analysis.py --exploratory
python lcm_analysis.py --exploratory
```

Exploratory results are saved separately and excluded from the measurement registers.

Continuous and exploratory modes can be combined:

```bash
python lcm_analysis.py --continuous --exploratory
```

### ACL batch processing

```bash
python acl_analysis.py /path/to/folder --no-show
```

Batch processing does not require individual serial numbers and is excluded from the registered measurement workflow.

### Additional options

Use `--help` to display all available command-line options:

```bash
python acl_analysis.py --help
python lcm_analysis.py --help
```

## Results and measurement tracking

Registered measurements are saved under:

```text
results/ACL/<serial_number>/<measurement_id>/
results/LCM/<module_identifier>/<measurement_id>/
```

Each completed measurement contains:

- QC report
- Numerical results (CSV)
- Measurement metadata
- Analysis configuration used for that measurement

Previously measured serial numbers trigger a warning but do not prevent repeated measurements. Existing measurements are never overwritten.

Exploratory results are saved under `results/exploratory/`.

### Measurement registers

Cumulative measurement registers are automatically updated after successful registered measurements:

```text
results/acl_measurement_register.csv
results/lcm_measurement_register.csv
```

The ACL register contains one row per measurement. The LCM register contains one row per individual loop and one combined module row.

The registers can also be rebuilt manually:

```bash
python measurement_register.py
```

Registers are generated from the individual measurement directories. Incomplete and exploratory measurements are excluded.

## Repository structure

```text
acl_analysis.py          ACL analysis
lcm_analysis.py          LCM analysis
configure_camera.py      ACL ROI configuration and preview
measurement_register.py  Cumulative measurement registers
tools/                   Shared analysis and workflow functions
settings/                Camera configuration and calibration
research/                Original exploratory analysis notebook
validation/              Numerical tests and reference validation
results/                 Locally generated results
```

Local camera configurations and generated results are excluded from Git.

## Current limitations

- The ACL LY calibration is provisional and has not been validated for the updated camera setup or unlaminated foils.
- No LCM LY calibration is currently available.
- LCM thresholding suppresses dark pixels but does not necessarily distinguish fibre fluorescence from TPB residue on the backing material.
- No automatic coating acceptance criteria have been established.
- Serial number entry and photograph selection are performed manually.

Feedback on the analysis, usability and measurement workflow is welcome.