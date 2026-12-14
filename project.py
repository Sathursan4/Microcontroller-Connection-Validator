"""PinGuard backend: database-driven microcontroller connection validation."""

import json
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"


def load_database():
    """Load supported microcontrollers and modules from JSON files."""
    with open(DATABASE_DIR / "microcontrollers.json", encoding="utf-8") as file:
        microcontrollers = json.load(file)
    with open(DATABASE_DIR / "modules.json", encoding="utf-8") as file:
        modules = json.load(file)
    return microcontrollers, modules


def validate_individual_modules(project, microcontrollers, modules):
    """Stage 1: validate module existence, required pins and MCU pin capabilities."""
    errors = []
    board = microcontrollers.get(project.get("microcontroller"))
    if board is None:
        return [{"severity": "ERROR", "stage": 1, "message": "Unknown microcontroller."}]

    for instance in project.get("modules", []):
        module_key = instance.get("module")
        module = modules.get(module_key)
        name = instance.get("name", module_key or "Unnamed module")

        if module is None:
            errors.append({"severity": "ERROR", "stage": 1,
                           "module": name, "message": f"Module '{module_key}' is not in the database."})
            continue

        assignments = instance.get("connections", {})
        address_config = instance.get("address_config", {})
        for pin_name, pin_spec in module["pins"].items():
            assignment = (address_config.get(pin_name) if pin_spec.get("kind") == "configuration"
                          else assignments.get(pin_name))
            if pin_spec.get("required") and not assignment:
                errors.append({"severity": "ERROR", "stage": 1, "module": name,
                               "message": f"Mandatory connection {pin_name} is not assigned."})
                continue
            if not assignment:
                continue

            if pin_spec["kind"] == "configuration":
                allowed = pin_spec.get("options", [])
                if assignment not in allowed:
                    errors.append({"severity": "ERROR", "stage": 1, "module": name,
                                   "message": f"{pin_name} must be one of {allowed}; received '{assignment}'."})
            elif pin_spec["kind"] == "power":
                if assignment not in board.get("power_rails", {}):
                    errors.append({"severity": "ERROR", "stage": 1, "module": name,
                                   "message": f"{pin_name} must use a supported power rail, not '{assignment}'."})
            elif pin_spec["kind"] == "ground":
                if assignment != "GND":
                    errors.append({"severity": "ERROR", "stage": 1, "module": name,
                                   "message": f"{pin_name} must be connected to GND."})
            else:
                gpio = board.get("gpio", {}).get(str(assignment))
                if gpio is None:
                    errors.append({"severity": "ERROR", "stage": 1, "module": name,
                                   "message": f"{pin_name} uses unavailable GPIO {assignment}."})
                    continue
                role = pin_spec.get("role")
                required_capability = {
                    "input": "input",
                    "output": "output",
                    "digital_bidir": "digital",
                    "analog_input": "adc",
                    "i2c_sda": "i2c_sda",
                    "i2c_scl": "i2c_scl",
                    "onewire_data": "digital",
                    "interrupt": "input",
                    "control_output": "output",
                    "address_select": "input",
                    "spi_sck": "spi_sck",
                    "spi_mosi": "spi_mosi",
                    "spi_miso": "spi_miso"
                }.get(role)
                if required_capability and required_capability not in gpio:
                    errors.append({"severity": "ERROR", "stage": 1, "module": name,
                                   "message": f"GPIO {assignment} cannot perform role '{role}' for {pin_name}."})

    return errors


def validate_electrical_compatibility(project, microcontrollers, modules):
    """Stage 2: check module supply voltage against the selected board power rail."""
    errors = []
    warnings = []
    board = microcontrollers.get(project.get("microcontroller"))
    if board is None:
        return errors, warnings

    rails = board.get("power_rails", {})
    for instance in project.get("modules", []):
        module = modules.get(instance.get("module"))
        if module is None:
            continue
        name = instance.get("name", instance.get("module", "Unnamed module"))
        connections = instance.get("connections", {})

        for pin_name, pin_spec in module["pins"].items():
            if pin_spec.get("kind") != "power" or not connections.get(pin_name):
                continue
            rail_name = connections[pin_name]
            if rail_name not in rails:
                continue
            voltage = rails[rail_name]
            low, high = pin_spec.get("voltage", module.get("supply_voltage", [voltage, voltage]))
            if not low <= voltage <= high:
                errors.append({"severity": "ERROR", "stage": 2, "module": name,
                               "message": f"{pin_name} is connected to {rail_name} ({voltage}V), "
                                          f"but the module accepts {low}-{high}V."})


        skip_logic_warning = instance.get("module") in {
            "ds18b20",
            "vl53l0x",
            "mpu6050"
        }
        logic_range = module.get("logic_voltage")
        if (
            not skip_logic_warning
            and logic_range
            and board.get("logic_voltage") is not None

        ):
            mcu_logic = board["logic_voltage"]
            low, high = logic_range
            if not low <= mcu_logic <= high:
                warnings.append({"severity": "WARNING", "stage": 2, "module": name,
                                 "message":(f"MCU logic is {mcu_logic}V; module signal specification "
                                            f"is listed as {low}-{high}V. Verify signal compatibility/level shifting.")})


    return errors, warnings


def group_shared_signal_pins(project, modules):
    """Build groups of module signal connections that use the same MCU GPIO."""
    by_gpio = defaultdict(list)
    for instance in project.get("modules", []):
        module = modules.get(instance.get("module"))
        if module is None:
            continue
        for pin_name, pin_spec in module["pins"].items():
            if pin_spec.get("kind") != "signal":
                continue
            gpio = instance.get("connections", {}).get(pin_name)
            if gpio:
                by_gpio[str(gpio)].append({
                    "module_name": instance.get("name", instance.get("module")),
                    "module_key": instance.get("module"),
                    "module_pin": pin_name,
                    "protocol": module.get("protocol"),
                    "role": pin_spec.get("role"),
                    "sharing": module.get("sharing", {}).get(pin_name, "exclusive"),
                    "address": instance.get("i2c_address", module.get("i2c_address_default"))
                })

    return {gpio: entries for gpio, entries in by_gpio.items() if len(entries) > 1}


def normalize_i2c_address(value):
    """Normalize a 7-bit I2C address to lowercase hexadecimal."""
    try:
        number = int(str(value).strip(), 0)
    except (TypeError, ValueError):
        raise ValueError(f"'{value}' is not a valid I2C address.")
    if not 0x08 <= number <= 0x77:
        raise ValueError(f"0x{number:02X} is outside the normal 7-bit I2C address range (0x08-0x77).")
    return f"0x{number:02X}".lower()


def get_i2c_address_configuration(instance, module):
    """Resolve an I2C device address from database metadata and instance settings."""
    addressing = module.get("addressing", {})
    method = addressing.get("method", "fixed")
    default = addressing.get("default_address", module.get("i2c_address_default"))
    if default is None:
        raise ValueError("The module database does not define a default I2C address.")

    if method == "fixed":
        return normalize_i2c_address(default), method, None

    if method == "strap":
        selection = addressing.get("selection", {})
        pin_name = selection.get("pin")
        options = selection.get("options", {})
        selected =(
            instance.get("address_config", {}).get(pin_name)
            if pin_name else None
        )
        # Optional strap pin: use the default address when unassigned.
        if not selected:
            return normalize_i2c_address(default), method, None

        # Validate the selected electrical state.
        if selected not in options:
            raise ValueError(
                f"Address-selection state for {pin_name or 'the strap pin'} is invalid."
            )

        return normalize_i2c_address(options[selected]), method, None

    if method == "runtime":
        requested = instance.get("i2c_address", default)
        address = normalize_i2c_address(requested)
        control_pin = addressing.get("control_pin")
        control_gpio = instance.get("connections", {}).get(control_pin) if control_pin else None
        return address, method, (control_pin, str(control_gpio) if control_gpio is not None else None)

    raise ValueError(f"Unsupported I2C addressing method '{method}'.")


def validate_i2c_buses(project, modules):
    """Validate I2C addresses using each module's database-defined addressing method."""
    errors = []
    warnings = []
    buses = defaultdict(list)

    # A bus is identified by the complete SDA/SCL pair, not either wire alone.
    for instance in project.get("modules", []):
        module = modules.get(instance.get("module"))
        if not module or module.get("protocol") != "i2c":
            continue

        connections = instance.get("connections", {})
        sda_pin = next((name for name, spec in module.get("pins", {}).items()
                        if spec.get("role") == "i2c_sda"), None)
        scl_pin = next((name for name, spec in module.get("pins", {}).items()
                        if spec.get("role") == "i2c_scl"), None)
        if not sda_pin or not scl_pin:
            errors.append({"severity": "ERROR", "stage": 3,
                           "module": instance.get("name", instance.get("module")),
                           "message": "I2C module metadata must define both SDA and SCL pins."})
            continue

        sda_gpio = connections.get(sda_pin)
        scl_gpio = connections.get(scl_pin)
        if sda_gpio is None or scl_gpio is None:
            # Stage 1 already reports missing mandatory bus connections.
            continue
        buses[(str(sda_gpio), str(scl_gpio))].append((instance, module))

    for (sda_gpio, scl_gpio), devices in buses.items():
        resolved = []
        runtime_reassignment_needed = False
        runtime_reassignment_ready = True

        for instance, module in devices:
            name = instance.get("name", instance.get("module", "Unnamed I2C device"))
            try:
                address, method, control = get_i2c_address_configuration(instance, module)
            except ValueError as exc:
                errors.append({"severity": "ERROR", "stage": 3, "module": name,
                               "message": f"I2C address configuration: {exc}"})
                continue

            default_raw = module.get("addressing", {}).get(
                "default_address", module.get("i2c_address_default")
            )
            default_address = normalize_i2c_address(default_raw)
            control_gpio = None
            control_pin = None
            if method == "runtime":
                control_pin, control_gpio = control
                if address != default_address:
                    runtime_reassignment_needed = True
                if address != default_address and not control_gpio:
                    runtime_reassignment_ready = False
                    errors.append({"severity": "ERROR", "stage": 3, "module": name,
                                   "message": f"Requested address {address} differs from default {default_address}, "
                                              f"but required control pin {control_pin} is not assigned."})

            resolved.append({
                "name": name,
                "address": address,
                "default_address": default_address,
                "method": method,
                "control_pin": control_pin,
                "control_gpio": control_gpio,
                "requires_unique_control": module.get("addressing", {}).get("requires_unique_control", False),
            })

        # Runtime-control lines must remain independent when the database requires it.
        unique_control_devices = [item for item in resolved
                                  if item["method"] == "runtime" and item["requires_unique_control"]
                                  and item["control_gpio"]]
        control_values = [item["control_gpio"] for item in unique_control_devices]
        if len(control_values) != len(set(control_values)):
            duplicates = sorted({value for value in control_values if control_values.count(value) > 1})
            affected = ", ".join(item["name"] for item in unique_control_devices
                                  if item["control_gpio"] in duplicates)
            errors.append({"severity": "ERROR", "stage": 3,
                           "message": f"I2C bus SDA GPIO {sda_gpio}, SCL GPIO {scl_gpio}: "
                                      f"runtime-address devices {affected} share control GPIO(s) "
                                      f"{', '.join(duplicates)}; independent control pins are required."})

        # Duplicate final/effective addresses are always a conflict on one bus.
        by_address = defaultdict(list)
        for item in resolved:
            by_address[item["address"]].append(item)
        for address, same_address in by_address.items():
            if len(same_address) > 1:
                names = ", ".join(item["name"] for item in same_address)
                errors.append({"severity": "ERROR", "stage": 3,
                               "message": f"I2C bus SDA GPIO {sda_gpio}, SCL GPIO {scl_gpio}: "
                                          f"{names} resolve to the same I2C address {address}."})

        # When multiple devices power up at the same factory address, runtime-address
        # devices must be independently held inactive while firmware assigns new ones.
        by_default = defaultdict(list)
        for item in resolved:
            by_default[item["default_address"]].append(item)

        for default_address, same_default in by_default.items():
            if len(same_default) < 2:
                continue
            runtime_devices = [item for item in same_default if item["method"] == "runtime"]
            if not runtime_devices:
                # Fixed/strap devices are checked using their resolved addresses above.
                # Different strap states can legitimately resolve to different addresses.
                continue

            missing_controls = [item["name"] for item in runtime_devices if not item["control_gpio"]]
            if missing_controls:
                detail = []
                detail.append("missing control pin for " + ", ".join(missing_controls))
                names = ", ".join(item["name"] for item in same_default)
                errors.append({"severity": "ERROR", "stage": 3,
                               "message": f"I2C bus SDA GPIO {sda_gpio}, SCL GPIO {scl_gpio}: "
                                          f"{names} share startup address {default_address}; "
                                          f"{'; '.join(detail)}. Separate control is required for safe startup."})
            else:
                control_values = [item["control_gpio"] for item in runtime_devices]
                resolved_values = [item["address"] for item in same_default]
                if (len(control_values) == len(set(control_values))
                        and len(resolved_values) == len(set(resolved_values))):
                    names = ", ".join(item["name"] for item in same_default)
                    warnings.append({"severity": "WARNING", "stage": 3,
                                     "message": f"I2C bus SDA GPIO {sda_gpio}, SCL GPIO {scl_gpio}: "
                                                f"{names} share startup address {default_address}. "
                                                "Unique control pins are assigned; firmware must isolate the runtime "
                                                "devices, assign their requested unique addresses, and verify startup order."})

        # A single runtime device whose requested address differs from its factory address
        # also needs firmware initialization, even when there is no address collision.
        if runtime_reassignment_needed and runtime_reassignment_ready and not any(
            warning.get("stage") == 3 and "firmware must isolate" in warning.get("message", "").lower()
            for warning in warnings
        ):
            warnings.append({"severity": "WARNING", "stage": 3,
                             "message": f"I2C bus SDA GPIO {sda_gpio}, SCL GPIO {scl_gpio}: "
                                        "At least one device requests a runtime address different from its factory "
                                        "address. Firmware must perform and verify the reassignment."})

    return errors, warnings


def validate_shared_pin_groups(project, modules):
    """Stage 3: classify shared pins using declared protocol and role rules."""
    errors = []
    warnings = []
    groups = group_shared_signal_pins(project, modules)

    for gpio, entries in groups.items():
        protocols = {entry["protocol"] for entry in entries}
        roles = {entry["role"] for entry in entries}
        policies = {entry["sharing"] for entry in entries}
        labels = ", ".join(f'{e["module_name"]}.{e["module_pin"]}' for e in entries)

        if (
            len(protocols) == 1
            and protocols == {"i2c"}
            and len(roles) == 1
            and roles <= {"i2c_sda", "i2c_scl"}
            and policies == {"i2c"}
        ):
            continue


        if len(protocols) == 1 and protocols == {"onewire"} and roles == {"onewire_data"} and policies == {"onewire"}:
            warnings.append({"severity": "UNVERIFIED", "stage": 3,
                             "message": f"GPIO {gpio}: 1-Wire sharing is structurally compatible ({labels}), "
                                        "but unique ROM IDs and pull-up resistor cannot be verified from pin assignments."})
            continue

        if len(protocols) == 1 and protocols == {"spi"} and len(roles) == 1 and next(iter(roles)) in {"spi_sck", "spi_mosi", "spi_miso"}:
            warnings.append({"severity": "UNVERIFIED", "stage": 3,
                             "message": f"GPIO {gpio}: SPI bus line sharing is plausible ({labels}); "
                                        "independent CS pins and MISO tri-state behaviour must be verified."})
            continue

        if all(policy == "exclusive" for policy in policies):
            errors.append({"severity": "ERROR", "stage": 3,
                           "message": f"GPIO {gpio}: exclusive signal pins are shared: {labels}."})
        elif len(roles) > 1 or len(protocols) > 1:
            errors.append({"severity": "ERROR", "stage": 3,
                           "message": f"GPIO {gpio}: incompatible protocol/role sharing: {labels}."})
        else:
            warnings.append({"severity": "UNVERIFIED", "stage": 3,
                             "message": f"GPIO {gpio}: sharing pattern needs a rule not implemented in this version: {labels}."})



    return errors, warnings, groups


def validate_project(project, microcontrollers=None, modules=None):
    """Run the complete three-stage validation and return a structured report."""
    if microcontrollers is None or modules is None:
        loaded_mcus, loaded_modules = load_database()
        microcontrollers = microcontrollers or loaded_mcus
        modules = modules or loaded_modules

    stage1_errors = validate_individual_modules(project, microcontrollers, modules)
    if stage1_errors:
        return {"status": "INVALID", "stage_reached": 1, "errors": stage1_errors,
                "warnings": [], "shared_groups": {}}

    stage2_errors, stage2_warnings = validate_electrical_compatibility(project, microcontrollers, modules)
    if stage2_errors:
        return {"status": "INVALID", "stage_reached": 2, "errors": stage2_errors,
                "warnings": stage2_warnings, "shared_groups": {}}

    stage3_errors, stage3_warnings, groups = validate_shared_pin_groups(
        project, modules
    )
    i2c_errors, i2c_warnings = validate_i2c_buses(project, modules)

    all_errors = stage3_errors + i2c_errors
    all_warnings = stage2_warnings + stage3_warnings + i2c_warnings
    status = (
        "INVALID" if all_errors
        else "REVIEW" if all_warnings
        else "VALID"

    )
    return {
        "status": status,
        "stage_reached": 3,
        "errors": all_errors,
        "warnings": all_warnings,
        "shared_groups": groups
    }


def save_project(project, filename):
    """Save a project configuration as JSON in saved_projects/."""
    folder = BASE_DIR / "saved_projects"
    folder.mkdir(exist_ok=True)
    safe_name = "".join(char for char in filename if char.isalnum() or char in "-_ ")
    if not safe_name:
        raise ValueError("Please provide a valid project filename.")
    path = folder / f"{safe_name.strip().replace(' ', '_')}.json"
    with open(path, "w", encoding="utf-8") as file:
        json.dump(project, file, indent=4)
    return path


def main():
    """Backend command-line demonstration."""
    microcontrollers, modules = load_database()
    print("PinGuard backend is ready.")
    print(f"Loaded {len(microcontrollers)} microcontrollers and {len(modules)} modules.")
    print("Run the GUI with: python gui.py")


if __name__ == "__main__":
    main()
