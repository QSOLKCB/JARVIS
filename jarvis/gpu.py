"""Measured NVIDIA telemetry; unavailable fields remain null."""
import csv
import math
import subprocess

def parse(text):
    devices=[]
    for row in csv.reader(text.splitlines()):
        if len(row)!=6:
            raise ValueError("Unexpected NVIDIA telemetry")
        index,name,temp,used,total,util=(v.strip() for v in row)
        def number(value):
            try:
                n=float(value)
                return n if math.isfinite(n) and n>=0 else None
            except ValueError:
                return None
        devices.append({"index":index,"name":name,"temperature_c":number(temp),
                        "used_mib":number(used),"total_mib":number(total),"util_percent":number(util)})
    return devices

def telemetry():
    try:
        result=subprocess.run(["nvidia-smi","--query-gpu=index,name,temperature.gpu,memory.used,memory.total,utilization.gpu",
                               "--format=csv,noheader,nounits"],capture_output=True,text=True,check=True,timeout=3)
        devices=parse(result.stdout)
        return {"available":bool(devices),"devices":devices}
    except (OSError,subprocess.SubprocessError,ValueError):
        return {"available":False,"devices":[]}
