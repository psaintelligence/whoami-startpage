// Phase 3b: XS-Leak login detection via image-redirect probing.
//
// Technique: Load an <img> pointing to a service's auth-gated URL that includes
// a redirect/continue parameter pointing to an image (favicon). When the user
// has an active session, the service redirects to the image → onload fires.
// When not logged in, the server serves an HTML login page or 404 → onerror fires.
//
// No timing heuristics — onload vs onerror is the sole signal.

const PROBE_TIMEOUT_MS = 6000;

const FAVICON = {
  google:    'https://www.google.com/favicon.ico',
  bing:      'https://www.bing.com/favicon.ico',
  facebook:  'https://static.xx.fbcdn.net/rsrc.php/yv/r/y8mYwxQ.png',
  github:    'https://github.com/favicon.ico',
  amazon:    'https://www.amazon.com/favicon.ico',
  reddit:    'https://www.redditstatic.com/favicon.ico',
  dropbox:   'https://www.dropbox.com/favicon.ico',
  x:         'https://abs.twimg.com/favicons/favicon.ico',
  slack:     'https://slack.com/favicon.ico',
  zoom:      'https://zoom.us/favicon.ico',
  telegram:  'https://my.telegram.org/favicon.ico',
  linkedin:  'https://www.linkedin.com/favicon.ico',
  instagram: 'https://www.instagram.com/favicon.ico',
  pinterest: 'https://www.pinterest.com/favicon.ico',
  spotify:   'https://open.spotify.com/favicon.ico',
  paypal:    'https://www.paypal.com/favicon.ico',
};

const LOGIN_TARGETS = [
  {
    name: 'Google',
    icon: '/static/img/google.svg',
    url: `https://accounts.google.com/CheckCookie?continue=${encodeURIComponent(FAVICON.google)}`,
  },
  {
    name: 'Microsoft',
    icon: '/static/img/microsoft.svg',
    url: `https://login.live.com/login.srf?wa=wsignin1.0&wreply=${encodeURIComponent(FAVICON.bing)}`,
  },
  {
    name: 'Facebook',
    icon: '/static/img/facebook.svg',
    url: `https://www.facebook.com/login.php?next=${encodeURIComponent(FAVICON.facebook)}`,
  },
  {
    name: 'Twitter/X',
    icon: '/static/img/x.svg',
    url: `https://twitter.com/i/flow/login?redirect_after_login=${encodeURIComponent(FAVICON.x)}`,
  },
  {
    name: 'Telegram',
    icon: '/static/img/telegram.svg',
    url: `https://my.telegram.org/auth?return=${encodeURIComponent(FAVICON.telegram)}`,
  },
  {
    name: 'Slack',
    icon: '/static/img/slack.svg',
    url: `https://slack.com/check?next=${encodeURIComponent(FAVICON.slack)}`,
  },
  {
    name: 'Zoom',
    icon: '/static/img/zoom.svg',
    url: `https://zoom.us/signin?next=${encodeURIComponent(FAVICON.zoom)}`,
  },
  {
    name: 'GitHub',
    icon: '/static/img/github.svg',
    url: `https://github.com/login?return_to=${encodeURIComponent(FAVICON.github)}`,
  },
  {
    name: 'Amazon',
    icon: '/static/img/amazon.svg',
    url: `https://www.amazon.com/ap/signin?openid.return_to=${encodeURIComponent(FAVICON.amazon)}`,
  },
  {
    name: 'Reddit',
    icon: '/static/img/reddit.svg',
    url: `https://www.reddit.com/login?dest=${encodeURIComponent(FAVICON.reddit)}`,
  },
  {
    name: 'Dropbox',
    icon: '/static/img/dropbox.svg',
    url: `https://www.dropbox.com/login?cont=${encodeURIComponent(FAVICON.dropbox)}`,
  },
  {
    name: 'LinkedIn',
    icon: '/static/img/linkedin.svg',
    url: `https://www.linkedin.com/checkpoint?redirectAfterLogin=${encodeURIComponent(FAVICON.linkedin)}`,
  },
  {
    name: 'Instagram',
    icon: '/static/img/instagram.svg',
    url: `https://www.instagram.com/accounts/login/?next=${encodeURIComponent(FAVICON.instagram)}`,
  },
  {
    name: 'Pinterest',
    icon: '/static/img/pinterest.svg',
    url: `https://www.pinterest.com/login/?next=${encodeURIComponent(FAVICON.pinterest)}`,
  },
  {
    name: 'Spotify',
    icon: '/static/img/spotify.svg',
    url: `https://accounts.spotify.com/en/login?continue=${encodeURIComponent(FAVICON.spotify)}`,
  },
  {
    name: 'PayPal',
    icon: '/static/img/paypal.svg',
    url: `https://www.paypal.com/signin?returnUri=${encodeURIComponent(FAVICON.paypal)}`,
  },
];

LOGIN_TARGETS.forEach((target, i) => {
  const skeleton = document.getElementById(`ls-${i}`);
  if (!skeleton) return;

  const resolve = (state) => {
    if (!skeleton || !document.body.contains(skeleton)) return;
    if (state === null) {
      skeleton.outerHTML = '<span class="badge badge-unknown">Unknown</span>';
    } else if (state) {
      skeleton.outerHTML = '<span class="badge badge-warn">Logged In</span>';
    } else {
      skeleton.outerHTML = '<span class="badge badge-ok">Not Detected</span>';
    }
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
