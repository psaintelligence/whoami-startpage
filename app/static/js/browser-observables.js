// Phase 2: collect browser/navigator observables, populate card, log to backend.

(function () {
  const nav = navigator;
  const conn = nav.connection || nav.mozConnection || nav.webkitConnection;

  // navigator.userAgentData (User-Agent Client Hints — Chromium only)
  const uad = nav.userAgentData || null;
  const uaBrands = uad
    ? uad.brands
        .filter(b => !/not.a.brand/i.test(b.brand))
        .map(b => `${b.brand} ${b.version}`)
        .join(', ') || NA
    : NA;

  const data = {
    uaBrands:     uaBrands,
    uaPlatform:   uad ? (uad.platform || NA) : NA,
    uaMobile:     uad ? (uad.mobile ? 'Yes' : 'No') : NA,
    platform:     nav.platform || NA,
    language:     nav.language || NA,
    languages:    nav.languages ? nav.languages.join(', ') : NA,
    vendor:       nav.vendor || NA,
    cpuCores:     nav.hardwareConcurrency ?? NA,
    deviceMemory: nav.deviceMemory != null ? `${nav.deviceMemory} GB` : NA,
    resolution:   `${screen.width}x${screen.height}`,
    availScreen:  `${screen.availWidth}x${screen.availHeight}`,
    pixelRatio:   window.devicePixelRatio ?? NA,
    colorDepth:   `${screen.colorDepth}-bit`,
    orientation:  screen.orientation ? screen.orientation.type : NA,
    timezone:     Intl.DateTimeFormat().resolvedOptions().timeZone || NA,
    connection:   conn ? (conn.effectiveType || conn.type || NA) : NA,
    doNotTrack:   nav.doNotTrack === '1' ? 'Enabled' : nav.doNotTrack === '0' ? 'Disabled' : 'Unset',
    cookies:      nav.cookieEnabled ? 'Enabled' : 'Disabled',
  };

  document.getElementById('browser-card').innerHTML = kvRows([
    ['UA Brands',     data.uaBrands,     'Structured browser brand list from navigator.userAgentData (Client Hints). Chromium-only. Harder to spoof than the UA string. Absence here indicates Firefox or Safari.'],
    ['UA Platform',   data.uaPlatform,   'OS platform from Client Hints API. More reliable than navigator.platform. Returns blank on non-Chromium browsers.'],
    ['Mobile',        data.uaMobile,     'Whether the browser reports itself as a mobile device via Client Hints. Mismatch with screen resolution can indicate spoofing.'],
    ['Platform',      data.platform,     'Legacy navigator.platform string. Commonly spoofed — Tor Browser and many privacy tools report "Win32" regardless of actual OS.'],
    ['Language',     data.language,     'Browser UI language. Can reveal locale even when a VPN changes your apparent IP country. Mismatch between language and IP location is a signal.'],
    ['Languages',    data.languages,    'Full ordered list of preferred languages from navigator.languages. Reveals regional and language preferences beyond the single top language.'],
    ['Vendor',        data.vendor,       'navigator.vendor — browser engine vendor string. Empty in Firefox, &quot;Google Inc.&quot; in Chrome, &quot;Apple Computer, Inc.&quot; in Safari. Another cross-check against UA Platform.'],
    ['CPU Cores',     data.cpuCores,     'navigator.hardwareConcurrency — logical CPU core count. Privacy-enhanced browsers (Tor, Brave) cap or round this value to reduce fingerprint entropy.'],
    ['Device Memory', data.deviceMemory, 'navigator.deviceMemory — RAM in GB, rounded to the nearest power of 2 and capped at 8 GB. Not available in Firefox or Safari. Absence is itself a signal.'],
    ['Resolution',    data.resolution,   'Physical screen dimensions in CSS pixels. Combined with pixel ratio this reveals the true hardware resolution. Unusual values may indicate a VM or remote desktop.'],
    ['Avail Screen',  data.availScreen,  'Available screen area after subtracting OS UI elements (taskbar, dock, menu bar). The difference from full resolution reveals OS chrome size.'],
    ['Pixel Ratio',   data.pixelRatio,   'window.devicePixelRatio — ratio of physical to CSS pixels. Values above 1 indicate Retina/HiDPI displays. Helps distinguish real devices from VMs.'],
    ['Color Depth',   data.colorDepth,   'Bits per pixel for color rendering. 24-bit is standard. Non-standard values may indicate unusual display configurations or virtualization.'],
    ['Orientation',   data.orientation,  'Screen orientation from screen.orientation.type. Desktop browsers typically report landscape-primary. Unexpected portrait may indicate mobile spoofing.'],
    ['Timezone',      data.timezone,     'Browser timezone from the Intl API. Independently set from the OS clock and can contradict the IP-based geolocation — a strong opsec signal.'],
    ['Connection',    data.connection,   'Network connection type from the Network Information API. Not available in Firefox/Safari. "4g" on a desktop may indicate mobile tethering.'],
    ['Do Not Track',  data.doNotTrack,   'navigator.doNotTrack — whether the DNT request header is sent. Largely ignored commercially but signals user intent. Absence is the statistical norm.'],
    ['Cookies',       data.cookies,      'Whether cookies are enabled. Disabled cookies break most session tracking but are rare outside of headless/bot environments.'],
  ]);

  fetch('/api/receive', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: 'browser_observables', data }),
  }).catch(() => {});
})();
