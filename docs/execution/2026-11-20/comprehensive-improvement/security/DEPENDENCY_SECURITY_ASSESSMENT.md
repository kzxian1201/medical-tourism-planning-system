# Dependency security assessment (no dependency changed)

## sharp 0.34.4
| Question | Finding | Evidence |
|---|---|---|
| Installed? | yes | `npm ls sharp`: `next@15.5.29 └── sharp@0.34.4` |
| Dependency path | transitive via `next` only (optional dependency for image optimisation) | same |
| Does the app use `next/image`? | no import found | grep (engineering-validation) |
| Is image optimisation enabled? | yes: `images.unoptimized` false by default; `dangerouslyAllowSVG: false`; no `remotePatterns` / `localPatterns` | `next.config.mjs`; Next defaults |
| Reachable? | `/_next/image` is served by the Next server and can optimise local files under `public/` (6 jpg, 1 ico, developer-controlled) | config + `public/` listing |
| Practical exposure | **low, not zero**: no remote sources, no user uploads, SVG off; an attacker controls only URL parameters (width, quality) on fixed local images | — |
| Exploitability tested? | **no** | — |
| Options | (a) `images.unoptimized: true` (no feature loss: no `next/image` in use); (b) sharp ≥ 0.35.5 via override (dependency change); (c) accept for localhost demo | **owner decision**; neither applied |

## Python
langgraph 1.2.10: medium advisory GHSA-3fx2-cqw9-xr3c (fixed 1.2.14) per 19 Nov research, not re-verified
today: see `framework/FRAMEWORK_UPGRADE_RISK_REGISTER.md`. No other advisory scan was run today (`pip-audit` not
installed; installing it is outside authorisation).
