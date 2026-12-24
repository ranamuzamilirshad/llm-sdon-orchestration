#!/usr/bin/env python3
"""
engine.py — Dynamic SDON Core Engine

Preserved capabilities:
- Dynamic Mininet-Optical topology
- Precise dataplane activation and teardown
- Dynamic host IP allocation
- Optical physics telemetry
- 40-channel C-Band WDM First-Fit allocation
- Spatial wavelength reuse

Added real-world capabilities:
- Fiber cut simulation
- Automatic restoration
- Link-disjoint 1+1 protection
- Gold/Silver/Bronze SLA policies
- Live alarm lifecycle
- OSNR degradation simulation
- Spectrum clash audit
"""

import math
import subprocess
import threading
from datetime import datetime, timezone

import networkx as nx
from mininet.log import setLogLevel, info
from mininet.link import TCLink
from mnoptical.dataplane import ROADM, Terminal, OpticalLink, OpticalNet

from topology import DEFAULT_TOPOLOGY


setLogLevel("info")


# ──────────────────────────────────────────────
# ITU-T 100 GHz C-BAND DWDM GRID
# Existing channel behavior preserved.
# ──────────────────────────────────────────────
WAVELENGTH_GRID = []
base_freq = 192.10
base_wave = 1560.61

for ch in range(1, 41):
    WAVELENGTH_GRID.append({
        "channel": ch,
        "freq_thz": round(base_freq + (ch * 0.10), 2),
        "wavelength_nm": round(base_wave - (ch * 0.8), 2)
    })


# ──────────────────────────────────────────────
# SLA POLICIES
# ──────────────────────────────────────────────
SLA_POLICIES = {
    "GOLD": {
        "launch_power_dbm": 2.0,
        "protection": "1+1 LINK-DISJOINT",
        "restoration": "PROTECTION SWITCH",
        "osnr_warning_db": 24.0,
        "osnr_critical_db": 20.0
    },
    "SILVER": {
        "launch_power_dbm": 0.0,
        "protection": "DYNAMIC",
        "restoration": "AUTOMATIC REROUTE",
        "osnr_warning_db": 20.0,
        "osnr_critical_db": 17.0
    },
    "BRONZE": {
        "launch_power_dbm": -2.0,
        "protection": "NONE",
        "restoration": "BEST EFFORT",
        "osnr_warning_db": 18.0,
        "osnr_critical_db": 15.0
    }
}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ──────────────────────────────────────────────
# Helper for Massive Scale IP Allocation
# ──────────────────────────────────────────────
def get_host_ip(host_name):
    """
    Safely generates IP addresses for up to 65,000 hosts.

    Examples:
        h1    -> 10.0.0.2
        h250  -> 10.0.1.1
        h5000 -> dynamic /16 address
    """
    idx = int("".join(filter(str.isdigit, str(host_name))) or "1")
    octet3 = idx // 250
    octet4 = (idx % 250) + 1
    return f"10.0.{octet3}.{octet4}"


class OpticalPhysics:
    """
    Optical physics model with backward-compatible calc(dist_km, hops)
    signature.

    Optional arguments support:
    - SLA launch power
    - Controlled OSNR degradation penalty
    """

    @staticmethod
    def calc(
        dist_km,
        hops,
        launch_power_dbm=0.0,
        osnr_penalty_db=0.0
    ):
        H = 6.62607015e-34
        C = 299792458.0
        ALPHA = 0.20
        NF_DB = 5.5
        LAMBDA = 1550e-9
        B_REF = 12.5e9
        RS = 32e9
        N_G = 1.468
        T_NODE = 0.5
        T_TP = 0.1
        FEC_TH = 3.8e-3
        MARGIN = 3.0

        dist_km = max(0.001, float(dist_km))
        hops = max(0, int(hops))
        launch_power_dbm = float(launch_power_dbm)
        osnr_penalty_db = max(0.0, float(osnr_penalty_db))

        num_spans = max(1, hops + 1)
        span_length_km = dist_km / num_spans
        spans_km = [span_length_km] * num_spans

        hv = (H * C / LAMBDA) * B_REF * 1000.0
        p_ch_mw = 10 ** (launch_power_dbm / 10.0)
        nf_lin = 10 ** (NF_DB / 10.0)

        losses_db = [ALPHA * d for d in spans_km]
        total_span_loss_db = sum(losses_db)

        inv_osnr_lin = sum(
            nf_lin * hv * (10 ** (loss_db / 10.0)) / p_ch_mw
            for loss_db in losses_db
        )

        raw_osnr_db = (
            -10.0 * math.log10(inv_osnr_lin)
            if inv_osnr_lin > 0
            else 40.0
        )

        osnr_db = raw_osnr_db - osnr_penalty_db

        # Existing inline-amplifier style receive-power behavior retained.
        rx_power_dbm = (
            launch_power_dbm - losses_db[-1]
            if losses_db
            else launch_power_dbm
        )

        snr_linear = (
            10 ** (osnr_db / 10.0)
        ) * (B_REF / RS)

        margin_snr_linear = (
            10 ** ((osnr_db - MARGIN) / 10.0)
        ) * (B_REF / RS)

        try:
            ber_current = 0.5 * math.erfc(
                math.sqrt(max(0.0, snr_linear) / 2.0)
            )
            ber_margin = 0.5 * math.erfc(
                math.sqrt(max(0.0, margin_snr_linear) / 2.0)
            )
        except (OverflowError, ValueError):
            ber_current = 0.5
            ber_margin = 0.5

        ber_display = (
            "< 1.00e-15"
            if ber_current <= 1e-15
            else f"{ber_current:.2e}"
        )

        if ber_margin <= FEC_TH:
            link_status = "UP"
            path_health = "GOOD"
        elif ber_current <= FEC_TH:
            link_status = "DEGRADED"
            path_health = "ACCEPTABLE"
        else:
            link_status = "DOWN"
            path_health = "POOR"

        prop_delay_ms = (
            dist_km * 1000.0 * N_G / C
        ) * 1000.0

        node_delay_ms = (hops * T_NODE) + T_TP
        total_latency_ms = prop_delay_ms + node_delay_ms

        return {
            "launch_power_dbm": round(launch_power_dbm, 2),
            "power_dbm": round(rx_power_dbm, 2),
            "rx_power_dbm": round(rx_power_dbm, 2),
            "span_loss_db": round(total_span_loss_db, 2),
            "raw_osnr_db": round(raw_osnr_db, 2),
            "osnr_penalty_db": round(osnr_penalty_db, 2),
            "osnr_db": round(osnr_db, 2),
            "ber": ber_display,
            "ber_numeric": ber_current,
            "latency_ms": round(total_latency_ms, 3),
            "link_status": link_status,
            "path_health": path_health
        }


class TopologyEngine:
    def __init__(self):
        self.net = None
        self.graph = nx.Graph()

        self.host_to_tp = {}
        self.tp_to_roadm = {}

        self.roadms = {}
        self.tps = {}
        self.hosts = {}

        self.active_paths = []
        self.current_config = DEFAULT_TOPOLOGY

        # Resilience state
        self.failed_links = set()
        self.alarms = []
        self.events = []
        self.alarm_counter = 1

        self.state_lock = threading.RLock()

    # ──────────────────────────────────────────
    # Generic Helpers
    # ──────────────────────────────────────────
    def _normalize_host(self, host):
        host = str(host or "").lower().strip()
        host = host.replace("host", "").strip()

        if host.isdigit():
            return f"h{int(host)}"

        digits = "".join(filter(str.isdigit, host))
        if digits and host.startswith("h"):
            return f"h{int(digits)}"

        return host

    def normalize_roadm_name(self, roadm):
        raw = str(roadm or "").lower().strip()

        # Direct graph match
        for node in self.graph.nodes:
            if str(node).lower() == raw:
                return str(node)

        digits = "".join(filter(str.isdigit, raw))
        if digits:
            number = int(digits)

            # Match current topology naming convention by number.
            for node in self.graph.nodes:
                node_digits = "".join(
                    filter(str.isdigit, str(node))
                )
                if node_digits and int(node_digits) == number:
                    return str(node)

            return f"r{number}"

        return raw

    def normalize_link_tuple(self, r1, r2):
        a = self.normalize_roadm_name(r1)
        b = self.normalize_roadm_name(r2)
        return tuple(sorted((a, b)))

    def link_to_text(self, link):
        if not link or len(link) != 2:
            return ""
        return f"{link[0]}<->{link[1]}"

    def path_links(self, roadm_path):
        links = []

        if not roadm_path:
            return links

        for index in range(len(roadm_path) - 1):
            links.append(
                self.normalize_link_tuple(
                    roadm_path[index],
                    roadm_path[index + 1]
                )
            )

        return links

    def path_uses_link(self, roadm_path, link):
        normalized_link = self.normalize_link_tuple(
            link[0], link[1]
        )
        return normalized_link in self.path_links(roadm_path)

    def path_is_operational(self, roadm_path):
        return all(
            link not in self.failed_links
            for link in self.path_links(roadm_path)
        )

    def _route_distance(self, roadm_path, include_access=True):
        if not roadm_path:
            return float("inf")

        if len(roadm_path) == 1:
            return 1.0 if include_access else 0.0

        total = 0.0

        for index in range(len(roadm_path) - 1):
            u = roadm_path[index]
            v = roadm_path[index + 1]

            if not self.graph.has_edge(u, v):
                return float("inf")

            total += float(
                self.graph[u][v].get("distance", 50.0)
            )

        if include_access:
            total += 1.0

        return total

    def _path_string(self, lp, roadm_path):
        src_tp = (
            lp.get("src_tp")
            or self.host_to_tp.get(lp.get("src"))
        )
        dst_tp = (
            lp.get("dst_tp")
            or self.host_to_tp.get(lp.get("dst"))
        )

        nodes = []

        if src_tp:
            nodes.append(src_tp)

        nodes.extend(list(roadm_path or []))

        if dst_tp:
            nodes.append(dst_tp)

        return " -> ".join(nodes)

    def _operational_graph(self, extra_excluded=None):
        graph_copy = self.graph.copy()

        excluded = set(self.failed_links)

        if extra_excluded:
            for link in extra_excluded:
                if isinstance(link, (tuple, list)) and len(link) == 2:
                    excluded.add(
                        self.normalize_link_tuple(
                            link[0], link[1]
                        )
                    )

        for u, v in list(graph_copy.edges()):
            if self.normalize_link_tuple(u, v) in excluded:
                graph_copy.remove_edge(u, v)

        return graph_copy

    def _add_event(self, event_type, message, **details):
        event = {
            "timestamp": utc_now(),
            "type": event_type,
            "message": message
        }
        event.update(details)

        self.events.append(event)
        self.events = self.events[-300:]

    # ──────────────────────────────────────────
    # Alarm Lifecycle
    # ──────────────────────────────────────────
    def raise_alarm(
        self,
        alarm_type,
        severity,
        title,
        message,
        lightpath_id=None,
        source_link=None
    ):
        with self.state_lock:
            source_link_text = ""

            if isinstance(source_link, (tuple, list)):
                source_link_text = self.link_to_text(
                    self.normalize_link_tuple(
                        source_link[0], source_link[1]
                    )
                )
            elif source_link:
                source_link_text = str(source_link)

            for alarm in self.alarms:
                if (
                    alarm.get("active")
                    and alarm.get("type") == alarm_type
                    and alarm.get("lightpath_id") == lightpath_id
                    and alarm.get("source_link") == source_link_text
                ):
                    alarm["message"] = message
                    alarm["description"] = message
                    alarm["last_seen"] = utc_now()
                    alarm["occurrences"] = (
                        int(alarm.get("occurrences", 1)) + 1
                    )
                    alarm["acknowledged"] = False
                    return alarm

            alarm = {
                "id": f"ALM-{self.alarm_counter:04d}",
                "type": alarm_type,
                "severity": severity.upper(),
                "title": title,
                "message": message,
                "description": message,
                "lightpath_id": lightpath_id,
                "lp_id": lightpath_id,
                "source_link": source_link_text,
                "active": True,
                "acknowledged": False,
                "occurrences": 1,
                "raised_at": utc_now(),
                "last_seen": utc_now(),
                "cleared_at": None
            }

            self.alarm_counter += 1
            self.alarms.append(alarm)
            self.alarms = self.alarms[-500:]

            self._add_event(
                "ALARM_RAISED",
                f"{severity.upper()} {title}: {message}",
                alarm_id=alarm["id"],
                lightpath_id=lightpath_id,
                source_link=source_link_text
            )

            return alarm

    def clear_matching_alarms(
        self,
        alarm_types=None,
        lightpath_id=None,
        source_link=None
    ):
        with self.state_lock:
            if isinstance(alarm_types, str):
                alarm_types = {alarm_types}
            elif alarm_types is not None:
                alarm_types = set(alarm_types)

            source_link_text = None

            if isinstance(source_link, (tuple, list)):
                source_link_text = self.link_to_text(
                    self.normalize_link_tuple(
                        source_link[0], source_link[1]
                    )
                )
            elif source_link is not None:
                source_link_text = str(source_link)

            cleared = 0

            for alarm in self.alarms:
                if not alarm.get("active"):
                    continue

                if (
                    alarm_types is not None
                    and alarm.get("type") not in alarm_types
                ):
                    continue

                if (
                    lightpath_id is not None
                    and alarm.get("lightpath_id") != lightpath_id
                ):
                    continue

                if (
                    source_link_text is not None
                    and alarm.get("source_link") != source_link_text
                ):
                    continue

                alarm["active"] = False
                alarm["cleared_at"] = utc_now()
                cleared += 1

            return cleared

    def clear_alarms_for_lightpath(self, lp_id):
        return self.clear_matching_alarms(
            lightpath_id=lp_id
        )

    def acknowledge_alarm(self, alarm_id):
        with self.state_lock:
            for alarm in self.alarms:
                if alarm.get("id") == alarm_id:
                    alarm["acknowledged"] = True
                    alarm["acknowledged_at"] = utc_now()
                    return True, f"Alarm {alarm_id} acknowledged."

            return False, f"Alarm {alarm_id} not found."

    def get_alarms(self, active_only=True):
        with self.state_lock:
            alarms = list(self.alarms)

            if active_only:
                alarms = [
                    alarm
                    for alarm in alarms
                    if alarm.get("active")
                ]

            return sorted(
                alarms,
                key=lambda alarm: alarm.get("raised_at", ""),
                reverse=True
            )

    def get_alarm_summary(self):
        active = self.get_alarms(active_only=True)

        return {
            "active": len(active),
            "critical": sum(
                1 for alarm in active
                if alarm.get("severity") == "CRITICAL"
            ),
            "major": sum(
                1 for alarm in active
                if alarm.get("severity") == "MAJOR"
            ),
            "warning": sum(
                1 for alarm in active
                if alarm.get("severity") == "WARNING"
            ),
            "acknowledged": sum(
                1 for alarm in active
                if alarm.get("acknowledged")
            )
        }

    # ──────────────────────────────────────────
    # Topology Lifecycle
    # ──────────────────────────────────────────
    def clean_slate(self):
        with self.state_lock:
            if self.net:
                try:
                    self.net.stop()
                except Exception:
                    pass

            self.net = None
            self.graph.clear()
            self.host_to_tp.clear()
            self.tp_to_roadm.clear()
            self.roadms.clear()
            self.tps.clear()
            self.hosts.clear()
            self.active_paths.clear()

            self.failed_links.clear()
            self.alarms.clear()
            self.events.clear()
            self.alarm_counter = 1

            clean_cmd = (
                "for intf in $(ip link | "
                "grep -oE '[a-zA-Z0-9_-]+-wdm[0-9]+|"
                "v_lp[a-zA-Z0-9_]+|v_lp_a|v_lp_b'); "
                "do ip link del $intf 2>/dev/null; done"
            )

            subprocess.run(
                clean_cmd,
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

    def build_from_config(self, config_json):
        self.clean_slate()
        self.current_config = config_json

        info(
            f"*** Instantiating Optical Network "
            f"({len(config_json['roadms'])} ROADMs, "
            f"{len(config_json['hosts'])} Hosts)...\n"
        )

        self.net = OpticalNet()

        for r_name in config_json["roadms"]:
            roadm = self.net.addSwitch(r_name, cls=ROADM)
            self.roadms[r_name] = roadm
            self.graph.add_node(r_name)

        for tp_obj in config_json["transponders"]:
            tp_name = tp_obj["name"]
            roadm_name = tp_obj["roadm"]

            tp = self.net.addSwitch(
                tp_name,
                cls=Terminal,
                transceivers=[
                    (f"{tp_name}-tx", 0.0, "C")
                ]
            )

            self.tps[tp_name] = tp
            self.tp_to_roadm[tp_name] = roadm_name

            self.net.addLink(
                tp,
                self.roadms[roadm_name],
                cls=OpticalLink,
                spans=[0.5]
            )

        for host_obj in config_json["hosts"]:
            host_name = host_obj["name"]
            tp_name = host_obj["tp"]

            ip_addr = get_host_ip(host_name)

            host = self.net.addHost(
                host_name,
                ip=f"{ip_addr}/16"
            )

            self.hosts[host_name] = host
            self.host_to_tp[host_name] = tp_name

            self.net.addLink(
                host,
                self.tps[tp_name],
                cls=TCLink
            )

        for link in config_json["fiber_links"]:
            a = link["src"]
            b = link["dst"]
            distance = float(link["distance"])

            spans = []
            remaining = distance

            while remaining > 0:
                span = min(remaining, 80)
                spans.append(span)
                remaining -= span

            self.net.addLink(
                self.roadms[a],
                self.roadms[b],
                cls=OpticalLink,
                spans=spans
            )

            self.graph.add_edge(
                a,
                b,
                distance=distance
            )

        info("*** Launching Emulated Data-Plane...\n")
        self.net.start()

        try:
            self.net.staticArp()
        except Exception:
            pass

        self._add_event(
            "TOPOLOGY_BUILT",
            (
                f"Topology started with {len(self.roadms)} ROADMs, "
                f"{len(self.tps)} transponders and "
                f"{len(self.hosts)} hosts."
            )
        )

        info("*** Dynamic Topology operational!\n")
        return self.net

    # ──────────────────────────────────────────
    # Path Computation
    # ──────────────────────────────────────────
    def _make_path_info(
        self,
        src_host,
        dst_host,
        roadm_path
    ):
        src_tp = self.host_to_tp[src_host]
        dst_tp = self.host_to_tp[dst_host]

        distance = self._route_distance(
            roadm_path,
            include_access=True
        )

        full_path = (
            [src_tp]
            + list(roadm_path)
            + [dst_tp]
        )

        return {
            "path": full_path,
            "roadm_path": list(roadm_path),
            "distance": float(distance),
            "hops": max(0, len(roadm_path) - 1),
            "src_host": src_host,
            "dst_host": dst_host,
            "src_tp": src_tp,
            "dst_tp": dst_tp
        }

    def find_path(
        self,
        src_h,
        dst_h,
        excluded_links=None
    ):
        src_h = self._normalize_host(src_h)
        dst_h = self._normalize_host(dst_h)

        if (
            src_h not in self.host_to_tp
            or dst_h not in self.host_to_tp
        ):
            return None

        src_tp = self.host_to_tp[src_h]
        dst_tp = self.host_to_tp[dst_h]

        src_roadm = self.tp_to_roadm[src_tp]
        dst_roadm = self.tp_to_roadm[dst_tp]

        if src_roadm == dst_roadm:
            return self._make_path_info(
                src_h,
                dst_h,
                [src_roadm]
            )

        try:
            graph = self._operational_graph(
                extra_excluded=excluded_links
            )

            roadm_path = nx.shortest_path(
                graph,
                src_roadm,
                dst_roadm,
                weight="distance"
            )

            return self._make_path_info(
                src_h,
                dst_h,
                roadm_path
            )

        except (
            nx.NetworkXNoPath,
            nx.NodeNotFound,
            Exception
        ):
            return None

    def find_disjoint_path(
        self,
        src_h,
        dst_h,
        working_roadm_path
    ):
        """
        Finds a link-disjoint path for Gold 1+1 protection.
        """
        src_h = self._normalize_host(src_h)
        dst_h = self._normalize_host(dst_h)

        if (
            src_h not in self.host_to_tp
            or dst_h not in self.host_to_tp
        ):
            return None

        src_tp = self.host_to_tp[src_h]
        dst_tp = self.host_to_tp[dst_h]

        src_roadm = self.tp_to_roadm[src_tp]
        dst_roadm = self.tp_to_roadm[dst_tp]

        if src_roadm == dst_roadm:
            return None

        working_links = set(
            self.path_links(working_roadm_path)
        )

        try:
            graph = self._operational_graph(
                extra_excluded=working_links
            )

            protection_roadm_path = nx.shortest_path(
                graph,
                src_roadm,
                dst_roadm,
                weight="distance"
            )

            return self._make_path_info(
                src_h,
                dst_h,
                protection_roadm_path
            )

        except (
            nx.NetworkXNoPath,
            nx.NodeNotFound,
            Exception
        ):
            return None

    # ──────────────────────────────────────────
    # WDM Spectrum Management
    # ──────────────────────────────────────────
    def _reserved_paths_for_lightpath(self, lp):
        sla = str(lp.get("sla", "SILVER")).upper()

        if sla == "GOLD":
            paths = []

            working = lp.get("working_roadm_path", [])
            protection = lp.get(
                "protection_roadm_path", []
            )

            if working:
                paths.append(working)

            if protection:
                paths.append(protection)

            if paths:
                return paths

        active_path = lp.get("roadm_path", [])

        return [active_path] if active_path else []

    def allocate_wavelength(
        self,
        roadm_path,
        extra_roadm_paths=None,
        ignore_lp_id=None
    ):
        """
        First-Fit WDM allocation with spatial reuse.

        Backward-compatible:
            allocate_wavelength(roadm_path)

        Gold protection:
            allocate_wavelength(
                working_path,
                extra_roadm_paths=[protection_path]
            )
        """
        requested_paths = [list(roadm_path or [])]

        if extra_roadm_paths:
            requested_paths.extend(
                list(path)
                for path in extra_roadm_paths
                if path
            )

        requested_links = set()

        for path in requested_paths:
            requested_links.update(
                self.path_links(path)
            )

        # Local service with no inter-ROADM span.
        if not requested_links:
            return WAVELENGTH_GRID[0]

        for grid_item in WAVELENGTH_GRID:
            channel = grid_item["channel"]
            channel_is_free = True

            for lp in self.active_paths:
                if (
                    ignore_lp_id
                    and lp.get("id") == ignore_lp_id
                ):
                    continue

                if int(lp.get("channel") or 0) != channel:
                    continue

                existing_links = set()

                for reserved_path in (
                    self._reserved_paths_for_lightpath(lp)
                ):
                    existing_links.update(
                        self.path_links(reserved_path)
                    )

                if requested_links.intersection(
                    existing_links
                ):
                    channel_is_free = False
                    break

            if channel_is_free:
                return grid_item

        return None

    def audit_spectrum(self):
        """
        Detects channel clashes on the same fiber segment.
        Spatial reuse on non-overlapping links is valid.
        """
        reservations = {}
        clashes = []

        for lp in self.active_paths:
            lp_id = lp.get("id")
            channel = int(lp.get("channel") or 0)

            if not channel:
                continue

            for path in self._reserved_paths_for_lightpath(lp):
                for link in self.path_links(path):
                    key = (
                        self.link_to_text(link),
                        channel
                    )

                    reservations.setdefault(
                        key, set()
                    ).add(lp_id)

        for (link_text, channel), lp_ids in reservations.items():
            if len(lp_ids) > 1:
                clashes.append({
                    "link": link_text,
                    "channel": channel,
                    "lightpaths": sorted(lp_ids)
                })

        occupied_channels = sorted({
            int(lp.get("channel"))
            for lp in self.active_paths
            if lp.get("channel")
        })

        return {
            "active_lightpaths": len(self.active_paths),
            "occupied_channel_numbers": occupied_channels,
            "unique_occupied_channels": len(
                occupied_channels
            ),
            "clash_count": len(clashes),
            "clashes": clashes,
            "result": (
                "PASS"
                if not clashes
                else "FAIL"
            )
        }

    # ──────────────────────────────────────────
    # Dataplane Activation / State / Removal
    # ──────────────────────────────────────────
    def activate_dataplane_lightpath(
        self,
        lp_id,
        src_host,
        dst_host
    ):
        try:
            node1 = self.net.get(src_host)
            node2 = self.net.get(dst_host)

            ip1 = get_host_ip(src_host)
            ip2 = get_host_ip(dst_host)

            clean_id = lp_id.replace(
                "-", "_"
            ).lower()

            veth1 = f"v_{clean_id}_a"
            veth2 = f"v_{clean_id}_b"

            subprocess.run(
                f"ip link add {veth1} "
                f"type veth peer name {veth2}",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            subprocess.run(
                f"ip link set {veth1} "
                f"netns {node1.pid}",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            subprocess.run(
                f"ip link set {veth2} "
                f"netns {node2.pid}",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            node1.cmd(f"ip link set {veth1} up")
            node2.cmd(f"ip link set {veth2} up")

            mac1 = node1.cmd(
                f"cat /sys/class/net/{veth1}/address"
            ).strip()

            mac2 = node2.cmd(
                f"cat /sys/class/net/{veth2}/address"
            ).strip()

            node1.cmd(
                f"ip route replace {ip2}/32 dev {veth1}"
            )
            node2.cmd(
                f"ip route replace {ip1}/32 dev {veth2}"
            )

            if mac2 and len(mac2) == 17:
                node1.cmd(
                    f"arp -s {ip2} {mac2} dev {veth1}"
                )

            if mac1 and len(mac1) == 17:
                node2.cmd(
                    f"arp -s {ip1} {mac1} dev {veth2}"
                )

            info(
                f"*** Data Plane Activated: {lp_id} "
                f"({src_host}:{ip1} <-> "
                f"{dst_host}:{ip2})\n"
            )

            return True

        except Exception as error:
            info(
                f"*** Data plane activation error: "
                f"{error}\n"
            )
            return False

    def set_dataplane_lightpath_state(
        self,
        lp_id,
        is_up
    ):
        lp = next(
            (
                path
                for path in self.active_paths
                if path.get("id") == lp_id
            ),
            None
        )

        if not lp or not self.net:
            return False

        try:
            src_host = lp.get("src")
            dst_host = lp.get("dst")

            node1 = self.net.get(src_host)
            node2 = self.net.get(dst_host)

            clean_id = lp_id.replace(
                "-", "_"
            ).lower()

            veth1 = f"v_{clean_id}_a"
            veth2 = f"v_{clean_id}_b"

            state = "up" if is_up else "down"

            node1.cmd(
                f"ip link set {veth1} {state} "
                f"2>/dev/null"
            )
            node2.cmd(
                f"ip link set {veth2} {state} "
                f"2>/dev/null"
            )

            return True

        except Exception as error:
            info(
                f"*** Dataplane state update warning "
                f"for {lp_id}: {error}\n"
            )
            return False

    def remove_dataplane_lightpath(self, lp_id):
        lp_id = str(lp_id or "").upper().strip()

        lp = next(
            (
                path
                for path in self.active_paths
                if path.get("id") == lp_id
            ),
            None
        )

        if not lp:
            return False, (
                f"Lightpath ID {lp_id} not found."
            )

        try:
            clean_id = lp_id.replace(
                "-", "_"
            ).lower()

            veth1 = f"v_{clean_id}_a"
            veth2 = f"v_{clean_id}_b"

            src_host = lp.get("src")
            dst_host = lp.get("dst")

            if self.net and src_host and dst_host:
                try:
                    node1 = self.net.get(src_host)
                    node2 = self.net.get(dst_host)

                    ip1 = get_host_ip(src_host)
                    ip2 = get_host_ip(dst_host)

                    node1.cmd(
                        f"ip route del {ip2}/32 "
                        f"2>/dev/null"
                    )
                    node2.cmd(
                        f"ip route del {ip1}/32 "
                        f"2>/dev/null"
                    )

                    node1.cmd(
                        f"arp -d {ip2} 2>/dev/null"
                    )
                    node2.cmd(
                        f"arp -d {ip1} 2>/dev/null"
                    )

                    node1.cmd(
                        f"ip link del {veth1} "
                        f"2>/dev/null"
                    )
                    node2.cmd(
                        f"ip link del {veth2} "
                        f"2>/dev/null"
                    )

                except Exception as namespace_error:
                    info(
                        "*** Warning during namespace "
                        f"cleanup: {namespace_error}\n"
                    )

            subprocess.run(
                f"ip link del {veth1} 2>/dev/null",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            subprocess.run(
                f"ip link del {veth2} 2>/dev/null",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            self.active_paths = [
                path
                for path in self.active_paths
                if path.get("id") != lp_id
            ]

            self.clear_alarms_for_lightpath(lp_id)

            self._add_event(
                "LIGHTPATH_REMOVED",
                f"Lightpath {lp_id} removed.",
                lightpath_id=lp_id
            )

            info(
                f"*** Data Plane Removed: {lp_id} "
                f"({src_host} <-> {dst_host})\n"
            )

            return True, (
                f"Successfully removed {lp_id}"
            )

        except Exception as error:
            return False, (
                f"Failed to remove {lp_id}: "
                f"{str(error)}"
            )

    # ──────────────────────────────────────────
    # Lightpath Telemetry Helpers
    # ──────────────────────────────────────────
    def get_lightpath(self, lp_id):
        lp_id = str(lp_id or "").upper().strip()

        return next(
            (
                path
                for path in self.active_paths
                if path.get("id") == lp_id
            ),
            None
        )

    def _set_wdm_metadata(self, lp, allocation):
        lp["channel"] = allocation["channel"]
        lp["freq_thz"] = (
            f"{allocation['freq_thz']} THz"
        )
        lp["wavelength_nm"] = (
            f"{allocation['wavelength_nm']} nm"
        )

    def _apply_active_path_info(self, lp, path_info):
        lp["roadm_path"] = list(
            path_info["roadm_path"]
        )
        lp["path"] = " -> ".join(
            path_info["path"]
        )
        lp["dist"] = float(
            path_info["distance"]
        )
        lp["src_tp"] = path_info["src_tp"]
        lp["dst_tp"] = path_info["dst_tp"]

    def _apply_active_roadm_path(
        self,
        lp,
        roadm_path,
        distance=None
    ):
        roadm_path = list(roadm_path or [])

        lp["roadm_path"] = roadm_path
        lp["path"] = self._path_string(
            lp,
            roadm_path
        )

        lp["dist"] = float(
            distance
            if distance is not None
            else self._route_distance(
                roadm_path,
                include_access=True
            )
        )

    def _nominal_service_status(self, lp):
        sla = str(
            lp.get("sla", "SILVER")
        ).upper()

        if (
            sla == "GOLD"
            and lp.get("active_path_role")
            == "PROTECTION"
        ):
            return "PROTECTION_ACTIVE"

        if (
            sla == "SILVER"
            and lp.get("restoration_active")
        ):
            return "RESTORED"

        return "UP"

    def _refresh_lightpath_metrics(
        self,
        lp,
        desired_status=None
    ):
        sla = str(
            lp.get("sla", "SILVER")
        ).upper()

        policy = SLA_POLICIES.get(
            sla,
            SLA_POLICIES["SILVER"]
        )

        roadm_path = lp.get(
            "roadm_path", []
        )

        hops = max(
            0,
            len(roadm_path) - 1
        )

        metrics = OpticalPhysics.calc(
            lp.get("dist", 1.0),
            hops,
            launch_power_dbm=policy[
                "launch_power_dbm"
            ],
            osnr_penalty_db=lp.get(
                "impairment_db", 0.0
            )
        )

        lp["launch_power_dbm"] = metrics[
            "launch_power_dbm"
        ]
        lp["power_dbm"] = metrics["power_dbm"]
        lp["rx_power_dbm"] = metrics[
            "rx_power_dbm"
        ]
        lp["span_loss_db"] = metrics[
            "span_loss_db"
        ]
        lp["raw_osnr_db"] = metrics[
            "raw_osnr_db"
        ]
        lp["osnr_penalty_db"] = metrics[
            "osnr_penalty_db"
        ]
        lp["osnr"] = metrics["osnr_db"]
        lp["ber"] = metrics["ber"]
        lp["latency_ms"] = metrics[
            "latency_ms"
        ]
        lp["path_health"] = metrics[
            "path_health"
        ]

        desired_status = (
            desired_status
            or self._nominal_service_status(lp)
        )

        if metrics["link_status"] == "DOWN":
            lp["status"] = "DOWN"
        elif metrics["link_status"] == "DEGRADED":
            lp["status"] = "DEGRADED"
        else:
            lp["status"] = desired_status

        self.evaluate_lightpath_alarms(lp)

        return metrics

    def _ber_to_float(self, ber_value):
        text = str(ber_value or "").strip()
        text = text.replace("<", "").strip()

        try:
            return float(text)
        except Exception:
            return 0.0

    def evaluate_lightpath_alarms(self, lp):
        lp_id = lp.get("id")

        self.clear_matching_alarms(
            alarm_types={
                "LOW_OSNR",
                "CRITICAL_OSNR",
                "HIGH_BER"
            },
            lightpath_id=lp_id
        )

        if lp.get("status") == "FAILED":
            return

        sla = str(
            lp.get("sla", "SILVER")
        ).upper()

        policy = SLA_POLICIES.get(
            sla,
            SLA_POLICIES["SILVER"]
        )

        osnr = float(lp.get("osnr", 0.0))
        ber_numeric = self._ber_to_float(
            lp.get("ber")
        )

        warning_threshold = policy[
            "osnr_warning_db"
        ]
        critical_threshold = policy[
            "osnr_critical_db"
        ]

        if osnr < critical_threshold:
            self.raise_alarm(
                "CRITICAL_OSNR",
                "CRITICAL",
                "Critical OSNR",
                (
                    f"{lp_id} OSNR is {osnr:.2f} dB, "
                    f"below the {critical_threshold:.2f} dB "
                    f"{sla} critical threshold."
                ),
                lightpath_id=lp_id
            )

        elif osnr < warning_threshold:
            self.raise_alarm(
                "LOW_OSNR",
                "WARNING",
                "Low OSNR",
                (
                    f"{lp_id} OSNR is {osnr:.2f} dB, "
                    f"below the {warning_threshold:.2f} dB "
                    f"{sla} warning threshold."
                ),
                lightpath_id=lp_id
            )

        if ber_numeric > 3.8e-3:
            severity = "CRITICAL"
        elif ber_numeric > 1e-6:
            severity = "MAJOR"
        else:
            severity = None

        if severity:
            self.raise_alarm(
                "HIGH_BER",
                severity,
                "High BER",
                (
                    f"{lp_id} BER has increased to "
                    f"{lp.get('ber')}."
                ),
                lightpath_id=lp_id
            )

    def _mark_lightpath_failed(
        self,
        lp,
        reason,
        source_link=None
    ):
        lp["status"] = "FAILED"
        lp["failure_reason"] = reason
        lp["last_failure_at"] = utc_now()

        self.set_dataplane_lightpath_state(
            lp["id"],
            False
        )

        self.raise_alarm(
            "LOS",
            "CRITICAL",
            "Loss of Signal",
            reason,
            lightpath_id=lp["id"],
            source_link=source_link
        )

    # ──────────────────────────────────────────
    # Fiber Link Inventory
    # ──────────────────────────────────────────
    def get_fiber_links(self):
        with self.state_lock:
            links = []

            for u, v, data in self.graph.edges(
                data=True
            ):
                link = self.normalize_link_tuple(
                    u, v
                )

                links.append({
                    "src": link[0],
                    "dst": link[1],
                    "link_id": self.link_to_text(link),
                    "distance_km": float(
                        data.get("distance", 50.0)
                    ),
                    "status": (
                        "FAILED"
                        if link in self.failed_links
                        else "UP"
                    )
                })

            def sort_key(item):
                src_num = int(
                    "".join(
                        filter(
                            str.isdigit,
                            item["src"]
                        )
                    ) or "0"
                )
                dst_num = int(
                    "".join(
                        filter(
                            str.isdigit,
                            item["dst"]
                        )
                    ) or "0"
                )
                return src_num, dst_num

            return sorted(links, key=sort_key)

    # ──────────────────────────────────────────
    # Option A + B: Cut, Protection, Restoration
    # ──────────────────────────────────────────
    def cut_fiber_span(self, r1, r2):
        with self.state_lock:
            link = self.normalize_link_tuple(
                r1, r2
            )

            if not self.graph.has_edge(
                link[0],
                link[1]
            ):
                return {
                    "success": False,
                    "error": (
                        f"Fiber span "
                        f"{self.link_to_text(link)} "
                        f"does not exist in the current topology."
                    )
                }

            if link in self.failed_links:
                return {
                    "success": True,
                    "already_failed": True,
                    "severed_link": self.link_to_text(link),
                    "affected_count": 0,
                    "restored_count": 0,
                    "failed_count": 0,
                    "transient_down_count": 0,
                    "message": (
                        f"Fiber span "
                        f"{self.link_to_text(link)} "
                        f"is already failed."
                    )
                }

            self.failed_links.add(link)

            self.raise_alarm(
                "FIBER_CUT",
                "CRITICAL",
                "Fiber Span Failure",
                (
                    f"Physical fiber failure simulated on "
                    f"{self.link_to_text(link)}."
                ),
                source_link=link
            )

            self._add_event(
                "FIBER_CUT",
                (
                    f"Fiber span "
                    f"{self.link_to_text(link)} failed."
                ),
                source_link=self.link_to_text(link)
            )

            affected_ids = []
            restored_ids = []
            failed_ids = []
            switched_ids = []
            transient_down_count = 0

            for lp in self.active_paths:
                lp_id = lp.get("id")
                sla = str(
                    lp.get("sla", "SILVER")
                ).upper()

                if sla == "GOLD":
                    working_path = lp.get(
                        "working_roadm_path",
                        lp.get("roadm_path", [])
                    )

                    protection_path = lp.get(
                        "protection_roadm_path",
                        []
                    )

                    working_affected = (
                        self.path_uses_link(
                            working_path,
                            link
                        )
                    )

                    protection_affected = (
                        self.path_uses_link(
                            protection_path,
                            link
                        )
                    )

                    if not (
                        working_affected
                        or protection_affected
                    ):
                        continue

                    affected_ids.append(lp_id)

                    working_ok = (
                        bool(working_path)
                        and self.path_is_operational(
                            working_path
                        )
                    )

                    protection_ok = (
                        bool(protection_path)
                        and self.path_is_operational(
                            protection_path
                        )
                    )

                    active_role = lp.get(
                        "active_path_role",
                        "WORKING"
                    )

                    active_path_failed = (
                        (
                            active_role == "WORKING"
                            and not working_ok
                        )
                        or (
                            active_role == "PROTECTION"
                            and not protection_ok
                        )
                    )

                    if active_path_failed:
                        transient_down_count += 1

                        self.set_dataplane_lightpath_state(
                            lp_id,
                            False
                        )

                    if (
                        active_role == "WORKING"
                        and not working_ok
                        and protection_ok
                    ):
                        lp["active_path_role"] = (
                            "PROTECTION"
                        )
                        lp["protection_status"] = (
                            "ACTIVE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            protection_path,
                            lp.get("protection_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status=(
                                "PROTECTION_ACTIVE"
                            )
                        )

                        if lp.get("status") != "DOWN":
                            self.set_dataplane_lightpath_state(
                                lp_id,
                                True
                            )

                        self.raise_alarm(
                            "PROTECTION_SWITCH",
                            "MAJOR",
                            "1+1 Protection Switch",
                            (
                                f"{lp_id} switched from its "
                                f"working path to the pre-reserved "
                                f"protection path."
                            ),
                            lightpath_id=lp_id,
                            source_link=link
                        )

                        restored_ids.append(lp_id)
                        switched_ids.append(lp_id)

                    elif (
                        active_role == "PROTECTION"
                        and not protection_ok
                        and working_ok
                    ):
                        lp["active_path_role"] = (
                            "WORKING"
                        )
                        lp["protection_status"] = (
                            "UNAVAILABLE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            working_path,
                            lp.get("working_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status="UP"
                        )

                        if lp.get("status") != "DOWN":
                            self.set_dataplane_lightpath_state(
                                lp_id,
                                True
                            )

                        restored_ids.append(lp_id)
                        switched_ids.append(lp_id)

                    elif (
                        not working_ok
                        and not protection_ok
                    ):
                        self._mark_lightpath_failed(
                            lp,
                            (
                                f"{lp_id} lost both its working "
                                f"and protection paths."
                            ),
                            source_link=link
                        )
                        lp["protection_status"] = (
                            "UNAVAILABLE"
                        )
                        failed_ids.append(lp_id)

                    else:
                        # Active path remains operational, but
                        # standby protection may be unavailable.
                        if not protection_ok:
                            lp["protection_status"] = (
                                "UNAVAILABLE"
                            )

                            self.raise_alarm(
                                "PROTECTION_LOSS",
                                "MAJOR",
                                "Protection Path Unavailable",
                                (
                                    f"{lp_id} remains operational "
                                    f"on its working path, but its "
                                    f"protection path is unavailable."
                                ),
                                lightpath_id=lp_id,
                                source_link=link
                            )
                        else:
                            lp["protection_status"] = (
                                "STANDBY"
                                if active_role == "WORKING"
                                else "ACTIVE"
                            )

                elif sla == "SILVER":
                    active_path = lp.get(
                        "roadm_path", []
                    )

                    if not self.path_uses_link(
                        active_path,
                        link
                    ):
                        continue

                    affected_ids.append(lp_id)
                    transient_down_count += 1

                    self.set_dataplane_lightpath_state(
                        lp_id,
                        False
                    )

                    alternate = self.find_path(
                        lp.get("src"),
                        lp.get("dst")
                    )

                    if alternate:
                        allocation = self.allocate_wavelength(
                            alternate["roadm_path"],
                            ignore_lp_id=lp_id
                        )
                    else:
                        allocation = None

                    if alternate and allocation:
                        self._apply_active_path_info(
                            lp,
                            alternate
                        )
                        self._set_wdm_metadata(
                            lp,
                            allocation
                        )

                        lp["restoration_active"] = True
                        lp["last_restored_at"] = utc_now()
                        lp["failure_reason"] = None

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status="RESTORED"
                        )

                        if lp.get("status") == "DOWN":
                            self._mark_lightpath_failed(
                                lp,
                                (
                                    f"{lp_id} found an alternate "
                                    f"route, but optical quality "
                                    f"was below the usable threshold."
                                ),
                                source_link=link
                            )
                            failed_ids.append(lp_id)
                        else:
                            self.set_dataplane_lightpath_state(
                                lp_id,
                                True
                            )

                            self.raise_alarm(
                                "AUTO_RESTORATION",
                                "WARNING",
                                "Automatic Restoration Active",
                                (
                                    f"{lp_id} was restored over "
                                    f"{' -> '.join(alternate['roadm_path'])} "
                                    f"using Channel "
                                    f"{allocation['channel']}."
                                ),
                                lightpath_id=lp_id,
                                source_link=link
                            )

                            restored_ids.append(lp_id)

                    else:
                        reason = (
                            f"{lp_id} could not be restored because "
                            f"no operational route or free wavelength "
                            f"was available."
                        )

                        self._mark_lightpath_failed(
                            lp,
                            reason,
                            source_link=link
                        )
                        failed_ids.append(lp_id)

                else:
                    # Bronze best-effort behavior.
                    active_path = lp.get(
                        "roadm_path", []
                    )

                    if not self.path_uses_link(
                        active_path,
                        link
                    ):
                        continue

                    affected_ids.append(lp_id)
                    transient_down_count += 1

                    self._mark_lightpath_failed(
                        lp,
                        (
                            f"{lp_id} failed after fiber loss. "
                            f"Bronze SLA does not include automatic "
                            f"restoration."
                        ),
                        source_link=link
                    )

                    failed_ids.append(lp_id)

            return {
                "success": True,
                "severed_link": self.link_to_text(link),
                "affected_count": len(affected_ids),
                "restored_count": len(restored_ids),
                "failed_count": len(failed_ids),
                "transient_down_count": transient_down_count,
                "affected_lightpaths": affected_ids,
                "restored_lightpaths": restored_ids,
                "failed_lightpaths": failed_ids,
                "protection_switched_lightpaths": switched_ids,
                "message": (
                    f"Fiber span {self.link_to_text(link)} "
                    f"was severed. "
                    f"Affected={len(affected_ids)}, "
                    f"Restored={len(restored_ids)}, "
                    f"Failed={len(failed_ids)}."
                )
            }

    def repair_fiber_span(
        self,
        r1,
        r2,
        revertive=True
    ):
        with self.state_lock:
            link = self.normalize_link_tuple(
                r1, r2
            )

            if link not in self.failed_links:
                return {
                    "success": False,
                    "message": (
                        f"Fiber span "
                        f"{self.link_to_text(link)} "
                        f"is not currently failed."
                    ),
                    "recovered_count": 0,
                    "reverted_count": 0
                }

            self.failed_links.remove(link)

            self.clear_matching_alarms(
                alarm_types={"FIBER_CUT"},
                source_link=link
            )

            self._add_event(
                "FIBER_REPAIRED",
                (
                    f"Fiber span "
                    f"{self.link_to_text(link)} repaired."
                ),
                source_link=self.link_to_text(link)
            )

            recovered_ids = []
            reverted_ids = []

            for lp in self.active_paths:
                lp_id = lp.get("id")
                sla = str(
                    lp.get("sla", "SILVER")
                ).upper()
                previous_status = lp.get("status")

                if sla == "GOLD":
                    working = lp.get(
                        "working_roadm_path",
                        lp.get("roadm_path", [])
                    )
                    protection = lp.get(
                        "protection_roadm_path",
                        []
                    )

                    working_ok = (
                        bool(working)
                        and self.path_is_operational(
                            working
                        )
                    )
                    protection_ok = (
                        bool(protection)
                        and self.path_is_operational(
                            protection
                        )
                    )

                    selected_role = lp.get(
                        "active_path_role",
                        "WORKING"
                    )

                    if revertive and working_ok:
                        if selected_role != "WORKING":
                            reverted_ids.append(lp_id)

                        lp["active_path_role"] = (
                            "WORKING"
                        )
                        lp["protection_status"] = (
                            "STANDBY"
                            if protection_ok
                            else "UNAVAILABLE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            working,
                            lp.get("working_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status="UP"
                        )

                    elif (
                        selected_role == "PROTECTION"
                        and protection_ok
                    ):
                        lp["protection_status"] = (
                            "ACTIVE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            protection,
                            lp.get("protection_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status=(
                                "PROTECTION_ACTIVE"
                            )
                        )

                    elif working_ok:
                        lp["active_path_role"] = (
                            "WORKING"
                        )
                        lp["protection_status"] = (
                            "STANDBY"
                            if protection_ok
                            else "UNAVAILABLE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            working,
                            lp.get("working_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status="UP"
                        )

                    elif protection_ok:
                        lp["active_path_role"] = (
                            "PROTECTION"
                        )
                        lp["protection_status"] = (
                            "ACTIVE"
                        )

                        self._apply_active_roadm_path(
                            lp,
                            protection,
                            lp.get("protection_dist")
                        )

                        self._refresh_lightpath_metrics(
                            lp,
                            desired_status=(
                                "PROTECTION_ACTIVE"
                            )
                        )

                    else:
                        continue

                    if lp.get("status") != "DOWN":
                        self.set_dataplane_lightpath_state(
                            lp_id,
                            True
                        )

                        if previous_status in {
                            "FAILED",
                            "DOWN"
                        }:
                            recovered_ids.append(lp_id)

                        self.clear_matching_alarms(
                            alarm_types={"LOS"},
                            lightpath_id=lp_id
                        )

                    if working_ok and protection_ok:
                        self.clear_matching_alarms(
                            alarm_types={
                                "PROTECTION_LOSS"
                            },
                            lightpath_id=lp_id
                        )

                    if (
                        lp.get("active_path_role")
                        == "WORKING"
                    ):
                        self.clear_matching_alarms(
                            alarm_types={
                                "PROTECTION_SWITCH"
                            },
                            lightpath_id=lp_id
                        )

                elif sla == "SILVER":
                    needs_evaluation = (
                        previous_status in {
                            "FAILED",
                            "DOWN",
                            "RESTORED"
                        }
                        or lp.get("restoration_active")
                    )

                    if not needs_evaluation:
                        continue

                    candidate = self.find_path(
                        lp.get("src"),
                        lp.get("dst")
                    )

                    if not candidate:
                        continue

                    allocation = self.allocate_wavelength(
                        candidate["roadm_path"],
                        ignore_lp_id=lp_id
                    )

                    if not allocation:
                        continue

                    original_path = lp.get(
                        "original_roadm_path",
                        lp.get(
                            "working_roadm_path",
                            []
                        )
                    )

                    is_original_route = (
                        list(candidate["roadm_path"])
                        == list(original_path)
                    )

                    self._apply_active_path_info(
                        lp,
                        candidate
                    )
                    self._set_wdm_metadata(
                        lp,
                        allocation
                    )

                    lp["restoration_active"] = (
                        not is_original_route
                    )
                    lp["failure_reason"] = None

                    desired_status = (
                        "UP"
                        if is_original_route
                        else "RESTORED"
                    )

                    self._refresh_lightpath_metrics(
                        lp,
                        desired_status=desired_status
                    )

                    if lp.get("status") != "DOWN":
                        self.set_dataplane_lightpath_state(
                            lp_id,
                            True
                        )

                        if previous_status in {
                            "FAILED",
                            "DOWN"
                        }:
                            recovered_ids.append(lp_id)

                        if (
                            previous_status == "RESTORED"
                            and is_original_route
                        ):
                            reverted_ids.append(lp_id)

                        self.clear_matching_alarms(
                            alarm_types={"LOS"},
                            lightpath_id=lp_id
                        )

                        if is_original_route:
                            self.clear_matching_alarms(
                                alarm_types={
                                    "AUTO_RESTORATION"
                                },
                                lightpath_id=lp_id
                            )

                else:
                    # Bronze service returns only when its
                    # original route is healthy again.
                    if previous_status not in {
                        "FAILED",
                        "DOWN"
                    }:
                        continue

                    original_path = lp.get(
                        "original_roadm_path",
                        lp.get("roadm_path", [])
                    )

                    if not self.path_is_operational(
                        original_path
                    ):
                        continue

                    allocation = self.allocate_wavelength(
                        original_path,
                        ignore_lp_id=lp_id
                    )

                    if not allocation:
                        continue

                    self._apply_active_roadm_path(
                        lp,
                        original_path,
                        lp.get("original_dist")
                    )
                    self._set_wdm_metadata(
                        lp,
                        allocation
                    )

                    lp["failure_reason"] = None

                    self._refresh_lightpath_metrics(
                        lp,
                        desired_status="UP"
                    )

                    if lp.get("status") != "DOWN":
                        self.set_dataplane_lightpath_state(
                            lp_id,
                            True
                        )
                        recovered_ids.append(lp_id)

                        self.clear_matching_alarms(
                            alarm_types={"LOS"},
                            lightpath_id=lp_id
                        )

            return {
                "success": True,
                "repaired_link": self.link_to_text(link),
                "recovered_count": len(recovered_ids),
                "reverted_count": len(reverted_ids),
                "recovered_lightpaths": recovered_ids,
                "reverted_lightpaths": reverted_ids,
                "message": (
                    f"Fiber span {self.link_to_text(link)} "
                    f"was repaired. "
                    f"Recovered={len(recovered_ids)}, "
                    f"Reverted={len(reverted_ids)}."
                )
            }

    # ──────────────────────────────────────────
    # Option D: OSNR Degradation Simulation
    # ──────────────────────────────────────────
    def degrade_lightpath(
        self,
        lp_id,
        penalty_db
    ):
        with self.state_lock:
            lp = self.get_lightpath(lp_id)

            if not lp:
                return False, {
                    "error": (
                        f"Lightpath {lp_id} not found."
                    )
                }

            if lp.get("status") == "FAILED":
                return False, {
                    "error": (
                        f"Lightpath {lp_id} is already failed. "
                        f"Repair the related fiber fault first."
                    )
                }

            penalty_db = max(
                0.0,
                min(40.0, float(penalty_db))
            )

            lp["impairment_db"] = penalty_db
            lp["last_impairment_at"] = utc_now()

            desired_status = (
                self._nominal_service_status(lp)
            )

            self._refresh_lightpath_metrics(
                lp,
                desired_status=desired_status
            )

            self.set_dataplane_lightpath_state(
                lp_id,
                lp.get("status") != "DOWN"
            )

            self._add_event(
                "OSNR_DEGRADATION",
                (
                    f"{lp_id} received an OSNR penalty "
                    f"of {penalty_db:.2f} dB."
                ),
                lightpath_id=lp_id,
                penalty_db=penalty_db
            )

            return True, {
                "message": (
                    f"Applied {penalty_db:.2f} dB OSNR "
                    f"degradation to {lp_id}."
                ),
                "lightpath": lp
            }

    def clear_lightpath_degradation(self, lp_id):
        with self.state_lock:
            lp = self.get_lightpath(lp_id)

            if not lp:
                return False, {
                    "error": (
                        f"Lightpath {lp_id} not found."
                    )
                }

            if not self.path_is_operational(
                lp.get("roadm_path", [])
            ):
                return False, {
                    "error": (
                        f"Cannot fully recover {lp_id} because "
                        f"its active route still contains a "
                        f"failed fiber span."
                    )
                }

            lp["impairment_db"] = 0.0
            lp["osnr_penalty_db"] = 0.0

            desired_status = (
                self._nominal_service_status(lp)
            )

            self._refresh_lightpath_metrics(
                lp,
                desired_status=desired_status
            )

            self.set_dataplane_lightpath_state(
                lp_id,
                lp.get("status") != "DOWN"
            )

            self._add_event(
                "OSNR_RECOVERY",
                (
                    f"Artificial OSNR impairment "
                    f"cleared from {lp_id}."
                ),
                lightpath_id=lp_id
            )

            return True, {
                "message": (
                    f"OSNR impairment cleared from {lp_id}."
                ),
                "lightpath": lp
            }

    def get_resilience_summary(self):
        statuses = {}

        for lp in self.active_paths:
            status = lp.get("status", "UNKNOWN")
            statuses[status] = (
                statuses.get(status, 0) + 1
            )

        links = self.get_fiber_links()

        return {
            "total_fiber_links": len(links),
            "healthy_fiber_links": sum(
                1 for link in links
                if link["status"] == "UP"
            ),
            "failed_fiber_links": sum(
                1 for link in links
                if link["status"] == "FAILED"
            ),
            "failed_links": [
                link["link_id"]
                for link in links
                if link["status"] == "FAILED"
            ],
            "active_services": len(
                self.active_paths
            ),
            "service_statuses": statuses,
            "alarm_summary": self.get_alarm_summary(),
            "spectrum_audit": self.audit_spectrum()
        }

    def ping(
        self,
        src="h1",
        dst="h26",
        count=3
    ):
        try:
            host = self.net.get(src)
            dst_ip = get_host_ip(dst)

            return host.cmd(
                f"ping -c {count} -W 1 {dst_ip}"
            )

        except Exception as error:
            return str(error)


ENGINE = TopologyEngine()