"""Manual sample identification and measurement storage for ACL and LCM QC."""

import json
import re
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

PROJECT_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_DIR / "results"


def validate_detector_type(detector_type):
    detector_type = detector_type.strip().upper()
    if detector_type not in ("ACL", "LCM"):
        raise ValueError("Detector type must be ACL or LCM.")
    return detector_type


def validate_loop_numbers(loop_numbers):
    """Return three canonical individual loop serial numbers, in input order."""
    if len(loop_numbers) != 3:
        raise ValueError("Enter exactly three loop numbers.")
    numbers = []
    for value in loop_numbers:
        value = str(value).strip().upper()
        if value.startswith("LCM-"):
            value = value[4:]
        if not re.fullmatch(r"[0-9]{1,4}", value):
            raise ValueError("Each loop number must contain one to four digits.")
        numbers.append(int(value))
    if len(set(numbers)) != 3:
        raise ValueError("The three loop numbers must be different.")
    return [f"LCM-{number:04d}" for number in numbers]


def module_serial_number(loop_numbers):
    loops = validate_loop_numbers(loop_numbers)
    return "LCM-" + "-".join(str(int(loop[4:])) for loop in loops)


def validate_serial_number(serial_number, detector_type="ACL"):
    detector_type = validate_detector_type(detector_type)
    serial_number = serial_number.strip().upper()
    if detector_type == "ACL":
        if not re.fullmatch(r"(?:ACL-(?:26|27)-[0-9]{4}|DSG-[0-9]{3})", serial_number):
            raise ValueError("Invalid serial number.\n\nAccepted formats:\n"
                             "ACL-26-XXXX\nACL-27-XXXX\nDSG-XXX\n\n"
                             "X must be a digit (0-9).")
        return serial_number
    if not re.fullmatch(r"LCM-[0-9]{1,4}-[0-9]{1,4}-[0-9]{1,4}", serial_number):
        raise ValueError("Enter an LCM module identifier, e.g. LCM-52-53-54.")
    return module_serial_number(serial_number.split("-")[1:])


def find_previous_measurements(
    detector_type,
    serial_numbers,
    results_dir=RESULTS_DIR,
):
    """Find completed measurements involving the specified samples."""

    detector_type = validate_detector_type(detector_type)

    # Reuse the register's existing validation logic.
    # Import locally to keep the dependency inside this function.
    from measurement_register import collect_measurements

    register, _ = collect_measurements(
        detector_type,
        results_dir=results_dir,
    )

    previous = {
        serial: []
        for serial in serial_numbers
    }

    if register.empty:
        return previous

    for serial in serial_numbers:

        matches = register[
            register["serial_number"] == serial
        ]

        for _, row in matches.iterrows():

            previous[serial].append({
                "measurement_id": row["measurement_id"],
                "analysis_timestamp": row["analysis_timestamp"],
                "module_serial_number": (
                    row["module_serial_number"]
                    if detector_type == "LCM"
                    else None
                ),
            })

    return previous


def ask_sample_details(image_path, detector_type):
    """Return sample details, or None if the operator cancels."""
    detector_type = validate_detector_type(detector_type)
    result = None
    root = tk.Tk()
    root.title(f"{detector_type} - Sample identification")
    root.resizable(False, False)
    frame = tk.Frame(root, padx=20, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text=f"{detector_type} measurement",
             font=("Arial", 16, "bold")).pack(anchor="w")
    tk.Label(frame, text=f"Photograph: {Path(image_path).name}",
             wraplength=420, justify="left").pack(anchor="w", pady=(5, 15))
    entries = []
    if detector_type == "ACL":
        tk.Label(frame, text="Serial number (required)").pack(anchor="w")
        entry = tk.Entry(frame, font=("Arial", 14), width=32)
        entry.pack(fill="x", pady=(5, 5))
        entries.append(entry)
        tk.Label(frame, text="ACL-26-XXXX, ACL-27-XXXX or DSG-XXX").pack(anchor="w", pady=(0, 12))
    else:
        tk.Label(frame, text="Enter loop numbers in region selection order.",
                 wraplength=420, justify="left").pack(anchor="w", pady=(0, 8))
        for i in range(1, 4):
            row = tk.Frame(frame)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=f"Loop {i}   LCM-").pack(side="left")
            entry = tk.Entry(row, font=("Arial", 14), width=12)
            entry.pack(side="left", fill="x", expand=True)
            entries.append(entry)
        preview = tk.StringVar(value="Module: —")
        tk.Label(frame, textvariable=preview, font=("Arial", 12, "bold")).pack(anchor="w", pady=(8, 12))

        def update_preview(event=None):
            try:
                preview.set("Module: " + module_serial_number([e.get() for e in entries]))
            except ValueError:
                preview.set("Module: —")
        for entry in entries:
            entry.bind("<KeyRelease>", update_preview)

    tk.Label(frame, text="Notes (optional)").pack(anchor="w")
    notes_entry = tk.Text(frame, width=46, height=4, wrap="word")
    notes_entry.pack(fill="x", pady=(5, 15))

    def confirm():
        nonlocal result

        # ----------------------------------------------------
        # Validate sample identification
        # ----------------------------------------------------

        try:

            if detector_type == "ACL":

                serial = validate_serial_number(
                    entries[0].get(),
                    "ACL",
                )

                details = {
                    "serial_number": serial,
                }

                serials_to_check = [serial]

            else:

                loops = validate_loop_numbers(
                    [e.get() for e in entries]
                )

                details = {
                    "serial_number": module_serial_number(loops),
                    "loop_serial_numbers": {
                        f"loop_{i}": loop
                        for i, loop in enumerate(loops, 1)
                    },
                }

                serials_to_check = loops

        except ValueError as error:

            messagebox.showerror(
                "Invalid serial number",
                str(error),
                parent=root,
            )

            return

        # ----------------------------------------------------
        # Check for previous measurements
        # ----------------------------------------------------

        try:

            previous = find_previous_measurements(
                detector_type,
                serials_to_check,
            )

        except Exception as error:

            proceed = messagebox.askyesno(
                "Measurement history unavailable",
                "Could not check previous measurements.\n\n"
                f"{error}\n\n"
                "Continue anyway?",
                icon="warning",
                parent=root,
            )

            if not proceed:
                return

            previous = {}

        warning_lines = []

        for serial, measurements in previous.items():

            if not measurements:
                continue

            n = len(measurements)

            warning_lines.append(
                f"{serial}: {n} previous "
                f"{'measurement' if n == 1 else 'measurements'}"
            )

            if detector_type == "LCM":

                modules = sorted({
                    measurement["module_serial_number"]
                    for measurement in measurements
                })

                warning_lines.append(
                    "  Previous module(s): "
                    + ", ".join(modules)
                )

        # ----------------------------------------------------
        # Display non-blocking warning
        # ----------------------------------------------------

        if warning_lines:

            warning_message = (
                "The following samples have already been measured:\n\n"
                + "\n".join(warning_lines)
                + "\n\n"
                "Repeated measurements are allowed.\n\n"
                "Do you want to continue?"
            )

            proceed = messagebox.askyesno(
                "Previously measured sample",
                warning_message,
                icon="warning",
                parent=root,
            )

            if not proceed:
                return

        # ----------------------------------------------------
        # Confirm measurement
        # ----------------------------------------------------

        details["notes"] = notes_entry.get(
            "1.0",
            "end",
        ).strip()

        result = details
        root.destroy()

    buttons = tk.Frame(frame)
    buttons.pack(fill="x")
    tk.Button(buttons, text="Continue", command=confirm, width=12).pack(side="right")
    tk.Button(buttons, text="Cancel", command=root.destroy, width=12).pack(side="right", padx=10)
    for i, entry in enumerate(entries):
        if i < len(entries) - 1:
            entry.bind("<Return>", lambda event, next_entry=entries[i+1]: next_entry.focus_set())
        else:
            entry.bind("<Return>", lambda event: confirm())
    root.bind("<Escape>", lambda event: root.destroy())
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    entries[0].focus_set()
    root.mainloop()
    return result


def create_measurement_metadata(image_path, detector_type, serial_number, notes="", loop_serial_numbers=None):
    detector_type = validate_detector_type(detector_type)
    serial_number = validate_serial_number(serial_number, detector_type)
    image_path = Path(image_path).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(image_path)
    now = datetime.now().astimezone()
    metadata = {
        "detector_type": detector_type,
        "serial_number": serial_number,
        "measurement_id": now.strftime("%Y-%m-%d_%H-%M-%S_%f"),
        "analysis_timestamp": now.isoformat(),
        "original_filename": image_path.name,
        "original_image_path": str(image_path),
        "notes": notes.strip(),
    }
    if detector_type == "LCM":
        if loop_serial_numbers is None:
            loops = validate_loop_numbers(serial_number.split("-")[1:])
        else:
            keys = ["loop_1", "loop_2", "loop_3"]
            if not isinstance(loop_serial_numbers, dict) or set(loop_serial_numbers) != set(keys):
                raise ValueError("LCM loop mapping must contain loop_1, loop_2 and loop_3.")
            loops = validate_loop_numbers([loop_serial_numbers[k] for k in keys])
        if module_serial_number(loops) != serial_number:
            raise ValueError("Loop identifiers do not match the module identifier or its order.")
        metadata["loop_serial_numbers"] = {f"loop_{i}": loop for i, loop in enumerate(loops, 1)}
    elif loop_serial_numbers is not None:
        raise ValueError("ACL measurements cannot have LCM loop identifiers.")
    return metadata


def create_measurement_directory(metadata, results_dir=RESULTS_DIR):
    detector = validate_detector_type(metadata["detector_type"])
    serial = validate_serial_number(metadata["serial_number"], detector)
    measurement_id = metadata["measurement_id"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}_[0-9]{6}", measurement_id):
        raise ValueError("Invalid measurement ID.")
    output_dir = Path(results_dir) / detector / serial / measurement_id
    output_dir.mkdir(parents=True, exist_ok=False)
    return output_dir


def save_measurement_metadata(metadata, output_dir):
    metadata_path = Path(output_dir) / "measurement.json"
    with metadata_path.open("x", encoding="utf-8") as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False)
    return metadata_path

# ------------------------------------------------------------
# Exploratory measurement directory
# ------------------------------------------------------------

def create_exploratory_directory(
    detector_type,
    results_dir=RESULTS_DIR,
):
    """Create a separate directory for exploratory analyses."""

    detector_type = detector_type.upper()

    if detector_type not in ("ACL", "LCM"):
        raise ValueError("Detector type must be ACL or LCM.")

    timestamp = datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S_%f"
    )

    output_dir = (
        Path(results_dir)
        / "exploratory"
        / detector_type
        / timestamp
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    return output_dir