// Phase 3b: XS-Leak cross-site exposure probes.
// Targets are single-sourced from app/lib/xsleak_targets.py via #xsleak-grid[data-targets].
// Protected or logged-out sessions trigger onerror -> "No Leak".
// Active cross-site session redirects trigger onload -> "Leaked".

(function () {
  const PROBE_TIMEOUT_MS = 6000;
  const grid = document.getElementById('xsleak-grid');
  if (!grid) return;

  let targets = [];
  try {
    targets = JSON.parse(grid.dataset.targets || '[]');
  } catch (_) {
    return;
  }

  const states = {};
  let resolvedCount = 0;
  let leakedCount = 0;

  function publishProgress() {
    if (!window.WSP) return;
    window.WSP.publish('xsleak_exposures', {
      targets: { ...states },
      leakedCount,
      total: targets.length,
      complete: resolvedCount >= targets.length,
    });
  }

  if (targets.length === 0) {
    publishProgress();
    return;
  }

  targets.forEach((target, i) => {
    const skeleton = document.getElementById(`xs-${i}`);
    if (!skeleton) return;

    const resolve = (state) => {
      if (!skeleton || !document.body.contains(skeleton)) return;
      if (state === null) {
        states[target.key] = 'timeout';
        skeleton.outerHTML = '<span class="badge badge-unknown">Timeout</span>';
      } else if (state) {
        states[target.key] = 'leaked';
        leakedCount += 1;
        skeleton.outerHTML = '<span class="badge badge-warn">Leaked</span>';
      } else {
        states[target.key] = 'no_leak';
        skeleton.outerHTML = '<span class="badge badge-ok">No Leak</span>';
      }
      resolvedCount += 1;
      publishProgress();
    };

    let settled = false;
    let timeoutId = null;

    const probe = document.createElement('img');
    probe.referrerPolicy = 'no-referrer';
    probe.className = 'probe-hidden';

    const settle = (state) => {
      if (settled) return;
      settled = true;
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
        timeoutId = null;
      }
      probe.onload = null;
      probe.onerror = null;
      probe.remove();
      resolve(state);
    };

    probe.onload  = () => settle(true);
    probe.onerror = () => settle(false);

    setTimeout(() => {
      probe.src = target.url;
      document.body.appendChild(probe);
      timeoutId = setTimeout(() => settle(null), PROBE_TIMEOUT_MS);
    }, Math.random() * 100);
  });
})();
