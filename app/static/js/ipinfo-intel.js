// Phase 3a: fetch IP threat intelligence from the backend and populate the card.

fetch('/api/intel')
  .then(r => r.json())
  .then(d => {
    const card = document.getElementById('intel-card');
    if (d.error) {
      card.innerHTML = `<p style="font-size:0.8rem;color:var(--text-muted)">${escHtml(d.error)}</p>`;
      return;
    }
    const p = d.data?.privacy || {};
    card.innerHTML = kvRows([
      ['VPN',     boolBadge(p.vpn),     'Whether IPInfo identifies this IP as belonging to a commercial VPN provider. A VPN exit node here means your real IP is masked — but the VPN provider itself can still see your traffic.'],
      ['Proxy',   boolBadge(p.proxy),   'Whether this IP is a known proxy server. Proxies forward requests on your behalf but offer less anonymity than VPNs and are often detectable via latency patterns.'],
      ['Tor',     boolBadge(p.tor),     'Whether this IP is a known Tor exit node. Tor exit nodes are publicly listed — any site can check this. Tor provides strong anonymity but exit node IPs are routinely blocked.'],
      ['Hosting', boolBadge(p.hosting), 'Whether this IP belongs to a datacenter or hosting provider (AWS, GCP, Hetzner, etc.). Residential IPs are far less likely to be flagged here. Hosting IPs are frequently used by bots and scrapers.'],
      ['Org',     d.data?.org || NA,   'The organisation that owns this IP block according to IPInfo. Cross-reference this with the GeoIP ISP field — discrepancies may indicate a misconfigured or spoofed IP.'],
    ], true);
  })
  .catch(() => {
    document.getElementById('intel-card').innerHTML =
      '<p style="font-size:0.8rem;color:var(--text-muted)">Request failed</p>';
  });
