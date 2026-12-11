"""Duplicate Detection Engine: exact, normalized, composite-key, RapidFuzz fuzzy, and geo proximity."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any

from rapidfuzz import fuzz


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def detect_duplicates(
    rows: list[dict[str, Any]],
    *,
    key_columns: list[str] | None = None,
    fuzzy_name_col: str | None = "hotel_name",
    fuzzy_address_col: str | None = "address",
    city_col: str | None = "city",
    lat_col: str | None = "latitude",
    lon_col: str | None = "longitude",
    similarity_threshold: float = 85.0,
    max_geo_meters: float = 250.0,
) -> list[dict[str, Any]]:
    """Detect exact, normalized, composite, and fuzzy/geo duplicate groups without auto-merging."""
    groups: list[dict[str, Any]] = []
    assigned_rows: set[int] = set()

    if not rows:
        return groups

    cols = key_columns or [c for c in rows[0].keys() if not c.startswith("_")]

    # 1. Exact / whitespace-normalized / case-insensitive composite key matching
    buckets: dict[str, list[int]] = defaultdict(list)
    for idx, r in enumerate(rows):
        sig = "|".join(_norm(r.get(c, "")) for c in cols)
        if sig.strip("|"):
            buckets[sig].append(idx)

    for sig, idxs in buckets.items():
        if len(idxs) > 1:
            groups.append({
                "match_type": "exact_normalized",
                "similarity_score": 100.0,
                "match_keys": cols,
                "row_indices": idxs,
            })
            assigned_rows.update(idxs)

    # 2. Fuzzy hotel/entity matching (RapidFuzz + optional geo proximity)
    if fuzzy_name_col and fuzzy_name_col in rows[0]:
        remaining = [i for i in range(len(rows)) if i not in assigned_rows and _norm(rows[i].get(fuzzy_name_col))]
        # Group by city if present to avoid O(N^2) blowup on large datasets
        city_buckets: dict[str, list[int]] = defaultdict(list)
        for i in remaining:
            c_key = _norm(rows[i].get(city_col, "")) if city_col and city_col in rows[i] else "_all"
            city_buckets[c_key or "_all"].append(i)

        used_fuzzy: set[int] = set()
        for _c_key, idxs in city_buckets.items():
            for pos, i in enumerate(idxs):
                if i in used_fuzzy:
                    continue
                name_i = _norm(rows[i].get(fuzzy_name_col))
                addr_i = _norm(rows[i].get(fuzzy_address_col, "")) if fuzzy_address_col else ""
                cluster = [i]
                best_sim = 0.0
                for j in idxs[pos + 1 :]:
                    if j in used_fuzzy:
                        continue
                    name_j = _norm(rows[j].get(fuzzy_name_col))
                    name_sim = fuzz.token_sort_ratio(name_i, name_j)
                    if name_sim < similarity_threshold:
                        continue
                    score = float(name_sim)
                    if addr_i and fuzzy_address_col:
                        addr_j = _norm(rows[j].get(fuzzy_address_col, ""))
                        if addr_j:
                            addr_sim = fuzz.token_set_ratio(addr_i, addr_j)
                            score = (name_sim * 0.65) + (addr_sim * 0.35)
                    if score >= similarity_threshold:
                        # Optional geographic proximity check when coordinates exist
                        geo_ok = True
                        if lat_col and lon_col:
                            try:
                                la1, lo1 = float(rows[i].get(lat_col) or ""), float(rows[i].get(lon_col) or "")
                                la2, lo2 = float(rows[j].get(lat_col) or ""), float(rows[j].get(lon_col) or "")
                                if haversine_meters(la1, lo1, la2, lo2) > max_geo_meters:
                                    geo_ok = False
                            except (TypeError, ValueError):
                                pass
                        if geo_ok:
                            cluster.append(j)
                            used_fuzzy.add(j)
                            best_sim = max(best_sim, round(score, 2))
                if len(cluster) > 1:
                    used_fuzzy.add(i)
                    groups.append({
                        "match_type": "fuzzy_entity",
                        "similarity_score": best_sim,
                        "match_keys": [k for k in (fuzzy_name_col, fuzzy_address_col, city_col) if k],
                        "row_indices": cluster,
                    })

    return groups
