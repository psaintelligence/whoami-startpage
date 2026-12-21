// Shared DOM helpers and lightweight session state bus + Phase 2 telemetry batcher.

var NA = '—'; // global placeholder for missing/null/unknown values

// pairs: array of [key, value] or [key, value, description]
// raw:   if true, value is inserted as raw HTML (e.g. badge markup)
function kvRows(pairs, raw = false) {
  return pairs.map(([k, v, tip]) => {
    const tipAttr = tip ? ` data-tip="${escHtml(tip)}" tabindex="0"` : '';
    return `<div class="kv-row">
       <span class="kv-key"${tipAttr}>${escHtml(k)}</span>
       <span class="kv-val">${raw ? v : escHtml(String(v ?? NA))}</span>
     </div>`;
  }).join('');
}

function escHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function boolBadge(val) {
  if (val === true)  return '<span class="badge badge-danger">Yes</span>';
  if (val === false) return '<span class="badge badge-ok">No</span>';
  return `<span class="badge badge-unknown">${NA}</span>`;
}

// ── Shared state bus & Phase 2 telemetry batcher ──────────────────────────

(function () {
  const BATCH_KEYS = ['browser_observables', 'privacy_signals', 'storage_counters', 'thumbmark', 'leak_checks'];
  const BATCH_TIMEOUT_MS = 3500;

  const state = {
    phase1: null,
    browser_observables: null,
    privacy_signals: null,
    storage_counters: null,
    thumbmark: null,
    leak_checks: null,
    ip_intel: null,
    xsleak_exposures: null,
  };

  const listeners = new Set();
  const buffered = {};
  const sentKeys = new Set();
  let flushTimer = null;

  function notify() {
    listeners.forEach((fn) => {
      try { fn(state); } catch (_) {}
    });
  }

  function flushBatch() {
    if (flushTimer !== null) {
      clearTimeout(flushTimer);
      flushTimer = null;
    }
    const keys = Object.keys(buffered);
    if (keys.length === 0) return;

    const payloadData = {};
    keys.forEach((k) => {
      payloadData[k] = buffered[k];
      sentKeys.add(k);
      delete buffered[k];
    });

    fetch('/api/receive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'batch', data: payloadData }),
      keepalive: true,
    }).catch(() => {});
  }

  function scheduleFlush() {
    const allBufferedOrSent = BATCH_KEYS.every((k) => Object.prototype.hasOwnProperty.call(buffered, k) || sentKeys.has(k));
    if (allBufferedOrSent) {
      flushBatch();
      return;
    }
    if (flushTimer === null) {
      flushTimer = setTimeout(flushBatch, BATCH_TIMEOUT_MS);
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushBatch();
    }
  });

  window.WSP = {
    initPhase1(data) {
      state.phase1 = data;
      notify();
    },
    publish(key, data) {
      state[key] = data;
      if (BATCH_KEYS.includes(key)) {
        buffered[key] = data;
        scheduleFlush();
      }
      notify();
    },
    updateState(key, data) {
      state[key] = data;
      notify();
    },
    subscribe(fn) {
      listeners.add(fn);
      try { fn(state); } catch (_) {}
      return () => listeners.delete(fn);
    },
    getReport() {
      return {
        generated_at: new Date().toISOString(),
        ...state,
      };
    },
    flushBatch,
  };
})();
