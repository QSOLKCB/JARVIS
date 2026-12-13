import argparse
import json
from . import runtime

def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("doctor", "serve", "smoke"))
    args = p.parse_args()
    if args.command == "doctor":
        print(json.dumps(runtime.doctor(), indent=2))
    elif args.command == "serve":
        from .server import serve
        serve()
    else:
        from .smoke import smoke
        smoke()

if __name__ == "__main__":
    main()
