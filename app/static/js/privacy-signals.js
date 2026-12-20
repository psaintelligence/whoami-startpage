// Phase 2b: privacy, bot, and UI-environment signals.

(function () {
  const nav = navigator;
  const win = window;
  const screen = win.screen;

  const data = {
    viewport:     `${win.innerWidth}x${win.innerHeight}`,
    outerSize:    `${win.outerWidth}x${win.outerHeight}`,
    windowPos:    `${win.screenX ?? 0},${win.screenY ?? 0}`,
    devicePixelRatio: win.devicePixelRatio ?? NA,
    maxTouchPoints: nav.maxTouchPoints ?? NA,
    pdfViewer:    nav.pdfViewerEnabled ? 'Enabled' : nav.pdfViewerEnabled === false ? 'Disabled' : NA,
    webdriver:    nav.webdriver === true ? 'Detected' : 'Not detected',
    gpc:          nav.globalPrivacyControl === true ? 'Enabled' : nav.globalPrivacyControl === false ? 'Disabled' : NA,
    mediaDevices: nav.mediaDevices && typeof nav.mediaDevices.enumerateDevices === 'function' ? 'Available' : 'Unavailable',
  };

  function render(permissions) {
    document.getElementById('privacy-card').innerHTML = kvRows([
      ['Viewport',      data.viewport,      'The actual browser viewport size (innerWidth x innerHeight). Compare with screen resolution to see OS chrome and scaling.'],
      ['Outer Window',  data.outerSize,     'The full browser window size including toolbars. Difference from viewport reveals browser UI chrome size.'],
      ['Window Position', data.windowPos,   'Screen coordinates of the top-left corner of the browser window. Multi-monitor setups report large or negative values.'],
      ['Touch Points',  data.maxTouchPoints, 'Maximum simultaneous touch points. 0 on most desktops; values ≥2 strongly indicate a touchscreen device.'],
      ['PDF Viewer',    data.pdfViewer,     'Whether the browser has a built-in PDF viewer. Signals the engine and can vary between privacy-hardened configurations.'],
      ['Webdriver',     data.webdriver,     'navigator.webdriver is true for browsers driven by Selenium, Puppeteer, Playwright, and similar automation. Strong bot signal.'],
      ['Global Privacy Control', data.gpc,  'GPC opt-out signal. Set by some browsers/extensions to tell sites not to sell/share personal data.'],
      ['Media Devices', data.mediaDevices,  'Whether navigator.mediaDevices is available. Absent in some headless/privacy modes; required for camera/mic fingerprinting.'],
      ['Camera',        permissions.camera,      'Permission state for camera access. Browsers may prompt, deny, or grant based on prior use and settings.'],
      ['Microphone',    permissions.microphone,  'Permission state for microphone access.'],
      ['Geolocation',   permissions.geolocation, 'Permission state for geolocation. prompt means a site can pop a location request.'],
      ['Notifications', permissions.notifications, 'Permission state for web notifications.'],
    ]);
  }

  const permissionNames = {
    camera: 'camera',
    microphone: 'microphone',
    geolocation: 'geolocation',
    notifications: 'notifications',
  };

  function finish(permissions) {
    render(permissions);

    fetch('/api/receive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'privacy_signals', data: { ...data, permissions } }),
    }).catch(() => {});
  }

  if (!nav.permissions || typeof nav.permissions.query !== 'function') {
    finish({ camera: NA, microphone: NA, geolocation: NA, notifications: NA });
  } else {
    const queries = Object.entries(permissionNames).map(([key, name]) =>
      nav.permissions.query({ name })
        .then((status) => ({ key, state: status.state }))
        .catch(() => ({ key, state: 'unavailable' }))
    );

    Promise.all(queries).then((results) => {
      const permissions = {};
      results.forEach(({ key, state }) => { permissions[key] = state; });
      finish(permissions);
    });
  }
})();
