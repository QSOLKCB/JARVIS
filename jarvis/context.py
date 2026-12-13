"""Read-only runtime grounding. Measurements are snapshots, not actions."""
import datetime
import json
from . import gpu

CAPABILITIES = (
    "You generate text through a local language model; you cannot perform physical "
    "actions, execute commands, change settings, start the renderer or run simulations. "
    "The browser renders a classical WebGL2 particle animation; its state is not known "
    "to you. The operator can click INITIATE CORE to request a greeting. "
    "Do not confuse fictional instruments with measurements. State uncertainty, "
    "correct false premises explicitly (even when joking), and never guess telemetry."
)

def snapshot():
    from . import runtime as rt
    try:
        cpu=rt.telemetry()
        host={k:cpu[k] for k in ("ram_total_bytes","ram_available_bytes","load_1m","logical_cpus")}
    except (OSError,ValueError,KeyError):
        host=None
    measured=gpu.telemetry()
    # Cap prompt size; omit names (which could contain arbitrary vendor text).
    devices=[{"index":int(d["index"]) if str(d["index"]).isascii() and str(d["index"]).isdigit() and len(str(d["index"]))<=6 else None,
              **{k:d.get(k) for k in ("temperature_c","used_mib","total_mib","util_percent")}}
             for d in measured["devices"][:4]]
    return {"captured_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "host":host,"gpu":{"available":bool(devices),"devices":devices,
                              "omitted_devices":max(0,len(measured["devices"])-4)}}

def grounding(observation):
    return CAPABILITIES + (
        "\nRead-only sample taken before inference, not a live sensor feed. "
        "Null means unavailable. Use only these values if asked; identify the sample time. "
        "Do not guess missing values. Measurements JSON: "
        +json.dumps(observation,separators=(",",":"),allow_nan=False))
