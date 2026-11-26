# Next.js security remediation (Phase 1, D-01)

Status: **COMPLETED** for Next.js; one related risk (sharp) **remains open, not authorised**.

## Change
| | Before | After |
|---|---|---|
| `next` installed | 15.5.3 | **15.5.29** (latest stable 15.5.x on 2026-11-20, published 2026-11-03) |
| `frontend/package.json` | `"next": "^15.5.3"` | `"next": "^15.5.29"` (only line changed) |
| `frontend/package-lock.json` | — | 10 entries changed version, all Next's own: `next`, `@next/env`, 8 × `@next/swc-*` (15.5.3 → 15.5.29); plus the root entry mirroring package.json. Nothing else |
| `sharp` | 0.34.4 | 0.34.4 (not upgraded: outside D-01; next 15.5.29 allows `^0.34.3 \|\| ^0.35.5`) |
| React / react-dom | 19.1.1 | 19.1.1 (peer `^18.2.0 \|\| ^19.0.0` satisfied) |

Command: `npm install next@15.5.29 --no-audit --no-fund` in `frontend/` ("changed 3 packages", exit 0).

## Validation (main repository, 2026-11-20)
| Check | Command | Result |
|---|---|---|
| Frontend tests | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 281 / 281 pass, 0 fail |
| TypeScript | `npx tsc --noEmit -p .` | exit 0 |
| Lint | `npx next lint` | no warnings or errors (notice: `next lint` deprecated in Next 16) |
| Production build | `npm run build` (`next build`) | exit 0, Next.js 15.5.29, compiled, 11/11 static pages |
| Advisories, installed version | GitHub Advisory DB `affects=next@15.5.29` | **0** |

## Advisories addressed (were affecting 15.5.3; source: GitHub-reviewed advisories for vercel/next.js)
| GHSA | Severity | Fixed in | Precondition | Project status before upgrade |
|---|---|---|---|---|
| GHSA-p293-qw3h-jr36 (CVE-2026-75604) | critical | 15.5.24 | Pages/App Router server on a Windows filesystem | **Conditional (applicable host)**: dev server ran on Windows; exploitability not tested |
| GHSA-2xp9-vwfh-vxw4 | critical | 15.5.24 | AVIF optimisation via sharp/libheif | Conditional: default optimiser on, no AVIF assets |
| GHSA-2464-fhr4-w9xw | critical | 15.5.28 | Image optimisation on glibc Linux | Not applicable on Windows; see sharp below for Linux |
| GHSA-h64f-5h5j-jqjh, GHSA-3x4c-7xq6-9pq8, GHSA-q8wf-6r8g-63ch | medium | 15.5.14-15.5.21 | `/_next/image` DoS (local/remote patterns, disk cache) | Conditional (default optimiser) / remote: not applicable |
| GHSA-c4j6-fc7j-m34r | high | 15.5.16 | WebSocket upgrade SSRF, built-in Node server | Conditional |
| Rewrites/redirects, i18n+middleware, SSG/ISR cache, `beforeInteractive`, Server Actions/App Router items (≥ 10 advisories) | low-high | ≤ 15.5.28 | Features not used (no rewrites, i18n, middleware, getStaticProps/ISR, catch-all, API routes, App Router) | Not applicable |

## Remaining risk (not fixed; needs an owner decision)
`sharp@0.34.4` has three **high** advisories: GHSA-wq5f-xc86-pv6w (librsvg, fixed 0.35.5),
GHSA-rgj7-g3m4-5g8c (libheif, fixed 0.35.4), GHSA-f88m-g3jw-g9cj (libvips, fixed 0.35.0). sharp backs
`/_next/image`, which is enabled by default (`next.config.mjs` has no `images` setting). GHSA-2464's own
workaround is sharp ≥ 0.35.5. Options: upgrade sharp to ≥ 0.35.5 (allowed by next's `^0.35.5` range), or
set `images.unoptimized: true` (the app imports no `next/image`). Neither is authorised by D-01.

## Server containment
No dev server is running after the upgrade. Manual start, localhost only:
`npm run dev -- --hostname 127.0.0.1` (in `frontend/`). Plain `npm run dev` binds all interfaces.

## Rollback
Copy `backup/gowellmy-exec-20261120/frontend/package.json` and `package-lock.json` back to `frontend/`,
then `npm ci` in `frontend/`.

This does not make the application secure as a whole (backend authentication, see the assessment).
