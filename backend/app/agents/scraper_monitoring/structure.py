"""Website HTML & JSON Structure Change Detection (ignoring dynamic noise)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from bs4 import BeautifulSoup


def compute_html_structure_fingerprint(
    html_content: str,
    *,
    exclude_selectors: list[str] | None = None,
    expected_selectors: list[str] | None = None,
) -> dict[str, Any]:
    """Fingerprint DOM tag hierarchy excluding dynamic ads/timestamps, and verify expected selectors."""
    soup = BeautifulSoup(html_content, "lxml")

    for sel in exclude_selectors or ["script", "style", "noscript", ".timestamp", ".ad-banner", "[data-session-id]"]:
        try:
            for node in soup.select(sel):
                node.decompose()
        except Exception:
            continue

    tag_skeleton: list[str] = []
    for tag in soup.find_all(True):
        classes = sorted(tag.get("class") or [])
        tag_id = tag.get("id") or ""
        # Ignore hash-like dynamic ids
        if len(tag_id) > 20 and any(ch.isdigit() for ch in tag_id):
            tag_id = ""
        tag_skeleton.append(f"{tag.name}#{tag_id}.{'.'.join(classes[:3])}")
        if len(tag_skeleton) >= 500:
            break

    fingerprint = hashlib.sha256("|".join(tag_skeleton).encode("utf-8")).hexdigest()

    missing_selectors: list[str] = []
    for sel in expected_selectors or []:
        try:
            if not soup.select(sel):
                missing_selectors.append(sel)
        except Exception:
            missing_selectors.append(sel)

    sanitized_excerpt = soup.body.get_text(" ", strip=True)[:500] if soup.body else soup.get_text(" ", strip=True)[:500]
    return {
        "fingerprint": fingerprint,
        "element_count": len(tag_skeleton),
        "missing_selectors": missing_selectors,
        "structure_ok": len(missing_selectors) == 0,
        "sanitized_excerpt": sanitized_excerpt,
    }


def compute_json_schema_signature(payload: Any, required_keys: list[str] | None = None) -> dict[str, Any]:
    sample = payload[0] if isinstance(payload, list) and payload else payload
    keys = sorted(sample.keys()) if isinstance(sample, dict) else []
    missing = [k for k in (required_keys or []) if k not in keys]
    sig = hashlib.sha256(json.dumps(keys).encode("utf-8")).hexdigest()
    return {
        "schema_hash": sig,
        "observed_keys": keys,
        "missing_required_keys": missing,
        "schema_ok": len(missing) == 0,
    }
