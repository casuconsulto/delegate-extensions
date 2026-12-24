"""delegate extension contract: envelope, canonical hash, approval, ledger.

core stays dumb: this module knows envelopes, not extension vocabulary.
spec: specs repo delegate-extensions.md
"""
import hashlib
import json
import os
import time

APPROVAL_TTL_SECS = 24 * 3600


def canonical(spec):
    return json.dumps(spec, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def spec_hash(spec):
    return hashlib.sha256(canonical(spec).encode()).hexdigest()


def make_envelope(extension, verb, spec, approval=None, dry_run=False):
    return {
        "extension": extension,
        "verb": verb,
        "spec": spec,
        "spec_hash": spec_hash(spec),
        "approval": approval,
        "dry_run": bool(dry_run),
        "created_at": int(time.time()),
    }


def check_envelope(env, require_approval=True, now=None):
    """return (ok, reason). approval binds to the exact spec hash."""
    now = int(time.time()) if now is None else now
    for field in ("extension", "verb", "spec", "spec_hash"):
        if field not in env:
            return False, f"missing envelope field: {field}"
    if spec_hash(env["spec"]) != env["spec_hash"]:
        return False, "spec_hash mismatch: spec changed after hashing"
    if env.get("dry_run") or not require_approval:
        return True, "dry-run: no approval needed"
    approval = env.get("approval")
    if not approval:
        return False, "missing approval: publishing verbs need oz approval"
    if approval.get("spec_hash") != env["spec_hash"]:
        return False, "approval hash mismatch: approved spec is not this spec"
    if approval.get("approved_by") != "oz":
        return False, "approval not from oz"
    age = now - int(approval.get("approved_at", 0))
    if age < 0 or age > APPROVAL_TTL_SECS:
        return False, f"approval stale or future-dated: age {age}s"
    return True, "approved"


class Ledger:
    """append-only idempotency ledger, one json object per line."""

    def __init__(self, path):
        self.path = path

    def get(self, key):
        if not os.path.exists(self.path):
            return None
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row.get("idempotency_key") == key:
                    return row
        return None

    def record(self, result):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return result
