# GoWell MY — Interview Q&A Master Bank (2026-12-02)

Every answer is bounded by `FINAL_DATA_PROVENANCE_MATRIX.md`, `FINAL_ENGINEERING_AND_PRODUCTION_EVIDENCE_MATRIX.md`,
`FINAL_REGRESSION_RECONCILIATION_AUDIT.md` (same folder) and the README.

Format: **Short** (say this) · **Deeper** · **Evidence** · **Caveat** · **Follow-up** · **中文**.

Three numbers to remember:
- **3,158 / 0 / 16** backend tests (2 Dec, offline);
- **340** frontend tests;
- **0.943 vs 0.668** nDCG@3 (BM25 vs keyword, planner-style queries, offline).

---

## A. Product and business problem

**A1. What problem does GoWell MY solve?**
- **Short:** Someone who has already chosen a procedure in Malaysia must coordinate a facility, dates, recovery time, flights, a hotel, budget and local transport, and these decisions depend on each other. GoWell MY turns that into one staged plan, where code checks budget, dates and recovery evidence and the user confirms each stage.
- **Deeper:** The value is in carrying constraints across steps. For example, a later return date changes the hotel cost, and the hospital choice changes where to stay. In a chat, the user carries all of that themselves.
- **Evidence:** README §1–2; graph in `ai_service/src/agentic/graph/graph.py`.
- **Caveat:** Planning and coordination only. No medical decisions, bookings or payments.
- **Follow-up:** "Why would anyone trust it?" → A3 / B9.
- **中文：** 用户已经选定在马来西亚做的医疗项目，但还要协调医院、日期、康复期、航班、酒店、预算和当地交通，而且这些决定互相影响。GoWell MY 把它变成分阶段的规划：预算、日期和康复证据由代码检查，每一步由用户确认。

**A2. Who are the users?**
- **Short:** International travellers coming to Malaysia for healthcare (the demo is Jakarta → Kuala Lumpur), Malaysians travelling between states, and family members planning for someone else.
- **Deeper:** Domestic users are only partly supported, because budgets are USD only and a ringgit budget is refused rather than converted.
- **Evidence:** README "Who it is for"; `docs/project/project-charter.md`.
- **Caveat:** It has never been used by real patients.
- **中文：** 来马来西亚就医的国际旅客（演示场景是雅加达→吉隆坡）、跨州就医的马来西亚人、以及替家人安排的照护者。国内用户只部分支持：预算只支持美元。

**A3. Why is it not just a chatbot?**
- **Short:** A chatbot leaves the user to track requirements and catch contradictions. GoWell MY moves that into code: fixed stages, budget/date/recovery checks, structured choices only, and verification bound to the exact flight and hotel chosen. It's a design difference, not a proven accuracy gain.
- **Deeper:** The LLMs propose options and write text. Code owns routing, pauses, money, dates, source labels and what the user approved (ADR-001).
- **Evidence:** README §3 table; `docs/adr/ADR-001-agentic-workflow.md`.
- **Caveat:** The comparison against general assistants is proposed in `docs/evaluation/evaluation-plan-v1.md` but has not been run.
- **Follow-up:** "So is it better than ChatGPT?" → "Unmeasured. I can show it is more constrained, not more accurate."
- **中文：** 聊天机器人要用户自己记住需求、发现前后矛盾。GoWell MY 把这些交给代码：固定阶段、预算/日期/康复检查、只接受结构化选择、验证绑定到用户选的那一组航班和酒店。这是设计上的区别，不是已证明的准确率提升。

**A4. What is the core value proposition?**
- **Short:** A traceable plan in which every detail shows where it came from, unknowns stay unknown, and nothing advances without the user's decision.
- **Evidence:** source labels (`lib/planView.ts`); unknown ≠ 0 tests (e5a).
- **Caveat:** Traceability is only as good as the data, and the data is unverified (B1).
- **中文：** 一份可追溯的计划：每个信息都标明来源，未知就显示未知，没有用户决定就不前进。

**A5. What are its boundaries?**
- **Short:** It never chooses treatment, diagnoses, judges fitness to travel, guarantees prices or availability, or books anything. Requests asking it to decide fitness to travel are declined in code before any model runs (AG-11).
- **Evidence:** `policies/clinical_boundary.py`; AG-11 report (51 tests).
- **Caveat:** AG-11 is a deterministic phrase-level gate, not a clinical-safety certification.
- **中文：** 不选择治疗、不诊断、不判断能否出行、不保证价格或名额、不做预订。要求系统判断"能不能飞"的请求会在调用模型前被代码拒绝（AG-11）。

## B. Data and dataset provenance

**B1. Where did your data come from?**
- **Short:** The runtime knowledge base is a 2024 seed dataset in the project: 8 hospitals, 5 treatments, 7 doctors, 5 visa rules and 8 hotels, plus 6,632 airports from a public GitHub airports file. The hospitals and hotels are real-named, but the seed never recorded where their details came from, and an LLM step rewrote the active copy. So I treat it as unverified, with permission not established. Separately, I built a 43-document openly licensed evaluation corpus (data.gov.my, World Bank, Wikipedia), which is not in the runtime.
- **Deeper:** Each KB record has provenance fields, but they say `source_url: internal://seed_file`. The integrity checker finds 0 of 416 fields with evidence. The governance audit records permission for 0 records.
- **Evidence:** `FINAL_DATA_PROVENANCE_MATRIX.md` §1–2.1.
- **Caveat:** This is the project's biggest limitation. It is why it is a portfolio demo, not a pilot.
- **Follow-up:** "Then why keep real names?" → "Historical seed. Before any pilot I'd remove or replace them (matrix §4 R-1..R-3)."
- **中文：** 运行时知识库是项目自带的 2024 年种子数据：8 家医院、5 种治疗、7 名医生、5 条签证规则、8 家酒店，外加来自 GitHub 公开机场数据的 6,632 个机场。医院和酒店用的是真实名称，但种子数据没有记录信息来源，而且当前副本曾被 LLM 改写过，所以我把它当作"未验证、使用权未确立"的数据。另外我建了一个 43 篇开放许可文档的评测语料（data.gov.my、世界银行、维基百科），不进入运行时。

**B2. Did you use real hospital data?**
- **Short:** Real hospital *names*, yes, in the seed KB. Verified real hospital *data*, no. None of the 8 records' details are sourced or verified, and the app never labels them verified. The demo uses only fictional "(synthetic)" clinics.
- **Evidence:** DB query (8 real-named hospitals, `is_mock_data: false`); demo `scenario.py`.
- **Caveat:** One earlier internal report wrongly called the runtime KB "synthetic". It isn't; the provenance matrix corrects that.
- **中文：** 知识库里有真实医院的名称，但没有经过验证的真实医院数据：8 条记录的细节都没有来源、没有验证，应用也从不标为"已验证"。演示只用标注"(synthetic)"的虚构诊所。

**B3. Did you scrape websites?**
- **Short:** For evaluation, yes: automated read-only fetches of public pages. On 25 Nov about 30 provider and government pages were fetched to check seed claims. That run touched KPJ, whose terms forbid bots, so KPJ is now classed PROHIBITED (incident INC-01) and excluded from all later collection. On 23 Nov and 1 Dec I downloaded open-licence datasets (data.gov.my, World Bank) and pinned Wikipedia revisions.
- **Deeper:** No login, form or terms acceptance; excerpt matching only. Nothing fetched went into the runtime KB.
- **Evidence:** `rag_dataset_v3/SOURCE_REGISTRY.csv`; `final_eval_v1/dataset/exclusions.csv` EX-05/06.
- **Caveat:** The KPJ seed record from 2024 is still in the runtime KB and retrievable. The primary INC-01 record isn't filed in the repository. Both are open owner actions.
- **Follow-up:** "What did you change after INC-01?" → "Rights screening first; prohibited and restricted sources are excluded before fetching."
- **中文：** 评测时做过自动化只读抓取公开网页：11 月 25 日为核对种子数据抓了约 30 个医院和政府页面，其中 KPJ 网站条款禁止机器人，因此 KPJ 被列为"禁止"（事件 INC-01），之后不再采集。11 月 23 日和 12 月 1 日下载的是开放许可数据集（data.gov.my、世界银行）和固定版本的维基百科。抓取内容都没有进入运行时知识库。需要坦白：2024 年的 KPJ 种子记录仍在知识库里，这是待处理的问题。

**B4. How did you obtain permission?**
- **Short:** I didn't obtain any provider permission. I used only data whose published licence allows reuse, CC BY 4.0 and CC BY-SA 4.0, recorded the licence sentence and hashes, and treated everything else as permission not established.
- **Evidence:** `data_provenance_v1/PROVENANCE_MANIFEST.json`; `final_eval_v1/dataset/sources.csv`.
- **Caveat:** Licence screening, not a legal opinion. Provider data would need agreements.
- **中文：** 我没有获得任何医院的授权。只使用公开许可允许再利用的数据（CC BY 4.0、CC BY-SA 4.0），记录许可原文和哈希，其他一律视为"使用权未确立"。

**B5. What does CC BY 4.0 permit and require?**
- **Short:** It permits copying, redistribution and adaptation, including commercially. It requires attribution, a link to the licence and an indication of changes, with no added restrictions. CC BY-SA additionally requires that adaptations are shared under the same licence, which is why the Wikipedia chunks keep CC BY-SA.
- **Evidence:** per-document `attribution_requirement` in `sources.csv`.
- **Caveat:** The licence covers copyright in the data, not its accuracy or fitness for medical use.
- **中文：** 允许复制、分发、改编（包括商用），要求署名、附许可链接、注明修改，不得附加限制。CC BY-SA 还要求改编作品用同样许可发布，所以维基百科的切片保持 CC BY-SA。

**B6. What is synthetic in your project?**
- **Short:** The demo scenario (2 clinics, 2 flights, 2 hotels, local services, a traveller profile and all their prices), a 52-record RAG-method corpus, and test fixtures. Every name carries "(synthetic)" and the UI labels it "Synthetic demo data".
- **Evidence:** `ai_service/src/agentic/demo/scenario.py`; `rag_method_v2/corpus_v2.json`.
- **Caveat:** The runtime KB is not synthetic (B2).
- **中文：** 演示场景（2 家诊所、2 个航班、2 家酒店、当地服务、旅客资料及全部价格）、52 条的检索方法语料、以及测试数据。所有名称都带"(synthetic)"，界面标注"Synthetic demo data"。

**B7. How did you transform and clean data?**
- **Short:** For open data: filter, aggregate without changing values, render deterministically to text and chunk (about 170 words), with hashes at each stage. The MOH beds slice went from 6,828 rows to 68, with internal sum checks. The 2024 seed went through an LLM "curator" step at build time, which is exactly why I don't trust it.
- **Evidence:** `final_eval_v1/dataset/build_dataset.py`, `manifest.json`; `rag_setup.py:86-139`.
- **Caveat:** The deterministic KB rebuild (`kb_rebuild.py`) is staged but not activated.
- **中文：** 开放数据：筛选、汇总（不改数值）、确定性地转成文本并切片（约 170 词），每一步都有哈希；卫生部床位数据从 6,828 行筛到 68 行并做了加总校验。2024 年种子数据在构建时经过 LLM "curator" 改写，这正是我不信任它的原因。

**B8. How do you trace a KB record back to its source?**
- **Short:** For open-corpus chunks: chunk → document → `sources.csv` row with URL, retrieval date, licence and content hash. For runtime KB records you can't: the trail ends at `internal://seed_file`, and I say so.
- **Evidence:** matrix §2.1–2.2.
- **Follow-up:** "How would you fix it?" → per-record `source_url`, `retrieved_at`, `rights_status` and a fail-closed filter (matrix §5).
- **中文：** 开放语料可以追溯：切片→文档→`sources.csv`（网址、获取日期、许可、哈希）。运行时知识库记录追溯不到，只到 `internal://seed_file`，我会直接说明这一点。

**B9. How do you prevent unverified data from becoming a verified claim?**
- **Short:** Labels are set by code, never by the model, and there is no "verified" value in practice: no record is verified, so IC-2 grades location at most `catalogue_recorded`. Unknown amounts stay unknown, a missing recovery record makes the check "incomplete", and a ranked lookup without a full match is PARTIAL, with an instruction not to present it as the requested record.
- **Evidence:** README §4; `intent_sovereignty.py`; `test_bm25_runtime_default.py`.
- **Caveat:** The model's free-text description can still be wrong. Labels limit claims; they don't make text true.
- **中文：** 标签由代码决定，不由模型决定；实际上没有任何记录是"已验证"，所以地点证据最多是 `catalogue_recorded`。未知金额保持未知，没有康复记录就判"incomplete"，检索没有完整匹配就是 PARTIAL，并告诉规划器不要把它当成用户要的那家。

**B10. What if a source changes or its permission is revoked?**
- **Short:** Remove the source's records, rebuild the index, re-run the evaluation and record the change. For data.gov.my I recorded the next update date (2026-12-31) as a re-check date.
- **Caveat:** This is a process recommendation. There is no automated revocation pipeline.
- **中文：** 删除该来源的记录、重建索引、重新评测并记录变更；data.gov.my 我记录了下次更新日期（2026-12-31）作为复查日期。目前没有自动化撤销流程。

## C. RAG and retrieval

**C1. Why RAG rather than fine-tuning?**
- **Short:** The facts must be traceable and replaceable per record, and I have no data worth training on. Retrieval keeps facts outside the model, where code can label and filter them.
- **Caveat:** "RAG" here is a lookup tool over a small SQLite KB, with no vector store.
- **中文：** 事实需要可追溯、可逐条替换，而且我没有值得训练的数据。检索让事实留在模型之外，代码可以标注和过滤。

**C2. Why BM25?**
- **Short:** On 68 AI-written planner-style queries over the real KB, keyword lookup required every word to match and missed natural phrasings. On held-out queries BM25 got nDCG@3 0.943 vs 0.668, CI excluding zero. It needs no new dependency (SQLite FTS5), and latency was similar (p50 about 18 ms vs 17 ms).
- **Deeper:** BM25 brought two new risks: wrong-city candidates (18/54) and returning records for unanswerable queries. Deterministic IC-1/IC-2 checks and the PARTIAL rule contain them.
- **Evidence:** `RAG_METHOD_ADMISSION_DECISION.md`; `rag_bm25_runtime_switch_2026_12/`.
- **Caveat:** Offline only. The live planner hasn't run with BM25.
- **中文：** 在 68 个按规划器风格写的查询上（AI 编写，基于真实知识库），关键词检索要求所有词都匹配，漏掉了自然表达；留出集上 BM25 的 nDCG@3 为 0.943，关键词为 0.668，置信区间不含 0。它不需要新依赖（SQLite FTS5），延迟相近。新风险（错误城市候选、不可回答查询也返回记录）由确定性的 IC-1/IC-2 和 PARTIAL 规则控制。只在离线验证过。

**C3. What alternatives were evaluated?**
- **Short:** Keyword, BM25, dense (MiniLM embeddings) and hybrid (RRF). Earlier rounds also compared trigram and TF-IDF on a synthetic corpus. Hybrid scored highest (0.988), but its gain over BM25 wasn't significant (Holm p 0.24), and the runtime has no encoder, so it wasn't adopted.
- **Evidence:** `RAG_FINAL_METHOD_COMPARISON.md`.
- **中文：** 比较了关键词、BM25、向量（MiniLM）和混合（RRF），早期还在合成语料上比较过 trigram 和 TF-IDF。混合最高（0.988），但相对 BM25 的提升不显著，而且运行时没有嵌入模型，所以没有采用。

**C4. What are Precision@K, Recall@K and nDCG@K?**
- **Short:** Precision@K is relevant results in the top K divided by K. Recall@K is relevant results in the top K divided by all relevant ones. nDCG@K rewards putting relevant results higher, using a log-discounted gain normalised by the ideal ranking.
- **Deeper:** With top 3 and usually one relevant record, Precision@3 is capped near 0.33–0.41 by construction.
- **中文：** Precision@K＝前 K 个中相关的数量÷K；Recall@K＝前 K 个中相关的数量÷全部相关数量；nDCG@K 衡量相关结果是否排得靠前（按位置对数折扣，再除以理想排序）。只返回 3 条且通常只有 1 条相关时，Precision@3 天然很低。

**C5. Why is retrieval quality different from answer accuracy?**
- **Short:** Retrieval metrics say whether the intended record came back. They say nothing about whether the record is true, current and permitted, or whether the generated plan is correct. My KB records are unverified, so perfect retrieval would still return unverified facts.
- **中文：** 检索指标只说明"想要的记录有没有被找回"，不说明记录本身是否真实、最新、可用，也不说明生成的计划是否正确。我的知识库未经验证，检索再准也只是找回未验证的信息。

**C6. How do you handle wrong-city and wrong-treatment candidates?**
- **Short:** Wrong treatment: IC-1 removes a record whose procedure differs, such as a knee record for a hip request, before the top three are chosen. Wrong city: IC-2 compares each clinic's city with the requested city and stops with `clinic_city_mismatch`, so it can't become a plan.
- **Evidence:** IC-1/IC-2 65/0; `test_planner_path_runs_bm25_by_default_and_a_wrong_city_candidate_never_becomes_a_plan`.
- **Caveat:** A different hospital in the same city isn't blocked deterministically. The user sees the name at the approval step.
- **中文：** 错误治疗：IC-1 在选出前三条之前删掉不同手术的记录（比如髋关节请求返回膝关节记录）。错误城市：IC-2 比较诊所城市和用户要求的城市，不符就以 `clinic_city_mismatch` 停下，不会成为计划。同城换医院目前没有确定性拦截，用户在审批时会看到名称。

**C7. How do you handle insufficient evidence?**
- **Short:** It stays unresolved. A ranked lookup with no full-word match is PARTIAL. On the 6 not-in-KB lookup cases, all 6 are unresolved under both strategies. A missing recovery record makes the check incomplete, and the run stops rather than guessing.
- **Evidence:** `RAG_BEFORE_AFTER_COMPARISON.md` §2–3.
- **Follow-up:** "How did you find that?" → H3.
- **中文：** 保持"未解决"：没有完整匹配就是 PARTIAL；6 个知识库里没有的查询，两种策略下都是 6/6 未解决；没有康复记录就判 incomplete 并停下，不去猜。

**C8. How would you improve retrieval further?**
- **Short:** Better data first: permissioned, per-record sourced data. Then an independently reviewed query set, a shipped encoder for hybrid if a held-out gain is shown, and a same-city provider-identity check.
- **中文：** 先改善数据（有授权、逐条有来源），再做独立审核的查询集；如果留出集证明有提升再上混合检索；再补同城医院身份校验。

## D. Agentic AI

**D1. Why multiple planner stages?**
- **Short:** Each stage has different tools and a different decision for the user: facility, then travel and hotel, then logistics. Separate stages give natural pause points and smaller prompts. It's a code-orchestrated workflow with LLM steps, not autonomous agents.
- **Evidence:** ADR-001; `graph.py`.
- **中文：** 每个阶段的工具和用户要做的决定不同（医院→交通与酒店→当地安排），分开后有自然的暂停点，提示词也更小。这是代码编排的工作流，里面有 LLM 步骤，不是自主多智能体。

**D2. How does tool calling work?**
- **Short:** Each planner is a LangChain `create_agent` with an allow-listed set of read-only tools and a structured-output schema (`ProviderStrategy`). The model may call tools up to a limit of 6, then must return a schema-valid object, which code validates.
- **Caveat:** Combining structured output and tools in one request isn't established for any listed Gemini model in this architecture. That's the live blocker.
- **中文：** 每个规划器是 LangChain 的 `create_agent`，带白名单只读工具和结构化输出模式（ProviderStrategy）。模型最多调用 6 次工具，然后必须返回符合模式的对象，由代码校验。结构化输出加工具调用同时使用，在这个架构里还没有在任何已列出的 Gemini 模型上验证过，这就是上线评测的阻碍。

**D3. How is context passed?**
- **Short:** Through LangGraph state: the user profile, the request, selected option ids and system stamps are checkpointed at each pause. Each planner gets only what its stage needs.
- **中文：** 通过 LangGraph 状态传递：用户资料、请求、已选选项 ID、系统标记在每次暂停时保存检查点，每个规划器只拿到本阶段需要的内容。

**D4. How is user intent preserved?**
- **Short:** Hard requirements are checked in code: treatment identity (IC-1), clinic city and hotel accessibility evidence (IC-2), budget and currency, dates and recovery. Options stay "agent-suggested". Only the user's structured choice changes state.
- **中文：** 硬性要求由代码检查：治疗一致性（IC-1）、诊所城市和酒店无障碍证据（IC-2）、预算与币种、日期与康复期。所有选项都是"系统建议"，只有用户的结构化选择才会改变状态。

**D5. How do you stop the agent silently changing user decisions?**
- **Short:** Replies are validated against the paused step. Only an offered option id or a redo is accepted, and free text or a wrong-step id changes nothing. A hotel the user chose stands as their choice even when its evidence is unknown, with a visible note. The verifier is bound to the exact pair, and a changed flight or hotel is re-verified.
- **Evidence:** INT suites; IC-2 report.
- **中文：** 回复要与当前暂停的步骤比对，只接受提供过的选项 ID 或"重做"，自由文本和别的步骤的 ID 一律不改变任何东西。用户选的酒店即使证据未知也保留为用户选择，并显示提示。验证结果绑定到那一组航班和酒店，换了就重新验证。

**D6. What is the role of HITL?**
- **Short:** The user approves each stage, and anything over budget needs explicit review. The graph pauses with `interrupt_before` before travel, logistics and finalize.
- **中文：** 每个阶段由用户确认，超预算必须明确审核；图在交通、当地安排、定稿前用 `interrupt_before` 暂停。

**D7. How do you recover from a failed workflow?**
- **Short:** Transient failures are retried up to 3 times per operation, with the count checkpointed. A terminal failure ends with an explicit status (failed, blocked, needs review), never a plan. Failure-injection tests pass 6/6.
- **Caveat:** No recovery across a process restart, because sessions are in memory.
- **中文：** 暂时性错误每个操作最多重试 3 次（计数保存在检查点）；无法恢复时以明确状态结束（失败、阻断、需审核），绝不产出计划；故障注入测试 6/6 通过。进程重启后无法恢复，因为会话在内存里。

**D8. What happens when a tool returns incomplete information?**
- **Short:** It's carried as incomplete: PARTIAL lookups, unknown amounts and missing evidence make the verdict INCOMPLETE. A failed or empty logistics result is never offered for approval.
- **中文：** 按"不完整"传递：PARTIAL 检索、未知金额、缺少证据都会让判定为 INCOMPLETE；失败或空的当地安排结果不会拿给用户审批。

## E. Engineering

**E1. Why this architecture?**
- **Short:** Things that must be right (money, dates, what the user approved) shouldn't depend on a model following instructions. So code owns the control flow and models fill in options.
- **中文：** 必须正确的东西（钱、日期、用户批准了什么）不应依赖模型听话，所以控制流由代码负责，模型只负责提出选项。

**E2. Why LangGraph and LangChain?**
- **Short:** LangGraph gives an explicit state graph, interrupts and checkpoints, which is exactly the pause-and-resume HITL I need. LangChain gives the tool-calling agent with structured output.
- **Caveat:** It's coupled to their versions (LangChain 1.3.14, LangGraph 1.2.10), and the structured-output-plus-tools behaviour depends on the provider.
- **中文：** LangGraph 提供显式状态图、中断和检查点，正好满足"暂停-继续"的人在回路；LangChain 提供带结构化输出的工具调用智能体。

**E3. How does the backend communicate with the frontend?**
- **Short:** `POST /chat/stream` streams Server-Sent Events. Requests carry a Firebase ID token. Request and event types are Pydantic models exported to JSON Schema and generated into TypeScript, and a CI check keeps them in sync.
- **中文：** `POST /chat/stream` 以 SSE 流式返回；请求带 Firebase ID token；请求和事件类型由 Pydantic 定义，导出 JSON Schema 再生成 TypeScript，CI 检查两边一致。

**E4. How is session state managed, and what are the persistence limits?**
- **Short:** In memory, in one process: LangGraph checkpoints plus a session registry. A restart loses everything, and multiple workers wouldn't share sessions. Postgres start is refused deliberately, rather than pairing in-memory ownership with database checkpoints.
- **Follow-up:** E10 / G3.
- **中文：** 在单进程内存中（LangGraph 检查点和会话登记）。重启全部丢失，多进程不共享。故意拒绝用 Postgres 启动，避免"内存里的归属"和"数据库里的检查点"不一致。

**E5. How do you handle authentication?**
- **Short:** Firebase Authentication on the client. The backend verifies the ID token itself on every protected route, replaces any `user_id` in the body with the token's, and treats another user's session id as unknown. 107 auth and session tests pass.
- **Caveat:** The signed-in browser path is untested (no test account yet). Firestore rules haven't been re-verified on the current code.
- **中文：** 前端用 Firebase 登录；后端在每个受保护接口自己验证 ID token，用 token 里的用户替换请求体里的 user_id，别人的会话 ID 视为不存在；107 个认证与会话测试通过。登录后的浏览器流程还没测过。

**E6. How do you protect secrets?**
- **Short:** `.env` files are git-ignored. Evaluation uses a separate test key with no fallback to the main key. Demo and E2E runs start with `.env` loading disabled. Reports record variable names only, never values.
- **Caveat:** Application logs aren't redacted.
- **中文：** `.env` 不进版本库；评测用单独的测试密钥且不回退到主密钥；演示和 E2E 启动时不加载 `.env`；报告只记变量名不记值。日志还没有脱敏。

**E7. How do you test regressions?**
- **Short:** About 3,170 backend tests drive the real FastAPI app and graph, with scripted models and blocked network, plus frontend unit, type, lint and build checks. Historical evaluation scripts are hash-frozen, so evidence can't drift silently. Latest result: 3,158 passed, 0 failed, 16 skipped. The skips are 15 Postgres tests and 1 unauthorised live test.
- **Evidence:** `FINAL_REGRESSION_RECONCILIATION_AUDIT.md` §2.
- **中文：** 约 3,170 个后端测试，通过真实 FastAPI 和图运行（模型是脚本、网络被封），外加前端单元、类型、lint 和构建检查；历史评测脚本用哈希冻结。最新：3,158 通过、0 失败、16 跳过（15 个需要 Postgres，1 个是未授权的线上测试）。

**E8. How do you trace a decision?**
- **Short:** A decision trace is written into each run report (`log/runs/`), and KB lookups log the configured and effective strategy. The replay site shows the traces for the demo runs.
- **Caveat:** Not visible in the product UI.
- **中文：** 每次运行的报告（`log/runs/`）里有决策轨迹，知识库查询会记录配置的和实际使用的检索策略；演示回放页面能看到轨迹。产品界面里看不到。

## F. Evaluation

**F1. What was evaluated offline?**
- **Short:** The whole workflow with scripted models, retrieval on three datasets (the KB lookup cases, planner-style queries over the KB, and the open corpus), and the safety gates (IC-1, IC-2, AG-11, budget, recovery).
- **中文：** 用脚本模型跑完整工作流；在三个数据集上评测检索（知识库查询用例、规划器风格查询、开放语料）；以及安全闸门（IC-1、IC-2、AG-11、预算、康复）。

**F2. What was not evaluated live?**
- **Short:** A complete live planning journey. On 1 Dec a bounded free-tier run completed grounded answers over the open corpus (59/64 requests OK), but the live agent run got 3 PASS / 6 FAIL / 3 UNCERTAIN, because every live KB lookup returned nothing. I fixed that cause offline but haven't re-run it live.
- **Evidence:** `final_closure_2026_12/LIVE_LLM_EVALUATION_REPORT.md`.
- **中文：** 完整的线上规划流程没有评测成功。12 月 1 日做过一次有限的免费额度线上运行：开放语料上的有据回答 59/64 成功；但智能体流程 3 通过、6 失败、3 不确定，原因是所有线上知识库查询都返回空。原因已离线修复，还没有重新线上运行。

**F3. How do you interpret the latest regression results?**
- **Short:** 3,158/0/16 means the workflow and rules behave as designed with scripted models on the 2 Dec code. It doesn't say anything about live models, real data or a signed-in browser. I reproduced it independently. An earlier failed run was caused by my own environment flag, which I documented rather than hid.
- **中文：** 3,158/0/16 说明在 12 月 2 日的代码上，用脚本模型时工作流和规则符合设计；不说明线上模型、真实数据或登录后浏览器的情况。我独立复现过，一次失败是自己的环境变量造成的，已如实记录。

**F4. What does the BM25 result establish?**
- **Short:** That, on AI-written planner-style queries over this KB, BM25 returns the intended record far more often than keyword lookup, without wrong-treatment records. It doesn't establish answer quality or anything about real-world providers.
- **中文：** 在这个知识库和 AI 编写的规划器风格查询上，BM25 比关键词检索更常找回想要的记录，且没有错误治疗记录；不能证明回答质量，也不能说明真实医院的情况。

**F5. What do the skipped tests mean?**
- **Short:** 15 need a throwaway PostgreSQL database and 1 is the live-model test, which needs an owner authorisation. They're skipped by design, not failing.
- **中文：** 15 个需要临时 PostgreSQL 数据库，1 个是需要业主授权的线上模型测试；是按设计跳过，不是失败。

**F6. What is missing from the methodology?**
- **Short:** Independent label review (all labels are developer- or AI-written), a live planning evaluation, a comparison with general assistants, paid-tier cost and latency for planning, and user studies.
- **中文：** 缺少独立的标注审核（全部由开发者或 AI 编写）、线上规划评测、与通用 AI 助手的对比、付费档的规划成本与延迟、以及用户研究。

**F7. How would you evaluate latency, tokens and cost?**
- **Short:** Through the existing bounded harness: per-call usage metadata, a pre-dispatch cost reservation, per-scenario and global call caps, and a fixed scenario set with a hash. First a compatibility smoke test (10 calls, at most USD 0.10), then two 130-call experiments capped at USD 1.50 each.
- **Evidence:** `FINAL_REGRESSION_RECONCILIATION_AUDIT.md` §7.
- **中文：** 用现有的受限测试框架：逐次调用的用量数据、调用前的成本预留、每场景和总调用上限、带哈希的固定场景集。先做兼容性冒烟测试（10 次调用、不超过 0.10 美元），再做两组各 130 次、各不超过 1.50 美元的实验。

## G. Production readiness

**G1. Is the system production-ready?**
- **Short:** No. It's defensible as an engineering portfolio demonstration. It isn't ready for a pilot, because it lacks permissioned data, a completed live journey, durable sessions, privacy and legal review, and monitoring.
- **中文：** 不是。它可以作为工程作品集演示；还不能试点，缺少有授权的数据、成功的线上流程、持久会话、隐私与法律审查和监控。

**G2. What would prevent deployment today?**
- **Short:** Production mode can't start, because it requires Postgres, which is deliberately refused. There's also no deployment pipeline, no monitoring, and unverified data.
- **中文：** 生产模式无法启动（要求 Postgres，而 Postgres 启动被故意拒绝）；没有部署流程、没有监控；数据未验证。

**G3. How would you make sessions durable and support multiple workers?**
- **Short:** Move the session registry and ownership into the same database as the LangGraph Postgres checkpointer, in one transaction boundary. Then run stateless workers behind a load balancer, with idempotent resume keyed by session and step.
- **Caveat:** A design, not implemented.
- **中文：** 把会话登记和归属放到与 LangGraph Postgres 检查点同一个数据库、同一事务边界里，然后无状态多进程加负载均衡，按"会话+步骤"做幂等恢复。这是设计，尚未实现。

**G4. How would you implement monitoring?**
- **Short:** Structured logs with redaction, metrics per node (latency, failures, tool calls, tokens, cost), alerts on failure rate and cost, and trace ids that link the UI, the API and the run reports.
- **中文：** 脱敏的结构化日志、按节点的指标（延迟、失败、工具调用、token、成本）、失败率和成本告警、贯穿界面、接口和运行报告的追踪 ID。

**G5. How would you establish data governance and validate real providers?**
- **Short:** Per-record source, licence and verification fields with a fail-closed filter. Provider-supplied data under agreement. Clinician-reviewed recovery entries. Re-check dates. Remove the prohibited-provider and doctor records first.
- **Evidence:** provenance matrix §5.
- **中文：** 每条记录带来源、许可、验证字段，并用默认拒绝的过滤；医院数据通过协议由医院提供；康复期由临床人员审核；设定复查日期；先删除被禁止来源和医生的记录。

**G6. What is the safest path to a controlled pilot?**
- **Short:** Fix the data first, then run the compatibility smoke test and a bounded live evaluation, the signed-in E2E test, durable sessions, and privacy and legal review, then a small pilot with a human coordinator reviewing every plan.
- **中文：** 先解决数据，再做兼容性冒烟测试和受限线上评测、登录后 E2E、持久会话、隐私与法律审查，最后小规模试点，每份计划由人工协调员审核。

## H. Personal engineering decisions

> **Contribution rule.** Say only what the record supports:
> - the original FYP (September 2025) is your own work;
> - for the re-engineering (Oct 2025 – Dec 2026), you set the direction, made the owner decisions recorded in the OD registers, and reviewed and accepted each increment;
> - much of the code, tests and evidence was produced with an AI coding assistant (Claude Code) under your direction. The provenance manifest even records "retrieved_by: Claude Code session".
>
> Before an interview, list concretely which parts you wrote or changed yourself. Do not claim more.

**H1. What was the hardest engineering problem?**
- **Short:** Making "the model can't overrule the user" true in code. Prompts weren't enough. A BM25 test showed a knee record answering a hip request, and a wrong-city clinic could become a plan. The answer was deterministic checks (IC-1, IC-2) in the graph, with tests, instead of more prompt text.
- **中文：** 让"模型不能推翻用户的要求"在代码里成立。提示词不够：BM25 测试出现过髋关节请求返回膝关节记录、外地诊所变成计划。解决办法是在图里加确定性检查（IC-1、IC-2）并写测试，而不是再改提示词。

**H2. Which trade-offs did you make?**
- **Short:**
  - BM25 over hybrid: no new dependency, and the gain wasn't significant.
  - Refusing to start with Postgres rather than shipping half-durable sessions.
  - Labels instead of claims: never say "verified".
  - Scripted demo mode for reproducibility, clearly labelled.
- **中文：** 选 BM25 不选混合检索（无新依赖、提升不显著）；宁可拒绝 Postgres 启动也不做"半持久"会话；用标签不用断言（从不说"已验证"）；演示用脚本模式保证可复现并明确标注。

**H3. What did you initially get wrong?**
- **Short:**
  - The README said the simpler keyword lookup was kept because nothing beat it. Then the live run showed keyword lookup found nothing for the planner's real queries.
  - BM25 first returned unrelated hospitals as SUCCESS for names not in the KB. Evaluation caught it, and that produced the PARTIAL rule.
  - An earlier report called the runtime KB synthetic. It isn't.
- **中文：** README 曾写"关键词检索更简单、没有更好的方法"，结果线上运行显示规划器的真实查询它一个也找不到；BM25 一开始对知识库里没有的医院返回不相关医院且标为成功，评测发现后才加了 PARTIAL 规则；还有报告曾把运行时知识库说成合成数据，其实不是。

**H4. What did evaluation change in your design?**
- **Short:** The default retrieval method (keyword → BM25), the PARTIAL status, the IC-1/IC-2 deterministic checks, the AG-11 clinical gate, and how I describe the data.
- **中文：** 改变了默认检索（关键词→BM25）、新增 PARTIAL 状态、IC-1/IC-2 确定性检查、AG-11 临床边界闸门，也改变了我描述数据的方式。

**H5. What would you do differently?**
- **Short:** Start from permissioned data and per-record provenance before building features, get independent label review early, and design durable sessions from the start.
- **中文：** 先拿到有授权、逐条可追溯的数据再做功能；尽早请人独立审核标注；一开始就设计持久会话。

**H6. What did you personally implement and verify?**
- **Short:** *(Fill in from your own record; see the contribution rule above.)* Safe framing: "I own the design decisions and the acceptance of every increment. Implementation was AI-assisted, and I verified each step against its tests and evidence packages."
- **中文：** （按自己的真实记录填写。）稳妥说法："设计决策和每一步的验收由我负责；实现借助了 AI 编程助手，我按测试和证据包逐步核实。"
