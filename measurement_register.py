"""Generate cumulative ACL and LCM measurement registers."""

from pathlib import Path
import json

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = PROJECT_DIR / "results"


def collect_measurements(detector_type, results_dir=RESULTS_DIR):
    """Collect completed, individually registered measurements."""

    results_dir = Path(results_dir)
    detector_dir = results_dir / detector_type

    measurements = []
    skipped = []
    seen_ids = set()

    csv_name = f"{detector_type.lower()}_results.csv"

    if not detector_dir.exists():
        return pd.DataFrame(), skipped

    # Expected structure:
    # results / detector / serial number / measurement ID
    for directory in sorted(detector_dir.glob("*/*")):

        if not directory.is_dir():
            continue

        try:

            # ------------------------------------------------
            # Check that the measurement is complete
            # ------------------------------------------------

            metadata_path = directory / "measurement.json"
            csv_path = directory / csv_name

            if detector_type == "ACL":

                required_files = [
                    metadata_path,
                    csv_path,
                    directory / "camera_config.json",
                    directory / "acl_calibration.json",
                ]

                reports = list(directory.glob("*_QC.png"))

            else:

                required_files = [
                    metadata_path,
                    csv_path,
                    directory / "lcm_config.json",
                ]

                reports = [directory / "lcm_report.png"]

            if not all(p.is_file() for p in required_files):
                raise ValueError("Missing measurement files.")

            if not reports or not all(p.is_file() for p in reports):
                raise ValueError("Missing QC report.")

            if (directory / "failed_images.csv").exists():
                raise ValueError("Measurement contains processing errors.")

            # ------------------------------------------------
            # Load metadata and numerical results
            # ------------------------------------------------

            with metadata_path.open(encoding="utf-8") as file:
                metadata = json.load(file)

            measurement_id = metadata["measurement_id"]
            serial_number = metadata["serial_number"]

            if metadata["detector_type"] != detector_type:
                raise ValueError("Detector type mismatch.")

            if directory.name != measurement_id:
                raise ValueError("Measurement ID mismatch.")

            if directory.parent.name != serial_number:
                raise ValueError("Serial number mismatch.")

            if measurement_id in seen_ids:
                raise ValueError("Duplicate measurement ID.")

            df = pd.read_csv(csv_path)

            # ------------------------------------------------
            # Validate the numerical results
            # ------------------------------------------------

            expected_rows = 1 if detector_type == "ACL" else 4

            if len(df) != expected_rows:
                raise ValueError(
                    f"Expected {expected_rows} result rows, "
                    f"found {len(df)}."
                )

            if not df["measurement_id"].eq(measurement_id).all():
                raise ValueError("CSV measurement ID mismatch.")

            if detector_type == "ACL":

                if not df["serial_number"].eq(serial_number).all():
                    raise ValueError("CSV serial number mismatch.")

            else:

                if not df["module_serial_number"].eq(serial_number).all():
                    raise ValueError("CSV module identifier mismatch.")

                loop_mapping = metadata["loop_serial_numbers"]

                expected_serials = [
                    loop_mapping["loop_1"],
                    loop_mapping["loop_2"],
                    loop_mapping["loop_3"],
                    serial_number,
                ]

                if df["serial_number"].tolist() != expected_serials:
                    raise ValueError("CSV loop identifier mismatch.")

            # ------------------------------------------------
            # Add traceability information
            # ------------------------------------------------

            df["measurement_directory"] = str(
                directory.relative_to(results_dir)
            )

            df["report_path"] = str(
                reports[0].relative_to(results_dir)
            )

            measurements.append(df)
            seen_ids.add(measurement_id)

        except Exception as error:

            skipped.append({
                "directory": str(directory),
                "reason": str(error),
            })

    if not measurements:
        return pd.DataFrame(), skipped

    register = pd.concat(
        measurements,
        ignore_index=True,
    )

    return register, skipped


def main():

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\nGenerating measurement registers...\n")

    all_skipped = []

    for detector_type in ("ACL", "LCM"):

        register, skipped = collect_measurements(detector_type)

        all_skipped.extend(skipped)

        output_path = (
            RESULTS_DIR
            / f"{detector_type.lower()}_measurement_register.csv"
        )

        if register.empty:

            # Remove a stale register if all its measurements
            # have subsequently been deleted.
            output_path.unlink(missing_ok=True)

            print(f"{detector_type}: No completed measurements.")
            continue

        # Write to a temporary file before replacing the register.
        temporary_path = output_path.with_suffix(".csv.tmp")

        register.to_csv(
            temporary_path,
            index=False,
        )

        temporary_path.replace(output_path)

        n_measurements = register["measurement_id"].nunique()

        print(f"{detector_type}:")
        print(f"  Measurements: {n_measurements}")
        print(f"  Result rows: {len(register)}")
        print(f"  Register: {output_path}\n")

    # --------------------------------------------------------
    # Report incomplete or invalid measurements
    # --------------------------------------------------------

    if all_skipped:

        print("Skipped measurements:\n")

        for entry in all_skipped:

            print(entry["directory"])
            print(f"  Reason: {entry['reason']}\n")

    else:

        print("No incomplete or invalid measurements detected.")


if __name__ == "__main__":
    main()