#!/usr/bin/env python3
"""
resource_discovery.py — Read-only Discovery, Full Telemetry, OSNR Analyzer & WDM Spectrum Inspector
"""
import math
import re


class ResourceDiscovery:
    def __init__(self, engine):
        self.engine = engine

    def _safe_hosts(self):
        return getattr(self.engine, "hosts", {}) or {}

    def _safe_tps(self):
        return getattr(self.engine, "tps", {}) or {}

    def _safe_roadms(self):
        return getattr(self.engine, "roadms", {}) or {}

    def _host_to_tp(self):
        return getattr(self.engine, "host_to_tp", {}) or {}

    def _tp_to_roadm(self):
        return getattr(self.engine, "tp_to_roadm", {}) or {}

    def _fiber_links(self):
        cfg = getattr(self.engine, "current_config", {}) or {}
        return list(cfg.get("fiber_links", []) or [])

    def _sort_name(self, name: str):
        digits = "".join(ch for ch in name if ch.isdigit())
        prefix = "".join(ch for ch in name if not ch.isdigit())
        return (prefix, int(digits) if digits else 0)

    # ──────────────────────────────────────────
    # SUMMARY
    # ──────────────────────────────────────────
    def get_summary(self):
        roadms = sorted(self._safe_roadms().keys(), key=self._sort_name)
        tps = sorted(self._safe_tps().keys(), key=self._sort_name)
        hosts = sorted(self._safe_hosts().keys(), key=self._sort_name)
        links = self._fiber_links()
        return {
            "total_roadms": len(roadms),
            "total_transponders": len(tps),
            "total_hosts": len(hosts),
            "total_fiber_links": len(links),
            "roadms": roadms,
            "transponders": tps,
            "hosts": hosts,
            "fiber_links": links
        }

    # ──────────────────────────────────────────
    # LIST ROADMS
    # ──────────────────────────────────────────
    def list_roadms(self):
        roadms = sorted(self._safe_roadms().keys(), key=self._sort_name)
        details = [self.get_roadm_info(r)["roadm"] for r in roadms]
        return {"status": "OK", "query": "LIST_ROADMS", "count": len(roadms), "roadms": details}

    # ──────────────────────────────────────────
    # ROADM INFO
    # ──────────────────────────────────────────
    def get_roadm_info(self, roadm_name: str):
        roadm_name = (roadm_name or "").lower().strip()
        num = "".join(ch for ch in roadm_name if ch.isdigit())
        roadm_name = f"r{num}" if num else roadm_name

        if roadm_name not in self._safe_roadms():
            return {
                "status": "FAILED",
                "error": f"ROADM '{roadm_name}' not found.",
                "available_roadms": sorted(self._safe_roadms().keys(), key=self._sort_name)
            }

        tps = sorted([tp for tp, r in self._tp_to_roadm().items() if r == roadm_name], key=self._sort_name)
        hosts = sorted([h for h, tp in self._host_to_tp().items() if tp in tps], key=self._sort_name)

        neighbors = []
        span_losses = []
        for link in self._fiber_links():
            a, b, d = link.get("src"), link.get("dst"), float(link.get("distance", 50))
            loss = round(0.20 * d, 2)
            if a == roadm_name:
                neighbors.append({"neighbor": b, "distance_km": d})
                span_losses.append({"link": f"{a} -> {b}", "distance_km": d, "span_loss_db": loss, "est_rx_power_dbm": round(0.0 - loss, 2)})
            elif b == roadm_name:
                neighbors.append({"neighbor": a, "distance_km": d})
                span_losses.append({"link": f"{b} -> {a}", "distance_km": d, "span_loss_db": loss, "est_rx_power_dbm": round(0.0 - loss, 2)})

        active = []
        for lp in getattr(self.engine, "active_paths", []) or []:
            path = str(lp.get("path", "")).lower()
            if roadm_name in path:
                active.append({
                    "id": lp.get("id"),
                    "src": lp.get("src"),
                    "dst": lp.get("dst"),
                    "channel": lp.get("channel", 1),
                    "freq_thz": lp.get("freq_thz", "193.1 THz"),
                    "wavelength_nm": lp.get("wavelength_nm", "1552.52 nm"),
                    "osnr_db": lp.get("osnr"),
                    "power_dbm": lp.get("power_dbm"),
                    "ber": lp.get("ber"),
                    "status": lp.get("status")
                })

        avg_osnr = "52.25 dB (baseline)" if not active else f"{round(sum(float(x['osnr_db']) for x in active) / len(active), 2)} dB"
        avg_ber = "< 1.00e-15" if not active else active[0]["ber"]

        return {
            "status": "OK",
            "query": "FULL_ROADM_OPTICAL_TELEMETRY",
            "roadm": {
                "name": roadm_name,
                "operational_status": "ACTIVE",
                "connected_transponders": tps,
                "transponder_count": len(tps),
                "connected_hosts": hosts,
                "host_count": len(hosts),
                "fiber_neighbors": neighbors,
                "optical_telemetry": {
                    "launch_power_dbm": "0.0 dBm",
                    "amplifier_noise_figure_db": 5.5,
                    "baseline_osnr": avg_osnr,
                    "estimated_ber": avg_ber,
                    "fec_threshold": "3.8e-3",
                    "path_health": "GOOD",
                    "span_physical_metrics": span_losses
                },
                "active_lightpath_count": len(active),
                "active_lightpaths_on_node": active
            }
        }

    # ──────────────────────────────────────────
    # OSNR RANKING
    # ──────────────────────────────────────────
    def get_osnr_ranking(self, is_lowest=True):
        roadms = sorted(self._safe_roadms().keys(), key=self._sort_name)
        lps = getattr(self.engine, "active_paths", []) or []

        roadm_osnr_map = {}
        for r in roadms:
            r_lps = [lp for lp in lps if r in str(lp.get("path", "")).lower()]
            if r_lps:
                min_osnr = min(float(lp.get("osnr", 52.25)) for lp in r_lps)
                roadm_osnr_map[r] = min_osnr

        for r in roadms:
            if r not in roadm_osnr_map:
                r_spans = [float(link.get("distance", 50)) for link in self._fiber_links() if link.get("src") == r or link.get("dst") == r]
                max_span = max(r_spans) if r_spans else 50.0
                est_osnr = round(52.25 - (10.0 * math.log10(max_span / 50.0)), 2)
                roadm_osnr_map[r] = est_osnr

        sorted_roadms = sorted(roadm_osnr_map.items(), key=lambda x: x[1])

        if is_lowest:
            target_r, target_val = sorted_roadms[0]
            title = "LOWEST_OSNR_ROADM_ANALYSIS"
            msg = f"ROADM {target_r} has the LOWEST OSNR in the network ({target_val} dB)."
        else:
            target_r, target_val = sorted_roadms[-1]
            title = "HIGHEST_OSNR_ROADM_ANALYSIS"
            msg = f"ROADM {target_r} has the HIGHEST (Best) OSNR in the network ({target_val} dB)."

        ranking = [{"roadm": r, "osnr_db": f"{val} dB"} for r, val in (sorted_roadms if is_lowest else reversed(sorted_roadms))]

        return {
            "status": "OK",
            "query": title,
            "analysis_result": {
                "target_roadm": target_r,
                "osnr_value": f"{target_val} dB",
                "direct_answer": msg
            },
            "all_roadms_osnr_ranking": ranking
        }

    # ──────────────────────────────────────────
    # HOST INFO
    # ──────────────────────────────────────────
    def get_host_info(self, host_name: str):
        host_name = (host_name or "").lower().strip().replace("host", "")
        num = "".join(ch for ch in host_name if ch.isdigit())
        host_name = f"h{num}" if num else host_name

        if host_name not in self._safe_hosts():
            return {"status": "FAILED", "error": f"Host '{host_name}' not found."}

        tp = self._host_to_tp().get(host_name)
        roadm = self._tp_to_roadm().get(tp) if tp else None
        idx = "".join(ch for ch in host_name if ch.isdigit()) or "0"
        return {
            "status": "OK",
            "query": "HOST_INFO",
            "host": {
                "name": host_name,
                "ip": f"10.0.0.{idx}",
                "subnet_mask": "255.0.0.0",
                "connected_transponder": tp,
                "connected_roadm": roadm
            }
        }

    # ──────────────────────────────────────────
    # TP UTILIZATION
    # ──────────────────────────────────────────
    def _get_tp_utilization(self):
        tps = sorted(self._safe_tps().keys(), key=self._sort_name)
        lps = getattr(self.engine, "active_paths", []) or []
        tp_to_roadm = self._tp_to_roadm()

        busy_tps = []
        free_tps = []

        for tp in tps:
            tp_hosts = [h for h, t in self._host_to_tp().items() if t == tp]
            tp_lps = []
            for lp in lps:
                if lp.get("src", "") in tp_hosts or lp.get("dst", "") in tp_hosts:
                    tp_lps.append(lp)

            roadm = tp_to_roadm.get(tp, "unknown")

            if tp_lps:
                busy_tps.append({
                    "transponder": tp,
                    "parent_roadm": roadm,
                    "connected_hosts": tp_hosts,
                    "active_lightpaths": len(tp_lps),
                    "lightpath_ids": [lp["id"] for lp in tp_lps],
                    "status": "BUSY"
                })
            else:
                free_tps.append({
                    "transponder": tp,
                    "parent_roadm": roadm,
                    "connected_hosts": tp_hosts,
                    "active_lightpaths": 0,
                    "status": "FREE"
                })

        return busy_tps, free_tps, tps

    # ──────────────────────────────────────────
    # ANSWER QUERY
    # ──────────────────────────────────────────
    def answer_query(self, text: str):
        t = (text or "").lower().strip()

        # STEP 0: Entity detection
        has_tp_word = bool(re.search(r"\b(?:transponder|tp)\b", t))
        has_roadm_word = bool(re.search(r"\b(?:roadm|roadam|rodam)\b", t))

        # ── 0.5. SPECIFIC LIGHTPATH / WDM SPECTRUM / FREQUENCY QUERY (NEW!) ──
        m_lp_query = re.search(r"\blp[-_]?(\d+)\b", t)
        is_wdm_inquiry = any(k in t for k in ["frequency", "freq", "wavelength", "channel", "spectrum", "lambda", "detail", "details"])

        if m_lp_query or (is_wdm_inquiry and "roadm" not in t and "tp" not in t):
            lps = getattr(self.engine, "active_paths", []) or []

            if m_lp_query:
                lp_num = int(m_lp_query.group(1))
                target_id = f"LP-{lp_num:03d}"
                found_lp = next((p for p in lps if p.get("id") == target_id or p.get("id") == f"LP-{lp_num}"), None)

                if found_lp:
                    return {
                        "status": "OK",
                        "query": f"LIGHTPATH_WDM_TELEMETRY_{target_id}",
                        "direct_answer": f"{target_id} ({found_lp.get('src')} -> {found_lp.get('dst')}) operates on Channel {found_lp.get('channel', 1)} ({found_lp.get('freq_thz', '193.1 THz')} / {found_lp.get('wavelength_nm', '1552.52 nm')}).",
                        "lightpath": {
                            "id": found_lp.get("id"),
                            "source": found_lp.get("src"),
                            "destination": found_lp.get("dst"),
                            "route": found_lp.get("path"),
                            "distance_km": found_lp.get("dist"),
                            "wdm_spectrum": {
                                "channel": found_lp.get("channel", 1),
                                "frequency_thz": found_lp.get("freq_thz", "193.1 THz"),
                                "wavelength_nm": found_lp.get("wavelength_nm", "1552.52 nm")
                            },
                            "optical_telemetry": {
                                "osnr_db": found_lp.get("osnr"),
                                "power_dbm": found_lp.get("power_dbm"),
                                "ber": found_lp.get("ber"),
                                "latency_ms": found_lp.get("latency_ms"),
                                "status": found_lp.get("status")
                            }
                        }
                    }
                else:
                    return {
                        "status": "FAILED",
                        "error": f"Lightpath '{target_id}' not found in active lightpaths.",
                        "active_lightpath_ids": [p["id"] for p in lps] if lps else ["No active lightpaths"]
                    }

            elif is_wdm_inquiry and lps:
                return {
                    "status": "OK",
                    "query": "WDM_SPECTRUM_ALLOCATION_SUMMARY",
                    "total_active_lightpaths": len(lps),
                    "wdm_spectrum_channels": [
                        {
                            "lightpath_id": p.get("id"),
                            "connection": f"{p.get('src')} -> {p.get('dst')}",
                            "channel": p.get("channel", 1),
                            "frequency": p.get("freq_thz", "193.1 THz"),
                            "wavelength": p.get("wavelength_nm", "1552.52 nm"),
                            "osnr": f"{p.get('osnr')} dB"
                        }
                        for p in lps
                    ]
                }

        # ── 1. OSNR RANKING ──
        lowest_keywords = [
            "kam osnr", "lowest osnr", "min osnr", "worst osnr",
            "sab se kam", "sb sy km", "sbse kam", "sabse kam", "minimum osnr",
            "sb sy k", "sb se k", "sabse k", "sab se k",
            "weakest osnr", "poor osnr", "bad osnr", "low osnr",
        ]
        lowest_single = ["kam", "km", "lowest", "min", "worst", "weak", "poor"]
        is_lowest_osnr = any(k in t for k in lowest_keywords) or (any(w in t for w in lowest_single) and "osnr" in t)

        highest_keywords = [
            "achi osnr", "acha osnr", "achay osnr", "accha osnr",
            "highest osnr", "best osnr", "max osnr",
            "sab se achi", "sab se acha", "sab se accha",
            "sb sy achi", "sb sy acha", "sb sy accha",
            "sbse achi", "sbse acha", "sbse accha",
            "sabse achi", "sabse acha", "sabse accha", "maximum osnr",
            "achi si osnr", "sabse zyada osnr", "sb sy zyada osnr",
            "strongest osnr", "good osnr", "high osnr", "better osnr",
        ]
        highest_single = ["achi", "acha", "achay", "accha", "highest", "best", "max", "strong", "zyada", "better"]
        is_highest_osnr = any(k in t for k in highest_keywords) or (any(w in t for w in highest_single) and "osnr" in t)

        if is_lowest_osnr:
            return self.get_osnr_ranking(is_lowest=True)
        if is_highest_osnr:
            return self.get_osnr_ranking(is_lowest=False)

        # ── 2. ROADM-to-ROADM Connectivity ──
        roadm_pair_match = re.search(
            r"(?:roadm|roadam|rodam|r)\s*(\d+)\s*(?:to|se|aur|and|from)\s*(?:roadm|roadam|rodam|r)\s*(\d+)",
            t
        )
        if roadm_pair_match:
            r1_name = f"r{roadm_pair_match.group(1)}"
            r2_name = f"r{roadm_pair_match.group(2)}"
            roadms = self._safe_roadms()

            if r1_name not in roadms or r2_name not in roadms:
                missing = r1_name if r1_name not in roadms else r2_name
                return {"status": "FAILED", "error": f"ROADM '{missing}' not found.", "available_roadms": sorted(roadms.keys(), key=self._sort_name)}

            direct_link = None
            for link in self._fiber_links():
                if (link["src"] == r1_name and link["dst"] == r2_name) or \
                   (link["src"] == r2_name and link["dst"] == r1_name):
                    direct_link = link
                    break

            r1_tps = [tp for tp, r in self._tp_to_roadm().items() if r == r1_name]
            r2_tps = [tp for tp, r in self._tp_to_roadm().items() if r == r2_name]
            r1_hosts = sorted([h for h, tp in self._host_to_tp().items() if tp in r1_tps], key=self._sort_name)
            r2_hosts = sorted([h for h, tp in self._host_to_tp().items() if tp in r2_tps], key=self._sort_name)

            active_on_route = [
                {"id": lp.get("id"), "src": lp.get("src"), "dst": lp.get("dst"), "osnr": lp.get("osnr"), "status": lp.get("status")}
                for lp in getattr(self.engine, "active_paths", []) or []
                if r1_name in str(lp.get("path", "")).lower() and r2_name in str(lp.get("path", "")).lower()
            ]

            result = {
                "status": "OK",
                "query": f"ROADM_TO_ROADM_{r1_name.upper()}_{r2_name.upper()}",
                "roadm_pair": f"{r1_name.upper()} <-> {r2_name.upper()}",
                "direct_fiber_link": "YES" if direct_link else "NO - Multi-hop required",
                "active_lightpaths_on_route": len(active_on_route),
                "active_lightpath_details": active_on_route,
                "hosts_on_source_roadm": r1_hosts,
                "hosts_on_dest_roadm": r2_hosts,
                "feasibility": "YES - Hosts on these ROADMs can be connected."
            }
            if direct_link:
                dist = float(direct_link.get("distance", 50))
                loss = round(0.20 * dist, 2)
                result["fiber_distance_km"] = dist
                result["span_loss_db"] = loss
                result["estimated_rx_power_dbm"] = round(0.0 - loss, 2)
                result["estimated_osnr_db"] = round(52.25 - (10.0 * math.log10(max(dist, 1) / 50.0)), 2)
            if r1_hosts and r2_hosts:
                result["suggested_command"] = f"connect {r1_hosts[0]} to {r2_hosts[0]}"
            return result

        # ── 3. TRANSPONDER Queries ──
        tp_keywords = [
            "transponder", "tp", "transponders", "tps",
            "which tp", "wich tp", "kaunsa tp", "konsa tp", "kis tp",
            "any tp", "koi tp", "all tp", "tp status", "tp busy", "tp free",
            "transponder busy", "transponder free", "transponder status",
        ]
        is_tp_query = has_tp_word or any(k in t for k in tp_keywords)

        if is_tp_query and not has_roadm_word:
            busy_tps, free_tps, all_tps = self._get_tp_utilization()
            tp_num_match = re.search(r"\b(?:tp|transponder)\s*(\d+)\b", t)
            if tp_num_match:
                tp_name = f"tp{tp_num_match.group(1)}"
                if tp_name not in self._safe_tps():
                    return {"status": "FAILED", "error": f"Transponder '{tp_name}' not found.", "available_tps": all_tps}

                roadm = self._tp_to_roadm().get(tp_name, "unknown")
                tp_hosts = sorted([h for h, tp in self._host_to_tp().items() if tp == tp_name], key=self._sort_name)
                tp_lps = [
                    {"id": lp.get("id"), "src": lp.get("src"), "dst": lp.get("dst"), "osnr": lp.get("osnr"), "status": lp.get("status")}
                    for lp in getattr(self.engine, "active_paths", []) or []
                    if lp.get("src") in tp_hosts or lp.get("dst") in tp_hosts
                ]

                is_removal_inquiry = any(w in t for w in ["remove", "delete", "disconnect", "saaf", "khatam", "hatao", "band"])

                if is_removal_inquiry:
                    if tp_lps:
                        return {
                            "status": "OK",
                            "query": f"TP_REMOVAL_FEASIBILITY_{tp_name.upper()}",
                            "transponder": tp_name,
                            "parent_roadm": roadm,
                            "connected_hosts": tp_hosts,
                            "removable_lightpaths": len(tp_lps),
                            "lightpath_details": tp_lps,
                            "direct_answer": f"YES! {len(tp_lps)} lightpath(s) on {tp_name} CAN be removed: {', '.join(lp['id'] for lp in tp_lps)}.",
                            "recommendation": f"To remove all, type: 'remove all hosts connected with {tp_name}'"
                        }
                    else:
                        return {
                            "status": "OK",
                            "query": f"TP_REMOVAL_FEASIBILITY_{tp_name.upper()}",
                            "transponder": tp_name,
                            "parent_roadm": roadm,
                            "connected_hosts": tp_hosts,
                            "removable_lightpaths": 0,
                            "direct_answer": f"No active lightpaths on {tp_name}. Nothing to remove.",
                            "recommendation": f"{tp_name} is already free."
                        }

                return {
                    "status": "OK",
                    "query": f"TRANSPONDER_{tp_name.upper()}_DETAIL",
                    "transponder": tp_name,
                    "parent_roadm": roadm,
                    "connected_hosts": tp_hosts,
                    "host_count": len(tp_hosts),
                    "active_lightpaths": len(tp_lps),
                    "lightpath_details": tp_lps,
                    "utilization": "BUSY" if tp_lps else "FREE"
                }

            is_busy = any(k in t for k in ["busy", "occupied", "mashroof", "load"])
            is_free = any(k in t for k in ["free", "available", "khali"])

            if is_busy and not is_free:
                msg = f"{len(busy_tps)} Transponder(s) currently BUSY: {', '.join(tp['transponder'] for tp in busy_tps)}." if busy_tps else "All Transponders are currently FREE."
                return {
                    "status": "OK", "query": "TP_BUSY_STATUS",
                    "direct_answer": msg,
                    "busy_transponders": busy_tps, "free_transponders": free_tps,
                    "total_transponders": len(all_tps),
                    "utilization_percent": f"{round(len(busy_tps)/len(all_tps)*100, 1)}%" if all_tps else "0%"
                }
            elif is_free and not is_busy:
                msg = f"{len(free_tps)} Transponder(s) FREE: {', '.join(tp['transponder'] for tp in free_tps)}." if free_tps else "ALL Transponders are BUSY."
                suggestions = []
                for ftp in free_tps:
                    if ftp["connected_hosts"]:
                        suggestions.append(f"{ftp['transponder']} ({ftp['parent_roadm']}): {', '.join(ftp['connected_hosts'][:3])}")
                rec = "Connect hosts via free transponders."
                if len(free_tps) >= 2 and free_tps[0]["connected_hosts"] and free_tps[1]["connected_hosts"]:
                    rec = f"Try: 'connect {free_tps[0]['connected_hosts'][0]} to {free_tps[1]['connected_hosts'][0]}'"
                return {
                    "status": "OK", "query": "TP_FREE_AVAILABLE",
                    "direct_answer": msg,
                    "free_transponders": free_tps, "busy_transponders": busy_tps,
                    "total_transponders": len(all_tps),
                    "hosts_on_free_tps": suggestions,
                    "recommendation": rec
                }
            else:
                return {
                    "status": "OK", "query": "TP_UTILIZATION_OVERVIEW",
                    "direct_answer": f"Out of {len(all_tps)} Transponders: {len(busy_tps)} BUSY, {len(free_tps)} FREE.",
                    "busy_transponders": busy_tps, "free_transponders": free_tps,
                    "total_transponders": len(all_tps),
                    "utilization_percent": f"{round(len(busy_tps)/len(all_tps)*100, 1)}%" if all_tps else "0%"
                }

        # ── 4. ROADM Utilization Queries ──
        roadm_util_keywords = [
            "busy", "free", "available", "occupied", "utilized",
            "khali", "mashroof", "load", "traffic", "usage",
            "which roadm", "wich roadm", "kaunsa roadm", "konsa roadm",
            "kis roadm", "any roadm", "koi roadm", "all roadm",
            "roadm status", "roadm utilization", "roadm capacity"
        ]
        has_optical_metric = any(k in t for k in ["osnr", "snr", "ber", "signal", "quality"])

        is_roadm_util_query = (
            (has_roadm_word or any(k in t for k in roadm_util_keywords))
            and not is_tp_query
            and not has_optical_metric
        )

        if is_roadm_util_query:
            roadms = sorted(self._safe_roadms().keys(), key=self._sort_name)
            lps = getattr(self.engine, "active_paths", []) or []

            busy_roadms = []
            free_roadms = []
            for r in roadms:
                r_lps = [lp for lp in lps if r in str(lp.get("path", "")).lower()]
                if r_lps:
                    busy_roadms.append({"roadm": r, "active_lightpaths": len(r_lps), "lightpath_ids": [lp["id"] for lp in r_lps], "status": "BUSY"})
                else:
                    free_roadms.append({"roadm": r, "active_lightpaths": 0, "status": "FREE"})

            is_busy = any(k in t for k in ["busy", "occupied", "mashroof", "load", "traffic"])
            is_free = any(k in t for k in ["free", "available", "khali", "connect"])

            if is_busy and not is_free:
                msg = f"{len(busy_roadms)} ROADM(s) currently BUSY: {', '.join(r['roadm'] for r in busy_roadms)}." if busy_roadms else "All ROADMs are FREE."
                return {"status": "OK", "query": "ROADM_BUSY_STATUS", "direct_answer": msg, "busy_roadms": busy_roadms, "free_roadms": free_roadms, "total_roadms": len(roadms), "utilization_percent": f"{round(len(busy_roadms)/len(roadms)*100, 1)}%" if roadms else "0%"}
            elif is_free and not is_busy:
                if free_roadms:
                    free_names = [r["roadm"] for r in free_roadms]
                    suggestions = []
                    for fr in free_roadms:
                        r_tps = [tp for tp, r in self._tp_to_roadm().items() if r == fr["roadm"]]
                        r_hosts = [h for h, tp in self._host_to_tp().items() if tp in r_tps]
                        if r_hosts:
                            suggestions.append(f"{fr['roadm']}: {', '.join(r_hosts[:3])}{'...' if len(r_hosts) > 3 else ''}")
                    return {"status": "OK", "query": "ROADM_FREE_AVAILABLE", "direct_answer": f"{len(free_roadms)} ROADM(s) FREE: {', '.join(free_names)}.", "free_roadms": free_roadms, "busy_roadms": busy_roadms, "total_roadms": len(roadms), "hosts_on_free_roadms": suggestions}
                else:
                    all_connected_hosts = set()
                    for lp in getattr(self.engine, "active_paths", []) or []:
                        all_connected_hosts.add(lp.get("src"))
                        all_connected_hosts.add(lp.get("dst"))

                    all_hosts = set(self._safe_hosts().keys())
                    available_hosts = sorted(all_hosts - all_connected_hosts, key=self._sort_name)

                    if available_hosts and len(available_hosts) >= 2:
                        suggested = f"connect {available_hosts[0]} to {available_hosts[1]}"
                        return {
                            "status": "OK",
                            "query": "ROADM_ALL_BUSY_BUT_CONNECTIONS_POSSIBLE",
                            "direct_answer": f"All {len(roadms)} ROADMs are currently carrying traffic, BUT new connections are STILL POSSIBLE because {len(available_hosts)} hosts are still free.",
                            "busy_roadms": busy_roadms,
                            "free_roadms": [],
                            "total_roadms": len(roadms),
                            "total_available_hosts": len(available_hosts),
                            "available_hosts_sample": available_hosts[:10],
                            "recommendation": f"Try: '{suggested}' — ROADMs share capacity across multiple lightpaths.",
                            "note": "ROADMs being 'busy' means they have active lightpaths, but they can carry additional lightpaths too. New connections work as long as source/destination hosts are available."
                        }
                    else:
                        return {
                            "status": "OK",
                            "query": "ROADM_FULLY_SATURATED",
                            "direct_answer": "All ROADMs are busy AND all hosts are already connected. Network at maximum utilization.",
                            "busy_roadms": busy_roadms,
                            "free_roadms": [],
                            "total_roadms": len(roadms),
                            "recommendation": "Remove existing lightpaths to free up hosts for new connections."
                        }
            else:
                return {"status": "OK", "query": "ROADM_UTILIZATION_OVERVIEW", "direct_answer": f"Out of {len(roadms)} ROADMs: {len(busy_roadms)} BUSY, {len(free_roadms)} FREE.", "busy_roadms": busy_roadms, "free_roadms": free_roadms, "total_roadms": len(roadms), "utilization_percent": f"{round(len(busy_roadms)/len(roadms)*100, 1)}%" if roadms else "0%"}

        # ── 5. Active Paths on Specific ROADM ──
        m_roadm = re.search(r"\b(?:roadm|roadam|rodam|r)\s*(\d+)\b", t)
        if m_roadm and any(k in t for k in ["active", "path", "lightpath", "metrics", "metric"]):
            roadm_name = f"r{m_roadm.group(1)}"
            active_lps = [lp for lp in getattr(self.engine, "active_paths", []) or [] if roadm_name in str(lp.get("path", "")).lower()]
            if active_lps:
                return {"status": "OK", "query": f"ACTIVE_LPS_ON_{roadm_name.upper()}", "roadm": roadm_name, "active_lightpath_count": len(active_lps), "active_lightpaths_metrics": active_lps}
            else:
                return {"status": "OK", "query": f"NO_ACTIVE_LPS_ON_{roadm_name.upper()}", "message": f"No active lightpaths through {roadm_name}.", "roadm_baseline_telemetry": self.get_roadm_info(roadm_name).get("roadm", {})}

        # ── 6. Methodology Guide ──
        if any(k in t for k in ["tarika", "tareeka", "kaise", "kasy", "how to connect", "how do i", "procedure", "method", "guide"]):
            return {
                "status": "OK", "query": "SDON_PROVISIONING_GUIDE",
                "network_concept": "In an Optical SDON, transponders cannot be connected directly without terminal hosts.",
                "step_by_step_procedure": [
                    "Step 1: Identify source and destination hosts (e.g., Host 1 on TP1, Host 11 on TP3).",
                    "Step 2: Type: 'connect host 1 to host 11'.",
                    "Step 3: Controller calculates optimal optical span across ROADMs.",
                    "Step 4: Controller provisions veth tunnels, ARP rules, and static IP routes."
                ]
            }

        # ── 7. 2-Host Feasibility ──
        cleaned = re.sub(r"\b\d+\s*(?:ghz|mhz|hz|gbps|mbps|km)\b", "", t)
        no_roadm_tp = re.sub(r"\b(?:roadm|roadam|rodam|r|tp|transponder)\s*\d+\b", "", cleaned)
        host_matches = re.findall(r"\b(?:host|h)\s*(\d+)\b", no_roadm_tp)
        if len(host_matches) < 2:
            generic = re.findall(r"\b\d+\b", no_roadm_tp)
            if len(generic) >= 2:
                host_matches = generic

        if len(host_matches) >= 2:
            h1_name = f"h{host_matches[0]}"
            h2_name = f"h{host_matches[1]}"
            active_lps = getattr(self.engine, "active_paths", []) or []
            existing_lp = next((lp for lp in active_lps if (lp["src"] == h1_name and lp["dst"] == h2_name) or (lp["src"] == h2_name and lp["dst"] == h1_name)), None)
            is_removal_inquiry = any(w in t for w in ["remove", "delete", "disconnect", "saaf", "khatam", "hatao", "hata", "band"])

            if existing_lp:
                if is_removal_inquiry:
                    return {"status": "OK", "query": "REMOVAL_FEASIBILITY", "connection_state": "CONNECTED_CAN_BE_REMOVED", "message": f"YES! {h1_name} and {h2_name} ARE connected via {existing_lp['id']}. Can be safely removed.", "lightpath_id": existing_lp["id"], "recommendation": f"Type: 'remove {existing_lp['id']}'"}
                else:
                    return {
                        "status": "OK",
                        "query": "PATH_ANALYSIS",
                        "connection_state": "ALREADY_CONNECTED",
                        "message": f"{h1_name} and {h2_name} are ALREADY CONNECTED via {existing_lp['id']}.",
                        "active_lightpath_details": {
                            "lightpath_id": existing_lp["id"],
                            "source": existing_lp["src"],
                            "destination": existing_lp["dst"],
                            "physical_path": existing_lp["path"],
                            "wdm_spectrum": {
                                "channel": existing_lp.get("channel", 1),
                                "frequency": existing_lp.get("freq_thz", "193.1 THz"),
                                "wavelength": existing_lp.get("wavelength_nm", "1552.52 nm")
                            },
                            "total_distance_km": existing_lp["dist"],
                            "current_osnr": existing_lp["osnr"],
                            "ber": existing_lp["ber"],
                            "status": existing_lp["status"]
                        }
                    }
            else:
                if is_removal_inquiry:
                    return {"status": "OK", "query": "REMOVAL_FEASIBILITY", "connection_state": "NOT_CONNECTED", "message": f"No lightpath between {h1_name} and {h2_name}. Nothing to remove.", "recommendation": f"Type: 'connect {h1_name} to {h2_name}' to create one."}

                path_info = self.engine.find_path(h1_name, h2_name)
                if path_info:
                    from engine import OpticalPhysics
                    metrics = OpticalPhysics.calc(path_info["distance"], path_info["hops"])
                    return {"status": "OK", "query": "PATH_FEASIBILITY_CHECK", "connection_state": "FEASIBLE_NOT_YET_PROVISIONED", "message": f"YES! {h1_name} and {h2_name} CAN be connected.", "prospective_optical_route": " -> ".join(path_info["path"]), "total_distance_km": path_info["distance"], "estimated_hops": path_info["hops"], "estimated_osnr": f"{metrics['osnr_db']} dB", "estimated_ber": metrics["ber"], "link_feasibility": metrics["link_status"], "recommendation": f"Type 'connect {h1_name} to {h2_name}' to activate."}

        # ── 8. Specific ROADM Info ──
        if m_roadm:
            r_info = self.get_roadm_info(f"r{m_roadm.group(1)}")
            if "host" in t and "roadm" in t and r_info["status"] == "OK":
                r = r_info["roadm"]
                return {"status": "OK", "query": "HOSTS_ON_ROADM", "roadm": r["name"], "hosts": r["connected_hosts"], "count": r["host_count"]}
            return r_info

        # ── 9. Single Host Info ──
        single_host = re.findall(r"\b(?:host|h)\s*(\d+)\b", t)
        if len(single_host) == 1 and any(k in t for k in ["ip", "info", "detail", "where", "status"]):
            return self.get_host_info(f"h{single_host[0]}")

        # ── 10. General OSNR / Optical Metrics ──
        if any(k in t for k in ["snr", "osnr", "ber", "power"]):
            lps = getattr(self.engine, "active_paths", [])
            if lps:
                return {"status": "OK", "query": "OPTICAL_METRICS_ACTIVE", "active_lightpaths_metrics": lps}
            return {"status": "OK", "query": "OPTICAL_METRICS_INFO", "message": "No active lightpaths. OSNR is evaluated per active lightpath.", "default_span_osnr": "52.25 dB per 50km span"}

        # ── 11. Active Lightpaths List ──
        if any(k in t for k in ["active", "lightpath", "lightpaths", "connection", "established", "show"]):
            lps = getattr(self.engine, "active_paths", []) or []
            if lps:
                return {"status": "OK", "query": "ACTIVE_LIGHTPATHS_LIST", "count": len(lps), "lightpaths": lps}
            return {"status": "OK", "query": "ACTIVE_LIGHTPATHS_LIST", "count": 0, "message": "No active lightpaths in the network."}

        # ── 12. Fallback ──
        summary_data = self.get_summary()
        return {
            "status": "OK", "query": "NETWORK_SUMMARY",
            "total_roadms": summary_data["total_roadms"],
            "total_transponders": summary_data["total_transponders"],
            "total_hosts": summary_data["total_hosts"],
            "total_fiber_links": summary_data["total_fiber_links"],
            "roadms": summary_data["roadms"],
            "transponders": summary_data["transponders"],
            "hosts": summary_data["hosts"],
            "fiber_links": summary_data["fiber_links"]
        }


def build_discovery(engine):
    return ResourceDiscovery(engine)