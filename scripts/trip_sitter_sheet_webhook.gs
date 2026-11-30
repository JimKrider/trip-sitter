/**
 * Trip Sitter Universal Google Sheets Webhook Receiver (Apps Script)
 *
 * Paste this file into Extensions -> Apps Script inside any Google Sheet,
 * then click Deploy -> New deployment -> Web app:
 *   - Execute as: Me
 *   - Who has access: Anyone
 *
 * Recommended shared-secret guard:
 *   In Project Settings -> Script properties, add:
 *     TRIP_SITTER_WEBHOOK_SECRET = <your-random-secret>
 *   Then export the same TRIP_SITTER_WEBHOOK_SECRET in your terminal, Gemini CLI,
 *   Antigravity Cloud project, or GitHub Actions secret.
 *   (To require a secret unconditionally, also set TRIP_SITTER_REQUIRE_SECRET = true.)
 */

var DASHBOARD_TAB = '00_Summary_Dashboard';
var RUNS_TAB = 'Trip_Sitter_Runs';
var CHANNELS_TAB = 'Channel_Breakdown';
var EVALS_TAB = 'Eval_Calibration';

var RUNS_HEADERS = [
  'Run_ID', 'Timestamp_UTC', 'Environment', 'Repo', 'Target_Doc',
  'Doc_SHA256', 'Git_Commit', 'Final_Verdict', 'Key1_Status',
  'Channels_Reported', 'Blockers', 'Majors', 'Nits',
  'Summary_Notes', 'PR_or_Issue', 'Report_Path'
];
var CHANNELS_HEADERS = [
  'Run_ID', 'Timestamp_UTC', 'Target_Doc', 'Channel', 'Status',
  'Blockers', 'Majors', 'Nits', 'Key_Finding'
];
var EVALS_HEADERS = [
  'Eval_ID', 'Timestamp_UTC', 'Environment', 'Model_ID', 'Git_Commit',
  'Fixture', 'K1_Planted', 'K1_Caught', 'K1_Recall',
  'K2_Blockers_Planted', 'K2_Blockers_Caught', 'K2_Blocker_Recall',
  'K2_Blocker_FP', 'K2_Blocker_FDR', 'Notes'
];

function doPost(e) {
  var lock = LockService.getScriptLock();
  var locked = false;
  try {
    var payload = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    var props = PropertiesService.getScriptProperties();
    var expectedSecret = props.getProperty('TRIP_SITTER_WEBHOOK_SECRET') || '';
    var requireSecret = String(props.getProperty('TRIP_SITTER_REQUIRE_SECRET') || '').toLowerCase() === 'true';
    if (requireSecret && !expectedSecret) {
      return _jsonResponse({ ok: false, error: 'SERVER_CONFIG_ERROR: TRIP_SITTER_WEBHOOK_SECRET is required' });
    }
    if (expectedSecret && String(payload.secret || '') !== expectedSecret) {
      return _jsonResponse({ ok: false, error: 'UNAUTHORIZED: invalid webhook secret' });
    }

    lock.waitLock(25000);
    locked = true;

    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var action = String(payload.action || '');

    if (action === 'bootstrap') {
      var boot = _bootstrapTabs(ss);
      SpreadsheetApp.flush();
      return _jsonResponse({ ok: true, action: 'bootstrap', result: boot });
    }

    if (action === 'append_run') {
      var res = _appendRun(ss, payload.run_row || [], payload.channel_rows || []);
      SpreadsheetApp.flush();
      return _jsonResponse({ ok: true, action: 'append_run', result: res });
    }

    if (action === 'append_eval') {
      var ev = _appendEval(ss, payload.eval_row || []);
      SpreadsheetApp.flush();
      return _jsonResponse({ ok: true, action: 'append_eval', result: ev });
    }

    return _jsonResponse({ ok: false, error: 'Unsupported action: ' + action });
  } catch (err) {
    return _jsonResponse({ ok: false, error: String(err && err.message ? err.message : err) });
  } finally {
    if (locked) {
      lock.releaseLock();
    }
  }
}

function _jsonResponse(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function _sanitizeCell(val) {
  if (typeof val !== 'string') return val;
  var clipped = val.length > 4000 ? val.slice(0, 3985) + '...[truncated]' : val;
  if (clipped.charAt(0) === "'") {
    return clipped.length > 4000 ? clipped.slice(0, 3985) + '...[truncated]' : clipped;
  }
  if (/^(?:[\t\r\n=+\-@]|\s+[=+\-@])/.test(clipped)) {
    var inner = clipped.length > 3999 ? clipped.slice(0, 3984) + '...[truncated]' : clipped;
    return "'" + inner;
  }
  return clipped;
}

function _isSheetEmpty(sheet) {
  var lastRow = sheet.getLastRow();
  var lastCol = sheet.getLastColumn();
  return lastRow === 0 || lastCol === 0;
}

function _canonicalBootstrapOps() {
  var channels = ['KEY 1', 'QUANT', 'PROOF', 'DOCS', 'OPS', 'SYNC'];
  var channelRows = [['Channel', 'Runs Logged', 'NO-GO Rate', 'Blockers', 'Majors', 'Nits']];
  for (var i = 0; i < channels.length; i++) {
    var ch = channels[i];
    var rowIdx = 17 + i;
    channelRows.push([
      ch,
      '=COUNTIF(' + CHANNELS_TAB + '!D2:D, "' + ch + '")',
      '=IF(B' + rowIdx + '=0, "NONE", TEXT(IFERROR(COUNTIFS(' + CHANNELS_TAB + '!D2:D, "' + ch + '", ' + CHANNELS_TAB + '!E2:E, "NO-GO")/B' + rowIdx + ', 0), "0.0%"))',
      '=SUMIF(' + CHANNELS_TAB + '!D2:D, "' + ch + '", ' + CHANNELS_TAB + '!F2:F)',
      '=SUMIF(' + CHANNELS_TAB + '!D2:D, "' + ch + '", ' + CHANNELS_TAB + '!G2:G)',
      '=SUMIF(' + CHANNELS_TAB + '!D2:D, "' + ch + '", ' + CHANNELS_TAB + '!H2:H)'
    ]);
  }
  return [
    {
      tab: DASHBOARD_TAB,
      range: 'A1:I2',
      data: [
        ['TRIP SITTER -- TWO-KEY AUDIT & EVAL TELEMETRY', '', '', '', '', '', '', 'Status', 'ACTIVE'],
        [
          'User-Linked Audit & Eval Dashboard (Antigravity + Gemini CLI + Web + CI)',
          '', '', '', '', '', '',
          'Last Run UTC',
          '=IF(COUNTA(' + RUNS_TAB + '!A2:A)=0, "NONE", INDEX(' + RUNS_TAB + '!B2:B, COUNTA(' + RUNS_TAB + '!A2:A)))'
        ]
      ]
    },
    {
      tab: DASHBOARD_TAB,
      range: 'A4:E14',
      data: [
        ['Audit KPI', 'Live Value', 'Formula Source', 'Target', 'Notes'],
        ['Total Audit Runs', '=COUNTA(' + RUNS_TAB + '!A2:A)', RUNS_TAB, '>= 1', 'All /trip-check runs logged'],
        ['GO Runs', '=COUNTIF(' + RUNS_TAB + '!H2:H, "GROUNDED -- TWO-KEY GO")', RUNS_TAB, '100% pre-merge', 'Runs passing Two-Key GO'],
        ['REVISE Runs', '=COUNTIF(' + RUNS_TAB + '!H2:H, "DRIFTING -- REVISE")', RUNS_TAB, '0 at release', 'Major findings needing revision'],
        ['NO-GO Runs', '=COUNTIF(' + RUNS_TAB + '!H2:H, "HALLUCINATING -- NO-GO")', RUNS_TAB, '0 at release', 'Blocked until remediated'],
        ['Overall Pass Rate', '=IF(B5=0, "NONE", TEXT(IFERROR(B6/B5, 0), "0.0%"))', 'Calculated', '>= 90%', 'Share of runs passing GO'],
        ['Total Blockers Caught', '=SUM(' + RUNS_TAB + '!K2:K)', RUNS_TAB, 'Tracked', 'Deduplicated BLOCKER findings'],
        ['Total Majors Caught', '=SUM(' + RUNS_TAB + '!L2:L)', RUNS_TAB, 'Tracked', 'Deduplicated MAJOR findings'],
        ['Total Nits Caught', '=SUM(' + RUNS_TAB + '!M2:M)', RUNS_TAB, 'Tracked', 'Deduplicated NIT findings'],
        [
          'Unique Documents Audited',
          '=IF(COUNTA(' + RUNS_TAB + '!E2:E)=0, 0, COUNTUNIQUE(FILTER(' + RUNS_TAB + '!D2:D&"|"&' + RUNS_TAB + '!E2:E, ' + RUNS_TAB + '!E2:E<>"")))',
          RUNS_TAB,
          'Expand',
          'Distinct (Repo, Target_Doc) pairs'
        ],
        [
          'Latest Final Verdict',
          '=IF(COUNTA(' + RUNS_TAB + '!A2:A)=0, "NONE", INDEX(' + RUNS_TAB + '!H2:H, COUNTA(' + RUNS_TAB + '!A2:A)))',
          RUNS_TAB,
          'GO',
          'Most recent verdict'
        ]
      ]
    },
    {
      tab: DASHBOARD_TAB,
      range: 'G4:I9',
      data: [
        ['Eval Calibration KPI', 'Live Value', 'Target'],
        ['Eval Runs Logged', '=COUNTA(' + EVALS_TAB + '!A2:A)', '>= 1'],
        ['Latest Key 1 Recall', '=IF(COUNTA(' + EVALS_TAB + '!A2:A)=0, "NONE", TEXT(INDEX(' + EVALS_TAB + '!I2:I, COUNTA(' + EVALS_TAB + '!A2:A)), "0.0%"))', '100.0%'],
        ['Latest Key 2 Blocker Recall', '=IF(COUNTA(' + EVALS_TAB + '!A2:A)=0, "NONE", TEXT(INDEX(' + EVALS_TAB + '!L2:L, COUNTA(' + EVALS_TAB + '!A2:A)), "0.0%"))', '>= 90.0%'],
        ['Latest Blocker FDR', '=IF(COUNTA(' + EVALS_TAB + '!A2:A)=0, "NONE", TEXT(INDEX(' + EVALS_TAB + '!N2:N, COUNTA(' + EVALS_TAB + '!A2:A)), "0.0%"))', '<= 15.0%'],
        ['Latest Eval Model', '=IF(COUNTA(' + EVALS_TAB + '!A2:A)=0, "NONE", INDEX(' + EVALS_TAB + '!D2:D, COUNTA(' + EVALS_TAB + '!A2:A)))', 'Tracked']
      ]
    },
    {
      tab: DASHBOARD_TAB,
      range: 'A16:F22',
      data: channelRows
    },
    { tab: RUNS_TAB, range: 'A1:P1', data: [RUNS_HEADERS] },
    { tab: CHANNELS_TAB, range: 'A1:I1', data: [CHANNELS_HEADERS] },
    { tab: EVALS_TAB, range: 'A1:O1', data: [EVALS_HEADERS] }
  ];
}

function _bootstrapTabs(ss) {
  var created = [];
  var initialized = [];
  var allTabs = [DASHBOARD_TAB, RUNS_TAB, CHANNELS_TAB, EVALS_TAB];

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

  // Evaluate A1 emptiness ONCE per governed tab prior to writing multi-block layouts
  var emptyTabs = {};
  allTabs.forEach(function (name) {
    var tab = ss.getSheetByName(name);
    emptyTabs[name] = Boolean(tab && String(tab.getRange('A1').getValue() || '').trim() === '');
  });

  _canonicalBootstrapOps().forEach(function (op) {
    if (!emptyTabs[op.tab]) return;
    var tab = ss.getSheetByName(op.tab);
    if (!tab) return;
    tab.getRange(op.range).setValues(op.data);
    if (initialized.indexOf(op.tab) === -1) {
      initialized.push(op.tab);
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
    runsSheet.appendRow(runRow.slice(0, RUNS_HEADERS.length).map(_sanitizeCell));
    appendedRun = true;
  }

  var appendedChannels = 0;
  var seenChannelRuns = _existingIds(chSheet);
  if (channelRows.length && !seenChannelRuns[runId]) {
    var safeRows = channelRows.map(function (row) {
      return row.slice(0, CHANNELS_HEADERS.length).map(_sanitizeCell);
    });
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
  evalSheet.appendRow(evalRow.slice(0, EVALS_HEADERS.length).map(_sanitizeCell));
  return { eval_id: evalId, appended_eval: true };
}
