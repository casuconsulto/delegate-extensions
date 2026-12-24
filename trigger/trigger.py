#!/usr/bin/env python3
"""tacitus-side trigger: propose -> oz approves -> dispatch envelope.

propose prints the exact spec + hash for oz to approve in chat.
dispatch refuses without an approval record matching the hash
(except dry-run). transport slice 1: write envelope json to a file
(inbox dir on the delegate, delivered via grant/local-agent) or
stdout. relay transport lands with delegate master wiring.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "contract"))
from envelope import make_envelope, spec_hash, check_envelope  # noqa: E402


def proposal_text(extension, verb, spec):
    lines = [f"{extension} {verb} proposal", f"spec_hash: {spec_hash(spec)}"]
    for key in sorted(spec):
        value = spec[key]
        if key == "description" and len(str(value)) > 400:
            value = str(value)[:400] + "…"
        lines.append(f"  {key}: {value}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("propose", "dispatch"):
        p = sub.add_parser(name)
        p.add_argument("--extension", default="youtube-upload")
        p.add_argument("--verb", default="upload")
        p.add_argument("--spec", required=True, help="spec json file")
        p.add_argument("--dry-run", action="store_true")
        if name == "dispatch":
            p.add_argument("--approved-by", default="")
            p.add_argument("--proposal-id", default="")
            p.add_argument("--out", default="-", help="envelope path or -")
    args = ap.parse_args()
    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    if args.cmd == "propose":
        print(proposal_text(args.extension, args.verb, spec))
        return
    approval = None
    if args.approved_by:
        approval = {"spec_hash": spec_hash(spec),
                    "approved_by": args.approved_by,
                    "approved_at": int(time.time()),
                    "proposal_id": args.proposal_id}
    env = make_envelope(args.extension, args.verb, spec,
                        approval=approval, dry_run=args.dry_run)
    ok, reason = check_envelope(
        env, require_approval=args.verb == "upload" and not args.dry_run)
    if not ok:
        sys.exit(f"refused: {reason}")
    text = json.dumps(env, indent=2, ensure_ascii=False)
    if args.out == "-":
        print(text)
    else:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"envelope written: {args.out} ({reason})")


if __name__ == "__main__":
    main()
