// Modern Leak & Opsec Checks: offline-deterministic checks for WebRTC local IPs,
// WebGL renderer exposure, Canvas/Audio/Font surfaces, Storage Quota, UA consistency,
// and Timezone vs. IP GeoIP longitude consistency.

(function () {
  const card = document.getElementById('leaks-card');
  if (!card) return;

  function badge(label, tone) {
    return `<span class="badge badge-${tone}">${escHtml(label)}</span>`;
  }

  function truncate(str, max) {
    if (!str) return NA;
    return str.length > max ? `${str.slice(0, max - 1)}…` : str;
  }

  function formatBytes(bytes) {
    if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes < 0) return NA;
    const gb = bytes / (1024 ** 3);
    if (gb >= 1) return `${gb.toFixed(1)} GB`;
    const mb = bytes / (1024 ** 2);
    return `${mb.toFixed(0)} MB`;
  }

  function detectWebRTC() {
    return new Promise((resolve) => {
      if (typeof RTCPeerConnection === 'undefined') {
        resolve({ label: 'Disabled', tone: 'ok', leaked: false, ips: [], mdns: false });
        return;
      }

      let done = false;
      let pc = null;
      const ips = new Set();
      let mdns = false;

      const finish = () => {
        if (done) return;
        done = true;
        if (pc) {
          try { pc.onicecandidate = null; pc.close(); } catch (_) {}
          pc = null;
        }
        const ipList = Array.from(ips);
        if (ipList.length > 0) {
          resolve({ label: `LAN IP (${ipList[0]})`, tone: 'danger', leaked: true, ips: ipList, mdns });
        } else if (mdns) {
          resolve({ label: 'Protected (mDNS)', tone: 'ok', leaked: false, ips: [], mdns: true });
        } else {
          resolve({ label: 'No Candidates', tone: 'ok', leaked: false, ips: [], mdns: false });
        }
      };

      const ipRegex = /candidate:\S+\s+\d+\s+\S+\s+\d+\s+(\S+)\s+\d+\s+typ\s+host/i;
      const timer = setTimeout(finish, 1200);

      try {
        pc = new RTCPeerConnection({ iceServers: [] });
        pc.createDataChannel('wsp-probe');
        pc.onicecandidate = (e) => {
          if (!e.candidate) {
            clearTimeout(timer);
            finish();
            return;
          }
          const m = e.candidate.candidate && e.candidate.candidate.match(ipRegex);
          if (m && m[1]) {
            const addr = m[1];
            if (addr.endsWith('.local')) {
              mdns = true;
            } else if (addr !== '0.0.0.0' && addr !== '::') {
              ips.add(addr);
            }
          }
        };
        pc.createOffer()
          .then((offer) => pc && pc.setLocalDescription(offer))
          .catch(() => { clearTimeout(timer); finish(); });
      } catch (_) {
        clearTimeout(timer);
        finish();
      }
    });
  }

  function detectWebGL() {
    try {
      const canvas = document.createElement('canvas');
      const gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
      if (!gl) return { renderer: null, virtualized: false };
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      const renderer = ext
        ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)
        : gl.getParameter(gl.RENDERER);
      const text = renderer ? String(renderer) : null;
      const virtualized = Boolean(text && /swiftshader|llvmpipe|mesa offscreen|software/i.test(text));
      const loseCtx = gl.getExtension('WEBGL_lose_context');
      if (loseCtx) loseCtx.loseContext();
      return { renderer: text, virtualized };
    } catch (_) {
      return { renderer: null, virtualized: false };
    }
  }

  function detectStorageQuota() {
    if (!navigator.storage || typeof navigator.storage.estimate !== 'function') {
      return Promise.resolve({ quota: null, restricted: false });
    }
    return navigator.storage.estimate()
      .then((est) => {
        const quota = typeof est.quota === 'number' ? est.quota : null;
        const restricted = quota !== null && quota < 500 * 1024 * 1024;
        return { quota, restricted };
      })
      .catch(() => ({ quota: null, restricted: false }));
  }

  function normalizeOs(raw) {
    if (!raw) return null;
    const s = String(raw).toLowerCase();
    if (s.includes('win')) return 'windows';
    if (s.includes('mac') || s.includes('darwin') || s.includes('os x')) return 'macos';
    if (s.includes('android')) return 'android';
    if (s.includes('ios') || s.includes('iphone') || s.includes('ipad')) return 'ios';
    if (s.includes('cros') || s.includes('chrome os')) return 'chromeos';
    if (s.includes('linux') || s.includes('x11')) return 'linux';
    return null;
  }

  function normalizeBrowser(raw) {
    if (!raw) return null;
    const s = String(raw).toLowerCase();
    if (s.includes('edg')) return 'edge';
    if (s.includes('opr') || s.includes('opera')) return 'opera';
    if (s.includes('firefox') || s.includes('fxios')) return 'firefox';
    if (s.includes('chrome') || s.includes('chromium') || s.includes('crios')) return 'chrome';
    if (s.includes('safari')) return 'safari';
    return null;
  }

  function evaluateUaConsistency(phase1, thumbmark) {
    const ua = phase1?.user_agent || navigator.userAgent || '';
    const uad = navigator.userAgentData || null;
    const sys = thumbmark?.components?.system || {};

    const osSignals = [normalizeOs(ua), normalizeOs(uad?.platform), normalizeOs(sys.os || sys.platform)].filter(Boolean);
    const uniqueOs = new Set(osSignals);

    const browserSignals = [normalizeBrowser(ua), normalizeBrowser(sys.browser?.name)].filter(Boolean);
    const uniqueBrowser = new Set(browserSignals);

    if (uniqueOs.size > 1 || uniqueBrowser.size > 1) {
      return { label: 'Mismatch', tone: 'warn', mismatch: true };
    }
    if (osSignals.length >= 2 || browserSignals.length >= 2) {
      return { label: 'Consistent', tone: 'ok', mismatch: false };
    }
    return { label: 'Single source', tone: 'neutral', mismatch: false };
  }

  function evaluateTzGeo(phase1) {
    const lon = phase1?.geoip?.longitude;
    if (typeof lon !== 'number' || !Number.isFinite(lon)) {
      return { label: 'No GeoIP', tone: 'unknown', mismatch: false, deltaHours: null };
    }
    const browserOffset = -new Date().getTimezoneOffset() / 60;
    const expectedOffset = lon / 15;
    let delta = Math.abs(browserOffset - expectedOffset) % 24;
    if (delta > 12) delta = 24 - delta;
    const rounded = Number(delta.toFixed(1));
    if (delta > 3.5) {
      return { label: `Mismatch (${rounded}h)`, tone: 'warn', mismatch: true, deltaHours: rounded };
    }
    return { label: `Consistent (${rounded}h)`, tone: 'ok', mismatch: false, deltaHours: rounded };
  }

  const webgl = detectWebGL();
  let webrtcResult = null;
  let quotaResult = null;
  let publishedOnce = false;

  function buildAndRender(state) {
    const tm = state?.thumbmark || null;
    const canvasHash = tm?.components?.canvas?.commonPixelsHash || null;
    const audioHash = tm?.components?.audio?.sampleHash;
    const fontsObj = tm?.components?.fonts || null;
    const fontCount = fontsObj && typeof fontsObj === 'object' ? Object.keys(fontsObj).length : null;

    const uaCheck = evaluateUaConsistency(state?.phase1, tm);
    const tzCheck = evaluateTzGeo(state?.phase1);

    const canvasBadge = !tm
      ? badge('Pending', 'unknown')
      : canvasHash
        ? badge(`Exposed (${String(canvasHash).slice(0, 8)}…)`, 'warn')
        : badge('Blocked', 'ok');

    const audioBadge = !tm
      ? badge('Pending', 'unknown')
      : audioHash !== undefined && audioHash !== null
        ? badge('Exposed', 'warn')
        : badge('Blocked', 'ok');

    const fontsBadge = fontCount === null
      ? badge('Pending', 'unknown')
      : badge(`${fontCount} detected`, fontCount > 10 ? 'warn' : 'ok');

    const webglText = webgl.renderer
      ? truncate(webgl.renderer, 36)
      : 'Unavailable';
    const webglBadge = webgl.renderer
      ? badge(webglText, webgl.virtualized ? 'warn' : 'neutral')
      : badge('Blocked', 'ok');

    const quotaLabel = !quotaResult
      ? badge('Pending', 'unknown')
      : quotaResult.quota === null
        ? badge(NA, 'unknown')
        : quotaResult.restricted
          ? badge(`${formatBytes(quotaResult.quota)} (Low)`, 'neutral')
          : badge(formatBytes(quotaResult.quota), 'ok');

    const webrtcBadge = webrtcResult
      ? badge(webrtcResult.label, webrtcResult.tone)
      : badge('Pending', 'unknown');

    card.innerHTML = kvRows([
      ['WebRTC',         webrtcBadge,                     'Checks local ICE host candidates (no external STUN). Raw LAN IPs indicate WebRTC exposes local addresses; .local mDNS indicates browser protection.'],
      ['WebGL',          webglBadge,                      'Unmasked GPU/renderer string exposed via WEBGL_debug_renderer_info. Virtualized/software renderers (SwiftShader/llvmpipe) often indicate headless or VM environments.'],
      ['Canvas',         canvasBadge,                     'Indicates whether Canvas readback returns a deterministic pixel hash (high-entropy fingerprint surface) via ThumbmarkJS.'],
      ['Audio',          audioBadge,                      'Indicates whether Web Audio API processing returns a deterministic sample hash (fingerprint surface) via ThumbmarkJS.'],
      ['Fonts',          fontsBadge,                      'Count of distinct system fonts detected via canvas width probing in ThumbmarkJS. More unique fonts increase fingerprint entropy.'],
      ['Storage Quota',  quotaLabel,                      'Estimated origin storage quota from navigator.storage.estimate(). Unusually small quotas can indicate private/incognito browsing mode.'],
      ['UA Consistency', badge(uaCheck.label, uaCheck.tone), 'Cross-checks HTTP User-Agent against Client Hints and ThumbmarkJS detected OS/browser. Mismatches reveal header spoofing.'],
      ['TZ vs GeoIP',    badge(tzCheck.label, tzCheck.tone), 'Compares browser UTC offset against expected solar offset from IP GeoIP longitude. Differences >3.5h strongly suggest VPN/proxy use.'],
    ], true);

    const summary = {
      webrtc: webrtcResult ? { leaked: webrtcResult.leaked, mdns: webrtcResult.mdns, label: webrtcResult.label } : null,
      webgl: { renderer: webgl.renderer, virtualized: webgl.virtualized },
      canvasExposed: tm ? Boolean(canvasHash) : null,
      audioExposed: tm ? (audioHash !== undefined && audioHash !== null) : null,
      fontCount,
      storageQuotaBytes: quotaResult ? quotaResult.quota : null,
      storageRestricted: quotaResult ? quotaResult.restricted : null,
      uaMismatch: uaCheck.mismatch,
      tzGeoMismatch: tzCheck.mismatch,
      tzGeoDeltaHours: tzCheck.deltaHours,
    };

    if (window.WSP && webrtcResult && quotaResult) {
      if (!publishedOnce) {
        publishedOnce = true;
        window.WSP.publish('leak_checks', summary);
      } else {
        window.WSP.updateState('leak_checks', summary);
      }
    }
  }

  let latestState = {};
  if (window.WSP) {
    window.WSP.subscribe((state) => {
      latestState = state;
      if (webrtcResult && quotaResult) {
        buildAndRender(latestState);
      }
    });
  }

  Promise.all([detectWebRTC(), detectStorageQuota()]).then(([wrtc, quota]) => {
    webrtcResult = wrtc;
    quotaResult = quota;
    buildAndRender(latestState);
  });
})();
