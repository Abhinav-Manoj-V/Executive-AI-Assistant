# Phase 10 security review

The tested boundary is the localhost application, disposable PostgreSQL fixtures, synthetic external responses and local Ollama. The tests cover unauthorized HTTP access, revoked sessions, workspace and object scope, and administrator boundaries. A passing suite establishes these cases only.

| Boundary | Control and evidence |
|---|---|
| Account, session and password | Argon2id password storage, bounded login, cookie-backed sessions, explicit same-origin mutations and password-version invalidation. Account, recovery and identity tests cover denied and expired access. |
| Provider authorization | Expiring single-use OAuth state, PKCE, scoped consent, encrypted token storage, refresh and disconnect. Provider contract tests exercise token rejection and expiration. |
| Workspace capability | Default deny with an executive-owned grant and version. API and workers recheck scope and version. Connected workflows fail before accessing a provider when a grant is revoked. |
| Individual approval | Scoped exact request, review, version and fingerprint where applicable, idempotent durable claim, and an unknown outcome when provider receipt is uncertain. AI and n8n can propose or enqueue operations. Approval endpoints control dispatch. |
| Knowledge and meeting sources | Scope enforced in vector selection and exact SQL load. Source text remains data. Obvious instruction-like lines are excluded from RAG excerpts and meeting overviews. The source remains visible to authorized readers. Filters do not cover every possible attack phrasing. |
| Audit | Workspace-bound append-only records, separate failure/denial/pending/completed status, provider mode, and restricted administrator exports. |
| Uploads | Validate audio signatures, size, duration, supported document types and textual boundaries. Limit file processing to authorized local inputs. |

## Remediation and disclosure

The initial advisory scan flagged the PDF parser and settings package. Upgraded `pypdf` from 6.14.2 to 7.3.1 and `pydantic-settings` from 2.14.1 to 2.14.2, preserving the existing dependency families. The Windows-only pywin32 environment marker had to be parsed separately from its version. OSV returned zero matches for pywin32 312. [OSV API](https://google.github.io/osv.dev/post-v1-querybatch/) · [Settings advisory](https://github.com/advisories/GHSA-4xgf-cpjx-pc3j) · [pypdf 7.3.1](https://pypi.org/project/pypdf/7.3.1/)

After remediation, OSV returned zero findings across 94 applicable Python pins. Production npm audit also returned zero findings. Dependency consistency and the final suite passed. [Raw final package scan](../evaluation/results/dependency-scan-final.json)

The package review covers the pinned Python distributions and npm production packages. It does not constitute container-image, local OS, host/network perimeter, or third-party account security certification. See [known limitations](known-limitations.md).
