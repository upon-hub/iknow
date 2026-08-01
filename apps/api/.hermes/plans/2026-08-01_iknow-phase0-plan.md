# Phase 0 Implementation Plan — iKnow Reliability & Error Handling

Goal: stop raw backend errors and silent failures from reaching the student; add one automatic retry and course-readiness preflight.

## Files to touch
- `apps/api/src/edututor_api/main.py` — backend: error log helper, `_is_placeholder_pack` used in `/api/packs/{id}`, `/api/packs/{id}/concepts`, chat exception wrapping.
- `apps/api/src/edututor_api/static/index.html` — frontend: rewrite `api()`, add `safeFetch()`, fallback bubble, retry button, course preflight.
- `apps/api/tests/test_api_integration.py` — tests for fallback, retry, placeholder course, session expiry recovery.

## Backend changes

### 1. Add structured error logging helper
At module level in `main.py`:

```python
import logging

_logger = logging.getLogger("iknow.api")

def _log_error(
    error_type: str,
    detail: str,
    *,
    pack_id: str | None = None,
    concept_id: str | None = None,
    student_id: str | None = None,
    status_code: int | None = None,
) -> None:
    _logger.error(
        "iknow.error",
        extra={
            "error_type": error_type,
            "detail": detail,
            "pack_id": pack_id,
            "concept_id": concept_id,
            "student_id": student_id or "anonymous",
            "status_code": status_code,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
```
Wire `uvicorn` access to stderr; add a simple Slack/Sentry hook using `settings.slack_webhook_url` if present (free-tier only).

### 2. Course-readiness preflight
Add `/api/packs/{pack_id}/ready` (or reuse `/api/packs/{pack_id}` and have the frontend call it first). Return:

```json
{ "pack_id": "...", "ready": true, "reason": null }
```

For placeholder packs return 200 with `ready: false` and a non-technical `reason`, plus log `content_gap`.

### 3. Chat exception handling
In `/api/chat/{session_id}` never return raw exception text. Wrap `reply_text` to a fixed fallback and log `llm_error`.

### 4. Session expiry recovery
Change "unknown session" 404 to include `session_expired: true` flag. Frontend will detect it and transparently re-call `/api/chat/start` with the same pack/concept, then replay the last user message.

## Frontend changes

### 1. Replace `api()` with `safeFetch()`

```js
async function safeFetch(path, options = {}, { retryOnce = true, timeoutMs = 30000 } = {}) {
  const doFetch = async () => {
    const controller = new AbortController();
    const t = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(path, { credentials:'same-origin', signal: controller.signal, ...options });
      const text = await res.text();
      const body = text ? (text.startsWith('{') || text.startsWith('[') ? JSON.parse(text) : text) : null;
      if (!res.ok) {
        const isAuth = res.status === 401 && path !== '/auth/me';
        if (isAuth) { showAuth(); }
        const detail = extractErrorMessage(body) || res.statusText || `Request failed (HTTP ${res.status})`;
        const err = new Error(detail);
        err.status = res.status;
        err.body = body;
        err.isHtml = typeof body === 'string' && body.trim().toLowerCase().startsWith('<!doctype');
        throw err;
      }
      return body;
    } finally { clearTimeout(t); }
  };
  try {
    return await doFetch();
  } catch (e) {
    if (retryOnce && (e.status >= 502 && e.status <= 504 || e.name === 'AbortError' || e.isHtml)) {
      await new Promise(r => setTimeout(r, 800));
      return await doFetch();
    }
    throw e;
  }
}
```

### 2. Fallback bubble with Retry
Add a helper that renders a tutor bubble:

```js
function fallbackBubble(message, retryHandler) {
  return {
    role: 'assistant',
    content: '',
    fallbackHtml: `
      <p>I'm having trouble reaching the tutor right now.</p>
      <button class="btn secondary small" onclick="${retryHandler}">Retry</button>
    `,
    retryHandler,
  };
}
```

Update `renderMessage` to use `message.fallbackHtml` when present. Update `sendChat()`:

```js
async function sendChat() {
  const input = $('chatInput');
  if (!input || !chatSessionId) return;
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  autoGrow(input);
  chatMessages.push({ role:'user', content:text });
  chatMessages.push({ role:'assistant', content:'Thinking…' });
  renderChat();
  const turnIndex = chatMessages.length - 1;
  const doSend = async () => safeFetch(`/api/chat/${chatSessionId}`, {
    method:'POST',
    body:JSON.stringify({ message:text, concept_id: activeConcept })
  });
  try {
    const res = await doSend();
    chatMessages[turnIndex] = { role:'assistant', content: res.content || 'I’m here — try asking that another way.' };
  } catch (e) {
    if (e.body && e.body.session_expired) {
      try {
        const start = await safeFetch('/api/chat/start', { method:'POST', body:JSON.stringify({ pack_id: activeCourse.pack_id, concept_id: activeConcept }) });
        chatSessionId = start.session_id;
        const res = await doSend();
        chatMessages[turnIndex] = { role:'assistant', content: res.content || 'I’m here — try asking that another way.' };
      } catch (e2) {
        chatMessages[turnIndex] = fallbackBubble(text, `retryLastChat('${escapeHtml(text.replace(/'/g, "\\'"))}')`);
      }
    } else {
      chatMessages[turnIndex] = fallbackBubble(text, `retryLastChat('${escapeHtml(text.replace(/'/g, "\\'"))}')`);
    }
  }
  saveStudentState();
  renderChat();
}

function retryLastChat(text) {
  const input = $('chatInput');
  if (input) { input.value = text; autoGrow(input); }
  sendChat();
}
```

### 3. Course preflight in `startChat()`
Before rendering the chat, call `/api/packs/{pack_id}/ready`. If not ready, show the reason and log to console; do not call `/api/chat/start`.

### 4. Stop treating `localStorage` chat messages as source of truth
Keep `saveStudentState` for UI chrome only (active course id, session id, concept id) — not the full `chatMessages` array. History still resets to the opening line on navigation because there is no persistent message store yet; Phase 1 fixes that. For Phase 0, at minimum make the resume path re-fetch the current session if the server still has it. Document that chat history resumption is limited to the current browser session until Phase 1.

## Tests to add
1. `test_chat_error_returns_friendly_fallback` — mock LLM failure, assert response JSON has `content` containing "having trouble" and no raw exception text.
2. `test_unknown_session_returns_session_expired_flag` — call `/api/chat/{fake_id}` and assert `session_expired: true`.
3. `test_placeholder_pack_ready_endpoint` — `/api/packs/{id}/ready` returns `ready: false` with non-technical reason.
4. `test_5xx_simulated_is_logged` — monkeypatch route to raise, assert error log record contains `error_type`.

## Stop conditions
- `uv run pytest -q` passes
- `uv run ruff check .` clean
- `uv run mypy .` no new errors
- `node --check` on extracted inline JS
- Browser smoke: login → course → chat → block `/api/chat/{id}` → see fallback → Retry succeeds
