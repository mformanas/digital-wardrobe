/**
 * Digital wardrobe: saves the body-width slider settings to this Google Sheet.
 *
 * Deployed as a web app (Execute as: Me, Who has access: Anyone). The wardrobe page has this web app's
 * address built in, so it loads and saves on its own. There is no passphrase for now (single user), so
 * anyone who has the address could read or change these rows.
 */
const PARTS = ['neck', 'shoulders', 'chest', 'waist', 'hips', 'upperarms', 'forearms', 'thighs', 'calves'];
const BODY = ['body_type', 'height_in', 'weight_lb', 'skin_tone', 'pose'];
const TEXT = ['body_type', 'skin_tone', 'pose'];
const HEADER = ['saved_at', 'profile'].concat(PARTS, ['est_weight_lb', 'est_waist_in'], BODY);

function sheet_() {
  const sh = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  if (sh.getLastRow() === 0) { sh.appendRow(HEADER); return sh; }
  // add any new columns to the header row
  const h = sh.getRange(1, 1, 1, Math.max(1, sh.getLastColumn())).getValues()[0];
  const missing = HEADER.filter((c) => h.indexOf(c) < 0);
  if (missing.length) sh.getRange(1, h.length + 1, 1, missing.length).setValues([missing]);
  return sh;
}
function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
// Read the newest saved settings for a profile.
function doGet(e) {
  const p = (e && e.parameter) || {};
  const profile = p.profile || 'default';
  const sh = sheet_();
  const v = sh.getDataRange().getValues();
  const h = v[0];
  for (let i = v.length - 1; i >= 1; i--) {
    if (String(v[i][h.indexOf('profile')]) === profile) {
      const widths = {};
      PARTS.forEach((part) => { widths[part] = Number(v[i][h.indexOf(part)]) || 0; });
      const body = {};
      BODY.forEach((c) => { if (h.indexOf(c) >= 0 && v[i][h.indexOf(c)] !== '') body[c === 'body_type' ? 'sex' : c] = TEXT.indexOf(c) >= 0 ? String(v[i][h.indexOf(c)]) : Number(v[i][h.indexOf(c)]); });
      return out_({ ok: true, saved_at: v[i][h.indexOf('saved_at')], widths: widths, body: body });
    }
  }
  return out_({ ok: true, widths: null });
}

// Append one row with the current settings (the sheet keeps the history).
function doPost(e) {
  let b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, error: 'bad request' }); }
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const sh = sheet_();
    const h = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
    const w = b.widths || {};
    const row = h.map((c) => {
      if (c === 'saved_at') return new Date();
      if (c === 'profile') return String(b.profile || 'default').slice(0, 40);
      if (c === 'est_weight_lb') return Number(b.est_weight_lb) || '';
      if (c === 'est_waist_in') return Number(b.est_waist_in) || '';
      if (c === 'body_type') return b.body_type === 'female' ? 'female' : 'male';
      if (c === 'height_in') return Math.max(48, Math.min(90, Number(b.height_in) || 68));
      if (c === 'weight_lb') return Math.max(60, Math.min(400, Number(b.weight_lb) || 170));
      if (c === 'skin_tone') return /^#[0-9a-fA-F]{6}$/.test(b.skin_tone || '') ? String(b.skin_tone) : '';
      if (c === 'pose') return /^[a-z_]{1,20}$/.test(b.pose || '') ? String(b.pose) : '';
      if (PARTS.indexOf(c) >= 0) return Math.max(-100, Math.min(100, Math.round(Number(w[c]) || 0)));
      return '';
    });
    sh.appendRow(row);
  } finally { lock.releaseLock(); }
  return out_({ ok: true });
}
