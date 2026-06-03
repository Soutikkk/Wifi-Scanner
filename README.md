# 📡 WiFi Scanner
# (VibeCoded)

A modern, responsive, and gorgeous cross-platform Python desktop application for scanning nearby WiFi networks. It features a sleek dark mode design using Python's standard `tkinter` library.

---

## ✨ Features

- **Cross-Platform scanning**: Automatically handles OS commands for both **Windows** (`netsh wlan`) and **Linux** (`nmcli`).
- **Modern Dark UI**: A customized, premium dark-mode theme utilizing custom flat buttons, placeholder-enabled search fields, and styled tree views.
- **Smart Sorting**: Networks are automatically sorted descending by signal strength when loaded. You can also click column headers to toggle ascending/descending sorts.
- **Dynamic Search & Filtering**: Filter SSIDs, security types, channels, bands, or MAC addresses instantly as you type.
- **Unicode Signal Bars**: Visually represents signal strength using clear graphical unicode bars (`📶 ▂▄▆█`).
- **Connected WiFi Badge**: Automatically queries and highlights the network you are currently connected to in a clean status badge and marks it in the table list.
- **CSV Export**: Export scanned network profiles to a `.csv` file with a single click.
- **Auto-Refresh Mode**: Automatically re-runs scans every 10 seconds.
- **Graceful Error Fallback & Demo Mode**: If physical scanning commands fail (due to disabled adapters, missing location services, or elevation rules), the app will display a status warning and **automatically fall back to high-fidelity simulated networks** so you can still utilize searching, sorting, exporting, and auto-refresh features.

---

## 🛠️ Requirements & Installation

This application has **zero external dependencies** and runs directly using Python 3's built-in modules.

### Windows Installation
1. Ensure [Python 3](https://www.python.org/downloads/) is installed.
2. Clone this repository or download the files.
3. Open your terminal or Command Prompt, navigate to the folder, and run:
   ```cmd
   python wifi_scanner.py
   ```

### Linux Installation
1. Ensure Python 3 is installed along with Tkinter (on Debian/Ubuntu systems, Tkinter is packaged separately):
   ```bash
   sudo apt-get update
   sudo apt-get install python3-tk
   ```
2. Run the application:
   ```bash
   python3 wifi_scanner.py
   ```

---

## 🔒 Platform Troubleshooting (Windows & Linux Permissions)

Scanning WiFi networks via OS commands has safety restrictions implemented by modern operating systems:

### Windows Location Services & Admin Elevation
If you run a scan on Windows and see the following warning in your status bar:
> `Hardware Scan Error (Network shell commands need location permission...). Loaded simulated fallback networks.`

This is because Windows limits WLAN scanning. To enable live hardware scanning:
1. **Enable Location Services**:
   - Open **Settings** -> **Privacy & Security** -> **Location**.
   - Turn **Location services** to **On**.
2. **Run as Administrator**:
   - Open Command Prompt or PowerShell as **Administrator**.
   - Navigate to the folder and run `python wifi_scanner.py`.

### Linux (nmcli)
Make sure `network-manager` is installed and running. If `nmcli` returns permission errors, you may need to add your user to the `netdev` group or run the script using `sudo python3 wifi_scanner.py`.

---

## 📂 File Structure

```
WiFi Scanner/
│
├── wifi_scanner.py     # Main application file (GUI & backend)
├── requirements.txt    # Dependency documentation
└── README.md           # Application documentation
```

---

## ⚙️ How It Works (Technical Design)

1. **Non-blocking Threading**: Network scanning executes in a background thread (`threading.Thread`) so that the Tkinter main loop remains active and responsive.
2. **Micro-animations**: A unicode loading spinner (`⠋`, `⠙`, `⠹`) updates every 80ms while scanning is active.
3. **Tabular Data Slicing**: Rather than relying on simple splits (which break on SSIDs that contain spaces), the parsers measure character index offsets of headers in command outputs to slice tabular results perfectly.
4. **Band Detection**: Automatically maps channel indices to frequency bands (`1-14` -> `2.4 GHz`, `36-165` -> `5 GHz`, `182-233` -> `6 GHz`).
