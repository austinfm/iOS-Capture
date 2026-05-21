import os
import sys
import unittest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime, timedelta

# Ensure workspace is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ios_capture.orchestrator import (
    get_file_type_label,
    resolve_udid,
    scan_device_directory,
    silent_reconnect,
    async_main,
    check_windows_service,
    print_usbmuxd_diagnostics
)
from pymobiledevice3.exceptions import (
    ConnectionFailedToUsbmuxdError,
    ConnectionTerminatedError,
    NotPairedError,
    NotTrustedError,
    PairingDialogResponsePendingError,
    UserDeniedPairingError,
    PasswordRequiredError,
    LockdownError
)


class TestOrchestratorUnit(unittest.IsolatedAsyncioTestCase):

    def test_file_type_label(self):
        """Verify file extension to type mapping."""
        self.assertEqual(get_file_type_label("photo.jpg"), "image")
        self.assertEqual(get_file_type_label("PHOTO.JPEG"), "image")
        self.assertEqual(get_file_type_label("screenshot.png"), "image")
        self.assertEqual(get_file_type_label("live.heic"), "image")
        self.assertEqual(get_file_type_label("movie.mp4"), "video")
        self.assertEqual(get_file_type_label("clip.mov"), "video")
        self.assertEqual(get_file_type_label("document.pdf"), "file")
        self.assertEqual(get_file_type_label("data.json"), "file")

    @patch("ios_capture.orchestrator.list_devices", new_callable=AsyncMock)
    async def test_resolve_udid_no_devices(self, mock_list_devices):
        """Test resolve_udid when no iOS devices are connected."""
        mock_list_devices.return_value = []
        udid = await resolve_udid(None)
        self.assertIsNone(udid)

    @patch("ios_capture.orchestrator.list_devices", new_callable=AsyncMock)
    async def test_resolve_udid_single_device(self, mock_list_devices):
        """Test resolve_udid when exactly one device is connected."""
        mock_dev = MagicMock()
        mock_dev.serial = "12345678-ABCD-EF01-2345-6789ABCDEF01"
        mock_list_devices.return_value = [mock_dev]

        udid = await resolve_udid(None)
        self.assertEqual(udid, "12345678-ABCD-EF01-2345-6789ABCDEF01")

    @patch("ios_capture.orchestrator.list_devices", new_callable=AsyncMock)
    async def test_resolve_udid_multiple_devices(self, mock_list_devices):
        """Test resolve_udid when multiple devices are connected and no UDID arg is provided."""
        mock_dev1 = MagicMock()
        mock_dev1.serial = "UDID-1"
        mock_dev1.connection_type = "usb"
        mock_dev2 = MagicMock()
        mock_dev2.serial = "UDID-2"
        mock_dev2.connection_type = "wifi"
        mock_list_devices.return_value = [mock_dev1, mock_dev2]

        udid = await resolve_udid(None)
        self.assertIsNone(udid)

    @patch("ios_capture.orchestrator.list_devices", new_callable=AsyncMock)
    async def test_resolve_udid_requested_found(self, mock_list_devices):
        """Test resolve_udid when a specific UDID is requested and is in the list."""
        mock_dev1 = MagicMock()
        mock_dev1.serial = "UDID-1"
        mock_dev2 = MagicMock()
        mock_dev2.serial = "UDID-2"
        mock_list_devices.return_value = [mock_dev1, mock_dev2]

        udid = await resolve_udid("UDID-2")
        self.assertEqual(udid, "UDID-2")

    @patch("ios_capture.orchestrator.list_devices", new_callable=AsyncMock)
    async def test_resolve_udid_usbmuxd_error(self, mock_list_devices):
        """Test resolve_udid handles usbmuxd offline connection failure."""
        mock_list_devices.side_effect = ConnectionFailedToUsbmuxdError()
        udid = await resolve_udid(None)
        self.assertIsNone(udid)

    @patch("subprocess.run")
    def test_check_windows_service_running(self, mock_run):
        """Verify check_windows_service returns 'running' when service is running."""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "STATE              : 4  RUNNING"
        mock_run.return_value = mock_result

        status = check_windows_service()
        self.assertEqual(status, "running")

    @patch("subprocess.run")
    def test_check_windows_service_stopped(self, mock_run):
        """Verify check_windows_service returns 'stopped' when service is stopped."""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "STATE              : 1  STOPPED"
        mock_run.return_value = mock_result

        status = check_windows_service()
        self.assertEqual(status, "stopped")

    @patch("subprocess.run")
    def test_check_windows_service_not_installed(self, mock_run):
        """Verify check_windows_service returns 'not_installed' when service is missing."""
        mock_result = MagicMock()
        mock_result.returncode = 1
        mock_result.stdout = "1060: The specified service does not exist as an installed service."
        mock_run.return_value = mock_result

        status = check_windows_service()
        self.assertEqual(status, "not_installed")

    @patch("subprocess.run")
    def test_check_windows_service_error(self, mock_run):
        """Verify check_windows_service handles errors gracefully."""
        mock_run.side_effect = Exception("Subprocess failed")
        status = check_windows_service()
        self.assertEqual(status, "error")

    @patch("ios_capture.orchestrator.sys")
    @patch("ios_capture.orchestrator.check_windows_service")
    def test_print_usbmuxd_diagnostics_windows_running(self, mock_check, mock_sys):
        """Verify diagnostics print appropriate message for Windows (running)."""
        mock_sys.platform = "win32"
        mock_check.return_value = "running"
        with patch("builtins.print") as mock_print:
            print_usbmuxd_diagnostics()
            printed_text = "".join(call[0][0] for call in mock_print.call_args_list if call[0] and isinstance(call[0][0], str))
            self.assertIn("Windows", printed_text)
            self.assertIn("RUNNING", printed_text)

    @patch("ios_capture.orchestrator.sys")
    @patch("ios_capture.orchestrator.check_windows_service")
    def test_print_usbmuxd_diagnostics_windows_stopped(self, mock_check, mock_sys):
        """Verify diagnostics print appropriate message for Windows (stopped)."""
        mock_sys.platform = "win32"
        mock_check.return_value = "stopped"
        with patch("builtins.print") as mock_print:
            print_usbmuxd_diagnostics()
            printed_text = "".join(call[0][0] for call in mock_print.call_args_list if call[0] and isinstance(call[0][0], str))
            self.assertIn("Windows", printed_text)
            self.assertIn("STOPPED", printed_text)

    @patch("ios_capture.orchestrator.sys")
    @patch("ios_capture.orchestrator.check_windows_service")
    def test_print_usbmuxd_diagnostics_windows_not_installed(self, mock_check, mock_sys):
        """Verify diagnostics print appropriate message for Windows (not installed)."""
        mock_sys.platform = "win32"
        mock_check.return_value = "not_installed"
        with patch("builtins.print") as mock_print:
            print_usbmuxd_diagnostics()
            printed_text = "".join(call[0][0] for call in mock_print.call_args_list if call[0] and isinstance(call[0][0], str))
            self.assertIn("Windows", printed_text)
            self.assertIn("NOT INSTALLED", printed_text)

    @patch("ios_capture.orchestrator.sys")
    def test_print_usbmuxd_diagnostics_macos(self, mock_sys):
        """Verify diagnostics print appropriate message for macOS."""
        mock_sys.platform = "darwin"
        with patch("builtins.print") as mock_print:
            print_usbmuxd_diagnostics()
            printed_text = "".join(call[0][0] for call in mock_print.call_args_list if call[0] and isinstance(call[0][0], str))
            self.assertIn("macOS", printed_text)
            self.assertIn("launchctl", printed_text)

    @patch("ios_capture.orchestrator.sys")
    @patch("os.path.exists")
    def test_print_usbmuxd_diagnostics_linux_no_socket(self, mock_exists, mock_sys):
        """Verify diagnostics print appropriate message for Linux when socket is missing."""
        mock_sys.platform = "linux"
        mock_exists.return_value = False
        with patch("builtins.print") as mock_print:
            print_usbmuxd_diagnostics()
            printed_text = "".join(call[0][0] for call in mock_print.call_args_list if call[0] and isinstance(call[0][0], str))
            self.assertIn("Linux", printed_text)
            self.assertIn("socket (/var/run/usbmuxd) was not found", printed_text)

    async def test_scan_device_directory(self):
        """Verify scan_device_directory walks and returns stats for found files."""
        mock_afc = AsyncMock()

        # Mock walk
        async def mock_walk(directory):
            yield "/DCIM/100APPLE", [], ["IMG_0001.JPG", "IMG_0002.MOV"]

        mock_afc.walk = mock_walk

        # Mock stat
        stat_img = {"st_size": 1024, "st_mtime": datetime.now()}
        stat_mov = {"st_size": 51200, "st_mtime": datetime.now()}

        async def mock_stat(path):
            if "IMG_0001" in path:
                return stat_img
            return stat_mov

        mock_afc.stat = mock_stat

        found = await scan_device_directory(mock_afc, "/DCIM")
        self.assertEqual(len(found), 2)
        self.assertEqual(found["/DCIM/100APPLE/IMG_0001.JPG"], stat_img)
        self.assertEqual(found["/DCIM/100APPLE/IMG_0002.MOV"], stat_mov)

    @patch("ios_capture.orchestrator.create_using_usbmux", new_callable=AsyncMock)
    async def test_silent_reconnect_success(self, mock_create):
        """Verify silent_reconnect successfully returns lockdown client on connection recovery."""
        mock_lockdown = MagicMock()
        mock_lockdown.get_value.return_value = "Test iPhone"
        mock_create.return_value = mock_lockdown

        success, name, client = await silent_reconnect("UDID-123", max_retries=2, delay=0.01)
        self.assertTrue(success)
        self.assertEqual(name, "Test iPhone")
        self.assertEqual(client, mock_lockdown)

    @patch("ios_capture.orchestrator.create_using_usbmux", new_callable=AsyncMock)
    async def test_silent_reconnect_failure(self, mock_create):
        """Verify silent_reconnect handles complete reconnection timeouts."""
        mock_create.side_effect = Exception("Connection Refused")

        success, name, client = await silent_reconnect("UDID-123", max_retries=2, delay=0.01)
        self.assertFalse(success)
        self.assertIsNone(name)
        self.assertIsNone(client)


class TestOrchestratorLoop(unittest.IsolatedAsyncioTestCase):

    @patch("ios_capture.orchestrator.resolve_udid", new_callable=AsyncMock)
    @patch("ios_capture.orchestrator.create_using_usbmux", new_callable=AsyncMock)
    @patch("ios_capture.orchestrator.AfcService")
    @patch("ios_capture.orchestrator.scan_device_directory", new_callable=AsyncMock)
    @patch("asyncio.sleep", new_callable=AsyncMock)
    async def test_orchestrator_sync_loop_edge_cases(
        self, mock_sleep, mock_scan, mock_afc_class, mock_create, mock_resolve
    ):
        """Simulate orchestrator loop and verify file states (stable size, active write, old markers)."""
        # 1. Setup mock arguments
        mock_resolve.return_value = "MOCK-UDID"
        mock_lockdown = MagicMock()
        mock_create.return_value = mock_lockdown

        # Setup AFC context manager mock
        mock_afc = AsyncMock()
        mock_afc.exists.return_value = True
        mock_afc_class.return_value.__aenter__.return_value = mock_afc

        # Mock startup time
        startup_time = datetime.now()

        # Files to scan on first poll:
        # - File A: Created before startup (should be ignored / added directly to processed)
        # - File B: Created after startup, stable size (should be pulled)
        # - File C: Created after startup, active writing (size increases/changes, should not pull yet)
        file_a = "/DCIM/100APPLE/IMG_OLD.JPG"
        file_b = "/DCIM/100APPLE/IMG_NEW_STABLE.JPG"
        file_c = "/DCIM/100APPLE/IMG_NEW_WRITING.MOV"

        first_scan = {
            file_a: {"st_size": 2048, "st_mtime": startup_time - timedelta(minutes=5)},
            file_b: {"st_size": 1000, "st_mtime": startup_time + timedelta(seconds=5)},
            file_c: {"st_size": 500, "st_mtime": startup_time + timedelta(seconds=5)},
        }

        # Files to scan on second poll:
        # - File B: Size stable (1000 -> 1000) -> pulled
        # - File C: Size changed (500 -> 800) -> remains pending
        second_scan = {
            file_a: {"st_size": 2048, "st_mtime": startup_time - timedelta(minutes=5)},
            file_b: {"st_size": 1000, "st_mtime": startup_time + timedelta(seconds=5)},
            file_c: {"st_size": 800, "st_mtime": startup_time + timedelta(seconds=5)},
        }

        # Files to scan on third poll:
        # - File C: Size stable (800 -> 800) -> pulled
        third_scan = {
            file_a: {"st_size": 2048, "st_mtime": startup_time - timedelta(minutes=5)},
            file_b: {"st_size": 1000, "st_mtime": startup_time + timedelta(seconds=5)},
            file_c: {"st_size": 800, "st_mtime": startup_time + timedelta(seconds=5)},
        }

        scan_generator = iter([first_scan, second_scan, third_scan])

        async def mock_scan_func(afc, path):
            try:
                return next(scan_generator)
            except StopIteration:
                # Raise KeyboardInterrupt to break the infinite orchestrator loop cleanly
                raise KeyboardInterrupt()

        mock_scan.side_effect = mock_scan_func

        # Run async_main with custom test arguments
        test_args = [
            "--udid", "MOCK-UDID",
            "--output-dir", "test_captures_out",
            "--delete-on-device"
        ]

        with patch("sys.argv", ["orchestrator.py"] + test_args):
            try:
                await async_main()
            except KeyboardInterrupt:
                pass  # Clean exit from our mock loop

        # Verify that only files that stabilized were pulled
        # File B (IMG_NEW_STABLE.JPG) should be pulled (called with afc.pull)
        # File C (IMG_NEW_WRITING.MOV) should be pulled on its stable poll
        expected_output_path = os.path.abspath("test_captures_out")
        mock_afc.pull.assert_any_call(file_b, expected_output_path, progress_bar=False)
        mock_afc.pull.assert_any_call(file_c, expected_output_path, progress_bar=False)

        # File A (IMG_OLD.JPG) should NOT be pulled because it was created before startup
        for call_arg in mock_afc.pull.call_args_list:
            self.assertNotEqual(call_arg[0][0], file_a)

        # Deletion verification
        mock_afc.rm.assert_any_call(file_b)
        mock_afc.rm.assert_any_call(file_c)
        for call_arg in mock_afc.rm.call_args_list:
            self.assertNotEqual(call_arg[0][0], file_a)

        # Clean up output dir if created
        if os.path.exists("test_captures_out"):
            import shutil
            shutil.rmtree("test_captures_out")

    @patch("ios_capture.orchestrator.resolve_udid", new_callable=AsyncMock)
    @patch("ios_capture.orchestrator.create_using_usbmux", new_callable=AsyncMock)
    async def test_orchestrator_not_paired_error(self, mock_create, mock_resolve):
        """Verify that NotPairedError triggers the security pairing prompt and exit."""
        mock_resolve.return_value = "MOCK-UDID"
        mock_create.side_effect = NotPairedError("Device not paired mock error")

        with patch("sys.argv", ["orchestrator.py", "--udid", "MOCK-UDID"]):
            with self.assertRaises(SystemExit) as cm:
                await async_main()
            self.assertEqual(cm.exception.code, 1)

    @patch("ios_capture.orchestrator.resolve_udid", new_callable=AsyncMock)
    @patch("ios_capture.orchestrator.create_using_usbmux", new_callable=AsyncMock)
    async def test_orchestrator_lockdown_password_protected_error(self, mock_create, mock_resolve):
        """Verify that a LockdownError for password protection outputs locked device message and exits."""
        mock_resolve.return_value = "MOCK-UDID"
        mock_create.side_effect = LockdownError("PasswordProtected")

        with patch("sys.argv", ["orchestrator.py", "--udid", "MOCK-UDID"]):
            with self.assertRaises(SystemExit) as cm:
                await async_main()
            self.assertEqual(cm.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
