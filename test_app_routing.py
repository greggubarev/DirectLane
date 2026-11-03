import socket
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pydivert.consts import Direction
from pydivert.packet import Packet

import app_routing
from packet_router import PacketRouter


def tcp_packet(source, destination, source_port, destination_port, direction):
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 40, 1, 0, 64, 6, 0,
                     socket.inet_aton(source), socket.inet_aton(destination))
    tcp = struct.pack("!HHIIHHHH", source_port, destination_port, 1, 0, 0x5002, 65535, 0, 0)
    return Packet(ip + tcp, interface=99, direction=direction)


def tcp6_packet(source, destination, source_port, destination_port, direction):
    ip = struct.pack("!IHBB16s16s", 6 << 28, 20, 6, 64,
                     socket.inet_pton(socket.AF_INET6, source),
                     socket.inet_pton(socket.AF_INET6, destination))
    tcp = struct.pack("!HHIIHHHH", source_port, destination_port, 1, 0, 0x5002, 65535, 0, 0)
    return Packet(ip + tcp, interface=99, direction=direction)


class ApplicationRoutingTests(unittest.TestCase):
    def test_running_programs_group_by_executable(self):
        records = [
            {"Name": "browser.exe", "ProcessId": 12, "ExecutablePath": "C:\\Apps\\browser.exe", "MainWindowTitle": ""},
            {"Name": "browser.exe", "ProcessId": 13, "ExecutablePath": "C:\\Apps\\BROWSER.exe", "MainWindowTitle": "Browser"},
            {"Name": "worker.exe", "ProcessId": 14, "ExecutablePath": "C:\\Apps\\worker.exe", "MainWindowTitle": ""},
        ]
        rows = app_routing.group_running_programs(records)
        self.assertEqual([row["name"] for row in rows], ["browser.exe", "worker.exe"])
        self.assertEqual(rows[0]["pids"], [12, 13])

    def test_add_remove_preserves_rule_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "Browser.exe"
            exe.write_bytes(b"MZ")
            state = {}
            app_routing.add_app(state, str(exe))
            rule_id = state["apps"][str(exe)]
            app_routing.add_app(state, str(exe))
            self.assertEqual(state["apps"][str(exe)], rule_id)
            app_routing.remove_app(state, str(exe))
            self.assertFalse(state["apps"])

    def test_router_changes_only_selected_flow_and_restores_reply(self):
        router = PacketRouter()
        router.programs = {"c:\\apps\\browser.exe"}
        router.interface_index = 14
        router.interface_ip = "192.168.0.78"
        router.port_owners[(6, 50000)] = 123
        router.port_owners[(6, 50001)] = 124
        with patch.object(router, "_path_for", side_effect=lambda pid: "c:\\apps\\browser.exe" if pid == 123 else "c:\\apps\\other.exe"):
            outbound = tcp_packet("10.8.0.2", "1.1.1.1", 50000, 443, Direction.OUTBOUND)
            router._rewrite(outbound)
            self.assertEqual(outbound.src_addr, "192.168.0.78")
            self.assertEqual(outbound.interface[0], 14)
            unrelated = tcp_packet("10.8.0.2", "1.1.1.1", 50001, 443, Direction.OUTBOUND)
            router._rewrite(unrelated)
            self.assertEqual(unrelated.src_addr, "10.8.0.2")
            reply = tcp_packet("1.1.1.1", "192.168.0.78", 443, 50000, Direction.INBOUND)
            router._rewrite(reply)
            self.assertEqual(reply.dst_addr, "10.8.0.2")
            self.assertEqual(reply.interface[0], 99)

    def test_sync_configures_in_process_router(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "Browser.exe"
            exe.write_bytes(b"MZ")
            snapshot = {"interface_index": 14, "interface_ip": "192.168.0.78"}
            with patch.object(app_routing.ROUTER, "configure") as configure:
                app_routing.sync_rules({"apps": {str(exe): "id"}}, snapshot)
            configure.assert_called_once_with({str(exe): "id"}, 14, "192.168.0.78", None)

    def test_ipv6_flow_uses_physical_address_and_restores_original(self):
        router = PacketRouter()
        router.programs = {"c:\\apps\\browser.exe"}
        router.interface_index = 14
        router.interface_ip6 = "2a00:1e88:76d9:d401:f21a:dc09:c0eb:2499"
        router.port_owners[(6, 50002)] = 123
        with patch.object(router, "_path_for", return_value="c:\\apps\\browser.exe"):
            outgoing = tcp6_packet("2001:4860::1", "2606:4700:4700::1111", 50002, 443, Direction.OUTBOUND)
            router._rewrite(outgoing)
            self.assertEqual(outgoing.src_addr, router.interface_ip6)
            self.assertEqual(outgoing.interface[0], 14)
            incoming = tcp6_packet("2606:4700:4700::1111", router.interface_ip6, 443, 50002, Direction.INBOUND)
            router._rewrite(incoming)
            self.assertEqual(incoming.dst_addr, "2001:4860::1")
            self.assertEqual(incoming.interface[0], 99)

    def test_enabling_app_resets_only_its_existing_vpn_tcp_connections(self):
        router = PacketRouter()
        router.interface_ip = "192.168.0.78"
        selected = "c:\\apps\\browser.exe"
        connections = [
            SimpleNamespace(pid=123, status="ESTABLISHED",
                            laddr=SimpleNamespace(ip="10.8.0.2", port=50000),
                            raddr=SimpleNamespace(ip="1.1.1.1", port=443)),
            SimpleNamespace(pid=124, status="ESTABLISHED",
                            laddr=SimpleNamespace(ip="10.8.0.2", port=50001),
                            raddr=SimpleNamespace(ip="1.1.1.1", port=443)),
            SimpleNamespace(pid=123, status="ESTABLISHED",
                            laddr=SimpleNamespace(ip="192.168.0.78", port=50002),
                            raddr=SimpleNamespace(ip="1.1.1.1", port=443)),
        ]
        with (patch("packet_router.psutil.net_connections", return_value=connections),
              patch.object(router, "_path_for", side_effect=lambda pid: selected if pid == 123 else "other.exe"),
              patch("packet_router.ctypes.WinDLL") as dll):
            dll.return_value.SetTcpEntry.return_value = 0
            router._reset_existing_tcp({selected})
            self.assertEqual(dll.return_value.SetTcpEntry.call_count, 1)
            self.assertEqual(router.stats["connections_reset"], 1)


if __name__ == "__main__":
    unittest.main()
