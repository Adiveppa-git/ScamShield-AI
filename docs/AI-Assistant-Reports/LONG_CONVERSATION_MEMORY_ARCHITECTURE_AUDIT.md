# ScamShield AI — Long-Conversation Memory Architecture Audit (READ-ONLY)

**Date:** 2026-12-27  
**Audit Type:** Strictly READ-ONLY (zero application source files modified, zero limits changed, Gemini NOT enabled, zero ML artifacts touched).  
**Objective:** Determine exactly how the existing ScamShield AI floating AI Assistant behaves across **8, 16, 30, 60, and 100+ continuous messages** without clearing chat.

---

## A. Executive Summary

The ScamShield AI Assistant is **visually unbounded** in browser memory during a session, **structurally stateless** across page reloads/restarts, and **hard-capped at a 6-message sliding window** from the frontend (`slice(-6)`) and an **8-message Pydantic API limit** (`max_length=8`).

Although the M5 `ConversationMemoryManager` implements an extractive `ContextSummarizer` and compaction logic, **`assistant_service.py` calls `sync_from_history()` on every turn using only the frontend's last 6 messages**, which **overwrites `rec.summary = ""` and drops all turns older than 3 user–assistant pairs**. Worse, `rec.topic` and `rec.entities` are *carried over* without clearing across unrelated topics — causing **confirmed cross-turn retrieval contamination** during Scenario C (30 unrelated questions) and **complete incident loss** in Scenario B (unable to resume `"What should I do about that money?"` after 2 distractor turns).

**Bottom line:** 30+ continuous *unrelated* questions do **not** crash or blow up payload/latency (avg **56.97 ms** guided-local; zero growth beyond 6 messages), **unless sent rapidly (>20/60s → HTTP 429)** — **but** long-range conversational memory, incident recovery beyond 3 turn pairs, topic-isolated retrieval, multi-tab isolation, server-restart persistence, and explicit Clear Chat backend reset are **not supported** today.

---

## B. Actual Architecture Diagram

```mermaid
flowchart TD
    UI["ScamShieldAssistant.jsx\nReact useState(messages) — Unbounded RAM\nNo localStorage / No DB / No session_id"]
    Slice["priorTurns = filter(complete).slice(-6)\nPer-msg slice: user<=2000, assistant<=4000"]
    Fetch["assistantService.streamMessage()\nPOST /api/v1/assistant/chat/stream"]
    RL["Rate Limiter: 20 req / 60s / user_id\n(In-memory; HTTP 429 on burst)"]
    Schema["AssistantChatRequest (schemas/assistant.py)\nmessage<=2000, conversation_history max_length=8\nper-turn content<=4000"]
    Ctx["build_conversation_state()\nScans [-16:] (dead >8)\nRebuilds IncidentState"]
    M5["ConversationMemoryManager (M5)\nSingleton dict[(user_id, 'default')]\nTTL=1800s, max_sessions=256, max_recent=6\nsync_from_history() WIPES summary & turns\nbut RETAINS stale topic & entities!"]
    Follow["resolve_followup_with_memory()\nInjects stale topic into short queries\n(caused T15/T20/T30 misrouting!)"]
    RAG["Hybrid RAG + General KB + Project KB\n(guided_local active; GEMINI_ENABLED=false)"]
    PB["PromptBuilder (when LLM enabled)\nNo token counter — char caps only\nWorst-case measured: 15,450 chars (~3,862 est. tok)"]

    UI --> Slice --> Fetch --> RL --> Schema --> Ctx --> M5 --> Follow --> RAG --> PB
```

---

## C. Verified Findings (Exact File Paths, Functions & Line Numbers)

### 1. Frontend Audit
| Concern | Evidence | Finding |
|---|---|---|
| Storage location | `ScamShieldAssistant.jsx:224` | `useState([WELCOME_MESSAGE])` in React component RAM only. Lost on page reload, unmount, or logout. |
| Complete history retained? | `ScamShieldAssistant.jsx:224, 651` | Yes in UI memory (no frontend cap on `messages` array). |
| Messages sent per request | `ScamShieldAssistant.jsx:637–649` | **Max 6 messages (3 user–assistant pairs)** via `.slice(-6)`. |
| Older message truncation | `ScamShieldAssistant.jsx:645–649` | Older messages are silently dropped from API calls; retained content truncated at `2000` chars (`user`) / `4000` chars (`assistant`). `MAX_MESSAGE_LENGTH = 2000` (`line 107`). |
| Stop / abort behavior | `ScamShieldAssistant.jsx:391–415` | Aborts SSE `AbortController`, marks message `isStreaming: false, stopped: true`. |
| Incomplete / stopped responses in history | `ScamShieldAssistant.jsx:638–644` | Excluded via `!m.isStreaming && !m.stopped && !m.incomplete && m.id !== 'welcome'`. |
| Retry behavior | `ScamShieldAssistant.jsx:659–664` | `handleRetry` reuses exact `retryPayload` (`text`, `priorTurns`, `userMsgId`); never duplicates the user bubble. |
| Clear Chat behavior | `ScamShieldAssistant.jsx:417–436` | Aborts active stream, resets `messages` to `[WELCOME_MESSAGE]`, calls `GET /api/v1/assistant/context`. **Does NOT call any backend memory-reset endpoint.** |
| Session ID consistency | `ScamShieldAssistant.jsx` & `assistantService.js` | **No `session_id` exists anywhere in the frontend.** All browser tabs for the same user collide on backend `session_id="default"`. |

### 2. Backend API & Schema Audit
| Concern | Evidence | Finding |
|---|---|---|
| Exact `conversation_history` limit | `backend/app/schemas/assistant.py:82–85` | `max_length=8` items (4 user–assistant turn pairs); `content` `max_length=4000` (`line 66`); `message` `max_length=2000` (`line 81`). |
| Shared across `/chat` and `/chat/stream`? | `backend/app/api/v1/assistant.py:121–156, 159–290` | Yes — both accept `AssistantChatRequest`. |
| Why 8-message limit? | `schemas/assistant.py:84` + `ScamShieldAssistant.jsx:645` | Hard schema cap to bound stateless request payloads; frontend sends 6 (2-item headroom below backend limit). |
| History reconstruction window | `conversation_context.py:200` | `recent = list(conversation_history)[-16:]` — entries 9–16 are **unreachable via HTTP API** due to Pydantic `max_length=8`. |
| Persistence | `conversation_memory.py:4–5` | **No permanent chat transcript collection in MongoDB** (`users` and `analysis_history` only). |
| Rate limit | `backend/app/core/config.py:61–62` | `ASSISTANT_RATE_LIMIT_REQUESTS = 20` per `60` seconds per `user_id` → bursts of 30/60/100 rapid questions hit `HTTP 429`. |
| Hardcoded session key | `assistant_service.py:2079, 2084, 3206` | Always passes `session_id="default"`. |
| Safe debug logging | `assistant_service.py:3224` | Logs structured metadata only (`intent`, `q_mode`, `urgency`, `region`, `cat`, `conf`, `multi`, `used_ctx`, `redacted`, `inj`, `latency_ms`, `mode`) — zero raw messages, tokens, or emails. |

### 3. M5 Memory Audit
| Concern | Evidence | Finding |
|---|---|---|
| Memory key structure | `conversation_memory.py:173, 193` | `dict[tuple[str, str], SessionMemoryRecord]` keyed by `(user_id, session_id)`. |
| User/session isolation | `conversation_memory.py:193, 355, 366` | Thread-safe (`threading.Lock`), strictly scoped to `(user_id, session_id)`. **However**, `assistant_service.py` hardcodes `session_id="default"`, so **tabs for the same user share and overwrite each other**. |
| TTL & capacity | `conversation_memory.py:31–33` | `DEFAULT_MAX_RECENT_TURNS = 6`, `DEFAULT_MAX_MEMORY_TTL_SECONDS = 1800.0` (30 min), `DEFAULT_MAX_SESSIONS = 256` (oldest-updated evicted first). |
| Summarization strategy | `context_summarizer.py:16, 34–139` | Deterministic extractive summarizer (`DEFAULT_MAX_SUMMARY_CHARS = 900`), deduplicates facts, strips injections/secrets. |
| Why summaries lose older history | `conversation_memory.py:251–287` | On every turn with non-empty history, `sync_from_history()` sets `rec.summary = ""` and replaces `rec.recent_turns` with only the supplied 6 messages — **erasing turns older than 6 messages**. |
| Stale topic/entity leak | `conversation_memory.py:251–252` | `extracted_entities = list(rec.entities)` and `latest_topic = rec.topic` are *seeded from the previous record* instead of reset — **leaking stale topics across unrelated turns**. |
| Multiple unrelated topics / incidents? | `conversation_memory.py:85–92` | No — `SessionMemoryRecord` stores a **single scalar `topic: str | None`** and flat lists (`incident_types`, `confirmed_platforms`, `entities`). |
| Server restart / multi-worker | `conversation_memory.py:445` | Process-local singleton `_DEFAULT_MEMORY_MANAGER`. **Lost on restart**; **not shared across multiple workers**. |
| Clear Chat clears backend? | `assistant.py` + `assistant_service.py:2078–2079` | **No explicit reset endpoint.** Backend resets *lazily* only when the user sends their next message with `conversation_history=[]`. |

### 4. Token & Context Management
- **Token budget:** **None** (no tokenizer or token counter exists).
- **Character limits (`PromptBuilder`, `prompt_builder.py:45–50, 115–226`):** `max_history_turns=6`, `max_turn_chars=1000`, `max_user_chars=2000`, `max_evidence_items=6`, `max_evidence_chars=3500`, `summary<=900`, `memory_metadata<=8 keys × 200 chars`, `system_context_note<=600`.
- **Measured worst-case prompt size (read-only script):** `system_instruction=2,248 chars` + `user_prompt=13,202 chars` = **`15,450 chars` (~`3,862` est. tokens at ~4 chars/token)** with `hist=6` and `ev=2` (`max_evidence_chars=3500` caps 1,200-char items at 2 before reaching `max_evidence_items=6`).
- **Gemini live status:** Confirmed disabled (`GEMINI_ENABLED=false`). Guided-local mode uses `conv_state` + `mem_followup` (from M5). Retrieved KB text does not truncate `conversation_history` in guided-local mode, though stale `mem_topic` actively contaminates retrieval queries.

### 5. Privacy & Security
- **Cross-user isolation:** Enforced structurally by JWT `user_id` + `(user_id, session_id)` dict key + per-user `asyncio.Lock` for streaming (`assistant.py:44–49`).
- **Sanitization:** `sanitize_memory_text()` (`memory_sanitizer.py:59–92`) redacts passwords, OTPs, PINs, CVVs, recovery/backup codes, tokens, emails, and phone numbers, and drops prompt-injection payloads before storage.
- **Residual risk:** Because no `session_id` is sent by the client, **two browser tabs logged into the same account overwrite each other's `(user_id, "default")` state**; and Clear Chat leaves M5 state alive in RAM up to 30 min (or until next empty-history turn).
- **Logging:** Clean — no raw user text, secrets, tokens, or emails logged (`assistant_service.py:3224`).

---

## D. Capacity Assessment (8, 16, 30, 60, and 100 Messages)

| History Length | Direct API Schema (`AssistantChatRequest`) | Frontend UI (`slice(-6)`) | Backend Context Retention | Observed / Verified Behavior |
|---|---|---|---|---|
| **8 messages** (4 pairs) | **ACCEPTED** (`state_turns=8`) | Sends only last 6 | Sees 6 (drops T1 pair) | Works for immediate short follow-ups only. |
| **16 messages** (8 pairs) | **REJECTED** (`too_long`, max 8) | Sends only last 6 | Sees 6 (drops 10 older msgs) | Older incidents **completely lost** unless in last 3 pairs; `conversation_context.py:200` (`[-16:]`) unreachable via HTTP. |
| **30 messages** (15 pairs) | **REJECTED** (`too_long`, max 8) | Sends only last 6 | Sees 6; summary wiped per turn; stale `topic`/`entities` leak | **Measured:** min `40.67 ms`, max `251.81 ms` (cold), avg `56.97 ms`, flat payload. **Defects:** T15 (`password managers`) & T20 (`ScamShield limitations`) → `ransomware`; T30 (`phishing again`) → `qr_code_fraud`. Rate-limited at 20 req/60s. |
| **60 messages** (30 pairs) | **REJECTED** (`too_long`, max 8) | Sends only last 6 | Same 6-msg ceiling | Constant latency/payload; **0% recall** of turns 1–54; hits `HTTP 429` if burst exceeds 20/60s; React DOM grows linearly. |
| **100+ messages** (50+ pairs) | **REJECTED** (`too_long`, max 8) | Sends only last 6 | Same 6-msg ceiling | Constant API payload; growing browser DOM/scroll height (unvirtualized list); **0% recall** of turns 1–94; `HTTP 429` on rapid send. |

---

## E. Read-Only Scenario Verification Outputs

### Scenario A — 5 Sequential Unrelated Questions (Frontend `slice(-6)` Replay)
| Turn | Query | Result | `mem_topic` | Issue |
|---|---|---|---|---|
| T1 | `What is phishing?` | `cat01_email_phishing \| Clone Phishing` | `phishing` | Narrow subtype for broad question. |
| T2 | `Explain AI, ML and DL.` | `general:gen_ai_ml_dl` | `phishing` | Stale `mem_topic` retained. |
| T3 | `How do hackers steal Instagram accounts?` | `cat06_social_media_fraud \| Vote-for-Me Account Phishing` | `instagram` | `"steal"` not in `hacked_account` verbs. |
| T4 | `How can I protect my laptop from malware?` | `general:gen_protect_laptop_malware` | `instagram` | Stale `mem_topic` retained. |
| T5 | `What is Hybrid RAG?` | `project_info` | `instagram` | Stale `mem_topic` retained. |

### Scenario B — Unexpected Bank Credit → Distractors → Resume
| Turn | Query | Result | Sent | Issue |
|---|---|---|---|---|
| T1 | `I received money unexpectedly in my bank account.` | `cat18 \| Unexpected Bank Credit` (`medium`) | 0 | OK |
| T2 | `Someone asks me to return it through a link.` | `cat18 \| Unexpected Bank Credit — Return Link` (`high`) | 2 | OK |
| T3 | `What should I do?` | **`cat29 \| Government ID / Document Misuse`** | 4 | Bare `"What should I do?"` missed `next_steps` matcher. |
| T4 | `Explain cloud computing.` | `general:gen_cloud_computing` | 6 | OK (isolated). |
| T5 | `How do hackers steal Instagram accounts?` | `general_security \| None` (`topic=instagram`) | 6 | Missed `"steal"` verb. |
| T6 | `What should I do about that money?` | **`cat29 \| Cloned Social-Media Profiles`** | 6 | **Turn 1–2 truncated by `.slice(-6)` and wiped by `sync_from_history()` — incident unrecoverable!** |

### Scenario C — 30 Continuous Unrelated Questions
- Latency: **min `40.67 ms`, max `251.81 ms`, avg `56.97 ms`**.
- `none_cat=0` (no welcome fallback triggered).
- **Confirmed cross-turn contamination:** stale `mem_topic` caused T15 (`password managers`) → `cat37_ransomware_extortion_malware`, T20 (`ScamShield limitations`) → `cat37_ransomware_extortion_malware`, T30 (`phishing again`) → `cat12_qr_code_fraud`.

### Confirmed Issues vs. Potential Risks vs. Unverified
- **Confirmed Issues:** (1) `sync_from_history()` wipes `summary` every turn; (2) stale `rec.topic`/`rec.entities` leak across unrelated topics; (3) no client `session_id` (multi-tab collision on `"default"`); (4) no backend Clear Chat endpoint; (5) Scenario B T3/T6 incident loss & Scenario C T15/T20/T30 contamination; (6) no token counter/budget.
- **Potential Risks:** Multi-worker divergence (in-memory singleton); DOM memory growth past 200+ rich Markdown bubbles; `HTTP 429` during rapid testing (>20/60s); losing entire chat history on accidental refresh.
- **Unverified:** Live Gemini token usage & multi-turn behavior (`GEMINI_ENABLED=false`); live browser rendering/scrolling performance at 100+ messages (`DevToolsActivePort` unavailable).

---

## F. Recommended Long-Conversation Architecture

1. **Client-generated per-tab `session_id` (UUID v4)** passed on every request + dedicated **`DELETE /api/v1/assistant/session`** endpoint called by `handleClearChat()`.
2. **Server-side Conversation Session Store (tiered):**
   - Dev/single-worker: in-memory TTL store (keyed by `(user_id, session_id)`).
   - Multi-worker/prod: optional Redis or encrypted/sanitized TTL-indexed MongoDB `assistant_sessions` collection storing **structured state only** (never raw secrets/OTPs/passwords).
3. **Multi-Topic / Multi-Incident Stack (`active_incident_id` + `incidents: dict[id, IncidentState]`):** Keep recent topics/incidents in separate slots instead of one scalar `topic`, allowing clean topic isolation AND reliable resumption of earlier incidents (`"What should I do about that money?"`) even after 10+ distractor turns.
4. **Incremental Append + True Rolling Compaction:** Stop calling destructive `sync_from_history()` with `slice(-6)` on every turn; persist each sanitized turn incrementally and compact evicted turns into a bounded rolling summary only when exceeding the window.
5. **Explicit Topic-Scoped `resolve_followup_with_memory()`:** Only inject `mem_topic` when the new query has anaphora/ellipsis **and** does not name a standalone topic (`is_standalone_question()`).
6. **True Token Budget Manager:** Replace fixed char estimates with a lightweight token estimator/budgeter capping system + summary + recent turns + evidence safely inside the model context limit.

---

## G. Prioritized Improvements (P0 / P1 / P2)

- **P0 (Correctness & Isolation):**
  1. Stop seeding `extracted_entities`/`latest_topic` from stale `rec` in `sync_from_history()` when the current query is standalone (fixes Scenario C T15/T20/T30 immediately).
  2. Add bare `"what should i do?"` to `next_steps` and `"steal"` verb to `hacked_account` (fixes Scenario B T3 and Scenario A T3 / B T5).
  3. Add `session_id` (per browser tab) and `POST/DELETE /api/v1/assistant/session` wired to `handleClearChat()`.
- **P1 (Long-Conversation Recall):**
  4. Persist `IncidentState` + `incidents` stack server-side (keyed by `(user_id, session_id)`) so older incidents survive 30/60/100+ turns even when only the last 6–8 raw messages are sent.
  5. Stop wiping `rec.summary` on every turn; implement true rolling summarization over evicted turns.
  6. Add an explicit token budget allocator in `PromptBuilder`.
- **P2 (Scale & Resilience):**
  7. Support Redis/MongoDB TTL-indexed session storage for multi-worker & server-restart durability.
  8. Add message virtualization/windowing in `ScamShieldAssistant.jsx` for 200+ message threads.
  9. Review rate-limiting strategy for bursty educational chats vs. abuse protection.

---

## H. Automated Testing Strategy (30+, 60+, and 100+ Messages)

1. **Multi-turn replay tests:** Simulate exact frontend `.slice(-6)` behavior for 30, 60, and 100 turns covering unrelated topics, interleaved incidents, and explicit returns (`"What should I do about that money?"`).
2. **Stale-topic contamination matrix:** Verify zero retrieval drift after switching from `ransomware` / `qr code scams` / `unexpected_credit` to standalone educational & project questions.
3. **Multi-tab & multi-user isolation tests:** Concurrent requests with `(userA, tab1)`, `(userA, tab2)`, and `(userB, tab1)` asserting zero state bleed and independent Clear Chat resets.
4. **Compaction & TTL tests:** Verify summary length stays bounded (`<= max_summary_chars`), secrets/OTPs/injections never enter summaries, and sessions expire cleanly after TTL.
5. **Latency & payload ceiling tests:** Measure p50/p95 latency and serialized prompt/token budget at 8, 16, 30, 60, and 100 messages.
6. **Live browser scroll/DOM check** (when Chrome DevTools is available): Verify scrolling, dynamic spacer behavior, and Stop/Retry/Clear at 100+ messages.
