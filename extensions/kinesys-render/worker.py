#!/usr/bin/env python3
"""kinesys-render extension worker, slice 1: validate only."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "contract"))
from envelope import check_envelope  # noqa: E402

FIELDS = {"playbook", "audio", "out", "seed", "idempotency_key"}
REQUIRED = {"playbook", "audio", "out", "idempotency_key"}


def handle(env, check_file=True):
    spec = env.get("spec", {})
    base = {"spec_hash": env.get("spec_hash", ""),
            "idempotency_key": spec.get("idempotency_key", "")}
    unknown = set(spec) - FIELDS
    if unknown:
        return {**base, "status": "refused",
                "reason": f"unknown fields: {sorted(unknown)}"}
    missing = sorted(REQUIRED - set(spec))
    if missing:
        return {**base, "status": "refused",
                "reason": f"missing required fields: {missing}"}
    ok, reason = check_envelope(env, require_approval=False)
    if not ok:
        return {**base, "status": "refused", "reason": reason}
    if env.get("verb") != "validate":
        return {**base, "status": "refused",
                "reason": "render execution is a later slice; validate only"}
    if check_file:
        for field in ("playbook", "audio"):
            if not os.path.exists(spec[field]):
                return {**base, "status": "refused",
                        "reason": f"{field} not found on delegate: {spec[field]}"}
    return {**base, "status": "validated", "out": spec["out"],
            "seed": spec.get("seed", 343)}
