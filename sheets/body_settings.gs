/**
 * Digital wardrobe: saves the body-width slider settings to this Google Sheet.
 *
 * Setup (once): open the sheet, Extensions > Apps Script, replace the code with this file and save,
 * then Deploy > New deployment > Web app, Execute as: Me, Who has access: Anyone.
 * Paste the web app URL (ends in /exec) into "Google Sheet" on the wardrobe page and choose a passphrase there.
 *
 * Passphrase: the first passphrase the page sends is stored in this script's properties and locks the sheet;
 * after that only that passphrase can read or write rows. To change it, open Project Settings >
 * Script properties in this editor and delete the WARDROBE_KEY property, then connect again from the page.
 * The page is public, so the passphrase is never stored in the repo, only here and in your own browser.
 */
const PARTS = ['neck', 'shoulders', 'chest', 'waist', 'hips', 'upperarms', 'forearms', 'thighs', 'calves'];
const HEADER = ['saved_at', 'profile'].concat(PARTS, ['est_weight_lb', 'est_waist_in']);

function sheet_() {
  const sh = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  if (sh.getLastRow() === 0) sh.appendRow(HEADER);
  return sh;
}
function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
// First passphrase received becomes the lock (stored in Script Properties, not in code).
function okKey_(k) {
  k = String(k || '');
  if (k.length < 6) return false;
  const props = PropertiesService.getScriptProperties();
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const saved = props.getProperty('WARDROBE_KEY');
    if (!saved) { props.setProperty('WARDROBE_KEY', k); return true; }
    return saved === k;
  } finally { lock.releaseLock(); }
}

// Read the newest saved settings for a profile.
function doGet(e) {
  const p = (e && e.parameter) || {};
  if (!okKey_(p.key)) return out_({ ok: false, error: 'wrong passphrase' });
  const profile = p.profile || 'default';
  const sh = sheet_();
  const v = sh.getDataRange().getValues();
  const h = v[0];
  for (let i = v.length - 1; i >= 1; i--) {
    if (String(v[i][h.indexOf('profile')]) === profile) {
      const widths = {};
      PARTS.forEach((part) => { widths[part] = Number(v[i][h.indexOf(part)]) || 0; });
      return out_({ ok: true, saved_at: v[i][h.indexOf('saved_at')], widths: widths });
    }
  }
  return out_({ ok: true, widths: null });
}

// Append one row with the current settings (the sheet keeps the history).
function doPost(e) {
  let b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, error: 'bad request' }); }
  if (!okKey_(b.key)) return out_({ ok: false, error: 'wrong passphrase' });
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
      if (PARTS.indexOf(c) >= 0) return Math.max(-100, Math.min(100, Math.round(Number(w[c]) || 0)));
      return '';
    });
    sh.appendRow(row);
  } finally { lock.releaseLock(); }
  return out_({ ok: true });
}
