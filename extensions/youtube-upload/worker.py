#!/usr/bin/env python3
"""youtube-upload extension worker. runs on the delegate (lenovo).

structured spec in, result data out. argv is constructed here, never
supplied by the caller. dry-run validates schema, file, approval
shape, and argv without touching youtube. real upload shells to the
existing uploader beside the credentials; channel verification stays
in the uploader.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "contract"))
from envelope import Ledger, check_envelope  # noqa: E402

FIELDS = {"file", "title", "description", "playlist", "synthetic",
          "made_for_kids", "keep_private", "suno_id", "idempotency_key"}
REQUIRED = {"file", "title", "description", "idempotency_key"}
BOOLS = {"synthetic", "made_for_kids", "keep_private"}
DEFAULT_UPLOADER = r"C:\Users\oz\tools\yt\yt_upload.py"


def validate_spec(spec):
    errors = []
    unknown = set(spec) - FIELDS
    if unknown:
        errors.append(f"unknown fields: {sorted(unknown)}")
    for field in sorted(REQUIRED - set(spec)):
        errors.append(f"missing required field: {field}")
    for field in BOOLS & set(spec):
        if not isinstance(spec[field], bool):
            errors.append(f"{field} must be boolean")
    if isinstance(spec.get("title"), str) and not (1 <= len(spec["title"]) <= 100):
        errors.append("title length must be 1-100")
    return errors


def build_argv(spec, uploader=DEFAULT_UPLOADER, python=sys.executable):
    argv = [python, uploader, "--file", spec["file"],
            "--title", spec["title"], "--description", spec["description"]]
    if spec.get("playlist"):
        argv += ["--playlist", spec["playlist"]]
    if spec.get("synthetic"):
        argv.append("--synthetic")
    if spec.get("made_for_kids"):
        argv.append("--made-for-kids")
    if spec.get("keep_private"):
        argv.append("--keep-private")
    return argv


def handle(env, ledger_path, uploader=DEFAULT_UPLOADER, runner=subprocess.run,
           check_file=True):
    spec = env.get("spec", {})
    base = {"spec_hash": env.get("spec_hash", ""),
            "idempotency_key": spec.get("idempotency_key", "")}
    errors = validate_spec(spec)
    if errors:
        return {**base, "status": "refused", "reason": "; ".join(errors)}
    ledger = Ledger(ledger_path)
    prior = ledger.get(spec["idempotency_key"])
    if prior and not env.get("dry_run"):
        return {**prior, "status": "duplicate",
                "reason": "idempotency_key already recorded; not re-executed"}
    ok, reason = check_envelope(env, require_approval=env.get("verb") == "upload")
    if not ok:
        return {**base, "status": "refused", "reason": reason}
    argv = build_argv(spec, uploader=uploader)
    if check_file and not os.path.exists(spec["file"]):
        return {**base, "status": "refused",
                "reason": f"file not found on delegate: {spec['file']}",
                "argv": argv}
    if env.get("dry_run") or env.get("verb") == "validate":
        return {**base, "status": "validated", "argv": argv,
                "file_bytes": os.path.getsize(spec["file"]) if check_file else None}
    proc = runner(argv, capture_output=True, text=True, timeout=3600)
    if proc.returncode != 0:
        result = {**base, "status": "failed",
                  "reason": (proc.stderr or proc.stdout)[-2000:]}
        return ledger.record(result)
    try:
        up = json.loads(proc.stdout[proc.stdout.rindex("{"):])
    except (ValueError, KeyError):
        up = {}
    result = {**base, "status": "uploaded",
              "video_id": up.get("id"), "url": up.get("url"),
              "privacy_status": up.get("privacyStatus"),
              "playlist_added": bool(spec.get("playlist"))}
    return ledger.record(result)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--envelope", required=True, help="envelope json file")
    ap.add_argument("--ledger", default=os.path.join(
        os.path.dirname(__file__), "ledger.jsonl"))
    ap.add_argument("--uploader", default=DEFAULT_UPLOADER)
    args = ap.parse_args()
    with open(args.envelope, encoding="utf-8") as f:
        env = json.load(f)
    print(json.dumps(handle(env, args.ledger, uploader=args.uploader),
                     indent=2, ensure_ascii=False))
