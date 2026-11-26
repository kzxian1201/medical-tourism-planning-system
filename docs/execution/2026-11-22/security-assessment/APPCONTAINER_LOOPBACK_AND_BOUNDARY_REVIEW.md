# WS-01D A2: AppContainer loopback and boundary review

Date: 2026-11-22. Documentation and read-only analysis. HEAD `045948d` with uncommitted changes. Follows `APPCONTAINER_FEASIBILITY_ASSESSMENT.md` (A1), which is unchanged.

**Labels:** VERIFIED (read in source, or observed on this machine), DOCUMENTED (official documentation), REPORTED (Q&A, security research or a third-party report; not official and not reproduced here), INFERRED, UNKNOWN, PROPOSED.

Evidence IDs (E1...) are listed in section 7. Evidence marked **(sum)** was available only as a machine summary of part of a page and could not be checked against the page text.

## 1. Conclusion

**Final status: INSUFFICIENT_EVIDENCE.** The loopback boundary is not resolved, and no option reviewed is shown to satisfy all U3 requirements.

1. **The default loopback denial is contradicted for this exact Windows build.** One developer reports that on build 26200, with the firewall on and no exemption, a container with no capabilities **reached** a host loopback listener (E9). Three other reports, on other systems or with no build stated, observed timeouts (E10, E11, E12). REPORTED; unreproduced. This machine is 26200 (VERIFIED).
2. **If E9 is right here, AppContainer would not block local PostgreSQL on 5432**, which was its main advantage. INFERRED.
3. Whether a Win32 container can accept on 127.0.0.1:8001, and from whom, is not documented for an unpackaged process. UNKNOWN.
4. Exemptions are **directional** in the documentation and need administrator rights (E1). No port restriction is documented. This corrects A1 (section 8).
5. File permissions could be narrow if copies are used. INFERRED. Profile deletion cannot be independently verified by a supported method. REPORTED (E15).

## 2. Priority 1: loopback boundary

Each direction is assessed separately. A finding in one row is not used as evidence for another.

### 2.1 Container process, outbound to a host loopback listener (the 5432 path)

| Finding | Label | Evidence |
|---|---|---|
| "loopback connections for IPC are blocked by default for packaged applications" | DOCUMENTED (packaged) | E1 |
| Loopback "cannot be used for interprocess communication (between two different apps)" | DOCUMENTED (archived, 2015 era) | E4 |
| Block appears at the receive/accept layer, so the caller sees a timeout | DOCUMENTED sample drop at `ALE_AUTH_RECV_ACCEPT_V4` (E5); REPORTED timeout | E5, E6 (sum), E10, E11, E12 |
| Build 26100, container with internet and local-network access on: four listening ports timed out; a port with no listener was refused; all worked after an exemption | REPORTED | E10 |
| Windows Server 2025, zero capabilities, no exemption: timeout with a working control; the diagnostic API did not classify it | REPORTED | E11 |
| `windows-latest` runner, firewall on, no exemption: timeout with `internetClient` and with none | REPORTED | E12 |
| **Build 26200, firewall on, no capabilities, no exemption: loopback listener reachable; internet blocked** | REPORTED | E9 |
| Behaviour on this machine | UNKNOWN | - |
| Cause of the difference (build, configuration, other software, test error) | UNKNOWN | - |

### 2.2 Container process, outbound to the machine's own LAN address

| Finding | Label | Evidence |
|---|---|---|
| Socket connections between two apps on one machine are disallowed by loopback address "or by explicitly specifying the local IP address" | DOCUMENTED (2021 Microsoft blog, packaged apps) | E5 |
| Build 26100: own LAN address timed out, while **another LAN host connected** with local network enabled | REPORTED | E10 |
| Behaviour on this machine | UNKNOWN | - |

### 2.3 Container process, inbound: bind and listen on 127.0.0.1:8001

| Finding | Label | Evidence |
|---|---|---|
| An app that listens on loopback "is prevented from receiving any incoming packets" | DOCUMENTED (archived; Windows Runtime apps) | E4 |
| "not supported for UWP application to listen on the loopback adapter outside of Visual Studio" | DOCUMENTED (2021 blog) | E5 |
| Current page: a packaged app can receive inbound loopback with `-is` or manifest rules | DOCUMENTED (packaged) | E1 |
| The quoted limits are on **receiving**. Whether `bind` or `listen` itself fails | UNKNOWN | - |
| Unpackaged Win32 process with only a profile | UNKNOWN: not covered by the pages read | - |

### 2.4 External client (not in a container) to the container's listener

| Finding | Label | Evidence |
|---|---|---|
| Packaged listener, unpackaged client: run `CheckNetIsolation LoopbackExempt -is`; it "must be running continuously" while listening | DOCUMENTED | E1 |
| "By default, UWP applications aren't allowed to receive loopback traffic" | DOCUMENTED | E3 |
| A listener's port "also needs to be allowed by firewall rules" | DOCUMENTED (archived) | E4 |
| One reporter asserts listeners in a sandbox **are** reachable from the host, without showing a test | REPORTED (assertion) | E10 |
| Unpackaged container on this machine | UNKNOWN | - |

### 2.5 Same process

| Finding | Label | Evidence |
|---|---|---|
| "allowed within an app within the same process" | DOCUMENTED (archived); same statement in E5 | E4, E5 |
| A sandboxed process connected to its own listener on build 26100 | REPORTED | E10 |
| The Selector loop uses this path (`socket.py:633, 641`) | VERIFIED in source | - |
| Works for this backend in a container | UNKNOWN | - |

### 2.6 Another process in the same container

| Finding | Label | Evidence |
|---|---|---|
| Flag set "only ... if the two AppContainers have the same package SID" | REPORTED (sum) | E6 |
| Official documentation of this case | UNKNOWN: definitions only, no semantics (E7) | E7 |

### 2.7 Direct answers

| Question | Answer | Label |
|---|---|---|
| 1. Can it bind and listen on 127.0.0.1:8001? | Not established. Documented limits concern packaged apps receiving traffic | UNKNOWN |
| 2. Can an external client connect? | Not by default for packaged apps; not documented for an unpackaged container | DOCUMENTED / UNKNOWN |
| 3. Is an exemption required? | Yes for packaged apps with an external client. Not established otherwise | DOCUMENTED / UNKNOWN |
| 4. App-wide or per port and direction? | **Direction: separate** (`-a` out, `-is` in; manifest `in`/`out`). **Port: no port setting in any mechanism read.** Scope is the package family or SID | DOCUMENTED (E1, E2, E8) |
| 5. Could granting loopback open 5432? | Outbound exemption: no port limit is documented, so 5432 would be included: INFERRED. Inbound-only exemption: not documented to grant outbound: UNKNOWN. **With no exemption, E9 suggests 5432 may already be reachable on this build** | INFERRED / UNKNOWN / REPORTED |
| 6. IPv4 and IPv6 differences? | Separate layers exist (E6, page text). Every loopback test found was IPv4. No source compares them. PostgreSQL here listens on both (VERIFIED) | DOCUMENTED layers / UNKNOWN behaviour |

Other: manifest loopback rules support TCP only, "The UDP protocol is not supported" (E8, DOCUMENTED). Exemptions added by `-a` can outlast the run; one project found a persistent exemption on a reused profile (E13, REPORTED).

## 3. Priority 2: filesystem boundary

Access needs a grant to both the user and the package; the result is the overlap (E14, DOCUMENTED).

| Item | Minimum need | Can it be narrow? | Label |
|---|---|---|---|
| Base Python | Read/execute: `python.exe`, `python311.dll`, `python3.dll`, `vcruntime140*.dll`, `DLLs` (15 MB), `Lib` without its `site-packages` (57 MB) | Yes, as a copy of roughly 75-80 MB. The 2,047 MB total is mostly the global `site-packages` (1,882 MB), which U3 does not need | Sizes VERIFIED; sufficiency INFERRED |
| Dependencies | Read/execute: `.venv/Lib/site-packages` (within about 280 MB) | Yes, as a copy. Whether every package is needed: UNKNOWN | INFERRED |
| System DLLs | `System32` | Already granted to packages | VERIFIED (A1) |
| Application source | Read: `ai_service/src` (8 MB, including data and KB folders), `ai_service/main.py`, package `__init__.py` files. Tests and evaluation not needed | Yes, as a copy that keeps the same relative layout (`env.py:15` uses the third parent) | Layout VERIFIED; sufficiency INFERRED |
| Configuration | None from files; settings come from the process environment. `.env` files are not needed | Yes | PROPOSED |
| Environment files | Two env-like names found outside `.git`, `node_modules` and the venv's `Lib`: `.env` (root) and `frontend/.env.local`. Neither is under `ai_service` | Excluded by not copying the root or `frontend` | VERIFIED (names only) |
| Knowledge base | Read on one file; read attributes on its folder for the journal check | Yes, on a copy. Making a copy reads the real file and was not done | PROPOSED / INFERRED |
| Data folder | Existing folder for `mkdir(exist_ok)`; JSON reads not expected in demo mode | Yes | VERIFIED code / INFERRED |
| Output and logs | Write on one scratch folder, if the project logger is redirected; otherwise write on a copied `log/` | Yes | PROPOSED |
| Container profile folder | Writable by design (E14) | Cannot be avoided with a profile | DOCUMENTED |
| Parent folders | Traverse. Present for this user; retention in a container token, and `resolve()` without parent access | - | UNKNOWN |

- **Existing grants:** none for any container identity on 29 folders under `ai_service/src` and 1,301 under the venv's `site-packages` (depth-limited; files not checked). VERIFIED.
- **Broad repository access is not needed** if copies are used; no real permission would change. INFERRED. Granting on the real `ai_service` and `.venv` would also avoid the env files, but changes real permissions.
- **Handles opened before launch keep their access** (registry handles, E16, REPORTED). The same for files is INFERRED. A launcher must not pass extra handles.
- **Registry:** an ordinary container writes to its own storage (E17, DOCUMENTED). LPAC registry behaviour is only partly documented (E16, REPORTED).
- None of this was tested on this machine. Enforcement: UNKNOWN.

## 4. Priority 3: profile lifecycle

| Question | Finding | Label |
|---|---|---|
| Is a profile needed? | "the profile needs to be created" (E14). Profile-free launch "isn't documented as a supported contract" (E18) | DOCUMENTED / REPORTED |
| Unpackaged apps | Must call the APIs themselves; "it can be complicated" (E17) | DOCUMENTED |
| Administrator rights, current user | Not stated (E19). Non-elevated success in one report (E20). On this Home edition | UNKNOWN |
| Edition limits | None stated for AppContainer. Windows Sandbox is **not** supported on Home (E21). Win32 app isolation is in preview and needs build 26100 or later (E22) | DOCUMENTED |
| State created | Per-user folders and registry storage (E19); firewall block rules at creation (E20) | DOCUMENTED / REPORTED |
| Exemption state | Set as a list of SIDs; callers must preserve existing entries (E2) | DOCUMENTED |
| Deletion | Deletes the profile; open handles may leave storage behind; on failure the state is undetermined and deletion should be repeated (E23) | DOCUMENTED |
| Deleting a missing profile | Returns success (E23), so success does not prove something was removed | DOCUMENTED / INFERRED |
| Verifying removal | No supported procedure identified to verify both registration and storage removal (E15) | REPORTED |

**Risks of incomplete cleanup**
- Leftover folders, registry storage or firewall entries. INFERRED.
- A leftover exemption that applies if the same name, and so the same SID, is reused (E13 shows the pattern). REPORTED / INFERRED.
- An exemption update that overwrites other apps' entries (E2). INFERRED. This machine has 157 container registrations (VERIFIED).
- A clean-looking result that cannot be verified by a supported method. REPORTED (E15).

## 5. Priority 4: architecture comparison

Can each option **independently** satisfy the requirement? "Not shown" means no evidence on this machine. No option is declared safe.

| Requirement | A. AppContainer, no exemption | B. AppContainer with exemption | C. OS firewall | D. Disconnection + driver block | E. Others (below) |
|---|---|---|---|---|---|
| External network | Not shown. DOCUMENTED default; consistent in E9 and E12. DNS path UNKNOWN | As A, if no network capability is added | Not shown. A program rule does not cover requests made by system services (INFERRED) | Not shown. Depends on every adapter staying off | Docker: DOCUMENTED |
| PostgreSQL 5432 | **Not shown; contradicted for build 26200 (E9)** | Outbound exemption: **No** (INFERRED). Inbound only: UNKNOWN | **UNKNOWN**: none of the pages read says whether program rules apply to loopback | **No OS control.** Driver block is a Python control (V2) and does not cover native code | Docker: INFERRED (own network stack) |
| HTTP to 8001 | UNKNOWN; same process best documented | Packaged: DOCUMENTED with `-is` running continuously. Unpackaged: UNKNOWN | Expected to work: INFERRED | Expected to work: INFERRED | Docker: only inside the container (INFERRED) |
| Read-only KB | Not shown; possible on a copy | As A | **No** protection; relies on `mode=ro` | **No** protection; relies on `mode=ro` | Docker: read-only mount DOCUMENTED |
| No unauthorised system change | Needs a profile: persistent user state | Profile plus an administrator-level exemption (E1) | Needs a firewall change | Needs the owner to change network state | Docker: start a service; image state |
| Fidelity | Copy on Windows | Copy on Windows | Working tree on Windows | Working tree on Windows | Docker/WSL: Linux, different loop and paths |

**E. Other documented architectures**

| Option | Finding | Label |
|---|---|---|
| Windows Sandbox | Not supported on Home edition (E21) | DOCUMENTED; unavailable here |
| Win32 app isolation | Preview; packaged apps and Visual Studio tooling; network behaviour not stated (E22) | DOCUMENTED; does not meet U3 as is |
| Docker `--network none` | "only the loopback device is created", IPv4 only; read-only mounts available (E24). Needs the service and a Linux image. Linux fidelity | DOCUMENTED; not tested here |
| WSL namespace | No official source read in this review | UNKNOWN |
| D plus the owner stopping PostgreSQL | Would remove the 5432 listener, but changes a service outside current authorisation | INFERRED |
| In-process application test without sockets | Avoids 8001 and external networking by design, but gives no HTTP access and no separate-process restart, so it answers a narrower question than U3 | INFERRED |

**Result:** no option is shown to satisfy all five requirements independently. Layering was not evaluated beyond noting that a driver block does not supply an OS control.

## 6. Unresolved questions

| ID | Question | Why it matters |
|---|---|---|
| Q1 | Does loopback denial hold on build 26200.9974, IPv4 and IPv6? | Decides whether A protects 5432 |
| Q2 | If E9 reproduces, why? | Decides whether it is configuration or platform behaviour |
| Q3 | Can an unpackaged container accept from the same process? | The event loop needs it |
| Q4 | Can it accept from another process in the same container, or from the host? | Decides where the client can run |
| Q5 | Does an inbound-only exemption leave outbound loopback blocked? | Decides whether B protects 5432 |
| Q6 | Are LAN-address, DNS, UDP and non-IP paths covered? | Completeness of isolation |
| Q7 | Do firewall program rules apply to loopback? | Decides whether C protects 5432 |
| Q8 | Does Python run with copy-only grants? Does read-only SQLite lock correctly? | Feasibility and valid results |
| Q9 | What remains after profile deletion? | Cleanup evidence |

Q1-Q6, Q8 and Q9 need an observed test; documentation alone cannot settle them. INFERRED. Such tests are outside this review.

## 7. Evidence table

| ID | Source | Type | Date | Supports | Limits |
|---|---|---|---|---|---|
| E1 | [Interprocess communication](https://learn.microsoft.com/en-us/windows/apps/develop/communication/interprocess-communication) | Microsoft docs | 2026-09 | Default block, `-a`/`-is`, admin, continuous run | Packaged apps |
| E2 | [NetworkIsolationSetAppContainerConfig](https://learn.microsoft.com/en-us/windows/win32/api/netfw/nf-netfw-networkisolationsetappcontainerconfig) | Microsoft docs | 2026-03 | SID list "allowed to send loopback traffic"; preserve entries | Privileges, ports not stated |
| E3 | [UWP firewall troubleshooting](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/troubleshooting-uwp-firewall) | Microsoft docs | - | Default receive block | UWP; partly read |
| E4 | [Loopback and network isolation](https://learn.microsoft.com/en-us/previous-versions/windows/apps/hh780593(v=win.10)) | Microsoft docs, archived | 2015/2021 | Same process; no receiving | Windows Runtime apps |
| E5 | [Diagnosing network isolation issues](https://techcommunity.microsoft.com/blog/coreinfrastructureandsecurityblog/diagnosing-network-isolation-issues/2511562) | Microsoft blog | 2021-07 | Own address; accept-layer drop; loopback DNS/proxy | UWP |
| E6 | [Project Zero: AppContainer network access](https://projectzero.google/2021/08/understanding-network-access-windows-app.html) | Security research | 2021-08 | Outbound filter, layers (page text); loopback, DNS, bypass **(sum)** | Older Windows; loopback part unchecked |
| E7 | [Filtering condition flags](https://learn.microsoft.com/en-us/windows/win32/fwp/filtering-condition-flags-), [ALE](https://learn.microsoft.com/en-us/windows/win32/fwp/application-layer-enforcement--ale-), [ALE layers](https://learn.microsoft.com/en-us/windows/win32/fwp/ale-layers), [WFP access control](https://learn.microsoft.com/en-us/windows/win32/fwp/access-control), [filter origin](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/filter-origin-documentation) | Microsoft docs | - | Flag definitions; access model | No loopback rule semantics |
| E8 | [uap4:Rule](https://learn.microsoft.com/en-us/uwp/schemas/appxpackage/uapmanifestschema/element-uap4-rule) | Microsoft docs | 2026-06 | Direction; no port; TCP only | Packaged apps |
| E9 | [nox PR 139](https://github.com/Crackxsy/nox/pull/139) | Third-party report | 2026-10 | **26200: loopback reachable, internet blocked** | One developer; AI-generated footer; no port, error or IPv6 detail |
| E10 | [github/app issue 4278](https://github.com/github/app/issues/4278) | Third-party report | 2026-09 | 26100: host loopback and own LAN timed out; self-connect worked; exemption fixed it | Single trial; IPv4; inbound asserted only |
| E11 | [workbench issue 105](https://github.com/Matawaka/workbench/issues/105) | Third-party report | 2026-09 | Server 2025: timeout; diagnostic gave no classification | Server; IPv4; AI-assisted |
| E12 | [shadi issue 530](https://github.com/agntcy/shadi/issues/530) | Third-party report | 2026-11 | Timeout with and without `internetClient`; DNS failed with none | Build not stated |
| E13 | [heel PR 122](https://github.com/lexoliu/heel/pull/122) | Third-party report | 2026-10 | Persistent exemption on a reused profile | Build not stated |
| E14 | [Launch an AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer) | Microsoft docs | 2025-09 | Profile, dual grant, Low integrity, network capability | - |
| E15 | [Q&A: verification after deletion](https://learn.microsoft.com/en-us/answers/questions/6054489/supported-independent-verification-after-deleteapp) | Microsoft Q&A (external staff) | 2026-10 | No supported verification of full removal | Not official |
| E16 | [Q&A: LPAC registry](https://learn.microsoft.com/en-us/answers/questions/6042024/does-windows-lpac-with-zero-capabilities-guarantee) | Microsoft Q&A (external staff) | 2026-10 | Inherited handles keep access | Not official |
| E17 | [AppContainer for legacy apps](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-for-legacy-applications-) | Microsoft docs | - | Unpackaged apps call the APIs; own storage | Loopback, admin not stated |
| E18 | [Q&A: profile-free launch](https://learn.microsoft.com/en-us/answers/questions/6054536/supported-profileless-lpac-creation-using-an-unreg) | Microsoft Q&A (external staff) | 2026-10 | Not a documented contract | Not official |
| E19 | [CreateAppContainerProfile](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile) | Microsoft docs | 2024-11 | Current user; folders and registry | Admin not stated |
| E20 | [Q&A: profile creation](https://learn.microsoft.com/en-us/answers/questions/6048744/createappcontainerprofile-under-cross-user-imperso) | Microsoft Q&A (external staff) | 2026-10 | Non-elevated success; firewall events | Not official |
| E21 | [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/) | Microsoft docs | - | Not supported on Home | - |
| E22 | [Win32 app isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/app-isolation-overview) | Microsoft docs | - | Preview; 26100+ | Network not stated |
| E23 | [DeleteAppContainerProfile](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-deleteappcontainerprofile) | Microsoft docs | 2024-02 | Deletion and caveats | Firewall entries not stated |
| E24 | [Docker none driver](https://docs.docker.com/engine/network/drivers/none/), [bind mounts](https://docs.docker.com/engine/storage/bind-mounts/) | Docker docs | - | Loopback only; read-only mounts | Linux VM |
| E25 | [Firewall rules](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules), [New-NetFirewallRule](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule) | Microsoft docs | - | Precedence; program path | Loopback not stated; second page partly read |
| L1 | This machine: build, listeners, registrations, folder grants, sizes, names | Local, read-only | 2026-11-22 | Environment facts | Folders depth-limited; no isolation behaviour |

Also read, no finding used: [IoT loopback](https://learn.microsoft.com/en-us/previous-versions/windows/iot-core/develop-your-app/loopback), [rappct example](https://docs.rs/crate/rappct/latest/source/examples/network_demo.rs) (no results published).

## 8. Corrections to A1 (file not edited)

| A1 statement | Correction | Label |
|---|---|---|
| A loopback exemption to reach 8001 would probably open 5432 | Exemptions are directional. Reaching 8001 from outside needs the **inbound** one, which is not documented to grant outbound access. The concern stands for an outbound exemption; for inbound only it is UNKNOWN | DOCUMENTED / UNKNOWN |
| Elevation for an exemption not stated | The current IPC page requires "administrator privileges" for this scenario | DOCUMENTED |
| Local 5432 denied: expected (INFERRED) | Contradicted for build 26200 by one unreproduced report | REPORTED |
| Base Python copy 2,047 MB | Roughly 75-80 MB appears to be needed | INFERRED |
| Cleanup check by comparing state | Still useful, but no supported method verifies full removal | REPORTED |

## 9. Recommendation

**Do not select an isolation method on present evidence. INSUFFICIENT_EVIDENCE.**

- **A** depends on loopback denial that is contradicted for this build.
- **B** adds an administrator-level change, is documented only for packaged apps, and has no documented port limit.
- **C** has no documentation found for loopback, and needs a system change.
- **D** keeps the real working tree and the simplest HTTP path, but has no OS-level control over 5432 and no write protection for the knowledge base.
- **E** offers documented network isolation only through Linux containers, which change what U3 would measure.

Of the open questions, Q1 and Q3 affect the choice most: Q1 because it decides whether A has any advantage for 5432, and Q3 because the backend cannot start in a container without it. This statement of missing evidence is not an approval request and authorises nothing.

## 10. Method and limits

- Public pages were found by generic web searches and read by delegated read-only agents; quotations are from their extracts. No project or personal details were sent. Third-party pages were treated as claims.
- Local work was read-only: version and registration counts, folder permissions, sizes and file names.
- No AppContainer API was called, and no profile, permission, firewall or WFP change was made. No Backend, Frontend, HTTP, database or model was used. `.env` files and the real knowledge base were not opened.
- A WSL source was not reviewed. Search is not exhaustive: absence of documentation here does not prove none exists.
