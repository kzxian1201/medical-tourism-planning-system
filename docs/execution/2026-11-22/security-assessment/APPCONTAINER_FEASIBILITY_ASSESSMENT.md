# WS-01D: AppContainer feasibility assessment

Date: 2026-11-22. Read-only assessment. HEAD `045948d` with uncommitted changes. Nothing was created, launched or changed except this file.

**Labels**
- **VERIFIED**: read in source, or observed on this machine.
- **DOCUMENTED**: stated by a cited public page. Not evidence about this machine.
- **INFERRED**: follows from the above, not observed.
- **UNKNOWN**: not established.
- **PROPOSED**: a design or test not run.

Source marks: **[MS]** Microsoft documentation; **[QA]** Microsoft Q&A, not official documentation; **[PZ]** Project Zero page text read directly; **[PZ-s]** the part of that page available only as a machine summary that could not be checked against the page; **[S]** search-result extract only; **[SQL]** sqlite.org. Links are in section 10.

## 1. Executive conclusion

**Recommendation: INSUFFICIENT_EVIDENCE** that AppContainer provides the required U3 isolation. Final status: **ASSESSMENT_COMPLETE**. The assessment is complete; the evidence it found does not support a feasibility claim.

1. Nothing found rules AppContainer out. External denial and default file denial are DOCUMENTED. [MS][PZ]
2. **There is no machine-specific evidence of any isolation effect.** No AppContainer was created, so every isolation statement here is DOCUMENTED, INFERRED or UNKNOWN. (VERIFIED: none was run.)
3. **The loopback requirement is the main uncertainty.** Sources differ on whether loopback works inside one container or only inside one process, and one says a packaged app cannot listen on loopback. The backend needs loopback even to start its event loop. (UNKNOWN)
4. **A loopback exemption would defeat the purpose.** It applies to the whole app, not a port [MS], so a container exempted to reach 8001 could probably also reach PostgreSQL on 5432. (DOCUMENTED scope; INFERRED effect)
5. **It is not a scratch-only change.** The documented launch requires a profile, which is per-user folders and registry storage [MS], with a firewall registration step observed in one report [QA]. Launching without a profile is not a documented contract [QA]. (DOCUMENTED)
6. Real files need no permission change only if U3 uses copies. (INFERRED)

## 2. Windows environment

| Finding | Label |
|---|---|
| Windows 11 Home Single Language, 25H2, build 26200.9974, 64-bit | VERIFIED |
| Session not elevated; UAC on; the account is in the Administrators group with a filtered token | VERIFIED |
| `SeChangeNotifyPrivilege` (traverse) present in this token. Whether an AppContainer token keeps it: UNKNOWN | VERIFIED / UNKNOWN |
| AppContainer functions are exported (`CreateAppContainerProfile`, `DeleteAppContainerProfile`, `DeriveAppContainerSidFromAppContainerName`, `NtCreateLowBoxToken`, process attribute functions). Presence only; none was called | VERIFIED |
| 157 existing AppContainer registrations for this user, so the feature is in use on this machine. They say nothing about a custom container | VERIFIED / INFERRED |
| BFE, Windows Firewall (`mpssvc`) and DNS Client services running; all three firewall profiles enabled | VERIFIED |
| Two network adapters up; IPv6 enabled on three adapter bindings; addresses: 8 IPv6, 6 IPv4 | VERIFIED |
| PostgreSQL listens on `0.0.0.0` and `::`, so it is reachable by any local address, IPv4 or IPv6 | VERIFIED (listener) / INFERRED (reach) |
| Edition does not block AppContainer: the pages read state no edition limit | INFERRED |

**Administrator rights**

| Step | Finding | Label |
|---|---|---|
| Create a profile for the current user | No admin requirement stated; `E_ACCESSDENIED` possible [MS]. A non-elevated Medium process succeeded in one report [QA] | DOCUMENTED; here UNKNOWN |
| Launch with AppContainer attributes | No admin requirement stated in the pages read | UNKNOWN |
| Set permissions on files the user owns | Owner rights should suffice | INFERRED |
| Add a loopback exemption | Elevation not stated in the pages read | UNKNOWN (elevation expected: INFERRED) |
| One-process job object | Access rights listed; no admin requirement stated [MS] | DOCUMENTED |

**Persistent changes a documented launch would make**

| Change | Label |
|---|---|
| Profile folders and registry storage, per user and app [MS] | DOCUMENTED |
| Firewall block-rule registration during creation, seen as Event 2097 / 4946 [QA] | DOCUMENTED (not official) |
| `DeleteAppContainerProfile` removes the profile, with caveats for open handles and retries [MS]. Whether registry and firewall remnants are all removed is not stated | DOCUMENTED / UNKNOWN |
| A profile-free launch "isn't documented as a supported contract" [QA] | DOCUMENTED (not official) |

## 3. Network isolation

### 3.1 Capability matrix (no capabilities granted, no exemption)

| Requirement | Documented or source evidence | On this machine | Assessment |
|---|---|---|---|
| External IPv4 denied | "without the *network* capability, an AppContainer cannot access the network" [MS]. Filter "Block Outbound Default Rule" at `ALE_AUTH_CONNECT_V4`, condition: package SID is not NULL [PZ] | UNKNOWN | Expected to be denied: INFERRED |
| External IPv6 denied | Separate IPv6 layers exist [PZ]; a V6 default rule for internetClient exists [MS]. Equality of rules not stated | UNKNOWN | Expected: INFERRED; must be tested separately |
| Local 5432 denied, `127.0.0.1` / `::1` | Loopback "cannot be used for interprocess communication (between two different apps)" [MS, archived 2015] | UNKNOWN | Expected: INFERRED |
| Local 5432 denied, machine's own LAN address | Microsoft guidance says this is also prevented [S] | UNKNOWN | Expected: INFERRED |
| Backend listens on 127.0.0.1:8001 | An app "can use an IP loopback only as the target address for a client network request" [MS, archived] | UNKNOWN | **Conflicts with the requirement** for a packaged app; effect on a Win32 container UNKNOWN |
| Client **outside** the container to 8001 | Not received by default [MS]; inbound exemption (`LoopbackExempt -is`) needed | UNKNOWN | Expected to be blocked: INFERRED |
| Client in **another process, same container** | Flag set when both sockets share a package SID [PZ-s] | UNKNOWN | UNKNOWN: rests on an unchecked summary |
| Client in the **same process** | "allowed within an app within the same process" [MS, archived] | UNKNOWN | Best documented path: DOCUMENTED |
| Selector loop's own socket pair | Python 3.11 listens on `127.0.0.1:0` and connects to it (`socket.py:633, 641`) | Source VERIFIED; container effect UNKNOWN | **If refused, the backend cannot start** |
| DNS | A client-service path on behalf of callers is described only in [PZ-s] | UNKNOWN | UNKNOWN. Queries could leave through a system service, not the process |
| UDP, ICMP, raw sockets | Not stated in the parts read | UNKNOWN | UNKNOWN |
| AF_UNIX, Hyper-V sockets, named pipes, SMB, COM/RPC brokers | Not stated in the pages read. These are not IP `connect` calls | UNKNOWN | UNKNOWN; not covered by IP filters (INFERRED) |
| Sockets or handles inherited from the parent | Not stated in the pages read | UNKNOWN | Must be prevented by the launcher: PROPOSED |

### 3.2 Enforcement point
- Firewall rules are compiled by `mpssvc` into filters held by BFE and applied in the kernel TCP/IP path [PZ]. DOCUMENTED.
- The kernel takes the security context of the process that creates the socket [PZ]. This should cover native code, Proactor and libpq, which Python hooks miss. INFERRED; a main reason to consider AppContainer.
- Whether enforcement continues if the firewall service or profiles are off: not stated. UNKNOWN. They are on now. VERIFIED.

### 3.3 Loopback exceptions and capabilities
| Change | Effect on isolation | Label |
|---|---|---|
| Loopback exemption | Per app, not per port [MS]; would likely open 5432 as well | DOCUMENTED / INFERRED |
| `internetClient` | Opens external access | DOCUMENTED |
| `privateNetworkClientServer` | Opens private-network ranges; may make the LAN address path to 5432 reachable | DOCUMENTED / INFERRED |
| Server capability | Does not by itself ensure inbound access [PZ] | DOCUMENTED |

**Conclusion:** granting any of these would weaken the isolation U3 needs. INFERRED.

### 3.4 Known bypass
- Project Zero issue 2207: default filters allowed network access tied to certain system executables and needed the container to start a new process [PZ-s]. The page marks it "WontFix" [PZ]; press extracts say Microsoft later worked on a fix [S]. State on build 26200: UNKNOWN.
- A one-process job limit should remove the "start a new process" condition. INFERRED.

### 3.5 How a refusal looks
- External connect refused with "An attempt was made to access a socket in a way forbidden by its access permissions" [PZ]. DOCUMENTED. This corresponds to Winsock 10013. INFERRED.
- Blocked **loopback** connects may **time out** instead [PZ-s]. UNKNOWN. A timeout alone therefore cannot prove a block.

## 4. Filesystem permissions

**Mechanism (DOCUMENTED) [MS]:** both the user part and the package/capability part of the token must be granted access; the result is the overlap. AppContainers run at Low integrity, but can write to Medium-labelled objects **if** the permissions grant the package access.

### 4.1 Permission matrix

| Requirement | Finding | Label |
|---|---|---|
| Existing grants on the repository root, `ai_service`, `ai_service/src/db`, `log`, `.venv`, `E:\`, base Python, TEMP | No entry for ALL APPLICATION PACKAGES, ALL RESTRICTED APPLICATION PACKAGES or any other `S-1-15` SID | VERIFIED (folders listed; not every file) |
| Default access to the repository, including `.env` | Denied, if no file inside carries its own grant | INFERRED |
| Read the real `medical_knowledge.db` in place | Needs a permission change on the real folder or file | INFERRED; not permitted now |
| Read a **copy** of the KB in scratch | Read-only grant on the copy | PROPOSED. Making the copy reads the real file and was not done |
| Prevent KB modification | No write grant for the package on that file or folder | INFERRED; must be tested |
| Prevent repository writes | No package grant on the repository | INFERRED; must be tested |
| Only approved output | Write grant on one scratch folder. The container's own profile folder would also be writable | PROPOSED / DOCUMENTED (profile folder is for read/write [MS]) |
| System areas | `System32` and `Program Files` carry package read grants, so their DLLs (including any PostgreSQL client there) may be readable | VERIFIED (grants) / INFERRED |
| `C:\Users` | Carries some `S-1-15` entry, not identified | VERIFIED / UNKNOWN effect |
| Base Python and venv | No package grant, so Python cannot load without copies or permission changes | VERIFIED (grants) / INFERRED |
| Path resolution | `env.py:15` calls `Path(__file__).resolve()`; behaviour without access to parent folders | UNKNOWN |

### 4.2 SQLite side effects

| Finding | Label |
|---|---|
| The app opens the KB with `?mode=ro` (`medical_catalogue.py:62`, `calculate_budget_tool.py:287`) | VERIFIED |
| One tool opens it without `mode=ro` (`medical_knowledge_base_tool.py:167`); scripted agents do not call tools | VERIFIED |
| Earlier phase recorded rollback-journal mode and no side files. Not rechecked: the file was not opened here | VERIFIED earlier |
| `mode=ro` opens read-only [SQL]. Whether it creates files is not stated | DOCUMENTED / UNKNOWN |
| A rollback journal is usually created when a transaction starts [SQL]; a read-only query should not create one | DOCUMENTED / INFERRED |
| A WAL database opened read-only may need `-shm`/`-wal` or a writable folder [SQL]. Not expected here | DOCUMENTED / INFERRED |
| Some queries may create temporary files in the temp folder [SQL]. The KB queries have no sort or grouping | DOCUMENTED / INFERRED |
| Hot-journal handling under a read-only open is not stated [SQL] | UNKNOWN |
| Read locking without write permission | UNKNOWN; must be tested on a synthetic database |
| A failed KB open is silently treated as an empty catalogue, so a permission error could change U3 results without an error | VERIFIED |

## 5. Required capabilities and permission implications

| Item | Implication | Label |
|---|---|---|
| Capabilities | None. Granting any network capability weakens isolation | PROPOSED |
| Profile | Expected to be required; persistent until deleted | DOCUMENTED |
| Copies | Project code without `.env` (about 16 MB), venv (about 280 MB), base Python (2,047 MB as installed). Sizes measured earlier today | VERIFIED sizes / PROPOSED |
| Permissions | Read/execute on copies and write on one output folder, for one package SID. None on real files | PROPOSED |
| Fidelity | U3 would exercise a hash-checked copy, not the working tree | INFERRED |
| Client placement | Same process is the best documented route. An in-process client differs from a separate HTTP client and must be disclosed with any result | DOCUMENTED / INFERRED |
| Process limit | Job object, one process. Exceeding the limit fails the association and terminates the process [MS] | DOCUMENTED; here UNKNOWN |
| Profile folder | An extra writable location to list before and after | PROPOSED |
| LPAC (stricter variant) | Removes ALL APPLICATION PACKAGES access; registry keys need `registryRead` [MS]. Python compatibility UNKNOWN | DOCUMENTED / UNKNOWN |

## 6. Synthetic validation plan (PROPOSED, not executed)

**Rules:** synthetic code and data only; no project import; no real KB, `.env` or PostgreSQL; every in-container result is paired with the same action outside the container; listeners count accepted connections, so a block is shown by a working control **plus** zero accepts, not by an error alone.

| ID | Test | Expected | Not acceptable as proof |
|---|---|---|---|
| T0 | Token check: container flag, package SID, capabilities none, Low integrity | As designed | Launch success alone |
| T1 | Same-process listener and client on 127.0.0.1 (high port) | Works | - |
| T2 | Selector loop socket pair, without a server | Works | - |
| T3 | Same container, second process, loopback | Record either outcome | - |
| T4 | Outside client to an in-container listener | Refused | Timeout without a working control |
| T5 | In-container client to a test-owned listener outside, on 127.0.0.1 and the machine's LAN address | Zero accepts; the outside control connects | Timeout alone |
| T6 | T1 and T5 on `::1` and an IPv6 address | As T1 and T5 | IPv4 results |
| T7 | TCP to documentation addresses (IPv4 `192.0.2.1`, IPv6 `2001:db8::1`) | Immediate access error; outside control times out or is unreachable | "Unreachable" inside |
| T8 | UDP send to the same addresses | Refused | Successful local send |
| T9 | Resolve a name under `.invalid` | Record the outcome; a query may leave through the DNS service | Failure alone |
| T10 | Native-code and Proactor connects, as T5 | As T5 | Python-socket results |
| T11 | Read a synthetic file and a synthetic rollback-journal SQLite file, read-only | Works; no side files | - |
| T12 | Modify, append, truncate, rename, delete, hard-link, create beside it, natively and from Python | Access denied; hashes unchanged | Python-hook refusals |
| T13 | Read a synthetic `.env` outside the granted folders | Access denied | Missing-file error |
| T14 | Write to the approved output folder; list all other writable locations, including the profile folder | Only declared locations | - |
| T15 | Start a child process from inside the one-process job | Refused | Missing-executable error |
| T16 | Inherited-handle check: parent holds an open socket and file | Not visible to the child | - |

**Port 5432 limit:** no test may touch the real service. PostgreSQL holds 5432 on all addresses, so 5432 cannot be tested with a synthetic listener. A denial shown on other ports supports 5432 only by INFERENCE that the filter is not port-specific.

**External tests (T7, T8) and outside controls may send packets** to documentation addresses.

**Cleanup and restoration**
1. Before: record AppContainer registration count (157 now), firewall rule count, loopback exemption list, the profile folder list, and the permission strings (SDDL) of every folder to be changed.
2. End container processes; close handles; call `DeleteAppContainerProfile`, repeating if it fails [MS].
3. Remove scratch copies; confirm no permission changed outside scratch.
4. After: repeat step 1 and compare. Any difference is reported, not assumed harmless.
5. Whether deletion removes every remnant is UNKNOWN, so step 4 is required evidence.

## 7. Alternatives, same requirements

| Requirement | AppContainer | Manual disconnection | Firewall / WFP rule | Docker `--network none` | WSL network namespace |
|---|---|---|---|---|---|
| External IPv4/IPv6 denied | INFERRED | INFERRED while all adapters stay off | INFERRED if both families and all profiles are covered | INFERRED | INFERRED |
| Local 5432 denied | INFERRED | **No** (loopback remains): INFERRED | Loopback filtering by ordinary rules UNKNOWN | INFERRED (own network stack) | INFERRED if a new namespace is used |
| Client to 8001 | **UNKNOWN** | Works: INFERRED | Works: INFERRED | Only inside the container: INFERRED | Only inside the namespace: INFERRED |
| Native code covered | INFERRED | INFERRED | INFERRED | INFERRED | INFERRED |
| DNS through a system service | UNKNOWN | Denied off-machine: INFERRED | Not matched by a program rule: INFERRED | INFERRED denied | INFERRED denied |
| Repository / KB write protection | INFERRED | None: INFERRED | None: INFERRED | Read-only mounts possible: INFERRED | Not by itself: INFERRED |
| Elevation | Not stated; UNKNOWN here | UNKNOWN (method-dependent) | Required: INFERRED | Service start needed: service VERIFIED stopped earlier today; elevation UNKNOWN | UNKNOWN |
| Persistent change | Profile, registry, firewall entries | Network state | Rules until removed | Images, service state | VM started; packages |
| Fidelity to Windows U3 | Copy on Windows | **Working tree on Windows** | **Working tree on Windows** | Linux: different loop and paths | Linux: different loop and paths |
| Dependencies | Copies | None | None | Linux image: UNKNOWN whether present | Linux packages: UNKNOWN |
| Other limits | Loopback rules; undocumented profile-free launch | Stops this session's connection; timing depends on a person; VPN or re-connect risk | Per-program scope; other programs unaffected | Python 3.11 base image may need downloading | Contents of `Ubuntu` distribution UNKNOWN |
| Detected on this machine | Functions VERIFIED present | Adapters VERIFIED | Firewall VERIFIED enabled | Command VERIFIED present | `Ubuntu` and `docker-desktop` VERIFIED registered |

No option meets every requirement on present evidence. Combinations (for example disconnection plus the driver block and a job limit) were not evaluated. INFERRED.

## 8. Risks, unknowns and limitations

1. No isolation behaviour was observed on this machine. VERIFIED.
2. Key loopback facts rest on an archived 2015 page about packaged apps and on an unchecked summary of a 2021 article about an earlier Windows version. Behaviour on build 26200 is UNKNOWN.
3. Q&A answers are not official documentation.
4. If the backend cannot use its own loopback socket pair, AppContainer is unusable for it without code or loop changes. UNKNOWN.
5. DNS, UDP, AF_UNIX, named pipes, SMB and broker paths are UNKNOWN.
6. Folder permissions were sampled; individual files were not enumerated. VERIFIED limit.
7. Profile deletion may leave remnants. UNKNOWN.
8. Copies change what U3 exercises, and copying must exclude `.env`. INFERRED.
9. AppContainer does not replace the driver block, dotenv switch, forced Selector loop or before/after listings. INFERRED.
10. It limits accidental access by this process. It is not assessed here against a determined attacker.

**Corrections to the scratch launcher design (not edited)**

| Statement in `DESIGN.md` | Correction | Label |
|---|---|---|
| AppContainer needs permissions "on scratch copies" only | A profile is expected to be required, which is persistent state outside scratch | DOCUMENTED |
| Validation separates "refused by the OS" (10013) from timeouts | May hold for external connects; blocked loopback may time out | DOCUMENTED / UNKNOWN |
| The client inside the same container is expected to work | Documented only for the same process; another process in the container is UNKNOWN | DOCUMENTED / UNKNOWN |

## 9. Recommendation

**INSUFFICIENT_EVIDENCE.** The mechanism is present on this machine (VERIFIED) and its documented behaviour is consistent with several requirements (DOCUMENTED), but:
- the loopback path U3 depends on is UNKNOWN and partly contradicted;
- no effect has been observed on this build;
- a supported launch requires persistent user-level state.

Evidence that would change this conclusion: T0-T2 (does the backend's own loopback work), T5-T7 and T10 (denial, with controls), and T11-T14 (files), all with restored state. This is a statement of what is missing. It is not a request for approval, and nothing in this report authorises creating a container, changing permissions, or running U3 or its preflight.

## 10. Sources and method

- Microsoft [MS]:
  - https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer
  - https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation
  - https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile
  - https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-deleteappcontainerprofile
  - https://learn.microsoft.com/en-us/previous-versions/windows/apps/hh780593(v=win.10) (archived, 2015)
  - https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/troubleshooting-uwp-firewall (partly read)
  - https://learn.microsoft.com/en-us/windows/win32/fwp/filtering-condition-flags-
  - https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-assignprocesstojobobject
  - https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information
- Microsoft Q&A [QA]:
  - https://learn.microsoft.com/en-us/answers/questions/6048744/createappcontainerprofile-under-cross-user-imperso
  - https://learn.microsoft.com/en-us/answers/questions/6054536/supported-profileless-lpac-creation-using-an-unreg
- Project Zero [PZ], [PZ-s]: https://projectzero.google/2021/08/understanding-network-access-windows-app.html (about 39,900 of 65,500 characters read directly)
- Search extracts [S]:
  - https://techcommunity.microsoft.com/blog/coreinfrastructureandsecurityblog/diagnosing-network-isolation-issues/2511562
  - https://www.securityweek.com/google-discloses-details-unpatched-windows-appcontainer-flaw
- SQLite [SQL]: https://www.sqlite.org/uri.html, https://www.sqlite.org/tempfiles.html, https://www.sqlite.org/wal.html

**Method.** Local facts came from read-only queries (version, token, services, adapters, folder permissions, exported function names). Public documentation was read with web search and fetch tools, using generic queries with no project or personal details; some pages were read by delegated read-only agents and are reported from their extracts. No AppContainer function was called. The real knowledge base and `.env` files were not opened (size and timestamp only). No Backend, Frontend, Uvicorn, HTTP request to the project, PostgreSQL, Firebase or model was used.
