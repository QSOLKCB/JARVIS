import argparse
import json
from . import runtime

def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("doctor", "serve", "smoke"))
    args = p.parse_args()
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
