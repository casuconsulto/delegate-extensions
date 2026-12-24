# delegate-extensions

extensions for the delegate system: each capability vendors its own
language — verbs, payload schema, result shape, control surface —
while delegate core stays dumb (transport, identity, approval
binding, opaque payloads). spec: `delegate-extensions.md` in the
casuconsulto specs repo; core spec: `delegate-system.md` there.

a delegate is another machine oz controls (first: the lenovo over
tailscale). an extension is how a capability speaks to it: tacitus
publishes a structured job spec, oz approves the exact spec
(hash-bound), the worker on the delegate executes and returns result
data. payloads are fields, never shell strings.

## pieces

- `contract/envelope.py` — envelope, canonical spec hash, approval
  check (hash match, oz, 24h ttl), idempotency ledger.
- `extensions/youtube-upload/` — manifest, schemas, worker (dry-run
  validate; real upload via the existing uploader beside the
  credentials on the lenovo), pane.
- `extensions/kinesys-render/` — manifest, schemas, validate-only
  worker, pane. proof the contract generalizes.
- `trigger/trigger.py` — tacitus side: `propose` prints spec + hash
  for approval; `dispatch` writes the envelope, refusing unapproved
  publishing verbs.
- `infra/registration.json` — pane registration for the infra shell
  (mount point + identity + theme tokens; extension renders its own
  piece). unmounted in slice 1.
- `casu-stub.md` — casu verb namespace + doctor debt-by-name.

## run

```sh
python3 -m unittest discover tests
python3 trigger/trigger.py propose --spec spec.json
python3 trigger/trigger.py dispatch --spec spec.json --dry-run --out env.json
python3 extensions/youtube-upload/worker.py --envelope env.json
```

dry-run needs no approval and touches nothing. a real upload needs
an approval record matching the spec hash and runs only on the
delegate where the file and credentials live.
