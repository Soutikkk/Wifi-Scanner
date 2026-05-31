#!/usr/bin/env python3
"""
WiFi Scanner - Modern Python Desktop Application
Author: Antigravity AI
Description: A cross-platform WiFi network scanner written in Python 3 using Tkinter.
             Supports scanning on Windows (netsh) and Linux (nmcli), automatic sorting,
             searching/filtering, exporting to CSV, auto-refresh, connected network status,
             and a gorgeous, modern dark theme.
"""

import os
import sys
import re
import csv
import time
import platform
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# =====================================================================
# DATA CLASSES & CONSTANTS
# =====================================================================

DARK_BG = "#0f172a"          # Slate 900
CARD_BG = "#1e293b"          # Slate 800
ACCENT_COLOR = "#6366f1"     # Indigo 500
ACCENT_HOVER = "#4f46e5"     # Indigo 600
TEXT_PRIMARY = "#f8fafc"     # Slate 50
TEXT_SECONDARY = "#94a3b8"   # Slate 400
HIGHLIGHT_BG = "#334155"     # Slate 700
CONNECTED_GREEN = "#10b981"  # Emerald 500
WARNING_AMBER = "#f59e0b"    # Amber 500
ERROR_RED = "#ef4444"        # Red 500

# =====================================================================
# PARSER & COMMAND RUNNER FUNCTIONS
# =====================================================================

def parse_windows_netsh(output: str) -> list[dict]:
    """
    Parses the stdout of 'netsh wlan show networks mode=bssid' on Windows.
    Groups results by BSSID to display detailed signal strength, bands, and security.
    """
    networks = []
    current_ssid = None
    current_auth = None
    current_bssid = None
    current_signal = None
    current_radio = None
    current_channel = None
    
    def add_current():
        """Helper to append a parsed network to the list."""
        nonlocal current_bssid, current_signal, current_radio, current_channel
        if current_ssid is not None:
            # Determine Frequency Band from Channel
            band = "Unknown"
            if current_channel:
                try:
                    ch = int(current_channel)
                    if 1 <= ch <= 14:
                        band = "2.4 GHz"
                    elif 36 <= ch <= 165:
                        band = "5 GHz"
                    elif 182 <= ch <= 233:
                        band = "6 GHz"
                except ValueError:
                    pass
            
            # Map radio type to band if band is unknown
            if band == "Unknown" and current_radio:
                radio_lower = current_radio.lower()
                if "802.11a" in radio_lower or "802.11ac" in radio_lower:
                    band = "5 GHz"
                elif "802.11b" in radio_lower or "802.11g" in radio_lower:
                    band = "2.4 GHz"
                elif "802.11n" in radio_lower:
                    band = "2.4/5 GHz"

            networks.append({
                "ssid": current_ssid if current_ssid.strip() else "<Hidden Network>",
                "security": current_auth or "Unknown",
                "bssid": current_bssid or "N/A",
                "signal": current_signal if current_signal is not None else 0,
                "band": band,
                "channel": current_channel or "N/A",
                "radio": current_radio or "N/A"
            })
            # Reset BSSID specific fields
            current_bssid = None
            current_signal = None
            current_radio = None
            current_channel = None

    lines = output.splitlines()
    for line in lines:
        line_str = line.strip()
        if not line_str:
            continue
        
        # Match SSID line (e.g., "SSID 1 : MyHomeWiFi")
        ssid_match = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", line_str)
        if ssid_match:
            # Before loading a new SSID, save the previously parsed BSSID details if any
            if current_ssid and current_bssid:
                add_current()
            current_ssid = ssid_match.group(1).strip()
            current_auth = None
            continue
        
        # Match Authentication (e.g., "Authentication : WPA2-Personal")
        auth_match = re.match(r"^Authentication\s*:\s*(.*)$", line_str)
        if auth_match:
            current_auth = auth_match.group(1).strip()
            continue
            
        # Match BSSID (e.g., "BSSID 1 : 00:11:22:33:44:55")
        bssid_match = re.match(r"^BSSID\s+\d+\s*:\s*([0-9a-fA-F:]+)$", line_str)
        if bssid_match:
            # If we already have a parsed BSSID for the current SSID, save it first
            if current_bssid:
                add_current()
            current_bssid = bssid_match.group(1).strip()
            continue
            
        # Match Signal (e.g., "Signal : 99%")
        signal_match = re.match(r"^Signal\s*:\s*(\d+)%", line_str)
        if signal_match:
            current_signal = int(signal_match.group(1).strip())
            continue
            
        # Match Radio type (e.g., "Radio type : 802.11ax")
        radio_match = re.match(r"^Radio type\s*:\s*(.*)$", line_str)
        if radio_match:
            current_radio = radio_match.group(1).strip()
            continue
            
        # Match Channel (e.g., "Channel : 36")
        channel_match = re.match(r"^Channel\s*:\s*(\d+)$", line_str)
        if channel_match:
            current_channel = channel_match.group(1).strip()
            continue

    # Append the last parsed network
    if current_ssid:
        add_current()
        
    return networks


def parse_linux_nmcli_terse(output: str) -> list[dict]:
    r"""
    Parses the terse output of nmcli: nmcli -t -f active,ssid,bssid,signal,security,chan dev wifi
    Terse format separates fields by ':' and escapes colons in MACs with '\:'.
    """
    networks = []
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        
        # Replace escaped colons in MAC addresses with placeholder
        temp_line = line.replace(r"\:", "__COLON__")
        parts = temp_line.split(":")
        
        if len(parts) >= 6:
            active = parts[0].replace("__COLON__", ":").strip()
            ssid = parts[1].replace("__COLON__", ":").strip()
            bssid = parts[2].replace("__COLON__", ":").strip()
            signal_str = parts[3].replace("__COLON__", ":").strip()
            security = parts[4].replace("__COLON__", ":").strip()
            channel = parts[5].replace("__COLON__", ":").strip()
            
            try:
                signal = int(signal_str)
            except ValueError:
                signal = 0
                
            band = "Unknown"
            if channel:
                try:
                    ch = int(channel)
                    if 1 <= ch <= 14:
                        band = "2.4 GHz"
                    elif 36 <= ch <= 165:
                        band = "5 GHz"
                    elif 182 <= ch <= 233:
                        band = "6 GHz"
                except ValueError:
                    pass
                    
            networks.append({
                "ssid": ssid if ssid else "<Hidden Network>",
                "security": security if security else "Open",
                "bssid": bssid,
                "signal": signal,
                "band": band,
                "channel": channel,
                "active": active.lower() == "yes" or active == "*"
            })
    return networks


def parse_linux_nmcli_tabular(output: str) -> list[dict]:
    """
    Parses the standard tabular output of 'nmcli dev wifi'.
    Identifies column index starts from the header to accurately slice fields,
    preventing issues with spaces in SSIDs.
    """
    lines = output.splitlines()
    if not lines:
        return []
    
    header_line = None
    header_idx = -1
    for i, line in enumerate(lines):
        if "BSSID" in line and "SSID" in line and "SIGNAL" in line:
            header_line = line
            header_idx = i
            break
            
    if header_line is None:
        return []
        
    columns = ["BSSID", "SSID", "MODE", "CHAN", "RATE", "SIGNAL", "BARS", "SECURITY"]
    col_pos = {}
    for col in columns:
        idx = header_line.find(col)
        if idx != -1:
            col_pos[col] = idx
            
    networks = []
    for line in lines[header_idx + 1:]:
        if not line.strip():
            continue
        
        # Sort headers by position to determine slicing boundaries
        sorted_cols = sorted(col_pos.items(), key=lambda x: x[1])
        row_data = {}
        for j in range(len(sorted_cols)):
            col_name, start_idx = sorted_cols[j]
            end_idx = sorted_cols[j+1][1] if j+1 < len(sorted_cols) else len(line)
            row_data[col_name] = line[start_idx:end_idx].strip()
            
        if "BSSID" in row_data and "SSID" in row_data:
            bssid = row_data["BSSID"]
            ssid = row_data["SSID"]
            active = line.startswith("*")
            
            signal_str = row_data.get("SIGNAL", "0")
            try:
                signal = int(signal_str)
            except ValueError:
                signal = 0
            
            security = row_data.get("SECURITY", "Unknown")
            channel = row_data.get("CHAN", "")
            
            band = "Unknown"
            if channel:
                try:
                    ch = int(channel)
                    if 1 <= ch <= 14:
                        band = "2.4 GHz"
                    elif 36 <= ch <= 165:
                        band = "5 GHz"
                    elif 182 <= ch <= 233:
                        band = "6 GHz"
                except ValueError:
                    pass
                    
            networks.append({
                "ssid": ssid if ssid and ssid != "--" else "<Hidden Network>",
                "security": security if security and security != "--" else "Open",
                "bssid": bssid,
                "signal": signal,
                "band": band,
                "channel": channel,
                "active": active
            })
    return networks


def scan_wifi_networks() -> tuple[list[dict], str]:
    """
    Executes platform-specific shell commands to scan for nearby networks.
    Returns (list_of_network_dicts, error_message).
    """
    system = platform.system()
    try:
        if system == "Windows":
            # Command specifically requested: netsh wlan show networks mode=bssid
            # Use CREATE_NO_WINDOW to prevent popups
            process = subprocess.run(
                ["netsh", "wlan", "show", "networks", "mode=bssid"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            if process.returncode != 0:
                # If command fails, provide details (e.g. location permission or interface down)
                err_msg = process.stderr.strip() or process.stdout.strip() or "Process returned exit code 1"
                return [], err_msg
            
            networks = parse_windows_netsh(process.stdout)
            return networks, ""
            
        elif system == "Linux":
            # Try terse fields format first (reliable splitter)
            process = subprocess.run(
                ["nmcli", "-t", "-f", "active,ssid,bssid,signal,security,chan", "dev", "wifi"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            if process.returncode == 0:
                networks = parse_linux_nmcli_terse(process.stdout)
                return networks, ""
            
            # Fallback to general nmcli dev wifi
            process = subprocess.run(
                ["nmcli", "dev", "wifi"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            if process.returncode != 0:
                err_msg = process.stderr.strip() or process.stdout.strip() or "nmcli command failed"
                return [], err_msg
            
            networks = parse_linux_nmcli_tabular(process.stdout)
            return networks, ""
        else:
            return [], f"Scanning is unsupported on system: {system}"
    except Exception as e:
        return [], str(e)


def get_connected_wifi() -> str:
    """
    Queries the active connected SSID name.
    """
    system = platform.system()
    try:
        if system == "Windows":
            # Try PowerShell Network Connection Profile (no elevation needed)
            process = subprocess.run(
                ["powershell", "-Command", "(Get-NetConnectionProfile -InterfaceAlias Wi-Fi).Name"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            if process.returncode == 0 and process.stdout.strip():
                return process.stdout.strip()
            
            # Fallback: parse netsh interfaces
            process = subprocess.run(
                ["netsh", "wlan", "show", "interfaces"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            if process.returncode == 0:
                for line in process.stdout.splitlines():
                    line = line.strip()
                    if line.startswith("SSID") and ":" in line:
                        parts = line.split(":", 1)
                        if len(parts) > 1 and parts[1].strip():
                            return parts[1].strip()
                            
        elif system == "Linux":
            process = subprocess.run(
                ["nmcli", "-t", "-f", "active,ssid", "dev", "wifi"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            if process.returncode == 0:
                for line in process.stdout.splitlines():
                    if line.startswith("yes:"):
                        parts = line.split(":")
                        if len(parts) > 1:
                            return parts[1].strip()
    except Exception:
        pass
    return ""


def get_mock_networks() -> list[dict]:
    """
    Returns realistic mock WiFi network data when scanning commands fail
    or when explicit Demo Mode is toggled on.
    """
    return [
        {"ssid": "🚀 SpaceX_Starlink_5G", "security": "WPA3-Personal", "bssid": "00:25:9C:20:1C:32", "signal": 98, "band": "5 GHz", "channel": "149", "radio": "802.11ax"},
        {"ssid": "_AirFiber-5G_", "security": "WPA2-Personal", "bssid": "34:CF:F6:DD:91:20", "signal": 92, "band": "5 GHz", "channel": "40", "radio": "802.11ac", "active": True},
        {"ssid": "Office_Secure_WiFi", "security": "WPA2-Enterprise", "bssid": "00:1E:E5:A2:3B:A0", "signal": 85, "band": "5 GHz", "channel": "36", "radio": "802.11ac"},
        {"ssid": "JioNet@Brainware", "security": "Open", "bssid": "A4:93:3F:8B:11:C4", "signal": 76, "band": "2.4 GHz", "channel": "6", "radio": "802.11n"},
        {"ssid": "moto g64 5G_Hotspot", "security": "WPA2-Personal", "bssid": "4A:D2:C3:FF:1E:AA", "signal": 70, "band": "5 GHz", "channel": "48", "radio": "802.11ax"},
        {"ssid": "Home_Sweet_Home_2G", "security": "WPA2-Personal", "bssid": "C8:3A:35:E1:9F:80", "signal": 65, "band": "2.4 GHz", "channel": "11", "radio": "802.11g"},
        {"ssid": "Living Room TV", "security": "WPA2-Personal", "bssid": "50:E6:66:D1:4F:22", "signal": 58, "band": "2.4 GHz", "channel": "1", "radio": "802.11n"},
        {"ssid": "Coffee_Shop_Free_WiFi", "security": "Open", "bssid": "00:14:D1:A1:A1:10", "signal": 42, "band": "2.4 GHz", "channel": "11", "radio": "802.11b"},
        {"ssid": "<Hidden Network>", "security": "WPA2-Personal", "bssid": "11:22:33:44:55:66", "signal": 35, "band": "5 GHz", "channel": "44", "radio": "802.11n"},
        {"ssid": "Neighbour_WiFi_Guest", "security": "WPA2-Personal", "bssid": "F0:7D:68:AA:BB:CC", "signal": 25, "band": "2.4 GHz", "channel": "6", "radio": "802.11n"},
    ]


# =====================================================================
# CUSTOM MODERN WIDGETS
# =====================================================================

class ModernButton(tk.Button):
    """
    A custom flat Tkinter Button with custom styling, borders, and hover micro-animations.
    """
    def __init__(self, parent, text, command, bg_color=ACCENT_COLOR, fg_color=TEXT_PRIMARY,
                 hover_color=ACCENT_HOVER, font=("Segoe UI", 10, "bold"), **kwargs):
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=bg_color,
            fg=fg_color,
            activebackground=hover_color,
            activeforeground=fg_color,
            font=font,
            relief="flat",
            bd=0,
            cursor="hand2",
            highlightthickness=0,
            padx=15,
            pady=8,
            **kwargs
        )
        self.bg_color = bg_color
        self.hover_color = hover_color
        
        self.bind("<Enter>", lambda e: self.config(bg=self.hover_color))
        self.bind("<Leave>", lambda e: self.config(bg=self.bg_color))


class SearchEntry(tk.Frame):
    """
    A custom entry box with search icon placeholder text,
    and a changing focus highlight border.
    """
    def __init__(self, parent, placeholder="Search WiFi Networks...", on_change_callback=None, **kwargs):
        super().__init__(parent, bg=HIGHLIGHT_BG, padx=1, pady=1)
        self.on_change_callback = on_change_callback
        
        self.entry = tk.Entry(
            self,
            bg=CARD_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            font=("Segoe UI", 10),
            highlightthickness=0
        )
        self.entry.pack(fill="both", expand=True, padx=12, pady=8)
        
        self.placeholder = placeholder
        self.entry.insert(0, self.placeholder)
        self.entry.config(fg=TEXT_SECONDARY)
        
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        self.entry.bind("<KeyRelease>", self._on_key_release)
        
    def _focus_in(self, event):
        if self.entry.get() == self.placeholder:
            self.entry.delete(0, tk.END)
            self.entry.config(fg=TEXT_PRIMARY)
        self.config(bg=ACCENT_COLOR) # Indigo focus highlight
        
    def _focus_out(self, event):
        if not self.entry.get():
            self.entry.insert(0, self.placeholder)
            self.entry.config(fg=TEXT_SECONDARY)
        self.config(bg=HIGHLIGHT_BG)
        
    def _on_key_release(self, event):
        if self.on_change_callback:
            self.on_change_callback()
            
    def get(self):
        val = self.entry.get()
        if val == self.placeholder:
            return ""
        return val
        
    def clear(self):
        self.entry.delete(0, tk.END)
        self._focus_out(None)


# =====================================================================
# MAIN GUI APPLICATION CLASS
# =====================================================================

class WifiScannerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("WiFi Scanner")
        self.root.geometry("900x650")
        self.root.configure(bg=DARK_BG)
        
        # Application State variables
        self.all_networks = []
        self.connected_ssid = ""
        self.is_scanning = False
        self.auto_refresh_after_id = None
        self.sort_descending = True
        self.sort_column = "Signal"
        
        # Configure Styles
        self._setup_styles()
        
        # Build Interface Components
        self._create_header_panel()
        self._create_control_panel()
        self._create_search_panel()
        self._create_table_panel()
        self._create_status_bar()
        
        # Initial scan
        self.root.after(100, self.start_scan_thread)

    def _setup_styles(self):
        """Initializes dark mode theme settings for ttk widgets."""
        self.style = ttk.Style()
        self.style.theme_use('clam')
        
        # Default Backgrounds
        self.style.configure('.', background=DARK_BG, foreground=TEXT_PRIMARY)
        self.style.configure('TFrame', background=DARK_BG)
        self.style.configure('Card.TFrame', background=CARD_BG, relief='flat')
        self.style.configure('TLabel', background=DARK_BG, foreground=TEXT_PRIMARY)
        
        # Checkbutton (Theme match)
        self.style.configure('TCheckbutton',
                            background=DARK_BG,
                            foreground=TEXT_PRIMARY,
                            font=("Segoe UI", 10))
        self.style.map('TCheckbutton',
                       background=[('active', DARK_BG)],
                       foreground=[('active', TEXT_PRIMARY)])
        
        # Treeview Customization (Modern flat table look)
        self.style.configure('Treeview',
                            background=CARD_BG,
                            foreground=TEXT_PRIMARY,
                            fieldbackground=CARD_BG,
                            rowheight=35,
                            font=('Segoe UI', 10),
                            borderwidth=0)
        self.style.map('Treeview',
                      background=[('selected', ACCENT_COLOR)],
                      foreground=[('selected', '#ffffff')])
                      
        # Treeview Columns Headers
        self.style.configure('Treeview.Heading',
                            background=DARK_BG,
                            foreground=TEXT_PRIMARY,
                            font=('Segoe UI', 10, 'bold'),
                            borderwidth=0,
                            relief='flat')
        self.style.map('Treeview.Heading',
                      background=[('active', HIGHLIGHT_BG)])
                      
        # Styled Scrollbars
        self.style.configure('Vertical.TScrollbar',
                            background=HIGHLIGHT_BG,
                            troughcolor=DARK_BG,
                            arrowcolor=TEXT_PRIMARY,
                            bordercolor=DARK_BG,
                            gripcount=0)
        self.style.map('Vertical.TScrollbar',
                      background=[('active', ACCENT_COLOR)])

    def _create_header_panel(self):
        """Creates the app logo title, and active connection status bar."""
        header_frame = tk.Frame(self.root, bg=DARK_BG, pady=15, padx=20)
        header_frame.pack(fill="x")
        
        # App Title & Icon
        title_label = tk.Label(
            header_frame,
            text="📡 WiFi Network Scanner",
            font=("Segoe UI", 20, "bold"),
            bg=DARK_BG,
            fg=TEXT_PRIMARY
        )
        title_label.pack(side="left")
        
        # Current Connected WiFi Info Box
        self.connected_box = tk.Label(
            header_frame,
            text="Checking active connection...",
            font=("Segoe UI", 10, "bold"),
            bg=CARD_BG,
            fg=TEXT_SECONDARY,
            padx=12,
            pady=6,
            bd=0,
            relief="flat"
        )
        self.connected_box.pack(side="right")

    def _create_control_panel(self):
        """Creates control actions (Scan, Export, Refresh, Demo Mode)."""
        control_frame = tk.Frame(self.root, bg=DARK_BG, padx=20, pady=5)
        control_frame.pack(fill="x")
        
        # Left Actions Container
        left_actions = tk.Frame(control_frame, bg=DARK_BG)
        left_actions.pack(side="left", fill="y")
        
        # 1. Main Scan Button
        self.scan_btn = ModernButton(
            left_actions,
            text="Scan Networks",
            command=self.start_scan_thread,
            bg_color=ACCENT_COLOR,
            hover_color=ACCENT_HOVER
        )
        self.scan_btn.pack(side="left", padx=(0, 10))
        
        # 2. CSV Export Button
        self.export_btn = ModernButton(
            left_actions,
            text="Export CSV",
            command=self.export_csv,
            bg_color=HIGHLIGHT_BG,
            hover_color="#475569"
        )
        self.export_btn.pack(side="left")
        
        # Right Actions Container (Toggles)
        right_actions = tk.Frame(control_frame, bg=DARK_BG)
        right_actions.pack(side="right", fill="y")
        
        # Auto refresh variable
        self.auto_refresh_var = tk.BooleanVar(value=False)
        self.auto_refresh_cb = ttk.Checkbutton(
            right_actions,
            text="Auto-Refresh (10s)",
            variable=self.auto_refresh_var,
            command=self.on_auto_refresh_toggle,
            style='TCheckbutton'
        )
        self.auto_refresh_cb.pack(side="left", padx=15)
        
        # Demo/Mock Mode Variable
        self.demo_mode_var = tk.BooleanVar(value=False)
        self.demo_mode_cb = ttk.Checkbutton(
            right_actions,
            text="Demo / Mock Mode",
            variable=self.demo_mode_var,
            command=self.on_demo_mode_toggle,
            style='TCheckbutton'
        )
        self.demo_mode_cb.pack(side="left")

    def _create_search_panel(self):
        """Creates the text input search box to filter networks dynamically."""
        search_frame = tk.Frame(self.root, bg=DARK_BG, padx=20, pady=10)
        search_frame.pack(fill="x")
        
        self.search_box = SearchEntry(
            search_frame,
            placeholder="Search by SSID, Security, Band, MAC or Channel...",
            on_change_callback=self.filter_networks
        )
        self.search_box.pack(fill="x")

    def _create_table_panel(self):
        """Constructs the table grid using ttk.Treeview with scrollbars."""
        table_frame = tk.Frame(self.root, bg=DARK_BG, padx=20, pady=5)
        table_frame.pack(fill="both", expand=True)
        
        # Treeview Columns
        columns = ("SSID", "Signal", "Security", "Band", "Channel", "BSSID")
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            style="Treeview"
        )
        
        # Set Column Headers & width allocations
        col_configs = {
            "SSID": {"width": 200, "anchor": "w"},
            "Signal": {"width": 120, "anchor": "center"},
            "Security": {"width": 140, "anchor": "center"},
            "Band": {"width": 90, "anchor": "center"},
            "Channel": {"width": 70, "anchor": "center"},
            "BSSID": {"width": 130, "anchor": "center"}
        }
        
        for col, cfg in col_configs.items():
            self.tree.heading(col, text=col, command=lambda c=col: self.sort_by_column(c))
            self.tree.column(col, width=cfg["width"], anchor=cfg["anchor"])
            
        # Add scrollbars
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview, style="Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Tag styling for alternating row backgrounds & active state
        self.tree.tag_configure('evenrow', background='#1e293b') # CARD_BG
        self.tree.tag_configure('oddrow', background='#151f32')  # Darker offset
        self.tree.tag_configure('active', background=CONNECTED_GREEN, foreground='#ffffff')

    def _create_status_bar(self):
        """Draws the bottom status label bar."""
        self.status_frame = tk.Frame(self.root, bg=DARK_BG, bd=1, relief="flat", padx=20, pady=8)
        self.status_frame.pack(fill="x", side="bottom")
        
        self.status_label = tk.Label(
            self.status_frame,
            text="Ready",
            font=("Segoe UI", 9),
            bg=DARK_BG,
            fg=TEXT_SECONDARY,
            anchor="w"
        )
        self.status_label.pack(fill="x")

    # =====================================================================
    # SIGNAL BARS CONVERTER
    # =====================================================================
    
    def get_signal_bars(self, signal: int) -> str:
        """
        Translates a signal strength percentage into a beautiful unicode bar icon.
        """
        if signal >= 80:
            return "📶 ▂▄▆█"
        elif signal >= 60:
            return "📶 ▂▄▆▕"
        elif signal >= 40:
            return "📶 ▂▄▕▕"
        elif signal >= 20:
            return "📶 ▂▕▕▕"
        else:
            return "📶 ▕▕▕▕"

    # =====================================================================
    # CORE SCAN THREADING & REFRESH LOGIC
    # =====================================================================

    def start_scan_thread(self):
        """Triggers the scanning operation in a background thread to keep GUI responsive."""
        if self.is_scanning:
            return
            
        self.is_scanning = True
        self.scan_btn.config(state="disabled")
        
        # Start Loading spinner animation
        self.animate_loading(0)
        
        # Spawn execution thread
        threading.Thread(target=self._run_scan_task, daemon=True).start()

    def animate_loading(self, step=0):
        """Renders loading animation sequence on the status label."""
        if not self.is_scanning:
            return
        spinners = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        spinner = spinners[step % len(spinners)]
        self.status_label.config(
            text=f"Scanning nearby networks {spinner} Please wait...",
            fg="#60a5fa" # Light Blue
        )
        self.root.after(80, self.animate_loading, step + 1)

    def _run_scan_task(self):
        """Worker function for subprocess execution (Threaded)."""
        err_msg = ""
        networks = []
        
        # 1. Fetch connected network profile
        connected = get_connected_wifi()
        
        # 2. Run scans based on Mode Selection (Demo vs Hardware Scan)
        if self.demo_mode_var.get():
            time.sleep(1.0) # Simulate delay
            networks = get_mock_networks()
        else:
            networks, err_msg = scan_wifi_networks()
            
            # If scanning commands fail or return empty (disabled adapter/no permissions)
            if err_msg or not networks:
                # Store the error
                full_error = err_msg or "No networks detected. Physical WiFi adapter might be disabled."
                # Fallback to Mock Data to keep the GUI interactive, and set Demo Mode checkbox
                networks = get_mock_networks()
                err_msg = f"Hardware Scan Error ({full_error}). Loaded simulated fallback networks."
                
                # Update demo check box safely on GUI thread
                self.root.after(0, lambda: self.demo_mode_var.set(True))
                
        # Send results to main loop
        self.root.after(0, self._on_scan_complete, networks, connected, err_msg)

    def _on_scan_complete(self, networks: list[dict], connected: str, error_msg: str):
        """Process scanned results, update table entries and badges."""
        self.is_scanning = False
        self.scan_btn.config(state="normal")
        self.all_networks = networks
        self.connected_ssid = connected
        
        # Update Connection Badge Label
        if self.connected_ssid:
            self.connected_box.config(
                text=f" Connected: {self.connected_ssid} ",
                bg="#065f46", # Dark Emerald
                fg="#34d399"  # Bright Emerald
            )
            
            # Find and mark active network in our list
            for net in self.all_networks:
                if net['ssid'].lower() == self.connected_ssid.lower():
                    net['active'] = True
        else:
            self.connected_box.config(
                text=" Not Connected ",
                bg="#451a03", # Dark Amber
                fg="#fbbf24"  # Bright Amber
            )
            
        # Automatically sort results by signal strength (default behavior)
        self.all_networks.sort(key=lambda x: x.get('signal', 0), reverse=self.sort_descending)
        
        # Refresh treeview table list
        self.filter_networks()
        
        # Display Scan Status/Warnings
        if error_msg:
            self.status_label.config(text=error_msg, fg=WARNING_AMBER)
        else:
            self.status_label.config(
                text=f"Scan complete. Found {len(self.all_networks)} networks.",
                fg=TEXT_SECONDARY
            )

    # =====================================================================
    # SEARCH, FILTERING, SORTING
    # =====================================================================

    def filter_networks(self):
        """Renders treeview entries filtered by search query string."""
        query = self.search_box.get().lower().strip()
        
        # Clear existing table data
        self.tree.delete(*self.tree.get_children())
        
        row_idx = 0
        for net in self.all_networks:
            # Check search criteria matches SSID, Security, MAC (BSSID), Band or Channel
            matches_search = (
                not query or
                query in net['ssid'].lower() or
                query in net['security'].lower() or
                query in net['bssid'].lower() or
                query in net['band'].lower() or
                query in net['channel'].lower()
            )
            
            if matches_search:
                sig_val = net.get('signal', 0)
                sig_display = f"{self.get_signal_bars(sig_val)} ({sig_val}%)"
                
                # Check active connection state for styling
                is_active = net.get('active', False)
                if is_active:
                    tag = 'active'
                elif row_idx % 2 == 0:
                    tag = 'evenrow'
                else:
                    tag = 'oddrow'
                
                self.tree.insert(
                    '',
                    'end',
                    values=(
                        net['ssid'],
                        sig_display,
                        net['security'],
                        net['band'],
                        net['channel'],
                        net['bssid']
                    ),
                    tags=(tag,)
                )
                row_idx += 1

    def sort_by_column(self, col: str):
        """Sorts the table entries according to column selection."""
        # Toggle reverse state if sorting on same column
        if self.sort_column == col:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = col
            self.sort_descending = True # Reset default sorting to descending
            
        def get_sort_key(item):
            # Special case parsers for sorting
            if col == "Signal":
                return item.get('signal', 0)
            elif col == "Channel":
                try:
                    return int(item.get('channel', 0))
                except ValueError:
                    return 0
            else:
                return str(item.get(col.lower(), "")).lower()

        self.all_networks.sort(key=get_sort_key, reverse=self.sort_descending)
        
        # Re-render list
        self.filter_networks()
        
        # Indicate sorting column and direction in Status Bar
        direction = "▼" if self.sort_descending else "▲"
        self.status_label.config(
            text=f"Sorted by {col} {direction}",
            fg=TEXT_SECONDARY
        )

    # =====================================================================
    # ACTION HANDLERS & CALLBACKS
    # =====================================================================

    def on_auto_refresh_toggle(self):
        """Checkbox callback to control 10-seconds auto-refresh scheduler."""
        if self.auto_refresh_var.get():
            self.status_label.config(text="Auto-refresh enabled (10s)", fg=TEXT_SECONDARY)
            self.schedule_auto_refresh()
        else:
            self.status_label.config(text="Auto-refresh disabled", fg=TEXT_SECONDARY)
            if self.auto_refresh_after_id:
                self.root.after_cancel(self.auto_refresh_after_id)
                self.auto_refresh_after_id = None

    def schedule_auto_refresh(self):
        """Recurrent timer loop for auto scanning."""
        if self.auto_refresh_after_id:
            self.root.after_cancel(self.auto_refresh_after_id)
            self.auto_refresh_after_id = None
            
        if self.auto_refresh_var.get():
            if not self.is_scanning:
                self.start_scan_thread()
            # Register next trigger loop
            self.auto_refresh_after_id = self.root.after(10000, self.schedule_auto_refresh)

    def on_demo_mode_toggle(self):
        """Alerts the user of mode changes and refreshes table."""
        if self.demo_mode_var.get():
            self.status_label.config(text="Demo Mode enabled. Displaying simulated networks.", fg=WARNING_AMBER)
        else:
            self.status_label.config(text="Demo Mode disabled. Displaying physical network scans.", fg=TEXT_SECONDARY)
        self.start_scan_thread()

    def export_csv(self):
        """Exports the active list to a CSV spreadsheet file."""
        if not self.all_networks:
            messagebox.showwarning(
                "Export Warning",
                "No scanned network records found to write to CSV.",
                parent=self.root
            )
            return
            
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Spreadsheet", "*.csv"), ("All Files", "*.*")],
            title="Export Scanned Networks",
            initialfile="wifi_scan_results.csv",
            parent=self.root
        )
        
        if not file_path:
            return
            
        try:
            with open(file_path, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                # Header columns
                writer.writerow([
                    "SSID", "Signal Strength (%)", "Security Type", 
                    "Band", "Channel", "BSSID", "Radio Type", "Active Connected Connection"
                ])
                for net in self.all_networks:
                    writer.writerow([
                        net.get('ssid', ''),
                        f"{net.get('signal', 0)}%",
                        net.get('security', ''),
                        net.get('band', ''),
                        net.get('channel', ''),
                        net.get('bssid', ''),
                        net.get('radio', 'N/A'),
                        "Yes" if net.get('active', False) else "No"
                    ])
                    
            messagebox.showinfo(
                "Export Successful",
                f"Successfully exported {len(self.all_networks)} network profiles to:\n{file_path}",
                parent=self.root
            )
        except Exception as e:
            messagebox.showerror(
                "CSV Export Failed",
                f"An error occurred while saving the data:\n{e}",
                parent=self.root
            )


# =====================================================================
# SYSTEM MAIN ENTRYPOINT
# =====================================================================

def main():
    root = tk.Tk()
    app = WifiScannerApp(root)
    
    # Custom window exit handler to clean timers
    def on_exit():
        if app.auto_refresh_after_id:
            root.after_cancel(app.auto_refresh_after_id)
        root.destroy()
        
    root.protocol("WM_DELETE_WINDOW", on_exit)
    root.mainloop()

if __name__ == "__main__":
    main()
