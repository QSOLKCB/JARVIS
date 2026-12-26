import argparse
import json
import os

def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("doctor", "serve", "smoke"))
    p.add_argument("--unhinged", action="store_true",
                   help="Set JARVIS_UNHINGED=1 for this server or doctor run. Stock stays selected by default.")
    args = p.parse_args()
    if args.unhinged:
        if args.command == "smoke":
            p.error("--unhinged is for serve or doctor only")
        os.environ["JARVIS_UNHINGED"] = "1"

    # The runtime reads the operator's opt-in once, on import.
    from . import runtime
    if args.command == "doctor":
        try:
            print(json.dumps(runtime.doctor(), indent=2))
        except OSError as exc:
            p.exit(1, f"Doctor failed: {exc}. Check local Ollama on 127.0.0.1:11434 and provision speech assets.\n")
    elif args.command == "serve":
        from .server import serve
        serve()
    else:
        from .smoke import smoke
        smoke()

if __name__ == "__main__":
    main()
