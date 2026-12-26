import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import system_monitor


class SystemMonitorTests(unittest.TestCase):
    def test_resources_reports_normalized_values(self):
        psutil = Mock()
        psutil.virtual_memory.return_value = SimpleNamespace(
            percent=42.0,
            total=16 * (1024 ** 3),
            available=8 * (1024 ** 3),
        )
        psutil.disk_usage.return_value = SimpleNamespace(
            total=100 * (1024 ** 3),
            free=25 * (1024 ** 3),
        )
        psutil.sensors_battery.return_value = SimpleNamespace(percent=73.2, power_plugged=True)
        psutil.cpu_percent.return_value = 12.5

        with patch.object(system_monitor, "_psutil", return_value=psutil):
            state = system_monitor.resources()

        self.assertEqual(state["cpu_percent"], 12.5)
        self.assertEqual(state["ram_percent"], 42.0)
        self.assertEqual(state["battery_percent"], 73)
        self.assertTrue(state["battery_charging"])

    def test_network_connected_handles_connection_failure(self):
        with patch.object(system_monitor.socket, "create_connection", side_effect=OSError("offline")):
            self.assertFalse(system_monitor.network_connected())


if __name__ == "__main__":
    unittest.main()
