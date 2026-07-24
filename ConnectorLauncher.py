#!/usr/bin/env python3
"""LoL Connector Launcher

Launches the LoL Connector UI as a companion to the Archipelago LoL Client.
This is part of the lol.apworld package.

Usage:
    python3 ConnectorLauncher.py          # Launch the connector UI
    python3 ConnectorLauncher.py --help   # Show help
"""

import sys
import os

def main():
    # Add the lol folder to the path so we can import ConnectorUI
    lol_dir = os.path.dirname(os.path.abspath(__file__))
    if lol_dir not in sys.path:
        sys.path.insert(0, lol_dir)
    
    try:
        from ConnectorUI import main as connector_main
        connector_main()
    except ImportError as e:
        print(f"Error: Could not import ConnectorUI: {e}", file=sys.stderr)
        print("Make sure you are running this from the lol/ directory of the apworld.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error running connector: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
