import os
import sys
import time
import asyncio
import argparse
import subprocess
import posixpath
import json
import socket
from datetime import datetime

# pymobiledevice3 imports
from pymobiledevice3.usbmux import list_devices
from pymobiledevice3.lockdown import create_using_tcp, create_using_usbmux, get_mobdev2_lockdowns
from pymobiledevice3.services.afc import AfcService
from pymobiledevice3.exceptions import (
    ConnectionFailedToUsbmuxdError,
    AfcFileNotFoundError,
    ConnectionTerminatedError,
    NotPairedError,
    NotTrustedError,
    PairingDialogResponsePendingError,
    UserDeniedPairingError,
    PasswordRequiredError,
    LockdownError
)


def get_file_type_label(filename: str) -> str:
    """Returns a label ('image', 'video', or 'file') based on extension."""
    ext = os.path.splitext(filename)[1].lower()
    if ext in ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.gif', '.tiff'):
        return "image"
    elif ext in ('.mp4', '.mkv', '.3gp', '.webm', '.mov', '.avi', '.m4v'):
        return "video"
    return "file"


CACHE_FILE = ".ip_cache.json"


async def safe_get_value(lockdown, key: str) -> str:
    """Helper to call get_value and handle both synchronous and asynchronous results."""
    val = lockdown.get_value(key=key)
    if asyncio.iscoroutine(val) or hasattr(val, "__await__"):
        return await val
    return val


def load_ip_cache() -> dict[str, dict]:
    """Loads the UDID -> IP and device metadata cache from disk."""
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_ip_cache(udid: str, ip: str, device_name: str):
    """Saves the IP address and metadata for the given UDID to the cache."""
    cache = load_ip_cache()
    cache[udid] = {
        "ip": ip,
        "device_name": device_name,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f, indent=4)
        print(f"[Cache] Saved IP {ip} for device '{device_name}' ({udid}) to {CACHE_FILE}")
    except Exception as e:
        print(f"[Cache] Failed to write cache file: {e}")


def resolve_device_name_ip(device_name: str) -> str | None:
    """Tries to resolve the device's mDNS name (DeviceName.local) to an IP address."""
    sanitized_name = "".join(c if c.isalnum() else "-" for c in device_name)
    while "--" in sanitized_name:
        sanitized_name = sanitized_name.replace("--", "-")
    sanitized_name = sanitized_name.strip("-")

    hostnames = [f"{sanitized_name}.local", f"{device_name}.local"]
    for hostname in hostnames:
        try:
            print(f"[Discovery] Attempting to resolve mDNS hostname '{hostname}'...")
            ip = socket.gethostbyname(hostname)
            if ip and not ip.startswith("127."):
                print(f"[Discovery] Resolved '{hostname}' to {ip}")
                return ip
        except Exception:
            pass
    return None


async def discover_device_ip(target_udid: str, timeout: float = 5.0) -> str | None:
    """Scans the local network via Bonjour to find the IP address of the target UDID."""
    print(f"[Discovery] Scanning local network via Bonjour to find IP address of device {target_udid} (timeout={timeout}s)...")
    try:
        async def scan():
            async for ip, lockdown in get_mobdev2_lockdowns():
                try:
                    dev_udid = lockdown.identifier
                except AttributeError:
                    try:
                        dev_udid = await safe_get_value(lockdown, "UniqueDeviceID")
                    except Exception:
                        continue
                if dev_udid == target_udid:
                    return ip
            return None

        return await asyncio.wait_for(scan(), timeout=timeout)
    except asyncio.TimeoutError:
        print("[Discovery] Bonjour network scan timed out.")
    except Exception as e:
        print(f"[Discovery] Bonjour scan failed: {e}")
    return None


def check_windows_service() -> str:
    """Checks the status of the Apple Mobile Device Service on Windows.
    Returns: 'running', 'stopped', 'not_installed', or 'error'.
    """
    try:
        # Check by service display/short name
        result = subprocess.run(
            ["sc", "query", "Apple Mobile Device Service"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0:
            if "RUNNING" in result.stdout.upper():
                return "running"
            elif "STOPPED" in result.stdout.upper():
                return "stopped"
        # If sc query display name fails, check the short service name
        result_short = subprocess.run(
            ["sc", "query", "AppleMobileDeviceService"],
            capture_output=True,
            text=True,
            check=False
        )
        if result_short.returncode == 0:
            if "RUNNING" in result_short.stdout.upper():
                return "running"
            elif "STOPPED" in result_short.stdout.upper():
                return "stopped"
            
        # Check if service does not exist (error 1060 is service does not exist)
        if "1060" in result.stdout or "1060" in result_short.stdout:
            return "not_installed"
            
        return "not_installed"
    except Exception:
        return "error"


def print_usbmuxd_diagnostics():
    """Prints a platform-specific diagnostic message when usbmuxd connection fails."""
    print("\n[Diagnostics] Connection to usbmuxd failed.")
    if sys.platform == "win32":
        print("Platform detected: Windows")
        status = check_windows_service()
        if status == "running":
            print("  -> Status: The 'Apple Mobile Device Service' is RUNNING.")
            print("  -> Troubleshooting:")
            print("     1. Your iOS device may be locked. Unlock it, unplug it, and plug it back in.")
            print("     2. Ensure you clicked 'Trust This Computer' on the iOS device and entered your passcode.")
            print("     3. Try a different USB port or cable (ensure it supports data transfer, not just power).")
        elif status == "stopped":
            print("  -> Status: The 'Apple Mobile Device Service' is installed but STOPPED.")
            print("  -> Troubleshooting:")
            print("     Start the service by opening PowerShell as Administrator and running:")
            print("       Restart-Service -Name \"Apple Mobile Device Service\"")
        elif status == "not_installed":
            print("  -> Status: The 'Apple Mobile Device Service' is NOT INSTALLED.")
            print("  -> Troubleshooting:")
            print("     You must install Apple's USB drivers by downloading iTunes or the Apple Devices app.")
            print("     Please install iTunes (from the Microsoft Store or Apple website) or the Apple Devices app,")
            print("     then restart your computer and try again.")
        else:
            print("  -> Status: Unknown driver status.")
            print("  -> Troubleshooting:")
            print("     Please ensure iTunes or the Apple Devices app is installed and running,")
            print("     and that the 'Apple Mobile Device Service' is started.")
    elif sys.platform == "darwin":
        print("Platform detected: macOS")
        print("  -> usbmuxd is a built-in system daemon on macOS.")
        print("  -> Troubleshooting:")
        print("     1. Unplug the iOS device, wait a few seconds, and plug it back in.")
        print("     2. Ensure the device is unlocked and you have accepted the 'Trust' prompt.")
        print("     3. If connection issues persist, restart the daemon by running:")
        print("          sudo launchctl kickstart -k system/com.apple.usbmuxd")
    else:
        print(f"Platform detected: {sys.platform} (Linux/Unix)")
        # Check if the usbmuxd socket exists
        socket_exists = os.path.exists("/var/run/usbmuxd")
        if not socket_exists:
            print("  -> Status: usbmuxd socket (/var/run/usbmuxd) was not found.")
            print("  -> Troubleshooting:")
            print("     The 'usbmuxd' daemon is not running or not installed.")
            print("     Install it using your package manager (e.g. 'sudo apt install usbmuxd')")
            print("     and start the service:")
            print("       sudo systemctl restart usbmuxd")
        else:
            print("  -> Status: usbmuxd socket exists, but connection failed.")
            print("  -> Troubleshooting:")
            print("     1. Unplug and replug the device.")
            print("     2. Ensure the device is unlocked and trusted.")
            print("     3. Restart the usbmuxd service:")
            print("       sudo systemctl restart usbmuxd")
    print()


async def resolve_udid(udid_arg: str | None) -> str | None:
    """Resolves the target device UDID."""
    try:
        devices = await list_devices()
    except ConnectionFailedToUsbmuxdError:
        print_usbmuxd_diagnostics()
        return None
    except Exception as e:
        print(f"[Error] Failed to query connected iOS devices: {e}")
        return None

    if udid_arg:
        # Check if requested UDID is connected
        for device in devices:
            if device.serial == udid_arg:
                return udid_arg
        print(f"[Warning] Requested UDID '{udid_arg}' not found in connected devices list.")
        print("Attempting to connect to it anyway...")
        return udid_arg

    # No UDID provided
    if not devices:
        print("[Discovery] No connected iOS devices found. Please connect your iOS device via USB (and make sure it is unlocked/trusted).")
        return None

    if len(devices) == 1:
        udid = devices[0].serial
        print(f"[Discovery] Found one connected iOS device: {udid}")
        return udid

    # Multiple devices
    print("[Discovery] Multiple connected iOS devices found:")
    for i, dev in enumerate(devices):
        conn_type = getattr(dev, "connection_type", "unknown")
        print(f"  [{i}] UDID: {dev.serial} (Connection: {conn_type})")
    print("\n[Error] Please specify a target device using the '--udid <UDID>' flag.")
    return None


async def scan_device_directory(afc: AfcService, device_dir: str) -> dict[str, dict]:
    """Recursively scans the device directory and returns a dictionary of file path -> stat."""
    found_files = {}
    try:
        async for root_dir, _, files in afc.walk(device_dir):
            for file in files:
                full_path = posixpath.join(root_dir, file)
                try:
                    file_stat = await afc.stat(full_path)
                    found_files[full_path] = file_stat
                except Exception:
                    continue
    except Exception:
        # Handle exceptions gracefully (e.g. if a folder is deleted during walk)
        pass
    return found_files


async def silent_reconnect(udid: str | None, ip_address: str | None = None, max_retries: int = 15, delay: int = 2) -> tuple[bool, str | None, any]:
    """Attempts to reconnect to the iOS device silently for 30 seconds."""
    if ip_address:
        print(f"[Fail-safe] Connection lost. Attempting silent reconnection to IP {ip_address} for 30 seconds...")
    else:
        print(f"[Fail-safe] Connection lost. Attempting silent reconnection to UDID {udid} for 30 seconds...")
    for attempt in range(max_retries):
        try:
            if ip_address:
                lockdown = await create_using_tcp(hostname=ip_address)
            else:
                lockdown = await create_using_usbmux(serial=udid)
            device_name = await safe_get_value(lockdown, "DeviceName")
            print(f"[Fail-safe] Reconnected successfully to device: {device_name}")
            return True, device_name, lockdown
        except Exception:
            pass
        await asyncio.sleep(delay)
    return False, None, None


def show_onboarding_guide():
    """Displays step-by-step instructions to set up iOS connection."""
    print("\n" + "=" * 55)
    print("  iOS WIRELESS SETUP - USB DISCOVERY")
    print("=" * 55 + "\n")
    print("We'll pair your iPhone/iPad and cache its IP address over USB.")
    print("This allows wireless capture in the future.\n")
    print("--- STEP 1: Connect via USB ---")
    print("  1. Plug your iOS device into this computer with a USB cable.")
    print("  2. Ensure the device is unlocked.\n")
    print("--- STEP 2: Trust This Computer ---")
    print("  1. If prompted on the device, tap 'Trust This Computer'.")
    print("  2. Enter your passcode on the device to confirm trust.\n")
    print("--- STEP 3: Wi-Fi subnet check ---")
    print("  1. Ensure both your computer and iOS device are connected")
    print("     to the same local Wi-Fi network.\n")


async def wait_for_usb_device(udid_arg: str | None = None) -> str:
    """Waits for an iOS device to be plugged in via USB/usbmuxd and returns its UDID."""
    print("[Discovery] Waiting for iOS device to be plugged in via USB...")
    while True:
        try:
            devices = await list_devices()
            if devices:
                if udid_arg:
                    for dev in devices:
                        if dev.serial == udid_arg:
                            return udid_arg
                else:
                    if len(devices) == 1:
                        udid = devices[0].serial
                        print(f"[Discovery] Found connected iOS device: {udid}")
                        return udid
                    else:
                        print("[Discovery] Multiple connected iOS devices found:")
                        for i, dev in enumerate(devices):
                            conn_type = getattr(dev, "connection_type", "unknown")
                            print(f"  [{i}] UDID: {dev.serial} (Connection: {conn_type})")
                        print("Please specify a target device using the '--udid <UDID>' flag.")
        except Exception:
            pass
        await asyncio.sleep(2)


def is_security_exception(e: Exception) -> bool:
    """Returns True if the exception is security-related (pairing, lock, trust)."""
    if isinstance(e, (NotPairedError, NotTrustedError, PairingDialogResponsePendingError, UserDeniedPairingError, PasswordRequiredError)):
        return True
    if isinstance(e, LockdownError):
        err_msg = str(e).lower()
        if "passwordprotected" in err_msg or "locked" in err_msg or "passcode" in err_msg:
            return True
    err_msg = str(e).lower()
    if "passwordprotected" in err_msg or "locked" in err_msg or "passcode" in err_msg or "not trusted" in err_msg or "not paired" in err_msg:
        return True
    return False


def handle_connection_exception(e: Exception):
    """Prints diagnostic and troubleshooting messages for connection failures and exits."""
    if isinstance(e, ConnectionFailedToUsbmuxdError):
        print_usbmuxd_diagnostics()
        sys.exit(1)
    elif isinstance(e, (NotPairedError, NotTrustedError, PairingDialogResponsePendingError, UserDeniedPairingError, PasswordRequiredError)):
        print("\n[Security Prompt] Device is not paired or trusted by this computer.")
        print("Please perform the following steps to establish connection:")
        print("  1. Unlock your iOS device and enter your passcode.")
        print("  2. If you see a 'Trust This Computer?' prompt, tap 'Trust'.")
        print("  3. Enter your passcode on the device again to confirm trust.")
        print(f"Details: {e}")
        sys.exit(1)
    elif isinstance(e, LockdownError):
        err_msg = str(e).lower()
        if "passwordprotected" in err_msg or "locked" in err_msg or "passcode" in err_msg:
            print("\n[Error] The iOS device is locked or passcode-protected.")
            print("Please unlock your iOS device and enter your passcode to allow connection.")
        else:
            print(f"\n[Error] Lockdown protocol error: {e}")
        sys.exit(1)
    else:
        err_msg = str(e).lower()
        if "passwordprotected" in err_msg or "locked" in err_msg or "passcode" in err_msg or "not trusted" in err_msg or "not paired" in err_msg:
            print("\n[Error] Connection blocked by device security.")
            print("Please unlock your iOS device, enter your passcode, and tap 'Trust' when prompted.")
        else:
            print(f"\n[Error] Failed to establish lockdown connection: {e}")
        sys.exit(1)


async def async_main():
    parser = argparse.ArgumentParser(description="iOS Image/Video Live-Sync Utility")
    parser.add_argument("--udid", "--serial", type=str, help="UDID (or serial number) of the target iOS device. Skips auto-discovery.")
    parser.add_argument("--ip", type=str, help="Connect directly to the iOS device via its IP address (Wi-Fi) bypassing usbmuxd discovery.")
    parser.add_argument("--poll-interval", type=int, default=3, help="Polling interval in seconds (default 3)")
    parser.add_argument("--delete-on-device", action="store_true", help="Delete source files from device after transfer to save storage")
    parser.add_argument("--output-dir", type=str, default=None, help="Directory to save pulled files (default: timestamped folder)")
    parser.add_argument("--device-dir", type=str, default="/DCIM", help="Directory on the iOS device to monitor (default: /DCIM)")
    parser.add_argument("--post-process", type=str, default=None, help="Path to a local Python script to run after the capture session ends")
    parser.add_argument("--type", type=str, choices=["all", "image", "video"], default="all", help="Media type to capture (all, image, video. default: all)")
    parser.add_argument("--dry-run", action="store_true", help="Preview the sync process without modifying the device or pulling files")
    parser.add_argument("--quiet", action="store_true", help="Silence polling, heartbeat, and stability logs")
    parser.add_argument("--clear-cache", action="store_true", help="Clear the cached device IP address(es) and exit")
    args = parser.parse_args()

    if args.clear_cache:
        if os.path.exists(CACHE_FILE):
            os.remove(CACHE_FILE)
            print(f"[Cache] Cleared IP cache ({CACHE_FILE}).")
        else:
            print("[Cache] No cache file found. Nothing to clear.")
        return

    # 1. Resolve device connection details
    udid = args.udid
    target_ip = args.ip
    lockdown = None

    if target_ip:
        # User specified IP explicitly
        print(f"[Orchestrator] Connecting directly to device over Wi-Fi at IP {target_ip}...")
        try:
            lockdown = await create_using_tcp(hostname=target_ip)
            try:
                udid = lockdown.udid
            except AttributeError:
                try:
                    udid = await safe_get_value(lockdown, "UniqueDeviceID")
                except Exception:
                    if not udid:
                        udid = "unknown"
        except Exception as e:
            handle_connection_exception(e)
    else:
        # Try Cache-First Flow
        cache = load_ip_cache()
        cached_ip = None
        cached_udid = None

        if udid:
            if udid in cache:
                cached_ip = cache[udid]["ip"]
                cached_udid = udid
        elif cache:
            if len(cache) == 1:
                cached_udid = list(cache.keys())[0]
                cached_ip = cache[cached_udid]["ip"]
            else:
                # Default to the most recently cached entry
                sorted_cache = sorted(cache.items(), key=lambda item: item[1].get("timestamp", ""), reverse=True)
                cached_udid = sorted_cache[0][0]
                cached_ip = sorted_cache[0][1]["ip"]
                print(f"[Discovery] Multiple devices in cache. Defaulting to cached IP {cached_ip} for '{sorted_cache[0][1].get('device_name', 'iOS Device')}' ({cached_udid}).")

        connected = False
        if cached_ip:
            print(f"[Orchestrator] Found cached IP {cached_ip} for device {cached_udid}. Attempting wireless connection...")
            try:
                lockdown = await create_using_tcp(hostname=cached_ip)
                udid = cached_udid
                target_ip = cached_ip
                connected = True
                print(f"[Orchestrator] Connected wirelessly to cached IP {cached_ip}.")
            except Exception as e:
                if is_security_exception(e):
                    handle_connection_exception(e)
                print(f"\n[!] Could not connect to cached IP {cached_ip}: {e}")
                print("You may be on a different network or the device IP changed.\n")
                try:
                    if sys.stdin.isatty():
                        choice = input("Attempt auto-discovery via USB? (y/n): ").strip().lower()
                    else:
                        choice = "y"
                except (KeyboardInterrupt, SystemExit):
                    sys.exit(0)
                except Exception:
                    choice = "y"

                if choice not in ('y', 'yes'):
                    print("Exiting.")
                    sys.exit(1)

        if not connected:
            # Check if any USB device is currently connected
            try:
                connected_devices = await list_devices()
            except Exception:
                connected_devices = []

            if not connected_devices:
                show_onboarding_guide()
                udid = await wait_for_usb_device(args.udid)
            else:
                udid = await resolve_udid(args.udid)
                if not udid:
                    sys.exit(1)

            # Establish USB connection first
            try:
                print(f"[Orchestrator] Connecting to device {udid} over USB...")
                lockdown = await create_using_usbmux(serial=udid)
            except Exception as e:
                handle_connection_exception(e)

            # Retrieve device name
            device_name = "iOS Device"
            try:
                device_name = await safe_get_value(lockdown, "DeviceName")
            except Exception:
                pass

            # Discover IP address over USB
            print(f"[Discovery] Resolving Wi-Fi IP for device '{device_name}' ({udid})...")
            resolved_ip = resolve_device_name_ip(device_name)
            if not resolved_ip:
                resolved_ip = await discover_device_ip(udid, timeout=4.0)

            if resolved_ip:
                save_ip_cache(udid, resolved_ip, device_name)
                print(f"[Discovery] Transitioning to wireless connection at {resolved_ip}...")
                try:
                    wireless_lockdown = await create_using_tcp(hostname=resolved_ip)
                    # Successful wireless connection! Close the USB connection and use wireless
                    lockdown = wireless_lockdown
                    target_ip = resolved_ip
                    print(f"[Discovery] Successfully connected wirelessly! You can unplug the USB cable now.")
                except Exception as wireless_err:
                    if is_security_exception(wireless_err):
                        handle_connection_exception(wireless_err)
                    print(f"[Discovery] Wireless connection failed: {wireless_err}")
                    print(f"[Discovery] Falling back to USB connection for this session.")
            else:
                print("[Discovery] Warning: Could not resolve device Wi-Fi IP address. Running session over USB.")

    # Get device name and info
    device_name = "iOS Device"
    try:
        device_name = await safe_get_value(lockdown, "DeviceName")
        product_version = await safe_get_value(lockdown, "ProductVersion")
        print(f"[Orchestrator] Connected to: {device_name} (iOS {product_version})")
    except Exception as e:
        print(f"[Orchestrator] Connected, but failed to fetch device details: {e}")


    # Determine output directory
    if args.output_dir:
        output_path = os.path.abspath(args.output_dir)
        os.makedirs(output_path, exist_ok=True)
        print(f"[Orchestrator] Output directory: {output_path}/")
    else:
        run_id = time.strftime("capture_%Y%m%d_%H%M%S")
        # Save default sessions inside a 'captures' subfolder to prevent working directory clutter
        output_path = os.path.abspath(os.path.join("captures", run_id))
        os.makedirs(output_path, exist_ok=True)
        print(f"[Orchestrator] Session folder: captures/{run_id}/")

    # Set temporal start marker
    start_time = datetime.now()
    print(f"[Orchestrator] Temporal marker set at system startup time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("[Orchestrator] Note: Only files created/modified after this time will be pulled.")

    processed_frames = set()
    pending_files = {}  # remote_path -> last_known_size

    if not args.quiet:
        print("[Orchestrator] System Live: Polling for new files...")

    try:
        while True:
            try:
                async with AfcService(lockdown) as afc:
                    if not await afc.exists(args.device_dir):
                        print(f"[Orchestrator] Directory '{args.device_dir}' does not exist on device.")
                        await asyncio.sleep(args.poll_interval)
                        continue

                    while True:
                        # Scan device files
                        found_files = await scan_device_directory(afc, args.device_dir)

                        # Clean up pending files no longer present
                        for pending_file in list(pending_files.keys()):
                            if pending_file not in found_files:
                                del pending_files[pending_file]

                        # Process files
                        for remote_file, file_stat in found_files.items():
                            if remote_file in processed_frames:
                                continue

                            # Check timestamp marker
                            mtime = file_stat.get("st_mtime")
                            if mtime and mtime < start_time:
                                # Old file, skip
                                processed_frames.add(remote_file)
                                continue

                            filename = posixpath.basename(remote_file)
                            file_type = get_file_type_label(filename)

                            # Filter type
                            if args.type != "all" and file_type != args.type:
                                continue

                            local_file = os.path.join(output_path, filename)
                            current_size = file_stat.get("st_size")
                            if current_size is None:
                                continue

                            if remote_file not in pending_files:
                                pending_files[remote_file] = current_size
                                if not args.quiet:
                                    print(f"[Orchestrator] New {file_type} detected: {remote_file} (waiting for file to write completely)")
                            else:
                                last_size = pending_files[remote_file]
                                if current_size == last_size:
                                    if current_size > 0:
                                        if args.dry_run:
                                            print(f"[Dry Run] Would pull {file_type}: {remote_file} -> {local_file}")
                                            processed_frames.add(remote_file)
                                            del pending_files[remote_file]
                                            if args.delete_on_device:
                                                print(f"[Dry Run] Would remove from device: {remote_file}")
                                        else:
                                            print(f"[Orchestrator] Pulling {file_type}: {remote_file} -> {local_file}")
                                            try:
                                                # Perform the pull
                                                await afc.pull(remote_file, output_path, progress_bar=False)
                                                print(f"[Orchestrator] Pull complete.")
                                                processed_frames.add(remote_file)
                                                del pending_files[remote_file]

                                                if args.delete_on_device:
                                                    print(f"[Orchestrator] Removing from device: {remote_file}")
                                                    await afc.rm(remote_file)
                                            except Exception as pull_err:
                                                print(f"[Error] Failed to pull {remote_file}: {pull_err}")
                                else:
                                    if not args.quiet:
                                        print(f"[Orchestrator] {file_type} is still writing (size: {current_size} bytes)...")
                                    pending_files[remote_file] = current_size

                        await asyncio.sleep(args.poll_interval)

            except (ConnectionTerminatedError, ConnectionResetError, asyncio.CancelledError) as conn_err:
                print(f"[Orchestrator] Connection lost: {conn_err}")
                reconnect_ip = target_ip
                if not reconnect_ip and udid:
                    cache = load_ip_cache()
                    if udid in cache:
                        reconnect_ip = cache[udid]["ip"]
                        print(f"[Fail-safe] Attempting reconnection using cached IP {reconnect_ip}...")
                success, device_name, new_lockdown = await silent_reconnect(udid, reconnect_ip)
                if success:
                    lockdown = new_lockdown
                    # Update target_ip if we successfully failed over to wireless
                    target_ip = reconnect_ip
                    continue
                else:
                    print("[CRITICAL ALERT] Reconnection timed out. Operator intervention required.")
                    break

    except KeyboardInterrupt:
        print("\n[Orchestrator] Monitoring stopped by operator.")
        if args.post_process:
            print(f"[Orchestrator] Running post-process: {args.post_process}")
            try:
                subprocess.run([sys.executable, args.post_process], check=True)
            except Exception as pe:
                print(f"[Error] Post-processing failed: {pe}")


def main():
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
