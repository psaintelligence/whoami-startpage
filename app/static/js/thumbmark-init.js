// ThumbmarkJS fingerprint — loaded after thumbmark.umd.js defines ThumbmarkJS global.

(function () {
  const card = document.getElementById('thumbmark-card');

  const timeout = setTimeout(() => {
    card.innerHTML = '<div class="kv-row"><span class="kv-key">Status</span><span class="kv-val muted">Timed out</span></div>';
  }, 15000);

  if (typeof ThumbmarkJS === 'undefined') {
    clearTimeout(timeout);
    card.innerHTML = '<div class="kv-row"><span class="kv-key">Status</span><span class="kv-val muted">Failed to load</span></div>';
    return;
  }

  const tm = new ThumbmarkJS.Thumbmark();

  tm.get().then((result) => {
    clearTimeout(timeout);

    const sys     = result.components?.system || {};
    const browser = sys.browser || {};

    card.innerHTML = kvRows([
      ['Thumbmark',             result.thumbmark  || NA, 'A hash computed from dozens of browser attributes by ThumbmarkJS — canvas, WebGL, audio, fonts, screen, and more. Approximately 90% unique per browser instance without any server-side component.'],
      ['OS',                    sys.os || sys.platform || NA, 'Operating system detected by ThumbmarkJS. Cross-reference with UA Platform — discrepancies suggest spoofing of one or both signals.'],
      ['Browser',               browser.name      || NA, 'Browser name as detected by ThumbmarkJS component analysis, independent of the User-Agent string. Useful for cross-referencing against the UA Brands and Platform fields above.'],
      ['ThumbmarkJS Version',   result.version    || NA, 'Version of the ThumbmarkJS library used to generate this fingerprint. Different versions may produce different hashes for the same browser — version pinning matters for consistency.'],
    ]);

    fetch('/api/receive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'thumbmark', data: result }),
    }).catch(() => {});

  }).catch((err) => {
    clearTimeout(timeout);
    card.innerHTML = `<div class="kv-row"><span class="kv-key">Status</span><span class="kv-val muted">Error: ${escHtml(String(err))}</span></div>`;
  });
})();
