"""
invget.py

Creates Asana tasks with machine info as a sort of off-label inventory
- Scrapes info from PCs: ip, mac, service tag, specs
- User input required for name (generally) and location, which is enum for me
- Checks for duplicates and creates/updates Asana project, with csv as backup

Author: JH-Ward
"""

import os
import json
import socket
import csv
import asana
from asana.rest import ApiException
from utils import cmd, to_dict, csv_existing_task

# ---------- config ----------
with open("config.json", "r", encoding="utf-8") as f:
    config = json.load(f)

PROJECT_GID = config["project_gid"]
custom_fields = config["custom_fields"]
locations = config["locations"]

# ---------- asana init ----------
configuration = asana.Configuration()
configuration.access_token = os.getenv("ASANA_API_KEY")
api_client = asana.ApiClient(configuration)

tasks_api_instance = asana.TasksApi(api_client)
opts = {
    "limit": 100,
    "opt_fields": (
        "gid,"
        "name,"
        "custom_fields.name,"
        "custom_fields.text_value,"
        "custom_fields.display_value,"
        "custom_fields.type,"
    ),
}

# ---------- helpers ----------
def find_existing_task(address):
    """
    checks for duplicates in the Asana project

    Parameters
    ----------
    address : str
        MAC address, this is what is compared for duplicate detection.

    Returns
    -------
    item['gid']: str
        gid for the duplicate task found. If none, returns none

    """

    try:
        tasks = tasks_api_instance.get_tasks_for_project(PROJECT_GID, opts)
        for item in tasks:
            for field in item['custom_fields']:
                if field.get("text_value") == address or field.get("display_value") == address:
                    return item['gid']
    except ApiException as e:
        print(f"Error checking for existing tasks: {e}")
    return None

# ---------- gather machine info ----------
hostname = socket.gethostname()
local_ip = socket.gethostbyname(hostname)

cpuName = to_dict(cmd("Get-WmiObject -Class Win32_Processor"))["Name"]
modelMem = to_dict(cmd("Get-WmiObject -Class Win32_ComputerSystem"))
model = modelMem["Model"]
MEM_SIZE = str(8 * round((int(modelMem["TotalPhysicalMemory"]) / 1024**3) / 8)) + "GB"
sTag = to_dict(cmd("Get-WmiObject -Class Win32_BIOS"))["SerialNumber"]
mac = (
    cmd("Get-NetAdapter | Where-Object Status -eq Up | Select-Object -ExpandProperty MacAddress")
    .replace("-", " "))

# ---------- choose primary user ----------
CHECK = 0
PRIMARY = None
invalid = ["All Users", "Default", "Default User", "desktop.ini"]
for user_dir in os.listdir("C:/Users"):
    if all(e not in user_dir for e in invalid):
        try:
            SIZE = os.path.getsize(f"C:/Users/{user_dir}")
        except OSError:
            SIZE = 0
        if SIZE > CHECK:
            CHECK = SIZE
            PRIMARY = user_dir

with open("MSDusers.txt", "r", encoding="utf-8") as file:
    for line in file:
        if PRIMARY and PRIMARY in line:
            task_user = line.split(",")[1].replace('"', "")
            break
    else:
        task_user = PRIMARY or "Unknown"

task_name_input = input(
    f"primary user detected as {task_user}\n"
    f"if this is incorrect please type the name of the primary user, otherwise press enter\n"
)
task_name = task_name_input or task_user

# ---------- choose location ----------
location_keys = list(locations.keys())
for i, loc_key in enumerate(location_keys):
    print(f"{i}\t{loc_key}")

while True:
    try:
        choice = int(input("Enter location: "))
        location = locations[location_keys[choice]]
        break
    except (ValueError, IndexError):
        print("Invalid input. Please input the number corresponding to the computer's location.")

# ---------- build payload ----------
invData = {
    "data": {
        "name": task_name,
        "completed": False,
        "custom_fields": {
            custom_fields["location"]: location,
            custom_fields["model"]: model,
            custom_fields["mac"]: mac,
            custom_fields["local_ip"]: local_ip,
            custom_fields["serial_number"]: sTag,
            custom_fields["hardware_summary"]: f"CPU: {cpuName}, RAM: {MEM_SIZE}",
        },
    }
}

# ---------- upsert ----------
existing_task_gid = find_existing_task(mac)

try:
    if existing_task_gid:
        print("Updating existing task")
        task = tasks_api_instance.update_task(task_gid=str(existing_task_gid),
                                              body=invData, opts={})
    else:
        print("Creating new inventory task")
        # projects must be a list of GIDs
        invData["data"]["projects"] = [PROJECT_GID]
        task = tasks_api_instance.create_task(invData, opts={})
    print("Success.")
except ApiException as e:
    print(f"Error interacting with Asana: {e}")

# ---------- csv log ----------
if not csv_existing_task(mac):
    with open("inventory.csv", "a", newline="", encoding="utf-8") as csvf:
        csvw = csv.writer(csvf)
        csvw.writerow([task_name, mac, local_ip, sTag, cpuName, MEM_SIZE])
