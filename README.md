# LoL Archipelago Connector

A companion application for the League of Legends Archipelago world. Displays real-time game status, unlocked champions, remaining checks, and team members.

## Features

- **Real-time Game Status**: Monitors the League Client and displays current match status
- **Champion Tracking**: Shows all unlocked champions and remaining checks per champion
- **Check Management**: Displays available objectives and automatically submits completed checks to the Archipelago server
- **Team Coordination**: Shows tracked teammates and supports auto-selection
- **Cross-Platform**: Runs on macOS, Windows, and Linux
- **IPC Integration**: Communicates with the Archipelago server via shared files in `~/LOLAP` (or `%localappdata%/LOLAP` on Windows)

## Installation

### Option 1: Standalone Launcher (Recommended)

After installing the `lol.apworld`:

```bash
cd /path/to/Archipelago/worlds/lol
python3 ConnectorLauncher.py
```

### Option 2: Direct Import

```bash
python3 -c "from ConnectorUI import main; main()"
```

## Usage

1. Start the Archipelago LoL Client (as normal)
2. Launch the Connector application (see Installation)
3. Click **"Start Tracking"** to begin monitoring the League Client
4. Play League of Legends - the connector will:
   - Detect when you enter a game
   - Display your champion and teammates
   - Show all available checks for your unlocked champions
   - Automatically send completed checks to the Archipelago server

## Configuration

The connector reads configuration files from the game communication path:

- **macOS/Linux**: `$HOME/LOLAP/`
- **Windows**: `%localappdata%/LOLAP/`

### Configuration Files (read-only, written by Archipelago Client)

- `Required_Kills.cfg`: Kills required for the "Get X Kills" check
- `Required_Assists.cfg`: Assists required for the "Get X Assists" check
- `Required_CS.cfg`: Creep score required for the "Get X Creep Score" check
- `Required_VS.cfg`: Vision score required for the "Get X Ward Score" check
- `Required_LP.cfg`: LP required to send as a check
- `Enabled_Checks.cfg`: List of enabled check types (Python list format)
- `Support_Special_Treatment.cfg`: Whether support champions have special rules (1 or 0)
- `Auto_Select_Teammates.cfg`: Auto-select all teammates (1 or 0)

## IPC File Communication

The connector communicates with the Archipelago LoL Client via files:

### Sending Checks

When checks are completed, the connector writes "send" files to the communication path. The Archipelago client monitors these and sends them to the server.

### Receiving Checks

The Archipelago client writes the following files that the connector reads:

- `Active_Locations.cfg`: Dictionary of location names
- `Active_Location_IDs.cfg`: Mapping of location names to their IDs
- `Checked_Locations.cfg`: List of checked location IDs
- `Hinted_Locations.cfg`: List of hinted location IDs

## Troubleshooting

### Champions list is empty

Ensure:
1. The Archipelago LoL Client is running and connected to a server
2. You are logged into League of Legends
3. The `~/LOLAP` directory exists and contains configuration files
4. Click "Refresh Now" to force a UI update

### League Client not detected

The connector needs the Live Client Data API running. Ensure:
1. League of Legends is running
2. You are in a game (or champion select)
3. The game is running on the default localhost:2999 port

### Auto-Select Teammates not persisting

The setting is saved to `Auto_Select_Teammates.cfg` and read on startup. Check file permissions if it's not persisting.

## Architecture

```
Archipelago LoL Client (Client.py)
    ↓ (writes IPC files)
Shared Files ($HOME/LOLAP)
    ↓ (reads IPC files)
LoL Connector UI (ConnectorUI.py)
    ↓ (polls League Client API)
League of Legends Live Client Data API
```

## For Developers

### Adding the Connector to Your Build

The connector is included in the `lol.apworld` distribution. To bundle it:

1. Ensure `ConnectorUI.py` and `ConnectorLauncher.py` are in the `lol/` folder
2. When packaging the apworld, include these files in the zip
3. Users can launch with: `python3 worlds/lol/ConnectorLauncher.py`

### Building a Standalone Executable

To create a standalone macOS .app bundle with PyInstaller:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --icon=icon.icns ConnectorUI.py
```

The executable will be in `dist/ConnectorUI`.

## Requirements

- Python 3.8+
- tkinter (included with Python on most systems)
- requests library (for champion data fetching)
- League of Legends Live Client running during gameplay

## License

This connector is part of the Archipelago LoL World and follows the same license.
