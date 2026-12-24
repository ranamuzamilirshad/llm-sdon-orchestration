#!/usr/bin/env python3
"""
topology.py — Dynamic Optical Topology with Custom Ring Distances
Limits: ROADMs <= 50, TPs <= 10, Hosts <= 10
"""

DEFAULT_TOPOLOGY = {
    "roadms": ["r1", "r2", "r3", "r4"],
    "transponders": [
        {"name": "tp1", "roadm": "r1"},
        {"name": "tp2", "roadm": "r1"},
        {"name": "tp3", "roadm": "r2"},
        {"name": "tp4", "roadm": "r2"},
        {"name": "tp5", "roadm": "r3"},
        {"name": "tp6", "roadm": "r3"},
        {"name": "tp7", "roadm": "r4"},
        {"name": "tp8", "roadm": "r4"}
    ],
    "hosts": [
        {"name": f"h{i}", "tp": f"tp{((i - 1) // 5) + 1}"} for i in range(1, 41)
    ],
    "fiber_links": [
        {"src": "r1", "dst": "r2", "distance": 40.0},
        {"src": "r2", "dst": "r3", "distance": 50.0},
        {"src": "r3", "dst": "r4", "distance": 55.0},
        {"src": "r4", "dst": "r1", "distance": 30.0}
    ]
}


class TopologyConfig:
    @staticmethod
    def generate_custom_config(num_roadms, num_tps_per_roadm, num_hosts_per_tp,
                               distances=None, default_distance=50.0):
        """
        distances: list of floats for ring links.
        Example for 4 ROADMs: [40, 50, 55, 30]
          -> r1-r2=40, r2-r3=50, r3-r4=55, r4-r1=30
        If distances is None or length mismatch, sab links par default_distance use hoga.
        """
        num_roadms = max(2, min(int(num_roadms), 50))
        num_tps_per_roadm = max(1, min(int(num_tps_per_roadm), 10))
        num_hosts_per_tp = max(1, min(int(num_hosts_per_tp), 10))
        default_distance = max(1.0, min(float(default_distance), 200.0))

        config = {
            "roadms": [],
            "transponders": [],
            "hosts": [],
            "fiber_links": []
        }

        # ROADMs
        for r_idx in range(1, num_roadms + 1):
            config["roadms"].append(f"r{r_idx}")

        # Transponders
        tp_counter = 1
        for r_name in config["roadms"]:
            for _ in range(num_tps_per_roadm):
                tp_name = f"tp{tp_counter}"
                config["transponders"].append({"name": tp_name, "roadm": r_name})
                tp_counter += 1

        # Hosts
        host_counter = 1
        for tp_obj in config["transponders"]:
            for _ in range(num_hosts_per_tp):
                h_name = f"h{host_counter}"
                config["hosts"].append({"name": h_name, "tp": tp_obj["name"]})
                host_counter += 1

        # Fiber Links (Ring) with custom distances
        num_r = len(config["roadms"])

        # Normalize distances list
        if not isinstance(distances, list) or len(distances) != num_r:
            distances = [default_distance] * num_r
        else:
            # Clamp each distance 1..200
            distances = [max(1.0, min(float(d), 200.0)) for d in distances]

        for i in range(num_r):
            src = config["roadms"][i] 
            dst = config["roadms"][(i + 1) % num_r]
            dist = distances[i]
            config["fiber_links"].append({
                "src": src,
                "dst": dst,
                "distance": float(dist)
            })

        return config