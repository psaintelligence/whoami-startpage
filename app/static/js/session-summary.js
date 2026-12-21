// Session Summary card: aggregates cross-card signals and powers JSON copy/export.

(function () {
  const card = document.getElementById('summary-card');
  const copyBtn = document.getElementById('btn-copy-json');
  if (!card || !window.WSP) return;

  function badge(label, tone) {
    return `<span class="badge badge-${tone}">${escHtml(label)}</span>`;
  }

  function render(state) {
    const p1 = state.phase1 || {};
    const geo = p1.geoip || {};
    const cfCountry = p1.cf_ipcountry ? String(p1.cf_ipcountry).toUpperCase() : null;
    const geoCountry = geo.country_iso ? String(geo.country_iso).toUpperCase() : null;

    let issues = 0;

    // 1. Location consistency (CF edge vs local GeoIP)
    let locationBadge;
    if (cfCountry && geoCountry) {
      if (cfCountry === geoCountry) {
        locationBadge = badge(`Match (${cfCountry})`, 'ok');
      } else {
        locationBadge = badge(`Mismatch (${cfCountry} ≠ ${geoCountry})`, 'warn');
        issues += 1;
      }
    } else if (cfCountry || geoCountry) {
      locationBadge = badge(`Single source (${cfCountry || geoCountry})`, 'neutral');
    } else {
      locationBadge = badge(NA, 'unknown');
    }

    // 2. IP Intel summary
    let intelBadge;
    const intel = state.ip_intel;
    if (!intel) {
      intelBadge = badge('Pending', 'unknown');
    } else if (intel.error) {
      intelBadge = badge('Unavailable', 'neutral');
    } else {
      const privacy = intel.data?.privacy || {};
      const flags = [];
      if (privacy.tor) flags.push('Tor');
      if (privacy.vpn) flags.push('VPN');
      if (privacy.proxy) flags.push('Proxy');
      if (privacy.hosting) flags.push('Hosting');
      if (flags.length > 0) {
        intelBadge = badge(flags.join(', '), privacy.tor ? 'danger' : 'warn');
        issues += 1;
      } else {
        intelBadge = badge('Residential', 'ok');
      }
    }

    // 3. Automation signal
    let automationBadge;
    const priv = state.privacy_signals;
    if (!priv) {
      automationBadge = badge('Pending', 'unknown');
    } else if (priv.webdriver === 'Detected') {
      automationBadge = badge('WebDriver', 'danger');
      issues += 1;
    } else {
      automationBadge = badge('Not detected', 'ok');
    }

    // 4. Storage consistency
    let storageBadge;
    const stor = state.storage_counters;
    if (!stor) {
      storageBadge = badge('Pending', 'unknown');
    } else if (stor.lsCount !== null && stor.cookieCount !== null && stor.lsCount !== stor.cookieCount) {
      storageBadge = badge('Discrepancy', 'warn');
      issues += 1;
    } else {
      storageBadge = badge('Consistent', 'ok');
    }

    // 5. Opsec / leak checks
    let opsecBadge;
    const leaks = state.leak_checks;
    if (!leaks) {
      opsecBadge = badge('Pending', 'unknown');
    } else {
      const leakFlags = [];
      if (leaks.webrtc?.leaked) leakFlags.push('WebRTC LAN');
      if (leaks.tzGeoMismatch) leakFlags.push('TZ Mismatch');
      if (leaks.uaMismatch) leakFlags.push('UA Mismatch');
      if (leakFlags.length > 0) {
        opsecBadge = badge(leakFlags.join(', '), leaks.webrtc?.leaked ? 'danger' : 'warn');
        issues += 1;
      } else {
        opsecBadge = badge('None', 'ok');
      }
    }

    // 6. XS-Leak exposures
    let xsleakBadge;
    const xsleaks = state.xsleak_exposures;
    if (!xsleaks) {
      xsleakBadge = badge('Pending', 'unknown');
    } else {
      const count = xsleaks.leakedCount || 0;
      const total = xsleaks.total || 0;
      const suffix = xsleaks.complete ? '' : '…';
      if (count > 0) {
        xsleakBadge = badge(`${count} / ${total} Leaked${suffix}`, 'warn');
        if (xsleaks.complete) issues += 1;
      } else {
        xsleakBadge = badge(`${count} / ${total}${xsleaks.complete ? ' No Leak' : suffix}`, xsleaks.complete ? 'ok' : 'unknown');
      }
    }

    // 7. Overall footprint rating
    let footprintBadge;
    if (issues === 0) {
      footprintBadge = badge('Clean', 'ok');
    } else if (issues <= 2) {
      footprintBadge = badge(`Attention (${issues})`, 'warn');
    } else {
      footprintBadge = badge(`Exposed (${issues})`, 'danger');
    }

    card.innerHTML = kvRows([
      ['Footprint',   footprintBadge, 'Overall summary count of notable discrepancies or exposed signals observed across cards.'],
      ['Location',    locationBadge,  'Compares Cloudflare edge country against the local MaxMind GeoLite2 database. Mismatches often indicate VPN/proxy routing or stale GeoIP data.'],
      ['IP Intel',    intelBadge,     'Summary of VPN, proxy, Tor, and hosting flags returned by IPinfo.io.'],
      ['Automation',  automationBadge,'Indicates whether navigator.webdriver reports a browser automation framework.'],
      ['Storage',     storageBadge,   'Checks whether cookie and localStorage visit counters agree. Divergent counts suggest selective clearing.'],
      ['Opsec Leaks', opsecBadge,     'Highlights WebRTC LAN IP exposure, timezone vs. GeoIP mismatches, and UA/Client Hints inconsistencies.'],
      ['XS-Leaks',    xsleakBadge,    'Number of live cross-site image redirect probes that leaked an active session.'],
    ], true);
  }

  window.WSP.subscribe(render);

  try {
    const initialPhase1 = JSON.parse(card.dataset.phase1 || '{}');
    window.WSP.initPhase1(initialPhase1);
  } catch (_) {
    window.WSP.initPhase1({});
  }

  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      const text = JSON.stringify(window.WSP.getReport(), null, 2);
      try {
        await navigator.clipboard.writeText(text);
        const orig = copyBtn.textContent;
        copyBtn.textContent = 'Copied';
        setTimeout(() => { copyBtn.textContent = orig; }, 1500);
      } catch (_) {
        copyBtn.textContent = 'Failed';
        setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1500);
      }
    });
  }
})();
