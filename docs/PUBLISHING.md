# WorkBridge distribution guide / 0.1.0-alpha.2

Three distinct deliverables. None has been published on your behalf.

| Deliverable | Destination | Contents |
|---|---|---|
| `WorkBridge_Public_CLI_alpha2.zip` | Public GitHub repository after review | Python CLI, canonical models, verification engine, fixtures, schema, tests, docs, CI and candidate release assets. No workspace server or private UI. |
| `WorkBridge_Website_alpha2.zip` | Vercel / static hosting, separate marketing repository | Your bilingual landing page, synthetic browser demo, product pages, docs, pricing proposals and contact draft. No database, no credentials. |
| `WorkBridge_Workspace_alpha2.zip` | Private repository and local Mac / private controlled deployment | Full Python package including engine, FastAPI, SQLite, UI, guide, tour, Docker files and tests. Not a public SaaS. |

## 1. Public CLI repository

Review WorkBridge branding, package-name availability, code ownership, proposed Apache-2.0 license and dependency licensing before you publish. `LICENSE-APACHE-2.0-PROPOSED.txt` is a candidate text, not an applied license. If approved, rename to `LICENSE` and update pyproject metadata. WorkBridge CLI uses a provisional distribution name `workbridge-cli`; no package has been reserved/published. Use GitHub alpha Releases first.

Extract public CLI ZIP, enter `workbridge-cli`:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
workbridge demo --scenario clean --gate --out evidence/clean
workbridge demo --scenario broken --out evidence/broken
```

After repository/brand/license review, create public repo using authenticated GitHub CLI (example name only):

```sh
git init -b main
git add .
git commit -m "WorkBridge offline alpha"
gh auth status
gh repo create workbridge --public --source=. --remote=origin --push
```

Run GitHub Actions CI across supported OS/Python versions; review all results, pin action SHAs and dependencies, build fresh wheel and sdist, review SBOM/vulnerability results and check provenance. The included release workflow creates downloadable CI artifacts; it does not publish. Candidate assets in `release-assets/` are local build outputs with checksums; rebuild after any source/license changes.

After verification:

```sh
python -m pip install build twine
python -m build
python -m twine check dist/*
shasum -a 256 dist/* > checksums.txt
git tag v0.1.0-alpha.2
git push origin v0.1.0-alpha.2
gh release create v0.1.0-alpha.2 dist/* checksums.txt --draft --prerelease --title "WorkBridge 0.1.0-alpha.2" --notes "Offline canonical verification alpha. No live vendor support."
```

Review the draft and attach generated SBOM and sample synthetic evidence if desired. Publish draft only after review. A user can download a reviewed wheel and install locally:

```sh
pipx install ./workbridge_cli-0.1.0a2-py3-none-any.whl
workbridge --version
workbridge demo --scenario broken
```

Do not install the public core and private workspace in the same environment because both provide the `workbridge` command and package namespace. Keep separate virtual environments. No PyPI install claim until the package name is cleared and Trusted Publishing configured. Public CI runs only synthetic fixtures.

## 2. Website deployment

Extract website ZIP; publish only `workbridge-website/` to a separate static site repo. `index.html` contains the supplied site's CSS, logo, animation and bilingual routes. No Node build needed. For Vercel choose Other/static, root containing index.html, no build command; output root `.`. Review GitHub and product links before going live.

Edit the `window.WORKBRIDGE_CONFIG` object near the beginning of index.html:

```js
window.WORKBRIDGE_CONFIG = {
  contactEmail: '', // set verified business address
  githubUrl: '', // actual reviewed public repo/release HTTPS URL
  workspaceUrl: '' // leave blank for private/local-only alpha
};
```

When blank, the corresponding external action is hidden. The bundled local `/home` page includes a link back to `/`. The public site keeps its browser demo (synthetic, independent from the engine). The pilot form generates a draft locally, not an actual sent email or lead database. Add a verified contact address and legal/privacy details; obtain appropriate review before launch. Do not present prices as available checkout or promise live compatibility. No public hosted workspace exists yet.

## 3. Private workspace

Keep source in a private `workbridge-workspace` repository. Run on your Mac: `workbridge serve --port 8001`, open `http://127.0.0.1:8001/`. For a customer demonstration, use synthetic data and share the screen or provide a vetted local package. A self-hosted development alpha can use the included Docker Compose on loopback (Docker not tested here). Never set a public bind or deploy the workspace as a Vercel static site. Do not commit secrets, local databases, customer snapshots, project archives, `.venv`, production evidence or confidential exports. Use a private protected environment and TLS if reviewing non-loopback deployment.

## 4. Commercial production gates

Before offering paid hosted service: lawful Jira/OpenProject test environments, real read-only vendor adapters and normalization, verified live probes, scoped RBAC/SSO and tenant isolation, encrypted backups and restore tests, safe job scheduling and remote runner protocol, retention, external security review, legal/tax/data processing and support agreements. The shipped alpha has a local workspace, not hosted subscriptions or enterprise-grade multi-tenant security. German translations are partial inside workspace; marketing site and tour/navigation are bilingual. Keep claims accurate.
