# WorkBridge CLI

**Move your software. Keep your business logic.**

Candidate public core, v0.1.0-alpha.2. Local canonical model verification for Jira DC to OpenProject. Not an importer, not a live API connector, not a public release or cutover certification. No cloud account or workspace server included.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
workbridge --version
workbridge doctor
workbridge demo --scenario broken --out evidence/broken
workbridge demo --scenario corrected --out evidence/corrected
workbridge demo --scenario clean --gate --out evidence/clean
```

Broken demo: three FAIL, one UNKNOWN, one UNSUPPORTED; BLOCKED. Corrected demo remains BLOCKED on unknown and unsupported rules. The separate clean supported subset yields GO within its offline scope. Each generates 192 test cases. The CLI never executes opaque plugin scripts or modifies vendor systems.

Use `workbridge init` in an empty folder to create fixture inputs and config. Replace inputs with authorized, sanitized canonical exports; refer to `docs/IR.md` and `schemas/`. `workbridge scan` validates files rather than scanning live systems; `map import` validates a mapping; `compare` and `test --mode offline` evaluate models; `repair plan --dry-run` generates review-only plans; `verify` gates; `report` exports evidence. CLI exit codes: 0 policy met, 2 blocked, 3 invalid config, 4 runtime/I/O or unsupported staging.

## Developer tests

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
python -m build
```

Candidate wheel/sdist in release-assets; rebuild after changing source/license. The public distribution does not include `serve`, FastAPI, SQLite or the workspace UI. The private workspace uses the same Python namespace and CLI command, so install them in separate environments.

## Release and license

No GitHub/PyPI publication has occurred. Confirm brand, package name, licensing and dependency review before release. `LICENSE-APACHE-2.0-PROPOSED.txt` is a candidate license text; owner must approve and apply it. See `docs/PUBLISHING.md`. No real customer data, secrets or vendor installation media. Never publish confidential evidence.
