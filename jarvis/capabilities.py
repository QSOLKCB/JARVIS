"""Read-only application capability contract; no dispatch or execution."""
import json
from types import MappingProxyType

VERSION="jarvis.capabilities.v1"
STATIC=MappingProxyType({
    "generate_text":"available",
    "speech_synthesis":"conditional",
    "microphone_transcription":"conditional",
    "browser_playback":"conditional",
    "conversation_memory":"conditional",
    "host_measurements":"conditional",
    "gpu_measurements":"conditional",
    "physical_actions":"unavailable",
    "camera_or_screen_vision":"unavailable",
    "shell_or_system_control":"unavailable",
    "separate_operator_approved_broker":"conditional",
    "renderer_control":"unavailable",
    "model_run_simulations":"unavailable",
    "quantum_computation":"unavailable",
    "internet_access":"unavailable",
    "emotion_or_consciousness":"not_established",
})

def registry(observation,*,memory=False):
    if type(memory) is not bool:
        raise ValueError("Invalid memory state")
    states=dict(STATIC)
    states["conversation_memory"]="enabled" if memory else "disabled"
    if observation is None:  # Unsampled capabilities remain conditional.
        return {"schema":VERSION,"states":states}
    states["host_measurements"]="sampled" if observation.get("host") is not None else "unavailable"
    devices=observation.get("gpu",{}).get("devices",[])
    states["gpu_measurements"]="sampled" if any(
        d.get(k) is not None for d in devices
        for k in ("temperature_c","used_mib","total_mib","util_percent")
    ) else "unavailable"
    return {"schema":VERSION,"states":states}

def describe(observation,*,memory=False,core=True):
    return (
        "Capability contract (application facts): "
        +json.dumps(registry(observation,memory=memory),separators=(",",":"))
        +"\nConditional means dependent on browser permission or local components, "
        "not evidence that an operation occurred. Sampled means read-only snapshot. "
        "Ordinary chat cannot call the separate operator-approved desktop broker; "
        "only its classical receipt confirms an operation. Never claim a launch in chat. "
        "You cannot perform physical actions, including fetching objects or cooking. "
        "You cannot see the operator or control the renderer. "
        + ("The quantum core is a classical WebGL2 visualisation. INITIATE CORE requests a greeting. " if core else "")
        + "Never claim or offer an unavailable action, even after admitting a limitation. "
        "Joke without implying real execution. For a likely harmless typo, infer the "
        "meaning from context or ask briefly if uncertain. Correct false premises, "
        "never guess telemetry, and never invent memories or measurements."
    )
