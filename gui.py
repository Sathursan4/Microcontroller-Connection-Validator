"""PinGuard browser GUI built with Streamlit.

Run with: streamlit run gui.py
The validation algorithm remains in project.py.
"""
import json
from pathlib import Path
import streamlit as st
from project import load_database, validate_project, save_project

st.set_page_config(page_title="PinGuard", page_icon="🔌", layout="wide")
microcontrollers, modules_db = load_database()

if "project" not in st.session_state:
    st.session_state.project = None
if "report" not in st.session_state:
    st.session_state.report = None

def start_project():
    st.session_state.project = {
        "name": st.session_state.project_name.strip(),
        "microcontroller": st.session_state.board_choice,
        "modules": []
    }
    st.session_state.report = None


def get_saved_projects():
    """Return saved project JSON files, newest first."""
    folder = Path(__file__).resolve().parent / "saved_projects"
    folder.mkdir(exist_ok=True)
    return sorted(folder.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)


def open_saved_project():
    """Load the selected saved project into the current GUI session."""
    selected_path = Path(st.session_state.saved_project_choice)

    try:
        with open(selected_path, encoding="utf-8") as file:
            saved_project = json.load(file)

        if not isinstance(saved_project, dict):
            raise ValueError("The project file must contain a JSON object.")
        if not isinstance(saved_project.get("modules"), list):
            raise ValueError("The project file does not contain a valid modules list.")
        if saved_project.get("microcontroller") not in microcontrollers:
            raise ValueError("The project uses an unknown microcontroller.")

        for item in saved_project["modules"]:
            if not isinstance(item, dict) or item.get("module") not in modules_db:
                raise ValueError("The project contains a module that is not in the current database.")

        st.session_state.project = saved_project
        st.session_state.report = None
        st.success(f"Opened project: {selected_path.name}")
        st.rerun()
    except (OSError, json.JSONDecodeError, ValueError) as error:
        st.error(f"Could not open project: {error}")


def show_open_project_section():
    """Display saved projects and let the user open one."""
    st.subheader("Open an existing project")
    saved_files = get_saved_projects()

    if not saved_files:
        st.info("No saved projects found. Save a project first.")
        return

    file_options = [str(path) for path in saved_files]
    st.selectbox(
        "Select a saved project",
        file_options,
        format_func=lambda path: Path(path).name,
        key="saved_project_choice"
    )
    st.button("Open selected project", on_click=open_saved_project)

def add_module():
    project = st.session_state.project
    module_key = st.session_state.new_module
    instance_name = st.session_state.instance_name.strip()
    if not instance_name:
        st.session_state.add_message = ("error", "Enter a unique instance name.")
        return
    if any(item["name"].casefold() == instance_name.casefold() for item in project["modules"]):
        st.session_state.add_message = ("error", "That instance name is already used.")
        return
    item = {"module": module_key, "name": instance_name, "connections": {}, "address_config": {}}
    addressing = modules_db[module_key].get("addressing", {})
    if addressing.get("method") == "runtime":
        item["i2c_address"] = addressing.get("default_address", "")
    project["modules"].append(item)
    st.session_state.instance_name = ""
    st.session_state.report = None
    st.session_state.add_message = ("success", f"{instance_name} added.")

def save_module_connections(index, module_key, values, address, address_config):
    instance = st.session_state.project["modules"][index]
    spec = modules_db[module_key]
    connections = {}
    for pin_name, pin_spec in spec["pins"].items():
        selected = values.get(pin_name, "")
        if pin_spec["kind"] == "ground":
            connections[pin_name] = "GND"
        elif selected:
            connections[pin_name] = str(selected)
    instance["connections"] = connections
    instance["address_config"] = address_config
    if spec.get("addressing", {}).get("method") == "runtime" and address:
        instance["i2c_address"] = address.strip()
    else:
        instance.pop("i2c_address", None)
    st.session_state.report = None

st.title("🔌 PinGuard")
st.caption("Microcontroller Connection Validator")
st.write("Build a microcontroller project, assign module connections, and check pin capabilities, electrical compatibility, and shared signal pins.")

if st.session_state.project is None:
    st.subheader("1. Create a project")
    st.text_input("Project name", key="project_name", placeholder="e.g. Smart Sensor System")
    board_keys = list(microcontrollers)
    st.selectbox("Select microcontroller", board_keys,
                 format_func=lambda key: microcontrollers[key]["name"], key="board_choice")
    if st.button("Create project", type="primary"):
        if not st.session_state.project_name.strip():
            st.error("Please enter a project name.")
        else:
            start_project()
            st.rerun()

    st.divider()
    show_open_project_section()
else:
    show_open_project_section()
    st.divider()
    project = st.session_state.project
    board = microcontrollers[project["microcontroller"]]
    st.subheader(f"Project: {project['name']}")
    st.write(f"**Microcontroller:** {board['name']}")
    st.caption(board.get("notes", ""))

    left, right = st.columns(2)
    with left:
        st.subheader("2. Add modules")
        st.selectbox("Module type", list(modules_db),
                     format_func=lambda key: modules_db[key]["name"], key="new_module")
        # The callback runs before Streamlit recreates the widgets,
        # so add_module() can safely clear the instance_name widget state.
        st.text_input("Unique instance name", key="instance_name", placeholder="e.g. ToF_Left")
        st.button("Add module", on_click=add_module)
        if "add_message" in st.session_state:
            level, message = st.session_state.pop("add_message")
            getattr(st, level)(message)
    with right:
        st.subheader("Project modules")
        if not project["modules"]:
            st.info("No modules added yet.")
        for i, item in enumerate(project["modules"]):
            c1, c2 = st.columns([4, 1])
            c1.write(f"**{item['name']}** — {modules_db[item['module']]['name']}")
            if c2.button("Remove", key=f"remove_{i}"):
                project["modules"].pop(i)
                st.session_state.report = None
                st.rerun()

    st.divider()
    st.subheader("3. Assign module connections")
    if project["modules"]:
        labels = [f"{x['name']} ({modules_db[x['module']]['name']})" for x in project["modules"]]
        index = st.selectbox("Choose module instance", range(len(project["modules"])),
                             format_func=lambda i: labels[i], key="selected_module_index")
        instance = project["modules"][index]
        module_key = instance["module"]
        spec = modules_db[module_key]
        current = instance.get("connections", {})
        gpio_options = list(board.get("gpio", {}))
        power_options = list(board.get("power_rails", {}))
        st.write(f"**{instance['name']} — {spec['name']}**")
        if spec.get("notes"):
            st.caption(spec["notes"])
        with st.form(key=f"connections_{index}"):
            values = {}
            address_config = {}
            addressing = spec.get("addressing", {})
            selection = addressing.get("selection", {})
            strap_pin = selection.get("pin") if addressing.get("method") == "strap" else None
            cols = st.columns(2)
            for pin_index, (pin_name, pin_spec) in enumerate(spec["pins"].items()):
                with cols[pin_index % 2]:
                    required = "Required" if pin_spec.get("required") else "Optional"
                    st.markdown(f"**{pin_name}** · {required}")
                    kind = pin_spec["kind"]
                    if pin_name == strap_pin:
                        strap_options = list(selection.get("options", {}))
                        old_state = instance.get("address_config", {}).get(pin_name, "")
                        options = [""] + strap_options
                        default = options.index(old_state) if old_state in options else 0
                        address_config[pin_name] = st.selectbox(
                            f"{pin_name} electrical state", options, index=default,
                            format_func=lambda x: "Select state" if not x else x,
                            key=f"address_state_{index}_{pin_name}")
                        st.caption("Connect this hardware strap pin to the corresponding LOW (GND) or HIGH (logic supply) level.")
                    elif kind == "configuration":
                        options = [""] + pin_spec.get("options", [])
                        old_state = instance.get("address_config", {}).get(pin_name, "")
                        default = options.index(old_state) if old_state in options else 0
                        address_config[pin_name] = st.selectbox(
                            f"{pin_name} configuration", options, index=default,
                            key=f"config_{index}_{pin_name}")
                    elif kind == "ground":
                        st.text_input(f"{pin_name} connection", value="GND (common ground)",
                                      disabled=True, key=f"gnd_{index}_{pin_name}")
                        values[pin_name] = "GND"
                    elif kind == "power":
                        options = [""] + power_options
                        old = current.get(pin_name, "")
                        default = options.index(old) if old in options else 0
                        values[pin_name] = st.selectbox(
                            f"{pin_name} power rail", options, index=default,
                            format_func=lambda x: "Not assigned" if not x else x,
                            key=f"power_{index}_{pin_name}")
                    else:
                        # Deliberately show ALL GPIOs; project.py validates capabilities.
                        options = [""] + gpio_options
                        old = str(current.get(pin_name, ""))
                        default = options.index(old) if old in options else 0
                        values[pin_name] = st.selectbox(
                            f"{pin_name} GPIO", options, index=default,
                            format_func=lambda x: "Not assigned" if not x else f"GPIO {x}",
                            key=f"gpio_{index}_{pin_name}")
            address = ""
            method = addressing.get("method", "fixed")
            if method == "runtime":
                address = st.text_input(
                    "Requested I2C address",
                    value=instance.get("i2c_address", addressing.get("default_address", "")),
                    help="This address is assigned by firmware during device initialization. Example: 0x30")
            elif method == "fixed":
                st.text_input("Fixed I2C address", value=addressing.get("default_address", ""), disabled=True)
            if st.form_submit_button("Save connections", type="primary"):
                save_module_connections(index, module_key, values, address, address_config)
                st.success("Connections saved.")
                st.rerun()
    else:
        st.info("Add at least one module to configure its connections.")

    st.divider()
    st.subheader("4. Validate project")
    if st.button("Run connection validation", type="primary", disabled=not project["modules"]):
        st.session_state.report = validate_project(project, microcontrollers, modules_db)
    report = st.session_state.report
    if report:
        status = report["status"]
        if status == "VALID":
            st.success(f"Status: {status}")
        elif status == "REVIEW":
            st.warning(f"Status: {status} — review the warnings below.")
        else:
            st.error(f"Status: {status}")
        st.write(f"**Validation stage reached:** {report['stage_reached']} of 3")
        if report["errors"]:
            st.markdown("#### Errors")
            for item in report["errors"]:
                st.error(f"{item.get('module', 'Project')}: {item['message']}")
        if report["warnings"]:
            st.markdown("#### Warnings / items to verify")
            for item in report["warnings"]:
                st.warning(f"{item.get('module', 'Project')}: {item['message']}")
        if report["shared_groups"]:
            st.markdown("#### Shared GPIO groups")
            for gpio, entries in report["shared_groups"].items():
                names = ", ".join(f"{e['module_name']}.{e['module_pin']}" for e in entries)
                st.write(f"- **GPIO {gpio}:** {names}")
        st.info("PinGuard is a rule-based checker using the included starter database. It cannot guarantee physical circuit safety. Verify your exact board and module datasheets.")

    st.divider()
    st.subheader("5. Save project")
    filename = st.text_input("Project filename", value=project["name"])
    project_json = json.dumps(project, indent=4)
    col_save, col_download = st.columns(2)
    with col_save:
        if st.button("Save on Codespace"):
            try:
                path = save_project(project, filename)
                st.success(f"Saved project: {path.name}")
            except ValueError as error:
                st.error(str(error))
    with col_download:
        st.download_button("Download project JSON", data=project_json,
            file_name=f"{filename.strip().replace(' ', '_') or 'PinGuard_project'}.json",
            mime="application/json")
    if st.button("Start a new project"):
        st.session_state.project = None
        st.session_state.report = None
        st.rerun()
