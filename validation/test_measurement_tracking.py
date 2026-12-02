"""Headless tests; run with python -m validation.test_measurement_tracking."""
import json
import tempfile
from pathlib import Path
from tools.measurement_tracking import (
    validate_serial_number, validate_loop_numbers, module_serial_number,
    create_measurement_metadata, create_measurement_directory,
    save_measurement_metadata,
)


def expect_error(error_type, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except error_type:
        return
    raise AssertionError(f"Expected {error_type.__name__}: {function.__name__}")


def main():
    for serial in ("ACL-26-0005", "ACL-27-0001", "DSG-045"):
        assert validate_serial_number(serial, "ACL") == serial
    assert validate_serial_number(" acl-26-0005 ") == "ACL-26-0005"
    for invalid in ("", "ACL05", "ACL-25-0005", "ACL-26-005", "DSG-45", "DSG-0045", "../ACL", "LCM-52-53-54"):
        expect_error(ValueError, validate_serial_number, invalid, "ACL")
    print("PASS: ACL and DSG validation")

    assert validate_loop_numbers(["54", "0052", "LCM-53"]) == ["LCM-0054", "LCM-0052", "LCM-0053"]
    assert module_serial_number([54, 52, 53]) == "LCM-54-52-53"
    assert validate_serial_number("lcm-0054-52-53", "LCM") == "LCM-54-52-53"
    for invalid in ([52, 52, 54], ["52", "0052", "54"], [52, 53], [52, 53, 10000], [52, 53, "abc"]):
        expect_error(ValueError, validate_loop_numbers, invalid)
    for invalid in ("LCM-52", "LCM-52-53", "LCM-52-53-52", "ACL-26-0005"):
        expect_error(ValueError, validate_serial_number, invalid, "LCM")
    print("PASS: LCM validation, duplicate rejection and loop order")

    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        image = base / "STT_TEST.JPG"
        image.touch()
        results = base / "results"
        for detector, serial in (("ACL", "ACL-26-0005"), ("ACL", "DSG-045"), ("LCM", "LCM-54-52-53")):
            metadata = create_measurement_metadata(image, detector, serial, "Test measurement")
            assert metadata["original_filename"] == image.name
            assert metadata["original_image_path"] == str(image.resolve())
            assert metadata["notes"] == "Test measurement"
            if detector == "LCM":
                assert metadata["loop_serial_numbers"] == {"loop_1": "LCM-0054", "loop_2": "LCM-0052", "loop_3": "LCM-0053"}
            output = create_measurement_directory(metadata, results)
            assert output.parent == results / detector / serial
            path = save_measurement_metadata(metadata, output)
            assert json.loads(path.read_text(encoding="utf-8")) == metadata
            second = create_measurement_metadata(image, detector, serial)
            second_output = create_measurement_directory(second, results)
            assert second_output != output and output.exists()
            expect_error(FileExistsError, create_measurement_directory, metadata, results)
            expect_error(FileExistsError, save_measurement_metadata, metadata, output)
        expect_error(ValueError, create_measurement_metadata, image, "LCM", "LCM-52-53-54", loop_serial_numbers={"loop_1": "LCM-0053", "loop_2": "LCM-0052", "loop_3": "LCM-0054"})
    print("PASS: Metadata, directory creation, repeated measurements and overwrite protection")
    print("\nAll measurement tracking tests passed.")


if __name__ == "__main__":
    main()
