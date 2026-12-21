// Client-side storage observables: cookies, localStorage, sessionStorage, indexedDB, Cache API.
// Each mechanism tracks an independent visit counter.
// Discrepancies between counters indicate selective clearing — itself an opsec signal.

(function () {
  const COOKIE_KEY   = 'wsp_visits';
  const LS_KEY       = 'wsp_visits';
  const SS_KEY       = 'wsp_session_views';
  const IDB_DB       = 'wsp';
  const IDB_STORE    = 'counters';
  const IDB_KEY      = 'visits';
  const CACHE_NAME   = 'wsp_cache';
  const CACHE_URL    = '/__wsp_visit_counter__';

  // ── Cookie ────────────────────────────────────────────────────────────────

  function readCookie() {
    const m = document.cookie.match(/(?:^|;\s*)wsp_visits=(\d+)/);
    return m ? parseInt(m[1], 10) : 0;
  }

  function writeCookie(n) {
    const exp = new Date();
    exp.setFullYear(exp.getFullYear() + 2);
    const secure = window.location.protocol === 'https:' ? '; Secure' : '';
    document.cookie = `${COOKIE_KEY}=${n}; expires=${exp.toUTCString()}; path=/; SameSite=Lax${secure}`;
  }

  let cookieCount = null;
  if (navigator.cookieEnabled) {
    const nextCookieCount = readCookie() + 1;
    writeCookie(nextCookieCount);
    const verified = readCookie();
    cookieCount = verified > 0 ? verified : null;
  }

  // ── localStorage ──────────────────────────────────────────────────────────

  let lsCount = 0;
  let lsFirstSeen = null;

  try {
    const raw  = localStorage.getItem(LS_KEY);
    const data = raw ? JSON.parse(raw) : {};
    lsCount    = (data.count || 0) + 1;
    lsFirstSeen = data.firstSeen || new Date().toISOString();
    localStorage.setItem(LS_KEY, JSON.stringify({ count: lsCount, firstSeen: lsFirstSeen }));
  } catch (_) { lsCount = null; }

  // ── sessionStorage ────────────────────────────────────────────────────────

  let ssCount = 0;

  try {
    ssCount = (parseInt(sessionStorage.getItem(SS_KEY), 10) || 0) + 1;
    sessionStorage.setItem(SS_KEY, ssCount);
  } catch (_) { ssCount = null; }

  // ── Render ────────────────────────────────────────────────────────────────

  function render(idbCount, cacheCount, faviconStatus) {
    const lsDate = lsFirstSeen ? new Date(lsFirstSeen) : null;
    const lsFirstSeenFmt = lsDate && !Number.isNaN(lsDate.getTime())
      ? lsDate.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
      : NA;

    let discrepancy = NA;
    if (lsCount !== null && cookieCount !== null) {
      const diff = lsCount - cookieCount;
      if (diff === 0)       discrepancy = 'None';
      else if (diff > 0)    discrepancy = `LS ahead by ${diff} (cookies cleared ${diff}×?)`;
      else                  discrepancy = `Cookie ahead by ${Math.abs(diff)}`;
    }

    document.getElementById('storage-card').innerHTML = kvRows([
      ['Session visits',        ssCount     ?? NA, 'Page loads in the current browser session stored in sessionStorage. Resets when the tab or window is closed. Counts refreshes and back-navigations within the same tab.'],
      ['Cache visits',          cacheCount  ?? NA, 'Visit count stored via the Cache API (used by Service Workers). Often the most persistent storage mechanism — some browsers require developer tools to clear it manually.'],
      ['Cookie visits',         cookieCount ?? NA, 'Visit count stored in a browser cookie (SameSite=Lax, 2-year expiry). Cleared when the user clears cookies or site data. Reset to 1 in private/incognito mode in most browsers.'],
      ['IndexedDB visits',      idbCount    ?? NA, 'Visit count stored in IndexedDB. A separate storage partition from cookies and localStorage. Browsers clear it differently — some require explicit site data clearing, others bundle it with cookies.'],
      ['LocalStorage visits',   lsCount     ?? NA, 'Visit count stored in localStorage. Persists independently of cookies — a higher count than the cookie counter indicates the user cleared cookies without clearing localStorage, a common but imperfect privacy action.'],
      ['LocalStorage first',    lsFirstSeenFmt,     'Date of first visit recorded in localStorage. Survives cookie clears. If this predates the cookie visit count reaching 1, cookies were cleared after the first visit.'],
      ['Count discrepancy',     discrepancy,         'Difference between the cookie and localStorage visit counters. A non-zero value means different storage mechanisms have been cleared at different times. This mismatch is a meaningful opsec signal.'],
      ['ETag Cache',            faviconStatus ?? NA, 'Detects returning visitors via a dedicated /api/probe/etag resource. On first visit the server returns HTTP 200 with an ETag. On return visits the browser revalidates that ETag and the server responds 304 — no cookie or localStorage needed.'],
    ]);
  }

  // ── indexedDB ─────────────────────────────────────────────────────────────

  function idbIncrement() {
    return new Promise((resolve) => {
      if (!window.indexedDB) return resolve(null);
      const req = indexedDB.open(IDB_DB, 1);
      req.onupgradeneeded = (e) => {
        e.target.result.createObjectStore(IDB_STORE);
      };
      req.onsuccess = (e) => {
        const db  = e.target.result;
        const tx  = db.transaction(IDB_STORE, 'readwrite');
        const st  = tx.objectStore(IDB_STORE);
        const get = st.get(IDB_KEY);
        get.onsuccess = () => {
          const next = (get.result || 0) + 1;
          st.put(next, IDB_KEY);
          tx.oncomplete = () => resolve(next);
          tx.onerror    = () => resolve(null);
        };
        get.onerror = () => resolve(null);
      };
      req.onerror = () => resolve(null);
    });
  }

  // ── Cache API ─────────────────────────────────────────────────────────────

  function cacheIncrement() {
    if (!window.caches) return Promise.resolve(null);
    return caches.open(CACHE_NAME).then((cache) => {
      return cache.match(CACHE_URL).then((existing) => {
        const prev = existing ? parseInt(existing.headers.get('X-Visit-Count') || '0', 10) : 0;
        const next = prev + 1;
        const resp = new Response('', {
          headers: { 'X-Visit-Count': next, 'Content-Type': 'text/plain' },
        });
        return cache.put(CACHE_URL, resp).then(() => next);
      });
    }).catch(() => null);
  }

  // ── Dedicated ETag cache-revalidation probe ─────────────────────────────

  function detectEtagCache() {
    // The Fetch API transparently converts HTTP 304 Not Modified into status 200.
    // Detect revalidated/cached responses via the server's X-Cache-Probe-Revalidated
    // header or PerformanceResourceTiming (responseStatus === 304 / transferSize === 0).
    const probePath = '/api/probe/etag';
    const prevCount = (typeof performance !== 'undefined' && performance.getEntriesByType)
      ? performance.getEntriesByType('resource').filter(e => e.name.endsWith(probePath)).length
      : 0;

    return fetch(probePath, { cache: 'no-cache' })
      .then((r) => {
        if (r.status === 304 || r.headers.get('X-Cache-Probe-Revalidated') === 'true') {
          return 'Returning';
        }
        if (typeof performance !== 'undefined' && performance.getEntriesByType) {
          const entries = performance.getEntriesByType('resource')
            .filter(e => e.name.endsWith(probePath));
          const entry = entries.length > prevCount ? entries[entries.length - 1] : null;
          if (entry && (entry.responseStatus === 304 || entry.transferSize === 0)) {
            return 'Returning';
          }
        }
        return 'New';
      })
      .catch(() => NA);
  }

  // ── Collect async results then render ─────────────────────────────────────

  // Render synchronous counters immediately, update when async results arrive
  render(null, null, NA);

  Promise.all([idbIncrement(), cacheIncrement(), detectEtagCache()]).then(([idbCount, cacheCount, etagStatus]) => {
    render(idbCount, cacheCount, etagStatus);
    if (window.WSP) {
      window.WSP.publish('storage_counters', {
        cookieCount,
        lsCount,
        lsFirstSeen,
        ssCount,
        idbCount,
        cacheCount,
        etagStatus,
      });
    }
  });
})();
