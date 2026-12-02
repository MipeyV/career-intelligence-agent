# Career Workspace frontend

React/TypeScript presentation for [UX1](../docs/CAREER-WORKSPACE.md) and the
[opt-in UX2a search Copilot](../docs/SEARCH-COPILOT.md).
Domain decisions remain in Python. Use the reviewed Node/npm versions from
`package.json`; install with `npm ci --ignore-scripts`, retaining strict engines
and peers. Dependency upgrades require the recorded review workflow.

```text
npm run lint
npm run format:check
npm run test
npm run build
npm run test:e2e
```

Run these commands from `web/`. Browser tests need the root Python environment
with the `api` extra and the explicitly installed pinned Chromium headless shell:
`node node_modules/@playwright/test/cli.js install chromium --only-shell`.
Playwright owns its synthetic server and stops it after testing; it refuses to
reuse another process on the selected port.

Generate contracts from the repository root with
`uv run --locked --offline --extra api python scripts/export_web_contract.py`.
`src/contracts.ts` is generated and intentionally excluded from Prettier.
`npm run build` produces `dist/` plus installed dependency notices. The optional
Python launcher serves that explicit build on the same origin as the API.

`npm run dev` is for presentation development only. It has no private API proxy,
bootstrap token or credential injected into its public bundle; use the built
same-origin application for the integrated private journey. The only persisted
browser preference is `career-theme`. No service worker, private offline cache,
analytics, model invocation or source collection is part of this frontend.
