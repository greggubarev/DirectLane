"""In-process IPv4 routing for selected Windows executables."""

import ipaddress
import ctypes
from collections import Counter
from pathlib import Path
import socket
import threading
import time

import psutil
import pydivert
from pydivert.consts import Flag, Layer


class _TcpRow(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulong) for name in
                ("state", "local_ip", "local_port", "remote_ip", "remote_port")]


class PacketRouter:
    def __init__(self):
        self.lock = threading.RLock()
        self.programs = set()
        self.interface_index = None
        self.interface_ip = None
        self.interface_ip6 = None
        self.port_owners = {}
        self.process_paths = {}
        self.nat = {}
        self.reverse = {}
        self.fragments = {}
        self.network = None
        self.socket = None
        self.last_error = None
        self.stats = Counter()
        self.last_prune = 0

    def configure(self, programs, interface_index, interface_ip, interface_ip6=None, reconnect=False):
        paths = {str(Path(path).resolve()).casefold() for path in programs}
        ipaddress.IPv4Address(interface_ip)
        if interface_ip6:
            ipaddress.IPv6Address(interface_ip6)
        with self.lock:
            adapter_changed = (interface_index != self.interface_index or
                               interface_ip != self.interface_ip or interface_ip6 != self.interface_ip6)
            newly_selected = paths - self.programs
            if adapter_changed and self.network is not None:
                self.stop()
            changed = paths != self.programs or adapter_changed
            self.programs = paths
            self.interface_index = int(interface_index)
            self.interface_ip = interface_ip
            self.interface_ip6 = interface_ip6
            if changed:
                self.nat.clear()
                self.reverse.clear()
                self.fragments.clear()
            if not paths:
                self.stop()
                return
            if self.network is not None:
                if newly_selected or reconnect:
                    self._reset_existing_tcp(paths if reconnect else newly_selected)
                return
            self.last_error = None
            # Socket events carry the PID; network packets alone do not.
            socket_handle = pydivert.WinDivert("tcp or udp", layer=Layer.SOCKET,
                                              flags=Flag.SNIFF | Flag.RECV_ONLY)
            socket_handle.open()
            try:
                address = ipaddress.IPv4Address(interface_ip)
                inbound = f"(ip and ip.DstAddr == {address})"
                if interface_ip6:
                    inbound += f" or (ipv6 and ipv6.DstAddr == {ipaddress.IPv6Address(interface_ip6)})"
                network_filter = ("(ip or ipv6) and (tcp or udp) and "
                                  f"(outbound or (inbound and ({inbound})))")
                network_handle = pydivert.WinDivert(network_filter, layer=Layer.NETWORK)
                network_handle.open()
            except Exception:
                socket_handle.close()
                raise
            self.socket = socket_handle
            self.network = network_handle
            threading.Thread(target=self._watch_sockets, daemon=True, name="DirectLane sockets").start()
            threading.Thread(target=self._route_packets, daemon=True, name="DirectLane packets").start()
            self._reset_existing_tcp(paths)

    def _reset_existing_tcp(self, selected):
        """Make already running apps reconnect after their bypass rule is enabled."""
        set_entry = ctypes.WinDLL("iphlpapi").SetTcpEntry
        set_entry.argtypes = (ctypes.POINTER(_TcpRow),)
        set_entry.restype = ctypes.c_ulong
        try:
            connections = psutil.net_connections(kind="tcp4")
        except (psutil.Error, OSError) as exc:
            self.last_error = str(exc)
            return
        for conn in connections:
            if (not conn.pid or conn.status != psutil.CONN_ESTABLISHED or
                    not conn.laddr or not conn.raddr or
                    conn.laddr.ip == self.interface_ip or
                    not ipaddress.ip_address(conn.raddr.ip).is_global or
                    self._path_for(conn.pid) not in selected):
                continue
            row = _TcpRow(12,
                          int.from_bytes(socket.inet_aton(conn.laddr.ip), "little"),
                          socket.htons(conn.laddr.port),
                          int.from_bytes(socket.inet_aton(conn.raddr.ip), "little"),
                          socket.htons(conn.raddr.port))
            error = set_entry(ctypes.byref(row))
            if error == 0:
                self.stats["connections_reset"] += 1
            else:
                self.stats["connection_reset_errors"] += 1
                self.last_error = f"SetTcpEntry failed: {error}"

    def stop(self):
        with self.lock:
            for handle in (self.network, self.socket):
                if handle is not None and handle.is_open:
                    handle.close()
            self.network = None
            self.socket = None
            self.nat.clear()
            self.reverse.clear()
            self.fragments.clear()

    def _path_for(self, pid):
        now = time.monotonic()
        cached = self.process_paths.get(pid)
        if cached and cached[1] > now:
            return cached[0]
        try:
            path = psutil.Process(pid).exe().casefold()
        except (psutil.Error, OSError):
            path = ""
        self.process_paths[pid] = (path, now + 10)
        return path

    def _watch_sockets(self):
        handle = self.socket
        try:
            while handle is not None and handle.is_open:
                try:
                    event = handle.recv(timeout=0.5)
                except TimeoutError:
                    continue
                info = event.socket
                self.stats["socket_events"] += 1
                if info is None or not info.LocalPort or info.Protocol not in (6, 17):
                    continue
                key = (int(info.Protocol), int(info.LocalPort))
                with self.lock:
                    if event.event == 4:  # CLOSE
                        if self.port_owners.get(key) == int(info.ProcessId):
                            self.port_owners.pop(key, None)
                    else:
                        self.port_owners[key] = int(info.ProcessId)
        except Exception as exc:
            if handle.is_open:
                self.last_error = str(exc)
                self.stop()

    def _fallback_owner(self, proto, port):
        kind = "tcp" if proto == 6 else "udp"
        try:
            for item in psutil.net_connections(kind=kind):
                if item.laddr and item.laddr.port == port and item.pid:
                    self.port_owners[(proto, port)] = item.pid
                    return item.pid
        except (psutil.Error, OSError):
            pass
        return None

    def _route_packets(self):
        handle = self.network
        try:
            while handle is not None and handle.is_open:
                try:
                    packet = handle.recv(timeout=0.5)
                except TimeoutError:
                    continue
                try:
                    send = True
                    send = self._rewrite(packet)
                finally:
                    if send is not False:
                        handle.send(packet)
        except Exception as exc:
            if handle.is_open:
                self.last_error = str(exc)
                self.stop()

    def _rewrite(self, packet):
        ip = packet.ipv4 or packet.ipv6
        if ip is None:
            return
        proto = packet.protocol[0]
        if proto not in (6, 17):
            return
        now = time.monotonic()
        with self.lock:
            if now - self.last_prune > 60:
                for flow, (touched, _) in list(self.nat.items()):
                    if now - touched > 300:
                        self.nat.pop(flow, None)
                        self.reverse.pop((flow[0], flow[2], flow[3], flow[4]), None)
                self.last_prune = now
            if packet.is_outbound:
                self.stats["outbound_seen"] += 1
                # A later fragment has no ports; use the first fragment's decision.
                if packet.ipv4 and ip.frag_offset:
                    key = (proto, packet.src_addr, packet.dst_addr, ip.ident)
                    if self.fragments.get(key, (None, 0))[1] > now:
                        packet.src_addr = self.interface_ip
                        packet.interface = self.interface_index
                    return
                if not packet.src_port or not packet.dst_port:
                    return
                if not ipaddress.ip_address(packet.dst_addr).is_global:
                    return
                flow = (proto, packet.src_addr, packet.src_port, packet.dst_addr, packet.dst_port)
                if flow not in self.nat:
                    pid = self.port_owners.get((proto, packet.src_port))
                    if pid is None:
                        pid = self._fallback_owner(proto, packet.src_port)
                    path = self._path_for(pid) if pid else ""
                    if path not in self.programs:
                        self.stats["outbound_other"] += 1
                        return
                    if packet.ipv6 and not self.interface_ip6:
                        self.stats["ipv6_blocked"] += 1
                        return False
                    if proto == 6 and not packet.tcp.syn:
                        return
                    self.nat[flow] = (now, packet.interface)
                    self.reverse[(proto, packet.src_port, packet.dst_addr, packet.dst_port)] = flow
                else:
                    self.nat[flow] = (now, self.nat[flow][1])
                if packet.ipv4 and ip.mf:
                    self.fragments[(proto, packet.src_addr, packet.dst_addr, ip.ident)] = (True, now + 30)
                packet.src_addr = self.interface_ip if packet.ipv4 else self.interface_ip6
                packet.interface = self.interface_index
                self.stats["outbound_rewritten"] += 1
            else:
                self.stats["inbound_seen"] += 1
                target_ip = self.interface_ip if packet.ipv4 else self.interface_ip6
                if packet.dst_addr != target_ip or not packet.src_port or not packet.dst_port:
                    return
                # The original source address can vary by flow (VPN adapter or physical adapter).
                flow = self.reverse.get((proto, packet.dst_port, packet.src_addr, packet.src_port))
                if flow is not None and flow in self.nat:
                    touched, original_interface = self.nat[flow]
                    if now - touched <= 300:
                        packet.dst_addr = flow[1]
                        packet.interface = original_interface
                        self.nat[flow] = (now, original_interface)
                        self.stats["inbound_rewritten"] += 1


ROUTER = PacketRouter()
