"""Shared session management for continuous QC measurements."""

from pathlib import Path
from tkinter import Tk, messagebox


def ask_next_measurement(completed, cancelled, failed):
    """Ask the operator whether to continue the session."""

    root = Tk()
    root.withdraw()

    try:

        return messagebox.askyesno(
            "Continuous measurement session",
            f"Session progress:\n\n"
            f"Completed measurements: {completed}\n"
            f"Cancelled measurements: {cancelled}\n"
            f"Failed measurements: {failed}\n\n"
            "Continue with another measurement?",
            parent=root,
        )

    finally:
        root.destroy()


def run_continuous_session(select_image, process_measurement):
    """Run repeated measurements until the operator ends the session."""

    completed = 0
    cancelled = 0
    failed = 0

    last_directory = None

    print("\n" + "=" * 55)
    print("Continuous measurement session started")
    print("=" * 55)

    while True:

        # ----------------------------------------------------
        # Select the next photograph
        # ----------------------------------------------------

        image_path = select_image(
            initial_dir=last_directory,
        )

        if not image_path:
            break

        image_path = Path(image_path).expanduser().resolve()

        last_directory = image_path.parent

        print(f"\nNext photograph: {image_path.name}")

        # ----------------------------------------------------
        # Process the measurement
        # ----------------------------------------------------

        try:

            status = process_measurement(image_path)

            if status == "success":
                completed += 1

            elif status == "cancelled":
                cancelled += 1

            elif status == "failed":
                failed += 1

            else:
                raise ValueError(
                    f"Unknown measurement status: {status}"
                )

        except Exception as error:

            failed += 1

            print(f"\nMeasurement failed: {error}")

        # ----------------------------------------------------
        # Ask whether to continue
        # ----------------------------------------------------

        if not ask_next_measurement(
            completed,
            cancelled,
            failed,
        ):
            break

    # --------------------------------------------------------
    # Final session summary
    # --------------------------------------------------------

    print("\n" + "=" * 55)
    print("CONTINUOUS SESSION SUMMARY")
    print("=" * 55)
    print(f"Completed measurements: {completed}")
    print(f"Cancelled measurements: {cancelled}")
    print(f"Failed measurements:    {failed}")
    print("=" * 55)

    return {
        "completed": completed,
        "cancelled": cancelled,
        "failed": failed,
    }


def refresh_measurement_register():
    """Rebuild the cumulative measurement registers."""

    try:

        from measurement_register import main as rebuild_registers

        rebuild_registers()

        return True

    except Exception as error:

        print("\nWARNING: Could not update measurement registers.")
        print(f"Reason: {error}")
        print("Individual measurement results have been preserved.")
        print("Run measurement_register.py to rebuild the registers.")

        return False