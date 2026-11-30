/**
 * Trip Sitter Universal Google Sheets Webhook Receiver (Apps Script)
 *
 * Paste this file into Extensions -> Apps Script inside any Google Sheet,
 * then click Deploy -> New deployment -> Web app:
 *   - Execute as: Me
 *   - Who has access: Anyone
 *
 * Optional shared-secret guard:
 *   In Project Settings -> Script properties, add:
 *     TRIP_SITTER_WEBHOOK_SECRET = <your-random-secret>
 *   Then export the same TRIP_SITTER_WEBHOOK_SECRET in your terminal, Gemini CLI,
 *   Antigravity Cloud project, or GitHub Actions secret.
 */

var DASHBOARD_TAB = '00_Summary_Dashboard';
var RUNS_TAB = 'Trip_Sitter_Runs';
var CHANNELS_TAB = 'Channel_Breakdown';
var EVALS_TAB = 'Eval_Calibration';

function doPost(e) {
  try {
    var payload = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    var expectedSecret = PropertiesService.getScriptProperties().getProperty('TRIP_SITTER_WEBHOOK_SECRET') || '';
    if (expectedSecret && String(payload.secret || '') !== expectedSecret) {
      return _jsonResponse({ ok: false, error: 'UNAUTHORIZED: invalid webhook secret' });
    }

    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var action = String(payload.action || '');

    if (action === 'bootstrap') {
      var boot = _bootstrapTabs(ss, payload.bootstrap_ops || []);
      return _jsonResponse({ ok: true, action: 'bootstrap', result: boot });
    }

    if (action === 'append_run') {
      var res = _appendRun(ss, payload.run_row || [], payload.channel_rows || []);
      return _jsonResponse({ ok: true, action: 'append_run', result: res });
    }

    if (action === 'append_eval') {
      var ev = _appendEval(ss, payload.eval_row || []);
      return _jsonResponse({ ok: true, action: 'append_eval', result: ev });
    }

    return _jsonResponse({ ok: false, error: 'Unsupported action: ' + action });
  } catch (err) {
    return _jsonResponse({ ok: false, error: String(err && err.message ? err.message : err) });
  }
}

function _jsonResponse(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function _sanitizeCell(val) {
  if (typeof val !== 'string') return val;
  if (/^[=+\-@\t\r]/.test(val)) return "'" + val;
  return val.length > 4000 ? val.slice(0, 3985) + '...[truncated]' : val;
}

function _isSheetEmpty(sheet) {
  var lastRow = sheet.getLastRow();
  var lastCol = sheet.getLastColumn();
  return lastRow === 0 || lastCol === 0;
}

function _bootstrapTabs(ss, bootstrapOps) {
  var created = [];
  var initialized = [];

  if (!ss.getSheetByName(DASHBOARD_TAB)) {
    var sheets = ss.getSheets();
    if (sheets.length === 1 && (sheets[0].getName() === 'Sheet1' || sheets[0].getName() === 'Sheet 1') && _isSheetEmpty(sheets[0])) {
      sheets[0].setName(DASHBOARD_TAB);
    } else {
      ss.insertSheet(DASHBOARD_TAB, 0);
    }
    created.push(DASHBOARD_TAB);
  }

  [RUNS_TAB, CHANNELS_TAB, EVALS_TAB].forEach(function (name) {
    if (!ss.getSheetByName(name)) {
      ss.insertSheet(name);
      created.push(name);
    }
  });

  bootstrapOps.forEach(function (op) {
    var parts = String(op.range || '').split('!');
    if (parts.length !== 2) return;
    var tab = ss.getSheetByName(parts[0]);
    if (!tab) return;
    if (!op.force && String(tab.getRange('A1').getValue() || '').trim() !== '') {
      return;
    }
    var rows = op.data || [];
    if (!rows.length || !rows[0].length) return;
    tab.getRange(parts[1]).setValues(rows);
    if (initialized.indexOf(parts[0]) === -1) {
      initialized.push(parts[0]);
    }
  });

  return { created_tabs: created, initialized_tabs: initialized };
}

function _existingIds(sheet) {
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) return {};
  var vals = sheet.getRange(2, 1, lastRow - 1, 1).getValues();
  var seen = {};
  vals.forEach(function (r) {
    var key = String(r[0] || '').trim();
    if (key) seen[key] = true;
  });
  return seen;
}

function _appendRun(ss, runRow, channelRows) {
  var runsSheet = ss.getSheetByName(RUNS_TAB);
  var chSheet = ss.getSheetByName(CHANNELS_TAB);
  if (!runsSheet || !chSheet) {
    throw new Error('Required tabs missing. Run --bootstrap-tabs first.');
  }
  var runId = String(runRow[0] || '').trim();
  if (!runId) throw new Error('run_row[0] (Run_ID) is required.');

  var seenRuns = _existingIds(runsSheet);
  var appendedRun = false;
  if (!seenRuns[runId]) {
    runsSheet.appendRow(runRow.map(_sanitizeCell));
    appendedRun = true;
  }

  var appendedChannels = 0;
  if (channelRows.length && appendedRun) {
    var safeRows = channelRows.map(function (row) { return row.map(_sanitizeCell); });
    var startRow = chSheet.getLastRow() + 1;
    chSheet.getRange(startRow, 1, safeRows.length, safeRows[0].length).setValues(safeRows);
    appendedChannels = safeRows.length;
  }

  return { run_id: runId, appended_run: appendedRun, appended_channels: appendedChannels };
}

function _appendEval(ss, evalRow) {
  var evalSheet = ss.getSheetByName(EVALS_TAB);
  if (!evalSheet) {
    throw new Error('Eval_Calibration tab missing. Run --bootstrap-tabs first.');
  }
  var evalId = String(evalRow[0] || '').trim();
  if (!evalId) throw new Error('eval_row[0] (Eval_ID) is required.');

  var seen = _existingIds(evalSheet);
  if (seen[evalId]) {
    return { eval_id: evalId, appended_eval: false };
  }
  evalSheet.appendRow(evalRow.map(_sanitizeCell));
  return { eval_id: evalId, appended_eval: true };
}
