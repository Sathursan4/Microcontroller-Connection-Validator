"""Tests for PinGuard's database-driven validation backend.

Run from the PinGuard project root:
    pytest -q
"""

import pytest

from project import (
    load_database,
    validate_project,
    normalize_i2c_address,
    get_i2c_address_configuration,
)


@pytest.fixture(scope="module")
def database():
    return load_database()


@pytest.fixture
def db(database):
    return database


def make_project(board, *modules):
    return {
        "name": "PinGuard test",
        "microcontroller": board,
        "modules": list(modules),
    }


def module(key, name, connections=None, address_config=None, i2c_address=None):
    item = {
        "module": key,
        "name": name,
        "connections": connections or {},
        "address_config": address_config or {},
    }
    if i2c_address is not None:
        item["i2c_address"] = i2c_address
    return item


def status(project, db):
    microcontrollers, modules = db
    return validate_project(project, microcontrollers, modules)


def test_database_contains_three_boards_and_eight_modules(db):
    microcontrollers, modules = db
    assert {"esp32_devkit_v1", "arduino_uno_r3", "raspberry_pi_pico"} <= set(microcontrollers)
    assert {
        "dht11", "hc_sr04", "i2c_oled", "mpu6050",
        "vl53l0x", "ds18b20", "led", "spi_sd_card",
    } <= set(modules)


def test_valid_esp32_digital_module(db):
    p = make_project(
        "esp32_devkit_v1",
        module("dht11", "DHT", {"VCC": "3V3", "GND": "GND", "DATA": "4"}),
    )
    assert status(p, db)["status"] == "VALID"


def test_valid_arduino_uno_i2c_default_addresses(db):
    p = make_project(
        "arduino_uno_r3",
        module("i2c_oled", "OLED", {"VCC": "3V3", "GND": "GND", "SDA": "A4", "SCL": "A5"}),
        module("mpu6050", "MPU", {"VCC": "3V3", "GND": "GND", "SDA": "A4", "SCL": "A5"}),
        module("vl53l0x", "ToF", {"VIN": "3V3", "GND": "GND", "SDA": "A4", "SCL": "A5"}),
    )
    report = status(p, db)
    assert report["status"] == "VALID"
    assert report["stage_reached"] == 3


def test_valid_pico_spi_pin_assignments(db):
    p = make_project(
        "raspberry_pi_pico",
        module("spi_sd_card", "SD", {
            "VCC": "3V3", "GND": "GND",
            "SCK": "18", "MISO": "16", "MOSI": "19", "CS": "17",
        }),
    )
    assert status(p, db)["status"] == "VALID"


def test_unknown_microcontroller_is_invalid_at_stage_one(db):
    report = status(make_project("not_a_board"), db)
    assert report["status"] == "INVALID"
    assert report["stage_reached"] == 1
    assert "Unknown microcontroller" in report["errors"][0]["message"]


def test_unknown_module_is_invalid(db):
    p = make_project("esp32_devkit_v1", module("not_a_module", "Unknown"))
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("not in the database" in e["message"] for e in report["errors"])


def test_missing_required_pin_is_invalid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("dht11", "DHT", {"VCC": "3V3", "GND": "GND"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("Mandatory connection DATA" in e["message"] for e in report["errors"])


def test_unavailable_gpio_is_invalid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("dht11", "DHT", {"VCC": "3V3", "GND": "GND", "DATA": "99"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("unavailable GPIO 99" in e["message"] for e in report["errors"])


def test_input_only_gpio_cannot_be_used_as_output(db):
    p = make_project(
        "esp32_devkit_v1",
        module("led", "LED", {"ANODE": "34", "CATHODE": "GND"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("cannot perform role 'output'" in e["message"] for e in report["errors"])


def test_pico_unsupported_i2c_pin_is_invalid(db):
    p = make_project(
        "raspberry_pi_pico",
        module("i2c_oled", "OLED", {
            "VCC": "3V3", "GND": "GND", "SDA": "22", "SCL": "5",
        }),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("cannot perform role 'i2c_sda'" in e["message"] for e in report["errors"])


def test_wrong_power_rail_voltage_is_invalid_at_stage_two(db):
    p = make_project(
        "esp32_devkit_v1",
        module("hc_sr04", "Ultrasonic", {
            "VCC": "3V3", "GND": "GND", "TRIG": "25", "ECHO": "34",
        }),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert report["stage_reached"] == 2
    assert any("accepts 5.0-5.0V" in e["message"] for e in report["errors"])


def test_two_oleds_at_same_default_strap_address_are_invalid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("i2c_oled", "OLED_1", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
        module("i2c_oled", "OLED_2", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("same I2C address 0x3c" in e["message"] for e in report["errors"])


def test_two_oleds_with_different_strap_states_are_valid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("i2c_oled", "OLED_1", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
        module("i2c_oled", "OLED_2", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"},
               {"SA0": "HIGH"}),
    )
    assert status(p, db)["status"] == "VALID"


def test_two_mpu6050s_with_default_and_alternate_addresses_are_valid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("mpu6050", "MPU_1", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
        module("mpu6050", "MPU_2", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"},
               {"AD0": "HIGH"}),
    )
    assert status(p, db)["status"] == "VALID"


def test_single_vl53l0x_without_xshut_can_use_default_address(db):
    p = make_project(
        "esp32_devkit_v1",
        module("vl53l0x", "ToF", {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
    )
    assert status(p, db)["status"] == "VALID"


def test_two_vl53l0x_without_independent_xshut_are_invalid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("vl53l0x", "ToF_Left", {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
        module("vl53l0x", "ToF_Right", {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("same I2C address 0x29" in e["message"] for e in report["errors"])


def test_two_vl53l0x_with_unique_xshut_and_addresses_need_review(db):
    p = make_project(
        "esp32_devkit_v1",
        module("vl53l0x", "ToF_Left",
               {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22", "XSHUT": "26"},
               i2c_address="0x30"),
        module("vl53l0x", "ToF_Right",
               {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22", "XSHUT": "27"},
               i2c_address="0x31"),
    )
    report = status(p, db)
    assert report["status"] == "REVIEW"
    assert any("firmware must isolate" in w["message"].lower() for w in report["warnings"])


def test_two_vl53l0x_cannot_share_same_xshut_gpio(db):
    p = make_project(
        "esp32_devkit_v1",
        module("vl53l0x", "ToF_Left",
               {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22", "XSHUT": "26"},
               i2c_address="0x30"),
        module("vl53l0x", "ToF_Right",
               {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22", "XSHUT": "26"},
               i2c_address="0x31"),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("independent control pins are required" in e["message"] for e in report["errors"])


def test_invalid_i2c_address_is_reported(db):
    p = make_project(
        "esp32_devkit_v1",
        module("vl53l0x", "ToF",
               {"VIN": "3V3", "GND": "GND", "SDA": "21", "SCL": "22", "XSHUT": "26"},
               i2c_address="0x80"),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("outside the normal 7-bit" in e["message"] for e in report["errors"])


def test_exclusive_signal_pin_sharing_is_invalid(db):
    p = make_project(
        "esp32_devkit_v1",
        module("dht11", "DHT", {"VCC": "3V3", "GND": "GND", "DATA": "13"}),
        module("led", "LED", {"ANODE": "13", "CATHODE": "GND"}),
    )
    report = status(p, db)
    assert report["status"] == "INVALID"
    assert any("exclusive signal pins are shared" in e["message"] for e in report["errors"])


def test_onewire_sharing_is_reviewed_as_unverified(db):
    p = make_project(
        "esp32_devkit_v1",
        module("ds18b20", "Temp_1", {"VDD": "3V3", "GND": "GND", "DQ": "16"}),
        module("ds18b20", "Temp_2", {"VDD": "3V3", "GND": "GND", "DQ": "16"}),
    )
    report = status(p, db)
    assert report["status"] == "REVIEW"
    assert any("unique ROM IDs" in w["message"] for w in report["warnings"])


def test_spi_bus_shared_lines_are_reviewed(db):
    # The current database contains one SPI SD-card module definition. Use two
    # instances to exercise the backend's shared SPI-line classification.
    p = make_project(
        "esp32_devkit_v1",
        module("spi_sd_card", "SD_1", {
            "VCC": "3V3", "GND": "GND", "SCK": "18",
            "MISO": "19", "MOSI": "23", "CS": "17",
        }),
        module("spi_sd_card", "SD_2", {
            "VCC": "3V3", "GND": "GND", "SCK": "18",
            "MISO": "19", "MOSI": "23", "CS": "16",
        }),
    )
    report = status(p, db)
    assert report["status"] == "REVIEW"
    assert any("SPI bus line sharing is plausible" in w["message"] for w in report["warnings"])


def test_i2c_bus_is_grouped_by_sda_and_scl_pair(db):
    p = make_project(
        "esp32_devkit_v1",
        module("i2c_oled", "OLED", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
        module("mpu6050", "MPU", {"VCC": "3V3", "GND": "GND", "SDA": "21", "SCL": "22"}),
    )
    report = status(p, db)
    assert report["status"] == "VALID"
    assert "21" in report["shared_groups"]
    assert "22" in report["shared_groups"]


def test_normalize_i2c_address_accepts_decimal_and_hex():
    assert normalize_i2c_address("0x3c") == "0x3c"
    assert normalize_i2c_address("60") == "0x3c"


@pytest.mark.parametrize("bad_address", ["not-an-address", "0x00", "0x80"])
def test_normalize_i2c_address_rejects_invalid_values(bad_address):
    with pytest.raises(ValueError):
        normalize_i2c_address(bad_address)


def test_strap_resolver_uses_default_when_optional_pin_is_unassigned(db):
    _, modules = db
    oled = module("i2c_oled", "OLED")
    address, method, control = get_i2c_address_configuration(oled, modules["i2c_oled"])
    assert (address, method, control) == ("0x3c", "strap", None)


def test_strap_resolver_uses_selected_alternate_address(db):
    _, modules = db
    mpu = module("mpu6050", "MPU", address_config={"AD0": "HIGH"})
    address, method, control = get_i2c_address_configuration(mpu, modules["mpu6050"])
    assert (address, method, control) == ("0x69", "strap", None)


def test_strap_resolver_rejects_unknown_selection(db):
    _, modules = db
    oled = module("i2c_oled", "OLED", address_config={"SA0": "MIDDLE"})
    with pytest.raises(ValueError):
        get_i2c_address_configuration(oled, modules["i2c_oled"])
