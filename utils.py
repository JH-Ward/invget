import subprocess
import csv

#simplify use of powershell
def cmd(command):
    result = subprocess.run(["powershell", "-Command", command],
                            capture_output=True, text=True, check=False)
    return result.stdout.strip()

#convert powershell column output to dictionary
def to_dict(command):
    compiled = {}
    for line in command.splitlines():
        lines = line.split(":",1)
        try:
            line_l = lines[0].replace(".","").strip()
            line_r = lines[1].strip()
            compiled[line_l] = line_r
        except IndexError as e:
            print(f"failed to extract line contents: {e}")
    return compiled

#check whether device already exists in local csv
def csv_existing_task(mac):
    try:
        with open("inventory.csv", "r", newline="", encoding="utf-8") as csvf:
            csvr = csv.reader(csvf)
            for line in csvr:
                if line[1]==mac:
                    return True
    except FileNotFoundError:
        with open("inventory.csv", "w", encoding="utf-8"):
            pass
        csv_existing_task(mac)
    return False
