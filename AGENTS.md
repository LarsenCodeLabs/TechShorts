

## Repository Structure

`TechShorts/` is the Git root. It currently contains the README, and license; inspect all files again once source or an archive is added. Keep concerns separated as the application grows: configuration/model routing, content and AI logic, persistence, media processing, scheduling/workers, platform adapters, dashboard, tests, and editable assets such as the Style Bible. Avoid a monolithic module and keep generated media, exports, secrets, and local databases out of Git.

## Core Product Constraints

- Target approximately 12-second, 9:16 videos; validate finished media with FFprobe.
- Generate 6–10 hooks, rank them, retain candidates and judgments, then write around the winner.
- Run factual and quality gates before paid rendering. Never invent citations, measured SEO data, or API capabilities.
- Centralize configurable OpenAI model routing and verify current official API documentation before model-specific work.
- Keep TikTok and YouTube metadata and publishing adapters separate.
- Enforce `OFFLINE`, `APPROVAL_REQUIRED`, and `AUTOMATIC` modes in backend workers. Offline mode must make publication technically impossible.
- Use explicit, observable, idempotent job transitions; bounded retries; persistent error history; and duplicate-dispatch protection.
- Package offline exports with `video.mp4`, `metadata.json`, `youtube.txt`, `tiktok.txt`, and genuine `sources.json`, plus ZIP output.

## Development and Verification

No application toolchain exists yet. Add exact commands to `TechShorts/README.md` only when implemented. The expected Python quality baseline is Ruff/formatting, type checking where practical, pytest, and compilation/import checks. Tests must mock paid/external APIs and cover model routing, publishing-mode safety, exports, filename sanitization, state transitions, retries, scheduling races, configuration, Style Bible loading, metadata mapping, and persistence. Never report a check as passing unless it was run; distinguish mocked tests from live integrations.

## Security and Configuration

Provide a safe `.env.example`; never commit `.env`, tokens, or credentials. Centralize typed configuration, protect OAuth state and tokens, validate paths and external responses, sanitize filenames, use subprocess argument arrays, set HTTP timeouts, and avoid logging secrets. Use migrations instead of runtime schema patches. Docker deployments must persist data/exports and restart without republishing completed jobs.

## Solana/Anchor Protocol Rules

Apply this section whenever Solana program code is present.

### Commands

- `anchor build` — build the workspace.
- `anchor test` — start the local validator and run Rust/TypeScript tests.
- `solana-test-validator` — run a standalone local validator.
- `cargo clippy --all-targets -- -D warnings` — reject Rust warnings.
- `cargo fmt --all` — format Rust.
- `npm run lint` or `prettier --write "tests/**/*.ts"` — format/check TypeScript.
- `anchor deploy --provider.cluster devnet` — deploy to devnet after verification.

### Architecture, Validation, and Style

Use the latest stable Anchor and `anchor_spl` for tokens and associated token accounts. Separate state accounts from instruction handlers. Derive PDAs with explicit seeds, minimize instruction loops and compute usage, and validate all CPI accounts. Require appropriate mutable signer checks for state changes, ownership constraints, and declarative `has_one`, `constraint`, and `seeds` validation. Use checked arithmetic (`checked_add`, `checked_sub`, `checked_mul`) instead of direct arithmetic.

Instruction handlers return `Result<()>`; expose custom `#[error_code]` errors. Document every public account field with `///`. Use `msg!()` sparingly. TypeScript tests use `anchor.workspace.MyProgram` and descriptive `describe`/`it` blocks.

## Commits and Pull Requests

Use focused, imperative subjects such as `Add offline publishing guard`. Pull requests must describe behavior and architecture changes, link issues, list commands and results, identify live versus mocked integrations, disclose limitations, and include screenshots or sample video/export output when relevant. Review the final diff for secrets, generated artifacts, stale documentation, and regressions.
