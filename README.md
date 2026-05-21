# iOS Capture: Live Sync Utility

A lightweight, robust command-line tool to continuously sync new images, screenshots, and videos from an iOS device (iPhone/iPad) to a local development machine in real-time. 

Perfect for mobile testing, UX design workflows, collection of training data, or real-time screenshot analysis.

---

## Key Features

- **Automated Discovery**: Scan and automatically connect to your iOS device via USB or Wi-Fi.
- **Wireless Live-Sync**: Supports connecting and polling wirelessly over your local Wi-Fi network (once Wi-Fi sync is enabled in iTunes/Finder).
- **Fail-Safe Reconnection**: Automatically monitors connectivity and attempts to reconnect silently for up to 30 seconds if the connection drops.
- **File Stability Protection**: Checks remote file sizes sequentially, ensuring a photo or video is fully written on the device before pulling it (prevents corrupted half-written transfers).
- **Temporal Marker**: Uses the session startup time as an anchor marker to ensure only images/videos captured *after* starting the utility are pulled.
- **Post-processing Hooks**: Trigger a custom Python script automatically when the capture session ends (e.g., to batch crop, rename, upload, or process the images).
- **Cross-Platform & Pure Python**: Run on Windows via `.bat` wrapper or macOS/Linux via `.sh` shell script. Powered by `pymobiledevice3`, a pure-Python implementation of lockdown and AFC protocols. This eliminates compilation issues, native C-library dependencies (like `libimobiledevice`), or platform-specific wheel compilation errors across Intel/Apple Silicon macOS, Windows, and Linux.

---

## Prerequisites

1. **Python 3**: Ensure Python 3 is installed on your computer.
2. **Apple Connection Services (usbmuxd)**:
   This utility communicates with iOS devices via the native Apple File Conduit (AFC) protocol, which runs on top of `usbmuxd`.
   - **Cross-Platform**: This tool operates cross-platform via pure Python reverse-engineered protocols (`pymobiledevice3`). It **does not require macOS or proprietary Apple tools** like Xcode command-line tools, `xcrun`, or `instruments`. It works natively on Windows, Linux, and macOS.
   - **Windows**: Install **iTunes** or the **Apple Devices** app from the Microsoft Store. This automatically installs the necessary Apple Mobile Device Support background service.
   - **macOS**: Built-in; no extra installation needed.
   - **Linux**: Install usbmuxd via your package manager (e.g., `sudo apt install usbmuxd libimobiledevice-utils`).

---

## Step-by-Step Device Setup

Before running the tool for the first time, configure your iOS device:

1. **Connect & Trust**:
   - **Unlock**: Unlock your iPhone or iPad before connecting it to your computer.
   - **Plug in**: Connect the iOS device to your computer using a reliable, data-capable USB cable.
   - **Trust Prompt**: Look at your device screen. You should see a dialog box saying **"Trust This Computer?"**.
   - **Select Trust**: Tap **Trust** on the prompt.
   - **Enter Passcode**: You will be prompted to enter your device passcode on the screen of your iPhone/iPad to authorize the pairing connection.
   - **Verify Lockdown state**: If the trust dialog does not pop up, check that the cable is a data cable, or try unplugging and plugging the device back in.
   - **Reset Trust (Optional)**: If you accidentally tapped "Don't Trust", unplug the device and reconnect it. If pairing is broken, you can reset all pairings on your iOS device by going to **Settings > General > Transfer or Reset [Device] > Reset > Reset Location & Privacy**.
2. **Enable Wi-Fi Sync (Optional for wireless)**:
   - **Windows (iTunes)**: Select your device icon in iTunes, go to the **Summary** tab, check **"Sync with this iPhone over Wi-Fi"**, and click **Apply**.
   - **macOS (Finder)**: Select your device in the Finder sidebar, check **"Show this iPhone when on Wi-Fi"** under the **General** tab, and click **Apply**.
3. **Enable Developer Mode (iOS 16+)**:
   - Go to **Settings > Privacy & Security** on your iOS device.
   - Scroll down to find **Developer Mode** and toggle it **ON**.
   - Restart your device when prompted.
   - After restarting, unlock your device and tap **Turn On** on the popup, then enter your passcode.
4. **Connect to Wi-Fi**:
   - Ensure both your computer and your iOS device are connected to the same local Wi-Fi network.
5. **Get Device IP Address (Optional for direct IP connection)**:
   - On your iOS device, open **Settings > Wi-Fi**.
   - Tap the blue info icon (**ⓘ**) next to the connected network.
   - Note down the **IP Address** (e.g., `192.168.1.15`).

---

## Automatic Wi-Fi Caching & Wireless Sync

iOS Capture features an **ADB-style caching and wireless transition workflow**. You only need to plug in your device via USB once to pair and cache its Wi-Fi IP address, and subsequent runs will automatically connect wirelessly over your local network:

1. **First-Time Setup (USB Caching)**:
   - Make sure your host computer and iOS device are connected to the same Wi-Fi network.
   - Plug in your iOS device via USB, unlock it, and accept the **"Trust This Computer"** prompt.
   - Run the script (e.g., `start_capture.bat`).
   - The script will automatically connect over USB, resolve the device's local Wi-Fi IP address (via mDNS and Bonjour), save it to `.ip_cache.json` in the root folder, and transition the active session wirelessly. Once you see the message `[Discovery] Successfully connected wirelessly! You can unplug the USB cable now.`, you can safely disconnect the USB cable and continue syncing wirelessly.
2. **Subsequent Runs (Wireless Caching Fallback)**:
   - Simply run the script *without* the USB cable connected.
   - The script automatically checks `.ip_cache.json` for a cached IP address, attempts to establish a wireless connection to it, and starts live syncing.
3. **Automatic Re-Discovery**:
   - If your device's IP address changes (e.g., due to DHCP renewal or moving to a different subnet) and the wireless connection to the cached IP fails, the script will notify you and ask if you want to attempt auto-discovery over USB.
   - Simply plug the device back in via USB to automatically update the cache and reconnect.

---

## How to Run

### Option A: Interactive / Guided Setup (Recommended)

Just run the wrapper script for your OS. It will check for Python, set up a virtual environment, install dependencies, and run the capture tool automatically:

- **Windows**:
  Double-click `start_capture.bat` or run in terminal:
  ```cmd
  start_capture.bat
  ```
- **macOS / Linux**:
  Make the shell script executable and run:
  ```bash
  chmod +x start_capture.sh
  ./start_capture.sh
  ```

### Option B: Advanced CLI Usage (Direct Python Execution)

You can run the module directly from your virtual environment with specific command-line arguments to customize your capture flow:

```bash
.venv/bin/python -m ios_capture.orchestrator [FLAGS]
```
*(On Windows: `.venv\Scripts\python.exe -m ios_capture.orchestrator [FLAGS]`)*

#### Available Flags

| Flag | Type | Description |
| :--- | :--- | :--- |
| `--udid <UDID>` / `--serial <SERIAL>` | String | Target a specific connected iOS device by its Unique Device Identifier (UDID) or serial number. Skips auto-discovery. |
| `--ip <IP>` | String | Connect directly to the iOS device via its local IP address (Wi-Fi) bypassing usbmuxd discovery. |
| `--poll-interval <SEC>` | Integer | Set how frequently (in seconds) the script checks for new files. Default: `3` seconds. |
| `--delete-on-device` | Flag | Deletes source images/videos from the device after successfully pulling them to save phone storage. |
| `--output-dir <PATH>` | String | Save pulled files to a local computer folder. If omitted, files are saved in a timestamped folder nested under `captures/` (e.g. `captures/capture_YYYYMMDD_HHMMSS/`). |
| `--device-dir <PATH>` | String | Directory path on the iOS device to monitor. Default: `/DCIM`. |
| `--post-process <PATH>` | String | Path to a local Python script to execute when capture ends (e.g., when you hit `Ctrl+C`). |
| `--type <TYPE>` | Choice | Restrict capture to specific media types. Options: `all` (default), `image`, `video`. |
| `--dry-run` | Flag | Run in simulation mode: prints what would be pulled or deleted but makes no changes to the device or local filesystem. |
| `--quiet` | Flag | Run in quiet mode: silences periodic polling status and heartbeat logs, printing only transfer operations and errors. |
| `--clear-cache` | Flag | Delete the cached device IP address(es) from `.ip_cache.json` and exit. Useful when your device has a new IP or you want to force a fresh USB discovery on the next run. |

---

## Example Custom Workflows

### Sync Videos Only
To capture only videos (e.g., MOV/MP4 files) and silence periodic heartbeats:
```bash
start_capture.bat --type video --quiet
```

### Dry Run Sync Preview
To check what files would be copied and deleted from your device without actually transferring them:
```bash
start_capture.bat --dry-run --delete-on-device
```

### Auto-Delete Captured Files from Phone
If you are doing high-volume capturing and don't want to fill your device's internal storage, enable auto-deletion:
```bash
start_capture.bat --delete-on-device
```

### Run Custom Post-Processing
Let's say you have a script called `process_images.py` that uploads or converts your files. You can configure the capture tool to trigger it automatically on exit:
```bash
start_capture.bat --post-process process_images.py
```


---

## Security & Best Practices

When using iOS Capture, keep the following security considerations in mind:

### 1. Device Pairing & Trust Records
- **Lockdown Trust**: To communicate with the iOS device, you must unlock it and tap **Trust** when connected via USB. This creates a secure, encrypted pairing record on your host computer.
- **Access Control**: Keep your host computer secure. Anyone with access to your host machine's pairing records could potentially access the device's AFC filesystem wirelessly if Wi-Fi sync is enabled.
- **Keys & Certificates Isolation**: This utility does **not** store, copy, or write cryptographic certificates, private keys, or `.plist` pairing records within the project workspace or repository. Handshaking is delegated entirely to system services (e.g. `%ProgramData%\Apple\Lockdown` on Windows, `/var/db/lockdown` on macOS, and `/var/lib/lockdown` on Linux).
- **Revoking Trust**: You can revoke all pairings from your iOS device at any time by going to **Settings > General > Transfer or Reset [Device] > Reset > Reset Location & Privacy**.

### 2. Sideloading-Free & Agentless Design
- **No Developer Certificates Required**: Unlike debuggers that automate the installation/sideloading of test apps, this tool is entirely **agentless**. It relies strictly on the native, built-in iOS **Apple File Conduit (AFC)** daemon. 
- **Zero Profile Risk**: Because the tool does not install custom apps or agents, it does not require, handle, or store Apple Developer Profiles, private code signing certificates, or provisioning profiles, eliminating the risk of developer certificate abuse or private signing key exposure.

### 3. Wi-Fi Sync on Trusted Networks
- **Trusted Networks Only**: Only enable and use Wi-Fi sync on trusted local networks (e.g., your home or private office). **Never** run Wi-Fi sync on public or untrusted Wi-Fi networks (such as coffee shops or airports).
- **Physical USB Connection**: When connecting via USB, do not leave your phone unlocked and unattended in public places.

---

## Troubleshooting

- **"Failed to connect to usbmuxd"**:
  - Unlike ADB, which manages its own server lifecycle, iOS connectivity relies on `usbmuxd`, which can occasionally lock up (especially on non-macOS hosts).
  - **To restart the usbmuxd daemon**:
    - **Windows**: Open PowerShell as Administrator and run `Restart-Service -Name "Apple Mobile Device Service"`. Alternatively, open `services.msc`, select **Apple Mobile Device Service**, and click **Restart**.
    - **macOS**: Run `sudo launchctl kickstart -k system/com.apple.usbmuxd`.
    - **Linux**: Run `sudo systemctl restart usbmuxd` (or `sudo service usbmuxd restart`).
  - Make sure iTunes or the Apple Devices app is installed (on Windows) or `usbmuxd` is installed via your package manager (on Linux).
- **No device found / connection fails**:
  - Make sure the iOS device is unlocked, connected via a data-capable cable, and that you have clicked **Trust** on the device.
- **Connection drops or is unstable over Wi-Fi**:
  - Keep the phone close to your Wi-Fi router.
  - Some corporate Wi-Fi networks block device-to-device communication (AP Isolation). If this is the case, consider hosting a mobile hotspot from your computer or phone and connecting both devices to it.
  - **Using direct IP connection**: If Bonjour/usbmuxd fails to discover your device over Wi-Fi, try connecting directly to its IP address:
    ```bash
    start_capture.bat --ip 192.168.1.15
    ```
    Ensure the device has been paired via USB to this machine at least once beforehand.
- **Device IP changed / stale cache**:
  - If the tool tries to connect to an old cached IP (e.g., after a DHCP renewal or network change), clear the cache and let it re-discover over USB:
    ```bash
    start_capture.bat --clear-cache
    ```
    Then plug in the device via USB and run again to rebuild the cache with the new IP.
