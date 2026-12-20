// Shared DOM helpers used by all other scripts.

var NA = '—'; // global placeholder for missing/null/unknown values

// pairs: array of [key, value] or [key, value, description]
// raw:   if true, value is inserted as raw HTML (e.g. badge markup)
function kvRows(pairs, raw = false) {
  return pairs.map(([k, v, tip]) => {
    const tipAttr = tip ? ` data-tip="${escHtml(tip)}"` : '';
    return `<div class="kv-row">
       <span class="kv-key"${tipAttr}>${k}</span>
       <span class="kv-val">${raw ? v : escHtml(String(v ?? NA))}</span>
     </div>`;
  }).join('');
}

function escHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function boolBadge(val) {
  if (val === true)  return '<span class="badge badge-danger">Yes</span>';
  if (val === false) return '<span class="badge badge-ok">No</span>';
  return `<span class="badge badge-unknown">${NA}</span>`;
}
