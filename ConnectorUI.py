"""LoL Connector UI - Archipelago Integration

Displays current game status, unlocked champions, remaining checks, and tracked teammates.
Communicates with the Archipelago server via IPC files in the game_communication_path.
"""

from __future__ import annotations

import platform
import sys
import threading
import time
import json
import os
import ast
import requests
import tkinter as tk
from tkinter import ttk, messagebox

# silence insecure request warnings for local LCU queries
try:
	import urllib3
	urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except Exception:
	pass


def gather_info() -> str:
	"""Return a short multi-line string with environment info."""
	lines = [
		f"Platform: {platform.system()} {platform.release()}",
		f"Machine: {platform.machine()}",
		f"Python: {platform.python_version()}",
	]
	return "\n".join(lines)


# --- League-watching helpers ---
url = "https://127.0.0.1:2999/liveclientdata/allgamedata"
unlocked_champion_ids: list[int] = []
champions: dict[int, dict] = {}

# populate champions mapping (best-effort, can fail offline)
try:
	versions_url = "https://ddragon.leagueoflegends.com/api/versions.json"
	most_recent_version = requests.get(versions_url, timeout=2).json()[0]
	champions_url = "https://ddragon.leagueoflegends.com/cdn/" + str(most_recent_version) + "/data/en_US/champion.json"
	champion_data = requests.get(champions_url, timeout=2).json().get("data", {})
	for champion in list(champion_data.keys()):
		champions[int(champion_data[champion]["key"])] = champion_data[champion]
except Exception:
	champions = {}

# game communication path (cross-platform, mirrors lol/Client.py)
if "localappdata" in os.environ:
	game_communication_path = os.path.join(os.path.expandvars("%localappdata%"), "LOLAP")
else:
	game_communication_path = os.path.join(os.path.expandvars("$HOME"), "LOLAP")
if not os.path.exists(game_communication_path):
	try:
		os.makedirs(game_communication_path)
	except Exception:
		pass

game_values = {
	"required_assists": 0,
	"required_cs": 0,
	"required_kills": 0,
	"required_lp": 0,
	"required_vs": 0,
	"current_lp": 0,
	"starting_champions": 0,
	"enabled_checks": None,
	"support_special_treatment": True,
}

tracked_teammates: set = set()


def _read_auto_select_teammates() -> bool:
	path = os.path.join(game_communication_path, "Auto_Select_Teammates.cfg")
	try:
		if os.path.exists(path):
			with open(path, 'r') as f:
				return bool(int(f.read().strip() or "0"))
	except Exception:
		pass
	return False


def _write_auto_select_teammates(enabled: bool) -> None:
	try:
		with open(os.path.join(game_communication_path, "Auto_Select_Teammates.cfg"), 'w') as f:
			f.write("1" if enabled else "0")
	except Exception:
		pass


def get_game_data():
	"""Return (status, data) similar to original connector."""
	try:
		data = requests.get(url, verify=False, timeout=1).json()
		if "activePlayer" not in data or "allPlayers" not in data:
			return "api_down", None
		events = data.get("events", {}).get("Events", [])
		if not events:
			return "loading", data
		for event in events:
			if event.get("EventName") == "GameEnd":
				return "game_over", data
		return "in_game", data
	except Exception:
		return "api_down", None


def get_items(game_values_local):
	# read AP files written by the Archipelago client to count unlocked champions/lp
	game_values_local["current_lp"] = 0
	unlocked_champion_ids.clear()
	try:
		for file in os.listdir(game_communication_path):
			if file.startswith("AP") and file.endswith(".item"):
				with open(os.path.join(game_communication_path, file), 'r') as f:
					lines = f.read().splitlines()
					if len(lines) >= 1:
						item_id = int(lines[0])
						decoded_item = item_id - 565000000
						if decoded_item == 0:
							game_values_local["current_lp"] += 1
						elif decoded_item in champions:
							unlocked_champion_ids.append(decoded_item)
	except Exception:
		pass


def read_cfg(game_values_local):
	# read cfg files from communication path written by Client.py
	files = []
	try:
		files = os.listdir(game_communication_path)
	except Exception:
		files = []
	
	def read_int(name, key):
		if name in files:
			try:
				with open(os.path.join(game_communication_path, name), 'r') as f:
					game_values_local[key] = int(f.readline())
			except Exception:
				game_values_local[key] = 0
		else:
			game_values_local[key] = 0

	read_int("Required_Assists.cfg", "required_assists")
	read_int("Required_CS.cfg", "required_cs")
	read_int("Required_Kills.cfg", "required_kills")
	read_int("Required_LP.cfg", "required_lp")
	read_int("Required_VS.cfg", "required_vs")
	read_int("Starting_Champion_Count.cfg", "starting_champions")
	
	# enabled checks
	if "Enabled_Checks.cfg" in files:
		try:
			with open(os.path.join(game_communication_path, "Enabled_Checks.cfg"), 'r') as f:
				game_values_local["enabled_checks"] = ast.literal_eval(f.read())
		except Exception:
			game_values_local["enabled_checks"] = None
	else:
		game_values_local["enabled_checks"] = None
	
	# support special treatment
	if "Support_Special_Treatment.cfg" in files:
		try:
			with open(os.path.join(game_communication_path, "Support_Special_Treatment.cfg"), 'r') as f:
				game_values_local["support_special_treatment"] = bool(int(f.read().strip()))
		except Exception:
			game_values_local["support_special_treatment"] = True
	else:
		game_values_local["support_special_treatment"] = True


def _player_name_from_record(player_data):
	return player_data.get("riotIdGameName") or player_data.get("summonerName")


def get_player_name(game_data):
	active_player = game_data.get("activePlayer", {})
	return _player_name_from_record(active_player)


def get_champion_name(game_data, player_name):
	if not player_name:
		return None
	for player in game_data.get("allPlayers", []):
		if _player_name_from_record(player) == player_name:
			return player.get("championName")


def get_champion_id(champion_name):
	for champion_id in champions:
		if champions[champion_id]["name"] == champion_name:
			return champion_id


def get_available_teammates(game_data):
	player_name = get_player_name(game_data)
	if not player_name:
		return []
	player_team = None
	for player in game_data.get("allPlayers", []):
		if _player_name_from_record(player) == player_name:
			player_team = player.get("team")
			break
	if player_team is None:
		return []
	teammate_names = []
	for player in game_data.get("allPlayers", []):
		name = _player_name_from_record(player)
		if player.get("team") == player_team and name and name != player_name:
			teammate_names.append(name)
	return sorted(teammate_names)


def poll_once_and_update(root, status_label, champion_count_label):
	"""Perform a single poll of game state and update the given labels via root.after."""
	game_status, game_data = get_game_data()
	# refresh local cfg/files
	get_items(game_values)
	read_cfg(game_values)

	# build a human friendly status
	if game_data is None:
		text = "Status: API down / not in game"
	else:
		player_name = get_player_name(game_data)
		champion_name = get_champion_name(game_data, player_name) or "Unknown"
		if game_status == "loading":
			text = f"Status: Loading ({champion_name})..."
		elif game_status == "game_over":
			text = f"Status: Game over ({champion_name})"
		else:
			text = f"Status: In game ({champion_name})"

	# schedule GUI update on main thread
	def do_update():
		try:
			status_label.config(text=text)
			champion_count_label.config(text=f"Champions unlocked: {len(unlocked_champion_ids)}")
		except Exception:
			pass
	root.after(0, do_update)


def create_window() -> None:
	root = tk.Tk()
	root.title("LoL Connector - Archipelago")
	root.geometry("800x500")

	# top info
	info = gather_info()
	lbl = tk.Label(root, text="LoL Connector - Archipelago Integration", font=("Helvetica", 14, "bold"))
	lbl.pack(pady=(8, 0))

	info_txt = tk.Text(root, height=2, width=80, wrap="word")
	info_txt.insert("1.0", info)
	info_txt.configure(state="disabled")
	info_txt.pack(padx=12, pady=4)

	# status area
	status_frame = tk.Frame(root)
	status_frame.pack(fill="x", padx=12)

	status_label = tk.Label(status_frame, text="Status: idle", anchor="w", font=("Helvetica", 10))
	status_label.pack(side="left")

	champion_count_label = tk.Label(status_frame, text="Champions unlocked: 0", anchor="e", font=("Helvetica", 10))
	champion_count_label.pack(side="right")

	# controls
	ctrl_frame = tk.Frame(root)
	ctrl_frame.pack(pady=8)

	tracking = {"running": False}

	def on_toggle_tracking() -> None:
		tracking["running"] = not tracking["running"]
		btn_text.set("Stop Tracking" if tracking["running"] else "Start Tracking")
		if tracking["running"]:
			start_poller()

	def on_quit() -> None:
		tracking["running"] = False
		root.quit()

	btn_text = tk.StringVar(value="Start Tracking")
	track_btn = tk.Button(ctrl_frame, textvariable=btn_text, command=on_toggle_tracking, width=16)
	track_btn.pack(side="left", padx=8)

	refresh_btn = tk.Button(ctrl_frame, text="Refresh Now", command=lambda: poll_once_and_update(root, status_label, champion_count_label), width=12)
	refresh_btn.pack(side="left", padx=8)

	quit_btn = tk.Button(ctrl_frame, text="Quit", command=on_quit, width=10)
	quit_btn.pack(side="left", padx=8)

	# background poller thread
	_poller = {"thread": None}

	def poll_loop():
		while tracking["running"]:
			poll_once_and_update(root, status_label, champion_count_label)
			time.sleep(1.0)

	def start_poller():
		if _poller["thread"] and _poller["thread"].is_alive():
			return
		_poller["thread"] = threading.Thread(target=poll_loop, daemon=True)
		_poller["thread"].start()

	root.protocol("WM_DELETE_WINDOW", on_quit)

	# --- lower UI: champions, values, teammates ---
	lower = tk.Frame(root)
	lower.pack(fill="both", expand=True, padx=12, pady=(0,12))

	# left: champions unlocked (Treeview)
	left = tk.Frame(lower)
	left.pack(side="left", fill="both", expand=True)
	left_header = tk.Frame(left)
	left_header.pack(fill="x")
	left_title = tk.Label(left_header, text="Champions Unlocked", font=("Helvetica", 10, "bold"))
	left_title.pack(side="left")
	hide_var = tk.BooleanVar(value=False)
	hide_cb = tk.Checkbutton(left_header, text="Hide Completed", variable=hide_var)
	hide_cb.pack(side="right")

	champ_tree = ttk.Treeview(left, columns=("name","remaining",), show="headings", selectmode="browse", height=10)
	champ_tree.heading("name", text="Champion")
	champ_tree.column("name", width=220, anchor="w")
	champ_tree.heading("remaining", text="Remaining")
	champ_tree.column("remaining", width=80, anchor="center")
	champ_tree.pack(fill="both", expand=True)

	# middle: remaining checks
	middle = tk.Frame(lower)
	middle.pack(side="left", fill="both", expand=True, padx=8)
	mid_title = tk.Label(middle, text="Remaining Checks", font=("Helvetica", 10, "bold"))
	mid_title.pack()
	values_tree = ttk.Treeview(middle, columns=("check",), show="headings", height=10)
	values_tree.heading("check", text="Check")
	values_tree.column("check", width=200, anchor="w")
	values_tree.pack(fill="both", expand=True)

	# right: tracked teammates
	right = tk.Frame(lower)
	right.pack(side="left", fill="y")
	right_title = tk.Label(right, text="Tracked Teammates", font=("Helvetica", 10, "bold"))
	right_title.pack()
	teammates_list = tk.Listbox(right, width=24, height=10)
	teammates_list.pack()
	auto_var = tk.BooleanVar(value=_read_auto_select_teammates())
	auto_cb = tk.Checkbutton(right, text="Auto Select All", variable=auto_var, command=lambda: _write_auto_select_teammates(bool(auto_var.get())))
	auto_cb.pack()

	# metadata to hold selection/sort
	root.metadata = {"champion_sort": "name", "selected_champion_id": None, "active_location_ids": None, "checked_location_ids": None, "hinted_location_ids": None}

	# helper: get champion id by name
	def _get_champion_id_by_name(name):
		for cid, info in champions.items():
			if info.get("name") == name:
				return cid

	# event: select champion
	def on_champion_select(event):
		sel = champ_tree.selection()
		if not sel:
			return
		values = champ_tree.item(sel[0], "values")
		if values:
			name = values[0]
			cid = _get_champion_id_by_name(name)
			root.metadata["selected_champion_id"] = cid
			display_values(root, values_tree, game_values)

	champ_tree.bind("<<TreeviewSelect>>", on_champion_select)

	# helper: update teammate list
	def update_teammate_selector(teammate_names, game_data=None):
		display = []
		auto_track = bool(auto_var.get())
		for name in teammate_names:
			tracking_mark = "✓ " if auto_track or name in tracked_teammates else "  "
			display.append(tracking_mark + name)
		teammates_list.delete(0, tk.END)
		for d in display:
			teammates_list.insert(tk.END, d)

	# implement display_champion_list
	def display_champion_list(root_obj):
		# read active/checked/hinted files written by Client.py
		active_locations = None
		active_location_ids = None
		checked_location_ids = None
		hinted_location_ids = None
		try:
			path = os.path.join(game_communication_path, "Active_Locations.cfg")
			if os.path.exists(path):
				with open(path, 'r') as f:
					active_locations = ast.literal_eval(f.read())
		except Exception:
			active_locations = None
		try:
			path = os.path.join(game_communication_path, "Active_Location_IDs.cfg")
			if os.path.exists(path):
				with open(path, 'r') as f:
					active_location_ids = ast.literal_eval(f.read())
		except Exception:
			active_location_ids = None
		try:
			path = os.path.join(game_communication_path, "Checked_Locations.cfg")
			if os.path.exists(path):
				with open(path, 'r') as f:
					checked_location_ids = set(ast.literal_eval(f.read()))
		except Exception:
			checked_location_ids = None
		try:
			path = os.path.join(game_communication_path, "Hinted_Locations.cfg")
			if os.path.exists(path):
				with open(path, 'r') as f:
					hinted_location_ids = set(ast.literal_eval(f.read()))
		except Exception:
			hinted_location_ids = None

		# build per-champion totals/done
		totals = {}
		done = {}
		if active_locations is not None:
			for name in active_locations:
				if name.startswith("Starting Champion"):
					champ_key = "Starting"
				else:
					champ_key = name.split(" - ", 1)[0]
				totals[champ_key] = totals.get(champ_key, 0) + 1
				done.setdefault(champ_key, 0)

		if active_location_ids is not None and checked_location_ids is not None:
			id_to_name = {int(v): k for k, v in active_location_ids.items() if v is not None}
			for lid in checked_location_ids:
				name = id_to_name.get(int(lid))
				if name:
					if name.startswith("Starting Champion"):
						champ_key = "Starting"
					else:
						champ_key = name.split(" - ", 1)[0]
					done[champ_key] = done.get(champ_key, 0) + 1

		# build champion rows
		champion_rows = []
		if active_locations is None or active_location_ids is None or checked_location_ids is None:
			def count_remaining(champion_id: int) -> int:
				prefix = "send" + str(566000000 + (champion_id * 100))
				cnt = 0
				try:
					for filename in os.listdir(game_communication_path):
						if filename.startswith(prefix):
							cnt += 1
				except Exception:
					cnt = 0
				total_objectives = 10
				return max(0, total_objectives - cnt)

			for champion_id in unlocked_champion_ids:
				remaining = count_remaining(champion_id)
				champion_rows.append((champions[champion_id]["name"], remaining))
		else:
			for champion_id in unlocked_champion_ids:
				name = champions[champion_id]["name"]
				total = totals.get(name, 0)
				done_count = done.get(name, 0)
				remaining = max(0, total - done_count)
				champion_rows.append((name, remaining))

		# apply sort
		sort_pref = root_obj.metadata.get("champion_sort", "name")
		reverse = False
		if sort_pref.endswith("_desc"):
			reverse = True
			sort_pref = sort_pref.replace("_desc", "")
		if sort_pref == "name":
			champion_rows.sort(key=lambda r: r[0], reverse=reverse)
		elif sort_pref == "remaining":
			champion_rows.sort(key=lambda r: int(r[1]), reverse=reverse)

		# filter hide completed
		if hide_var.get():
			champion_rows = [r for r in champion_rows if int(r[1]) > 0]

		# update tree
		for i in champ_tree.get_children():
			champ_tree.delete(i)
		for name, rem in champion_rows:
			champ_tree.insert("", tk.END, values=(name, rem))

		# cache
		root_obj.metadata["active_location_ids"] = active_location_ids
		root_obj.metadata["checked_location_ids"] = checked_location_ids
		root_obj.metadata["hinted_location_ids"] = hinted_location_ids

		# auto-select first
		if root_obj.metadata.get("selected_champion_id") is None and champion_rows:
			root_obj.metadata["selected_champion_id"] = _get_champion_id_by_name(champion_rows[0][0])

		# update champion count label
		champion_count_label.config(text=f"Champions unlocked: {len(unlocked_champion_ids)}")

	# implement display_values
	def display_values(root_obj, values_tree_widget, game_values_local):
		selected_champion_id = root_obj.metadata.get("selected_champion_id")
		active_location_ids = root_obj.metadata.get("active_location_ids")
		checked_location_ids = root_obj.metadata.get("checked_location_ids")

		values_tree_widget.delete(*values_tree_widget.get_children())
		if selected_champion_id is None or selected_champion_id not in champions:
			return
		champion_name = champions[selected_champion_id]["name"]
		if active_location_ids is None or checked_location_ids is None:
			return
		checked_ids = {int(x) for x in checked_location_ids}
		prefix = champion_name + " - "
		x_substitutions = {
			"Get X Kills": f"Get {game_values_local['required_kills']} Kills",
			"Get X Assists": f"Get {game_values_local['required_assists']} Assists",
			"Get X Creep Score": f"Get {game_values_local['required_cs']} Creep Score",
			"Get X Ward Score": f"Get {game_values_local['required_vs']} Ward Score",
		}
		rows = []
		for loc_name, loc_id in (active_location_ids.items() if isinstance(active_location_ids, dict) else []):
			if not loc_name.startswith(prefix):
				continue
			if loc_id is not None and int(loc_id) in checked_ids:
				continue
			suffix = loc_name[len(prefix):]
			rows.append((x_substitutions.get(suffix, suffix),))
		for r in rows:
			values_tree_widget.insert("", tk.END, values=r)

	# periodic UI refresher to keep lists in sync
	def ui_refresh_cycle():
		display_champion_list(root)
		display_values(root, values_tree, game_values)
		try:
			update_teammate_selector([])
		except Exception:
			pass
		root.after(2000, ui_refresh_cycle)

	# start periodic UI updates
	root.after(2000, ui_refresh_cycle)

	root.mainloop()


def main() -> None:
	print(gather_info())
	create_window()


if __name__ == "__main__":
	main()
