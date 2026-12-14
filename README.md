# 🔌 PinGuard – Microcontroller Connection Validator

**A Python application for validating electronic connections before building physical circuits.**

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.9%2B-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Streamlit-Framework-red?logo=streamlit" alt="Streamlit">
  <img src="https://img.shields.io/badge/JSON-Database-lightgrey" alt="JSON">
  <img src="https://img.shields.io/badge/Pytest-Testing-green?logo=pytest" alt="Pytest">
</p>


---

## 💡 Project Overview

PinGuard is an individual Python project originally developed and submitted as my **CS50P Final Project**.

The idea came from a practical problem I identified while working with microcontrollers and electronic modules. Different boards have different GPIO capabilities, while connected modules may have specific pin, voltage, and communication requirements. Incorrect connections can lead to GPIO conflicts, communication failures, and electrical compatibility issues.

**PinGuard addresses this problem through a database-driven connection validation system with an interactive graphical interface.**

## 🎯 Problem & Solution

| Problem | PinGuard's Approach |
|---|---|
| Incorrect GPIO assignments | Checks pin availability and capabilities. |
| Voltage incompatibilities | Validates power rail compatibility. |
| Conflicting shared pins | Identifies incompatible signal-pin sharing. |
| I²C address conflicts | Checks effective device addresses and addressing methods. |

## ⚙️ Implementation

The application performs validation in three stages:

1. **Individual Connection Validation** – Checks required pin assignments, GPIO capabilities, and power and ground connections.
2. **Electrical Compatibility** – Compares microcontroller power rails with module voltage requirements.
3. **Shared Pin & Bus Validation** – Checks incompatible pin sharing, I²C address conflicts, and communication-bus conditions requiring further verification.

A key design decision was to make the system **database-driven rather than hardcoding individual hardware rules**.

- `microcontrollers.json` stores GPIO capabilities, power rails, and microcontroller specifications.
- `modules.json` stores module pin requirements, voltage ranges, communication protocols, sharing rules, and addressing information.

The backend reads these definitions and applies general validation rules. This makes it possible to support additional microcontrollers and modules by extending the databases while keeping the core validation algorithm separate.

## 🖥️ Graphical User Interface

The Streamlit interface allows users to select a microcontroller, add multiple modules, assign connections, run validation, and save project configurations.

### 1. Main application interface

![PinGuard Main Interface](assets/PinGuard-Main.png)

### 2. Validation result – Valid

![PinGuard Valid Result](assets/PinGuard-ValidResult.png)

### 3. Validation result – Invalid

![PinGuard Invalid Result](assets/PinGuard-InvalidResult.png)


## 🔩 Supported Hardware

**Microcontrollers**

`ESP32 DevKit V1` · `Arduino Uno R3` · `Raspberry Pi Pico`

**Electronic Modules**

`DHT11` · `HC-SR04` · `SSD1306 OLED` · `MPU6050` · `VL53L0X` · `DS18B20` · `LED` · `SPI SD Card Module`

## 🛠️ Technologies & Skills

| Technology | Application |
|---|---|
| Python | Backend logic and modular programming |
| Streamlit | Interactive GUI development |
| JSON | Structured hardware databases |
| Pytest | Automated testing |
| Software Design | Database-driven architecture and backend–GUI separation |

## 📁 Project Structure

```text
PinGuard/
├── project.py
├── gui.py
├── test_project.py
├── requirements.txt
├── database/
│   ├── microcontrollers.json
│   └── modules.json
└── saved_projects/
```

- `project.py` – Backend validation functions and project management.
- `gui.py` – Streamlit graphical interface.
- `test_project.py` – Automated backend tests.
- `database/` – Microcontroller and module definitions.
- `saved_projects/` – Saved project configurations.

## 🎬 Project Demonstration

[▶️ Watch the PinGuard demonstration on YouTube](https://youtu.be/PwTA81bC20o)

## 🚀 Running the Application

**Requirements:** Python 3.9 or later.

```bash
git clone https://github.com/Sathursan4/PinGuard.git
cd PinGuard
pip install -r requirements.txt
python -m streamlit run gui.py
```

To run the automated tests:

```bash
pytest -v
```

## ⚠️ Limitations

PinGuard is a rule-based validation tool. It cannot verify physical wiring, calculate total circuit current consumption, or guarantee firmware behaviour.

Users should always consult component datasheets and verify voltage levels, power requirements, level shifters, pull-up resistors, and common ground connections before powering a circuit. A `VALID` result only confirms that the entered configuration passed the implemented validation rules.

## 🎓 Academic Background

Developed and submitted as my **CS50's Introduction to Programming with Python (CS50P) Final Project**, offered by Harvard University.

🏅 **[View CS50P Certificate](https://cs50.harvard.edu/certificates/48134f83-676c-440e-bc70-131fa8206d12)**

---

<p align="center">
  <strong>PinGuard — Turning a practical hardware challenge into a software solution.</strong>
</p>