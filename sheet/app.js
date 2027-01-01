/* Sharp Sheet - app.js : UI only. All numbers come from model.js and the CSV files in /data. */
(function () {
  'use strict';
  const K = window.KCModel;
  const FB = (sp) => K.isFb(sp);   // football: NFL and NCAAF share the football model, props and screens
  const PT = (sp) => K.isPts(sp);   // scored in points: football and the NBA (spreads, one-decimal projections)
  const SPN = { nfl: 'NFL', ncaaf: 'NCAAF', nhl: 'NHL', nba: 'NBA' }, SPS = Object.keys(SPN);
  // the headline player bet on each sport's game cards
  const LEAD = (sp) => (FB(sp) ? { key: 'atd', h: 'Most likely touchdown scorers' } : sp === 'nhl' ? { key: 'atg', h: 'Most likely goal scorers' } : { key: 'pts', ms: 20, line: 19.5, h: 'Most likely to score 20 or more' });
  const leadAttrs = (sp) => { const L = LEAD(sp); return 'data-key="' + L.key + '"' + (L.ms ? ' data-line="' + L.line + '" data-ms="' + L.ms + '"' : ''); };
  // game bets that get a chance. NBA spreads and totals are left out: the Dec 11 test found them no better than a coin flip
  const GAMEBETS = (sp) => (sp === 'nba' ? ['win'] : ['win', 'spread', 'total']);
  const perSp = (f) => { const o = {}; SPS.forEach((sp) => { o[sp] = f(); }); return o; };
  const $ = (s, el) => (el || document).querySelector(s);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { sp: 'nfl', tab: 'slate', M: {}, U: {}, meta: {}, lab: {}, parlay: [], xgv: { v: 'top', w: '10' }, players: { cat: {}, q: '', sort: {}, sel: null }, games: { team: '' } };
  const TABS = [['slate', 'Slate'], ['props', 'Bets'], ['lab', 'Bet Lab'], ['parlay', 'Parlay'], ['teams', 'Teams'], ['players', 'Players'], ['xg', 'Top 10 & xG'], ['games', 'Games'], ['track', 'Model Bets'], ['acc', 'Accuracy']];
  const fmtET = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const fmtDay = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'long', month: 'long', day: 'numeric' });
  const fmtShort = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', month: 'short', day: 'numeric' });
  const fmtTime = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit' });
  const dayKey = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date(iso));
  const pc = (p, d) => K.pct(p, d);
  const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } } };

  /* ---------- loading ---------- */
  async function loadAll() {
    const tables = ['games', 'team_games', 'player_games', 'upcoming'];
    const jobs = [];
    for (const sp of SPS) for (const t of tables) jobs.push(fetch('data/' + sp + '_' + t + '.csv').then((r) => { if (!r.ok) throw new Error(sp + ' ' + t + ' ' + r.status); return r.text(); }).then((x) => [sp, t, K.parseCSV(x)]));
    jobs.push(fetch('data/meta.json').then((r) => r.json()).then((m) => ['meta', 'meta', m]));
    const optCsv = (name) => fetch('data/' + name).then((r) => (r.ok ? r.text() : '')).then((x) => (x ? K.parseCSV(x) : [])).catch(() => []);
    jobs.push(optCsv('injuries.csv').then((rows) => ['inj', 'inj', rows]));
    jobs.push(optCsv('goalies.csv').then((rows) => ['gk', 'gk', rows]));
    jobs.push(optCsv('dk_props.csv').then((rows) => ['dk', 'dk', rows]));
    jobs.push(optCsv('nfl_adv.csv').then((rows) => ['advnfl', 'adv', rows]));
    jobs.push(optCsv('nhl_skaters.csv').then((rows) => ['advnhl', 'adv', rows]));
    jobs.push(optCsv('nfl_eff.csv').then((rows) => ['eff', 'eff', rows]));
    jobs.push(fetch('data/suggest_log.json').then((r) => (r.ok ? r.json() : [])).catch(() => []).then((x) => ['slog', 'slog', x]));   // Dec 19: suggestions saved each morning   // Dec 19: nflverse play-by-play team efficiency
    jobs.push(fetch('data/nhl_xg.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['xg', 'xg', x]));
    jobs.push(fetch('data/nhl_top10.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['top', 'top', x]));   // Dec 24: nightly Top 10 (shots, goals)
    jobs.push(fetch('data/nfl_top10.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['topnfl', 'top', x]));
    // Dec 28 (Keith): college football and NBA Tonight, the same format
    jobs.push(fetch('data/ncaaf_top10.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['topncaaf', 'top', x]));
    jobs.push(fetch('../data/nhl_picks.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['gpicks', 'gpicks', x]));   // Dec 29 (Keith): our anytime goals, the one goal list (main page file)
    jobs.push(fetch('../data/our_parlays.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['parlays', 'parlays', x]));   // Dec 31 (Keith): the email's $20 parlays
    jobs.push(fetch('data/backtest.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['btsum', 'btsum', x]));   // Jan 1 2027 (Keith): every model's backtest
    jobs.push(fetch('data/value.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['value', 'value', x]));   // Dec 28: value scanner (Pinnacle fair price vs other books)
    jobs.push(fetch('data/nba_top10.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((x) => ['topnba', 'top', x]));   // Dec 27: NFL Tonight (TD, yards)
    jobs.push(optCsv('dimers.csv').then((rows) => ['dimers', 'dimers', rows]));
    jobs.push(optCsv('bpi.csv').then((rows) => ['bpi', 'bpi', rows]));
    jobs.push(fetch('data/teams.csv').then((r) => (r.ok ? r.text() : '')).then((x) => ['teams', 'teams', x ? K.parseCSV(x) : []]).catch(() => ['teams', 'teams', []]));
    const out = await Promise.all(jobs); const raw = perSp(() => ({}));
    S.colors = perSp(() => ({})); S.inj = perSp(() => ({})); S.adv = perSp(() => []); let gkRows = [];
    out.forEach(([sp, t, rows]) => {
      if (sp === 'meta') S.meta = rows;
      else if (sp === 'inj') rows.forEach((r) => { if (S.inj[r.sport]) S.inj[r.sport][K.normName(r.name) + '|' + r.team] = r; });
      else if (sp === 'gk') gkRows = rows;
      else if (sp === 'advnfl') S.adv.nfl = rows;
      else if (sp === 'advnhl') S.adv.nhl = rows;
      else if (sp === 'eff') { S.eff = {}; rows.forEach((r) => { S.eff[r.team] = r; }); }
      else if (sp === 'xg') S.xg = rows;
      else if (sp === 'top') S.top = rows;
      else if (sp === 'topnfl') S.topNfl = rows;
      else if (sp === 'topncaaf') S.topNcaaf = rows;
      else if (sp === 'topnba') S.topNba = rows;
      else if (sp === 'value') S.value = rows;
      else if (sp === 'gpicks') S.gpicks = rows;
      else if (sp === 'parlays') S.parlays = Array.isArray(rows) ? rows : [];
      else if (sp === 'btsum') S.btsum = rows;
      else if (sp === 'slog') S.slog = Array.isArray(rows) ? rows : [];
      else if (sp === 'bpi') { S.bpi = {}; rows.forEach((r) => { S.bpi[String(r.game_id)] = { h: +r.home_pct, a: +r.away_pct }; }); }
      else if (sp === 'dimers') {
        // Dimers.com's free per-game win probabilities (scraped - no public API), shown as an outside reference only, never blended into the model
        S.dimers = perSp(() => ({}));
        rows.forEach((r) => {
          const D = S.dimers[r.sport]; if (!D || !r.home || !r.away) return;
          D[K.normName(r.home)] = { pct: +r.home_pct }; D[K.normName(r.away)] = { pct: +r.away_pct };
        });
      }
      else if (sp === 'dk') {
        // DraftKings props: one-sided "X or more" and anytime odds, plus each player's main over/under line
        S.dk = perSp(() => ({ ms: {}, ladder: {}, ou: {} }));
        rows.forEach((r) => {
          const D = S.dk[r.sport]; if (!D) return; const gid = String(r.game_id), aid = String(r.athlete_id);
          if (r.kind === 'ou') { if (r.line !== '') D.ou[gid + '|' + aid + '|' + r.key] = +r.line; return; }
          const ms = r.kind === 'any' ? 'any' : +r.line; const k = gid + '|' + aid + '|' + r.key + '|' + ms;
          if (r.odds !== '' && r.odds != null) { D.ms[k] = +String(r.odds).replace('+', ''); if (ms !== 'any') { const lk = gid + '|' + aid + '|' + r.key; (D.ladder[lk] = D.ladder[lk] || []).push(ms); } }
        });
      }
      else if (sp === 'teams') rows.forEach((r) => { if (S.colors[r.sport]) S.colors[r.sport][r.name] = r; });
      else raw[sp][t] = rows;
    });
    S.raw = raw;
    // upcoming slate: drop games from earlier days (Eastern) and any game that already has a final score
    const today = dayKey(new Date().toISOString());
    for (const sp of SPS) {
      S.M[sp] = K.buildSport(sp, raw[sp].games, raw[sp].team_games, raw[sp].player_games);
      const done = new Set(raw[sp].games.map((g) => String(g.game_id)));
      S.U[sp] = raw[sp].upcoming.filter((g) => dayKey(g.date) >= today && !done.has(String(g.game_id)));
    }
    // attach announced NHL starting goalies to upcoming games
    S.U.nhl.forEach((g) => {
      const m = gkRows.find((r) => r.home === g.home && r.away === g.away && r.date === dayKey(g.date));
      if (m) { g.home_goalie = m.home_goalie; g.home_goalie_status = m.home_status; g.away_goalie = m.away_goalie; g.away_goalie_status = m.away_status; }
    });
  }

  /* ---------- small UI parts ---------- */
  const abbr = (M, t) => M.abbr[t] || t;
  /* injuries and goalies */
  function injOf(sp, p) { const r = S.inj && S.inj[sp] && S.inj[sp][K.normName(p.name) + '|' + p.team]; return r && !/^active$/i.test(r.status) ? r : null; }
  function isOut(sp, p) { const r = injOf(sp, p); return !!r && /^(out|injured reserve|suspension|physically unable|non-football)/i.test(r.status); }
  function injShort(st) { st = String(st || ''); if (/^out/i.test(st)) return 'OUT'; if (/injured reserve/i.test(st)) return 'IR'; if (/doubtful/i.test(st)) return 'D'; if (/questionable/i.test(st)) return 'Q'; if (/day-to-day/i.test(st)) return 'DTD'; if (/suspension/i.test(st)) return 'SUSP'; return st.slice(0, 4).toUpperCase(); }
  function injTag(sp, p) { const r = injOf(sp, p); if (!r) return ''; return ' <em class="inj ' + (isOut(sp, p) ? 'out' : 'q') + '" title="' + esc(r.status + ': ' + r.comment) + '">' + esc(injShort(r.status)) + '</em>'; }
  function starterFor(g, team) { // announced starting goalie for a team in an upcoming NHL game
    if (!g) return null;
    if (team === g.home && g.home_goalie) return { name: g.home_goalie, status: g.home_goalie_status || '' };
    if (team === g.away && g.away_goalie) return { name: g.away_goalie, status: g.away_goalie_status || '' };
    return null;
  }
  // Dec 20 (Keith): one number for props on both tabs. Tested on 34 days of saved DraftKings prices (54,653 NHL/NBA props):
  // the "N+" price less DraftKings' cut beat this model (NHL shots: when the price said 12+ points more than the model,
  // the price said 63%, the model 46%, and 64% hit). Same math as the Live props "Most likely" list (logit shift 0.18).
  const DKCUT = 0.18;
  function pxChance(am) { const p = K.amToProb(am); return p == null || !(p > 0 && p < 1) ? null : 1 / (1 + Math.exp(-(Math.log(p / (1 - p)) - DKCUT))); }
  function dkOdds(sp, gid, pid, key, ms) { const D = S.dk && S.dk[sp]; if (!D) return null; const v = D.ms[String(gid) + '|' + String(pid) + '|' + key + '|' + (ms == null ? 'any' : ms)]; return v == null || isNaN(v) ? null : v; }
  function dkLine(sp, gid, pid, key) { const D = S.dk && S.dk[sp]; if (!D) return null; const v = D.ou[String(gid) + '|' + String(pid) + '|' + key]; return v == null ? null : v; }
  function dkLadder(sp, gid, pid, key) { const D = S.dk && S.dk[sp]; return (D && D.ladder[String(gid) + '|' + String(pid) + '|' + key]) || []; }
  function goalieLine(g) {
    if (!g || !(g.home_goalie || g.away_goalie)) return '';
    const one = (n, s) => n ? '<b>' + esc(n) + '</b> <em class="inj ' + (/confirm/i.test(s) ? 'st' : 'q') + '">' + esc(/confirm/i.test(s) ? 'Confirmed' : (s || 'Projected')) + '</em>' : 'TBD';
    return '<div class="g-goalies"><span class="k">Goalies</span>' + one(g.away_goalie, g.away_goalie_status) + '<i>vs</i>' + one(g.home_goalie, g.home_goalie_status) + '</div>';
  }
  function goalieExcluded(g, p) { const s = starterFor(g, p.team); return !!s && K.normName(s.name) !== K.normName(p.name); }
  function hexOk(h) { return /^[0-9a-f]{6}$/i.test(String(h || '')); }
  function lum(h) { const n = parseInt(h, 16); const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
  function badge(M, team, sm) { // team-colour abbreviation badge (no logos)
    const c = (S.colors && S.colors[M.sp] && S.colors[M.sp][team]) || null;
    let style = '';
    const col = c ? String(c.color || '') : '', al = c ? String(c.alt || '') : '';
    if (hexOk(col)) {
      const alt = hexOk(al) && al.toLowerCase() !== col.toLowerCase() ? al : (lum(col) > 0.4 ? '0b1220' : 'ffffff');
      style = ' style="--tc:#' + col + ';--tt:' + (lum(col) > 0.45 ? '#0b1220' : '#ffffff') + ';--ta:#' + alt + '"';
    }
    return '<span class="mono' + (sm ? ' sm' : '') + '"' + style + '>' + esc(abbr(M, team)) + '</span>';
  }
  function probBar(M, gm) {
    const h = gm.homeWin, a = gm.awayWin;
    return '<div class="pbar" role="img" aria-label="Win probability: ' + esc(gm.away) + ' ' + pc(a) + ', ' + esc(gm.home) + ' ' + pc(h) + '">' +
      '<span class="seg away" style="width:' + (a * 100).toFixed(1) + '%"><b>' + esc(abbr(M, gm.away)) + ' ' + pc(a) + '</b></span>' +
      '<span class="seg home" style="width:' + (h * 100).toFixed(1) + '%"><b>' + pc(h) + ' ' + esc(abbr(M, gm.home)) + '</b></span></div>';
  }
  function fairOdds(p) {
    if (p < 0.02) return 'longer than +4900'; if (p > 0.98) return 'shorter than -4900';
    const a = K.probToAm(p); return a == null ? '-' : (a > 0 ? '+' + a : String(a));
  }
  const topScorers = (M, gm) => K.topScorers(M, gm, isOut);   // Dec 19: shared with model.js

  /* ---------- Slate ---------- */
  function lean(gm) { // model on its own vs the market, in win-probability points
    if (gm.sp === 'ncaaf') return null;   // college: the Nov 13 test showed ratings alone (log-loss .74) far worse than the closing line (.57), so a gap there is noise, not a lead
    if (gm.sp === 'nba') return null;   // NBA: same story on Dec 11 (ratings alone .637, closing line .617)
    if (gm.mktHomeWin == null) return null;
    const d = gm.modelHomeWin - gm.mktHomeWin;
    return { team: d > 0 ? gm.home : gm.away, pts: Math.abs(d) * 100 };
  }
  function lineTags(M, g, gm) {
    const t = []; const f = (v) => (v > 0 ? '+' : '') + v;
    if (PT(M.sp)) { if (g.spread_detail) t.push(g.spread_detail); }
    else if (g.home_ml !== '' && g.away_ml !== '') { t.push(abbr(M, gm.away) + ' ' + f(g.away_ml)); t.push(abbr(M, gm.home) + ' ' + f(g.home_ml)); }
    if (g.over_under !== '') t.push('O/U ' + g.over_under);
    if (!t.length) t.push('No line yet');
    return t.map((x) => '<span class="tag">' + esc(x) + '</span>').join('');
  }
  function teamRow(M, team, p, fav) {
    return '<div class="trow' + (fav ? ' fav' : '') + '">' + badge(M, team) + '<span class="tn">' + esc(team) + '</span><span class="tp">' + pc(p) + '</span></div>';
  }
  function renderSlate() {
    const M = S.M[S.sp]; const up = S.U[S.sp].slice().sort((a, b) => (a.date < b.date ? -1 : 1));
    const models = up.slice(0, S.sp === 'ncaaf' ? 40 : FB(S.sp) ? 16 : 40).map((g) => { const gm = K.gameModel(M, g); return { g, gm, ln: lean(gm) }; });
    let h = '<div class="hero"><h2>' + ('The ' + SPN[S.sp] + ' board') + '<span>Win chances, projections and likely scorers</span></h2><div class="pills"><span class="pillc"><i class="dot" aria-hidden="true"></i><b>' + models.length + '</b> games on the board</span><span class="pillc">Model and market, blended</span></div></div>' +
      '<p class="lede">Tap a game to test a bet in the Bet Lab, or tap any button or player to add it to your parlay.</p>';
    if (!models.length) return h + '<p class="empty">No upcoming games are on the schedule right now.</p>';
    const edges = models.filter((x) => x.ln && x.ln.pts >= 4).sort((a, b) => b.ln.pts - a.ln.pts).slice(0, 3);
    if (edges.length) {
      h += '<div class="sec-h"><span class="redpill">Model vs market</span><h2>Where the model disagrees</h2><span class="sub">The market is usually sharper, so treat these as leads to research, not picks.</span></div><div class="edges">' + edges.map(({ g, gm, ln }) => {
        const mk = ln.team === gm.home ? gm.mktHomeWin : 1 - gm.mktHomeWin; const md = ln.team === gm.home ? gm.modelHomeWin : 1 - gm.modelHomeWin;
        return '<article class="card edge" data-game="' + esc(g.game_id) + '" tabindex="0" role="button" aria-label="Open ' + esc(g.away) + ' at ' + esc(g.home) + ' in Bet Lab"><span class="e-m">' + esc(abbr(M, gm.away)) + ' at ' + esc(abbr(M, gm.home)) + ' &middot; ' + esc(fmtET.format(new Date(g.date))) + ' ET</span><span class="e-t">Model leans ' + esc(ln.team) + '</span><span class="e-n">The model alone gives them <b>' + pc(md) + '</b> to win, against ' + pc(mk) + ' in the market: a ' + ln.pts.toFixed(1) + '-point gap.</span></article>';
      }).join('') + '</div>';
    }
    const days = {}; models.forEach((x) => { (days[dayKey(x.g.date)] = days[dayKey(x.g.date)] || []).push(x); });
    for (const d of Object.keys(days)) {
      h += '<h2 class="day">' + esc(fmtDay.format(new Date(days[d][0].g.date))) + '</h2><div class="cards">';
      for (const { g, gm, ln } of days[d]) {
        const sc = topScorers(M, gm); const favHome = gm.homeWin >= 0.5;
        const proj = PT(M.sp) ? (esc(abbr(M, gm.away)) + ' ' + gm.asB.toFixed(1) + ' &ndash; ' + esc(abbr(M, gm.home)) + ' ' + gm.hsB.toFixed(1)) : (esc(abbr(M, gm.away)) + ' ' + gm.la.toFixed(2) + ' &ndash; ' + esc(abbr(M, gm.home)) + ' ' + gm.lh.toFixed(2));
        const val = ln && ln.pts >= 4 ? '<div class="value">Model leans ' + esc(ln.team) + ' by ' + ln.pts.toFixed(1) + ' points vs the market</div>' : '';
        h += '<article class="card game" data-game="' + esc(g.game_id) + '" tabindex="0" role="button" aria-label="Open ' + esc(g.away) + ' at ' + esc(g.home) + ' in Bet Lab">' +
          '<div class="g-top"><span class="g-time">' + esc(fmtTime.format(new Date(g.date))) + ' ET</span><span class="g-lines">' + lineTags(M, g, gm) + '</span></div>' +
          teamRow(M, gm.away, gm.awayWin, !favHome) + teamRow(M, gm.home, gm.homeWin, favHome) + goalieLine(g) +
          '<div class="split' + (favHome ? '' : ' away-fav') + '" aria-hidden="true"><span class="a" style="width:' + (gm.awayWin * 100).toFixed(1) + '%"></span><span class="h" style="width:' + (gm.homeWin * 100).toFixed(1) + '%"></span></div>' +
          '<div class="g-proj"><span>Projected <b>' + proj + '</b></span><span>Total <b>' + gm.total.toFixed(1) + '</b></span></div>' + val +
          '<div class="g-sc"><span class="k">' + LEAD(M.sp).h + ' &middot; tap to add</span>' + sc.map((s) => '<button type="button" class="chip addchip" data-add="prop" data-sp="' + M.sp + '" data-game="' + esc(g.game_id) + '" data-pid="' + esc(s.p.id) + '" ' + leadAttrs(M.sp) + ' aria-label="Add ' + esc(s.p.name) + ' to parlay">' + esc(s.p.name) + ' <b>' + pc(s.pr) + '</b><i aria-hidden="true">+</i></button>').join('') + '</div>' +
          '<div class="g-add"><span class="k">Add to parlay</span>' +
          addBtn('data-add="win" data-sp="' + M.sp + '" data-game="' + esc(g.game_id) + '" data-team="' + esc(gm.away) + '"', esc(abbr(M, gm.away)) + ' win ' + pc(gm.awayWin)) +
          addBtn('data-add="win" data-sp="' + M.sp + '" data-game="' + esc(g.game_id) + '" data-team="' + esc(gm.home) + '"', esc(abbr(M, gm.home)) + ' win ' + pc(gm.homeWin)) +
          (g.over_under !== '' && GAMEBETS(M.sp).includes('total') ? addBtn('data-add="total" data-sp="' + M.sp + '" data-game="' + esc(g.game_id) + '" data-side="over" data-line="' + esc(g.over_under) + '"', 'Over ' + esc(g.over_under)) + addBtn('data-add="total" data-sp="' + M.sp + '" data-game="' + esc(g.game_id) + '" data-side="under" data-line="' + esc(g.over_under) + '"', 'Under ' + esc(g.over_under)) : '') +
          '</div></article>';
      }
      h += '</div>';
    }
    return h;
  }

  /* ---------- Bet Lab ---------- */
  function labDefaults() {
    const M = S.M[S.sp]; const up = S.U[S.sp].slice().sort((a, b) => (a.date < b.date ? -1 : 1));
    const g = up[0];
    return { gameId: g ? g.game_id : 'custom', home: g ? g.home : M.teams[0].name, away: g ? g.away : M.teams[1].name, btype: 'win', team: g ? g.home : '', line: '', side: 'over', odds: '', ptype: LEAD(M.sp).key, pteam: '', pid: '', pside: 'over', pline: LEAD(M.sp).line || 0.5, podds: '' };
  }
  function usage(sp, p) { // how involved a player is: used to put the busiest players first
    const rows = K.eligibleRows(sp, p);
    return rows.reduce((s, r) => s + (FB(sp) ? (r.rush_att || 0) + K.tgtOf(r) + (r.pass_att || 0) * 0.5 : sp === 'nba' ? (r.min || 0) : (r.shots || 0) + (r.saves || 0) * 0.2), 0);
  }
  function labGame() { // build game object for the model
    const L = S.lab[S.sp], M = S.M[S.sp];
    const up = S.U[S.sp].find((g) => g.game_id === L.gameId);
    if (up) return Object.assign({}, up);
    return { home: L.home, away: L.away, spread_detail: '', over_under: '', home_ml: '', away_ml: '' };
  }
  function opt(v, label, sel) { return '<option value="' + esc(v) + '"' + (sel ? ' selected' : '') + '>' + esc(label) + '</option>'; }
  function bpiLine(g, gm) {
    const b = S.bpi && g && S.bpi[String(g.game_id)]; if (!b || !(b.h > 0)) return null;
    return 'ESPN BPI (the power-index model from ESPN, a separate outside number - not blended in here): ' + gm.home + ' ' + b.h.toFixed(1) + '%, ' + gm.away + ' ' + b.a.toFixed(1) + '% to win.';
  }
  function dimersLine(sp, gm) {
    const D = S.dimers && S.dimers[sp]; if (!D) return null;
    const h = D[K.normName(gm.home)], a = D[K.normName(gm.away)];
    if (!h || !a) return null;
    return 'Dimers.com (their free picks page, a separate outside model - not blended in here): ' + gm.home + ' ' + h.pct.toFixed(1) + '%, ' + gm.away + ' ' + a.pct.toFixed(1) + '% to win.';
  }
  function renderLab() {
    const sp = S.sp, M = S.M[sp]; if (!S.lab[sp]) S.lab[sp] = labDefaults(); const L = S.lab[sp];
    const up = S.U[sp].slice().sort((a, b) => (a.date < b.date ? -1 : 1));
    const g = labGame(); L.home = g.home; L.away = g.away;
    if (L.team !== L.home && L.team !== L.away) L.team = L.home;
    if (L.pteam !== L.home && L.pteam !== L.away) L.pteam = L.home;
    const gm = K.gameModel(M, g);
    let h = '<div class="lab">';
    h += '<section class="card"><h2><span class="step">1</span>Pick the game</h2><label class="f">Game<select id="lab-game">' + up.map((u) => opt(u.game_id, u.away + ' at ' + u.home + ' - ' + fmtShort.format(new Date(u.date)), u.game_id === L.gameId)).join('') + opt('custom', 'Any matchup (choose teams)', L.gameId === 'custom') + '</select></label>';
    if (L.gameId === 'custom') {
      const names = M.teams.map((t) => t.name).sort();
      h += '<div class="row2"><label class="f">Away<select id="lab-away">' + names.map((n) => opt(n, n, n === L.away)).join('') + '</select></label><label class="f">Home<select id="lab-home">' + names.map((n) => opt(n, n, n === L.home)).join('') + '</select></label></div>';
    }
    const labLines = K.gameReasoning(M, gm); const dl = dimersLine(sp, gm); if (dl) labLines.push(dl); const bl = bpiLine(g, gm); if (bl) labLines.push(bl);
    h += '<div class="lab-game">' + probBar(M, gm) + '<ul class="why">' + labLines.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul></div></section>';

    h += '<section class="card"><h2><span class="step">2</span>Game bet</h2><div class="row3"><label class="f">Bet<select id="lab-btype">' + [['win', 'Team to win'], ['spread', PT(sp) ? 'Point spread' : 'Puck line'], ['total', 'Total goals/points']].filter(([k]) => GAMEBETS(sp).includes(k)).map(([k, l]) => opt(k, l, L.btype === k)).join('') + '</select></label>';
    if (L.btype !== 'total') h += '<label class="f">Team<select id="lab-team">' + [L.home, L.away].map((t) => opt(t, t, t === L.team)).join('') + '</select></label>'; else h += '<label class="f">Side<select id="lab-side">' + opt('over', 'Over', L.side === 'over') + opt('under', 'Under', L.side === 'under') + '</select></label>';
    if (L.btype !== 'win') h += '<label class="f">Line<input id="lab-line" type="number" step="0.5" inputmode="decimal" value="' + esc(L.line) + '" placeholder="' + (L.btype === 'total' ? (sp === 'nba' ? 'e.g. 225.5' : sp === 'nhl' ? 'e.g. 6.5' : 'e.g. 45.5') : sp === 'nhl' ? 'e.g. -1.5' : 'e.g. -3.5') + '"></label>';
    h += '<label class="f">Your odds (optional)<input id="lab-odds" type="number" step="1" inputmode="numeric" value="' + esc(L.odds) + '" placeholder="e.g. -110"></label></div><div id="lab-res"></div>' + (sp === 'nba' ? '<p class="note">NBA spreads and totals are left out: in a test on this season\'s games, chances for them were no better than a coin flip.</p>' : '') + '</section>';

    // player props
    const players = Object.values(M.players).filter((p) => p.team === L.pteam && (sp === 'nhl' || K.eligibleRows(sp, p).length)).sort((a, b) => (usage(sp, b) - usage(sp, a)) || (a.name < b.name ? -1 : 1));
    const pk = Object.keys(K.PROPS[sp]);
    if (!pk.includes(L.ptype)) L.ptype = pk[0];
    const relevant = players.filter((p) => { const k = L.ptype; if (sp === 'nhl') return k === 'saves' ? p.pos === 'G' : p.pos !== 'G'; const r = K.eligibleRows(sp, p); if (k === 'pass_yds' || k === 'pass_td') return r.some((x) => x.pass_att > 0); if (k === 'rec_yds' || k === 'rec') return r.some((x) => K.tgtOf(x) > 0); if (k === 'rush_yds') return r.some((x) => x.rush_att > 0); return true; });
    if (!relevant.find((p) => p.id === L.pid)) L.pid = relevant[0] ? relevant[0].id : '';
    const def = K.PROPS[sp][L.ptype];
    h += '<section class="card"><h2><span class="step">3</span>Player prop</h2><div class="row3"><label class="f">Team<select id="lab-pteam">' + [L.home, L.away].map((t) => opt(t, t, t === L.pteam)).join('') + '</select></label>' +
      '<label class="f">Prop<select id="lab-ptype">' + pk.map((k) => opt(k, K.PROPS[sp][k].short || K.PROPS[sp][k].label, k === L.ptype)).join('') + '</select></label>' +
      '<label class="f">Player<select id="lab-pid">' + relevant.map((p) => { const ij = injOf(sp, p); const ex = L.ptype === 'saves' && goalieExcluded(g, p); return opt(p.id, p.name + (p.pos ? ' (' + p.pos + ')' : '') + (ij ? ' - ' + injShort(ij.status) : '') + (ex ? ' - not starting' : ''), p.id === L.pid); }).join('') + '</select></label>';
    if (!def.anytime) h += '<label class="f">Side<select id="lab-pside">' + opt('over', 'Over', L.pside === 'over') + opt('under', 'Under', L.pside === 'under') + '</select></label><label class="f">Line<input id="lab-pline" type="number" step="0.5" inputmode="decimal" value="' + esc(L.pline) + '"></label>';
    h += '<label class="f">Your odds (optional)<input id="lab-podds" type="number" step="1" inputmode="numeric" value="' + esc(L.podds) + '" placeholder="e.g. +150"></label></div><div id="lab-pres"></div></section></div>';
    return h;
  }

  function evText(p, push, odds) {
    const imp = K.amToProb(odds); if (!imp) return '';
    const o = +odds; const win = o > 0 ? o : 10000 / -o; const ev = p * win - (1 - p - (push || 0)) * 100;
    const edge = p - imp;
    return '<div class="ev ' + (edge >= 0 ? 'pos' : 'neg') + '">Your odds ' + (o > 0 ? '+' : '') + o + ' imply ' + pc(imp, 1) + '. The estimate is ' + (edge >= 0 ? 'above' : 'below') + ' that by ' + Math.abs(edge * 100).toFixed(1) + ' points, about ' + (ev >= 0 ? '+' : '-') + '$' + Math.abs(ev).toFixed(0) + ' per $100 if the estimate is right.</div>';
  }
  function resultCard(title, r, odds, why, note) {
    if (r.p == null || isNaN(r.p)) return '<p class="empty">Enter a line to see the probability.</p>';
    const imp = K.amToProb(odds); const e = imp ? r.p - imp : null;
    const verdict = e == null ? '' : (e >= 0.02 ? '<span class="verdict pos">Value</span>' : e <= -0.02 ? '<span class="verdict neg">Overpriced</span>' : '<span class="verdict mid">Fair price</span>');
    return '<div class="res"><div class="res-h"><div class="big">' + pc(r.p, 1) + '</div><div class="res-t"><b>' + esc(title) + '</b><span>Fair odds ' + fairOdds(r.p) + (r.push > 0.001 ? ' &middot; push chance ' + pc(r.push, 1) : '') + '</span></div>' + verdict + '</div>' +
      '<div class="meter"><span style="width:' + (r.p * 100).toFixed(1) + '%"></span></div>' + evText(r.p, r.push, odds) +
      '<ul class="why">' + why.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>' + (note ? '<p class="note">' + esc(note) + '</p>' : '') + '</div>';
  }
  function logBars(M, p, key) {
    const rows = K.eligibleRows(M.sp, p).slice(0, 10).reverse(); if (!rows.length) return '';
    const vals = rows.map((r) => K.statVal(M.sp, key, r)); const mx = Math.max(1, ...vals);
    return '<div class="log" aria-label="Last games">' + rows.map((r, i) => '<div class="lb"><span class="bar" style="height:' + Math.max(3, vals[i] / mx * 44).toFixed(0) + 'px"></span><b>' + (Number.isInteger(vals[i]) ? vals[i] : vals[i].toFixed(1)) + '</b><i>' + esc(fmtShort.format(new Date(r.date))) + '</i></div>').join('') + '</div>';
  }
  function updateLabResults() {
    const sp = S.sp, M = S.M[sp], L = S.lab[sp]; if (!L) return; const g = labGame(); const gm = K.gameModel(M, g);
    const box = $('#lab-res'), pbox = $('#lab-pres');
    if (box) {
      let r, title, why = [], note = '';
      if (L.btype === 'win') {
        r = K.betProb(M, gm, { type: 'win', team: L.team }); title = L.team + ' to win';
        why = [L.team + ' win chance ' + pc(r.p, 1) + ' after blending the model with the betting market (when a line exists). The breakdown is in step 1.'];
      } else if (L.btype === 'spread') {
        const line = parseFloat(L.line); if (isNaN(line)) r = { p: null }; else {
          r = K.betProb(M, gm, { type: 'spread', team: L.team, line }); title = L.team + ' ' + (line > 0 ? '+' : '') + line;
          const m = L.team === gm.home ? gm.margin : -gm.margin;
          why = PT(sp) ? ['Projected margin for ' + L.team + ': ' + (m >= 0 ? '+' : '') + m.toFixed(1) + ' points, with game-to-game spread of about ' + gm.sdMargin.toFixed(1) + '. To cover ' + (line > 0 ? '+' : '') + line + ' they need to finish ' + (-line >= 0 ? 'ahead by more than ' + (-line) : 'no worse than ' + (-line)) + '.'] :
            ['Hockey margins are small. The puck line uses the full goal distribution for both teams, with overtime and shootout decided by one goal.'];
        }
      } else {
        const line = parseFloat(L.line); if (isNaN(line)) r = { p: null }; else {
          r = K.betProb(M, gm, { type: 'total', side: L.side, line }); title = (L.side === 'over' ? 'Over ' : 'Under ') + line;
          why = ['Projected total ' + gm.total.toFixed(1) + (gm.mktTotal != null ? ' (market ' + gm.mktTotal + ')' : '') + (PT(sp) ? ' with spread of about ' + gm.sdTotal.toFixed(1) + ' points.' : ', built from each team\'s expected goals.')];
        }
      }
      note = 'Built from this season\'s results, blended with the betting market' + (sp === 'nhl' ? ' and adjusted for announced starting goalies' : '') + (sp === 'nba' ? '. Late scratches and rest days are not in the model.' : '. Weather and late lineup news are not in the model.');
      box.innerHTML = resultCard(title || '', r, L.odds, why, note) + (r && r.p != null && !isNaN(r.p) ? addBtn('data-add="lab"', '+ Add this bet to your parlay', 'wide') : '');
    }
    if (pbox) {
      const p = M.players[L.pid];
      if (!p) pbox.innerHTML = '<p class="empty">No players found for that selection.</p>'; else {
        const def = K.PROPS[sp][L.ptype]; const line = def.anytime ? 0.5 : parseFloat(L.pline);
        if (isNaN(line)) pbox.innerHTML = '<p class="empty">Enter a line.</p>'; else {
          const r = K.propProb(M, p, L.ptype, L.pside, line, gm);
          const title = def.anytime ? p.name + ' ' + def.label.toLowerCase() : p.name + ' ' + (L.pside === 'over' ? 'over ' : 'under ') + line + ' ' + def.label.toLowerCase();
          const ij = injOf(sp, p); const why = r.why.slice();
          if (ij) why.unshift('Injury report: ' + ij.status + '. ' + ij.comment);
          if (L.ptype === 'saves') { const s = starterFor(g, p.team); if (s) why.unshift(K.normName(s.name) === K.normName(p.name) ? p.name + ' is the ' + (s.status || 'projected').toLowerCase() + ' starter.' : s.name + ' (' + (s.status || 'projected').toLowerCase() + ') is starting, not ' + p.name + ', so this prop would not apply.'); }
          pbox.innerHTML = resultCard(title, r, L.podds, why, r.low ? 'Small sample: ' + r.n + ' game' + (r.n === 1 ? '' : 's') + ' played. Treat this as rough.' : 'Role changes and late lineup news are not in the model.') + addBtn('data-add="labprop"', '+ Add this prop to your parlay', 'wide') + logBars(M, p, L.ptype);
        }
      }
    }
  }

  /* ---------- Parlay builder ---------- */
  const amToDec = (o) => { o = +o; if (!o) return null; return o > 0 ? 1 + o / 100 : 1 + 100 / -o; };
  const decToAm = (d) => (d >= 2 ? Math.round((d - 1) * 100) : Math.round(-100 / (d - 1)));
  const fmtAm = (a) => (a > 0 ? '+' + a : String(a));
  function saveParlay() { store.set('ss-parlay', JSON.stringify(S.parlay)); }
  function loadParlay() { try { const x = JSON.parse(store.get('ss-parlay') || '[]'); S.parlay = Array.isArray(x) ? x.filter((l) => l && typeof l.p === 'number') : []; } catch (e) { S.parlay = []; } }
  function findGame(sp, gameId, home, away) {
    const g = S.U[sp].find((x) => x.game_id === gameId);
    return g ? Object.assign({}, g) : { game_id: gameId, home, away, spread_detail: '', over_under: '', home_ml: '', away_ml: '', date: '' };
  }
  function makeLeg(spec) {
    const sp = spec.sp, M = S.M[sp]; const g = findGame(sp, spec.gameId, spec.home, spec.away); const gm = K.gameModel(M, g);
    const leg = { sp, gameId: spec.gameId, matchup: abbr(M, g.away) + ' @ ' + abbr(M, g.home), date: g.date || '', odds: spec.odds || '' };
    const sgn = (v) => (v > 0 ? '+' : '') + v;
    if (spec.kind === 'win') {
      leg.p = K.betProb(M, gm, { type: 'win', team: spec.team }).p; leg.label = spec.team + ' to win';
      if (!leg.odds) { const ml = spec.team === g.home ? g.home_ml : g.away_ml; if (ml !== '' && ml != null) leg.odds = String(ml); }
      leg.id = sp + '|' + spec.gameId + '|win|' + spec.team;
    } else if (spec.kind === 'spread') {
      leg.p = K.betProb(M, gm, { type: 'spread', team: spec.team, line: spec.line }).p; leg.label = spec.team + ' ' + sgn(spec.line);
      leg.id = sp + '|' + spec.gameId + '|spread|' + spec.team + '|' + spec.line; if (!leg.odds) leg.odds = '-110';
    } else if (spec.kind === 'total') {
      leg.p = K.betProb(M, gm, { type: 'total', side: spec.side, line: spec.line }).p; leg.label = (spec.side === 'over' ? 'Over ' : 'Under ') + spec.line + ' total ' + (PT(sp) ? 'points' : 'goals');
      leg.id = sp + '|' + spec.gameId + '|total|' + spec.side + '|' + spec.line; if (!leg.odds) leg.odds = '-110';
    } else {
      const p = M.players[spec.pid]; if (!p) return null; const def = K.PROPS[sp][spec.key];
      const line = def.anytime ? 0.5 : spec.line; const r = K.propProb(M, p, spec.key, spec.side || 'over', line, gm);
      leg.p = r.p; leg.label = def.anytime ? p.name + ' ' + def.label.toLowerCase() : (spec.ms != null ? p.name + ' ' + spec.ms + '+ ' + def.label.toLowerCase() : p.name + ' ' + (spec.side === 'under' ? 'under ' : 'over ') + line + ' ' + def.label.toLowerCase());
      leg.id = sp + '|' + spec.gameId + '|prop|' + spec.pid + '|' + spec.key + '|' + (spec.side || 'over') + '|' + line;
    }
    if (leg.p == null || isNaN(leg.p)) return null;
    return leg;
  }
  function addLeg(spec) {
    const leg = makeLeg(spec); if (!leg) return false;
    if (S.parlay.some((l) => l.id === leg.id)) { flash('That leg is already in your parlay.'); return false; }
    if (S.parlay.length >= 12) { flash('A parlay can hold up to 12 legs here.'); return false; }
    S.parlay.push(leg); saveParlay(); flash('Added: ' + leg.label); return true;
  }
  function parlayMath(legs) {
    const p = legs.reduce((s, l) => s * l.p, 1);
    const withOdds = legs.filter((l) => amToDec(l.odds));
    const dec = withOdds.length === legs.length && legs.length ? withOdds.reduce((s, l) => s * amToDec(l.odds), 1) : null;
    const games = {}; legs.forEach((l) => { games[l.gameId] = (games[l.gameId] || 0) + 1; });
    const sameGame = Object.values(games).some((n) => n > 1);
    return { p, dec, sameGame };
  }
  function flash(msg) {
    const el = $('#toast'); if (!el) return; el.textContent = msg; el.hidden = false; el.classList.remove('show'); void el.offsetWidth; el.classList.add('show');
    clearTimeout(flash.t); flash.t = setTimeout(() => { el.hidden = true; }, 2200);
  }
  function renderSlip() {
    const el = $('#slip'); if (!el) return;
    const n = S.parlay.length; el.hidden = !n || S.tab === 'parlay'; document.body.classList.toggle('has-slip', !el.hidden);
    if (!n) return;
    const m = parlayMath(S.parlay);
    el.innerHTML = '<div class="wrap slip-in"><div class="slip-t"><b>' + n + '-leg parlay</b><span>Chance ' + pc(m.p, 1) + ' &middot; fair odds ' + fairOdds(m.p) + '</span></div><button type="button" class="btn" data-tab="parlay">View parlay</button></div>';
  }
  function addBtn(attrs, label, cls) { return '<button type="button" class="add ' + (cls || '') + '" ' + attrs + '>' + label + '</button>'; }
  function legSuggestions() { return K.suggest(S.M[S.sp], S.U[S.sp], { isOut }); }   // Dec 19: the logic lives in model.js, shared with the record and the daily log
  function renderParlay() {
    const legs = S.parlay; let h = '<div class="lab">';
    h += '<section class="card"><div class="pl-head"><h2>Your parlay</h2>' + (legs.length ? '<button type="button" class="btn ghost" id="pl-clear">Clear all</button>' : '') + '</div>';
    if (!legs.length) h += '<p class="empty">No legs yet. Add them from the game cards on the Slate, from Bet Lab results, or from the suggestions here.</p>';
    else {
      h += '<ol class="legs">' + legs.map((l, i) => '<li class="leg"><span class="sport-tag">' + l.sp.toUpperCase() + '</span><div class="leg-m"><b>' + esc(l.label) + '</b><span>' + esc(l.matchup) + (l.date ? ' &middot; ' + esc(fmtET.format(new Date(l.date))) + ' ET' : '') + '</span></div><div class="leg-p">' + pc(l.p) + '<span>fair ' + fairOdds(l.p) + '</span></div><label class="leg-o"><span>Odds</span><input type="number" inputmode="numeric" step="1" data-leg-odds="' + i + '" value="' + esc(l.odds) + '" placeholder="-110" aria-label="Odds for ' + esc(l.label) + '"></label><button type="button" class="rm" data-rm="' + i + '" aria-label="Remove ' + esc(l.label) + '">&times;</button></li>').join('') + '</ol>';
    }
    h += '</section>';
    h += '<section class="card"><h2>Combined chance</h2><div id="pl-sum"></div></section>';
    const sg = legSuggestions();
    const nm = SPN[S.sp];
    h += '<section class="card"><h2>Suggested legs (' + nm + ')</h2><p class="note" style="margin-top:0">The model\'s most likely outcomes on the upcoming slate. Even strong legs compound: three 70% legs all hit only about 34% of the time.</p>' +
      '<h3 class="mini">Most likely winners</h3><ul class="sugg">' + sg.wins.map((w) => '<li><div><b>' + esc(w.team) + ' to win</b><span>' + esc(abbr(S.M[S.sp], w.g.away)) + ' @ ' + esc(abbr(S.M[S.sp], w.g.home)) + ' &middot; ' + esc(fmtET.format(new Date(w.g.date))) + '</span></div><em>' + pc(w.p) + '</em>' + addBtn('data-add="win" data-sp="' + S.sp + '" data-game="' + esc(w.g.game_id) + '" data-team="' + esc(w.team) + '"', '+ Add') + '</li>').join('') + '</ul>' +
      '<h3 class="mini">' + LEAD(S.sp).h + '</h3><ul class="sugg">' + sg.scorers.map((s) => '<li><div><b>' + esc(s.p.name) + '</b><span>' + esc(abbr(S.M[S.sp], s.p.team)) + ' &middot; ' + esc(abbr(S.M[S.sp], s.g.away)) + ' @ ' + esc(abbr(S.M[S.sp], s.g.home)) + '</span></div><em>' + pc(s.pr) + '</em>' + addBtn('data-add="prop" data-sp="' + S.sp + '" data-game="' + esc(s.g.game_id) + '" data-pid="' + esc(s.p.id) + '" ' + leadAttrs(S.sp), '+ Add') + '</li>').join('') + '</ul>' +
      (sg.yards || []).filter((Y) => Y.list.length).map((Y) => '<h3 class="mini">' + esc(Y.h) + '</h3><ul class="sugg">' + Y.list.map((s) => '<li><div><b>' + esc(s.p.name) + '</b><span>' + esc(abbr(S.M[S.sp], s.p.team)) + ' &middot; ' + esc(abbr(S.M[S.sp], s.g.away)) + ' @ ' + esc(abbr(S.M[S.sp], s.g.home)) + '</span></div><em>' + pc(s.pr) + '</em>' + addBtn('data-add="prop" data-sp="' + S.sp + '" data-game="' + esc(s.g.game_id) + '" data-pid="' + esc(s.p.id) + '" data-key="' + Y.key + '" data-line="' + (Y.ms - 0.5) + '" data-ms="' + Y.ms + '"', '+ Add') + '</li>').join('') + '</ul>').join('') + '</section>';
    return h + '</div>';
  }
  function updateParlaySummary() {
    const box = $('#pl-sum'); renderSlip(); if (!box) return;
    const legs = S.parlay; if (!legs.length) { box.innerHTML = '<p class="empty">Add at least one leg.</p>'; return; }
    const m = parlayMath(legs);
    const why = ['Combined chance = ' + legs.map((l) => pc(l.p)).join(' &times; ') + ' = ' + pc(m.p, 1) + '. This assumes the legs don\'t affect each other.'];
    let extra = '';
    if (m.dec) {
      const book = decToAm(m.dec); const imp = 1 / m.dec; const e = m.p - imp; const payout = 10 * m.dec;
      const verdict = e >= 0.02 ? '<span class="verdict pos">Value</span>' : e <= -0.02 ? '<span class="verdict neg">Overpriced</span>' : '<span class="verdict mid">Fair price</span>';
      extra = '<div class="pl-book"><div><span class="k">Parlay odds from your legs</span><b>' + fmtAm(book) + '</b></div><div><span class="k">Implied chance</span><b>' + pc(imp, 1) + '</b></div><div><span class="k">$10 pays</span><b>$' + payout.toFixed(2) + '</b></div>' + verdict + '</div>';
      why.push('Your legs\' odds multiply to ' + fmtAm(book) + ' (decimal ' + m.dec.toFixed(2) + '), which implies ' + pc(imp, 1) + '. The estimate is ' + (e >= 0 ? 'above' : 'below') + ' that by ' + Math.abs(e * 100).toFixed(1) + ' points.');
    } else why.push('Enter odds for every leg to see the parlay price, payout and whether it looks like value.');
    if (m.sameGame) why.push('Some legs come from the same game. Those outcomes are related (for example a team winning and its running back scoring), so the true combined chance can differ from this estimate.');
    box.innerHTML = '<div class="res" style="border:0;padding-top:0;margin-top:0"><div class="res-h"><div class="big">' + pc(m.p, 1) + '</div><div class="res-t"><b>' + legs.length + '-leg parlay hits</b><span>Fair odds ' + fairOdds(m.p) + '</span></div></div><div class="meter"><span style="width:' + Math.max(0.5, m.p * 100).toFixed(1) + '%"></span></div>' + extra + '<ul class="why">' + why.map((x) => '<li>' + x + '</li>').join('') + '</ul></div>';
  }

  /* ---------- Props board: every milestone prop on the upcoming slate ---------- */
  const MILESTONES = {
    nfl: [['atd', 'Anytime TD', [null]], ['rec_yds', 'Receiving yds', [25, 40, 60, 80, 100]], ['rec', 'Receptions', [3, 5, 7]], ['rush_yds', 'Rushing yds', [40, 60, 80, 100]], ['pass_yds', 'Passing yds', [200, 250, 300]], ['pass_td', 'Passing TDs', [2, 3]], ['rushrec_yds', 'Rush + rec yds', [50, 75, 100]]],
    nhl: [['atg', 'Anytime goal', [null]], ['points', 'Points', [1, 2]], ['shots', 'Shots on goal', [2, 3, 4]], ['saves', 'Goalie saves', [20, 25, 30]]],
    nba: [['pts', 'Points', [10, 15, 20, 25, 30]], ['reb', 'Rebounds', [4, 6, 8, 10]], ['ast', 'Assists', [4, 6, 8, 10]], ['threes', 'Threes', [1, 2, 3, 4]], ['pra', 'Pts + reb + ast', [20, 25, 30, 35, 40]]]
  };
  MILESTONES.ncaaf = MILESTONES.nfl;
  function propRelevant(sp, key, p, rows) {
    if (sp === 'nhl') return key === 'saves' ? p.pos === 'G' : p.pos !== 'G';
    const avg = (k) => rows.reduce((s, r) => s + (r[k] || 0), 0) / Math.max(1, rows.length);
    if (sp === 'nba') return avg('min') >= 15 && rows.reduce((s, r) => s + K.statVal(sp, key, r), 0) / Math.max(1, rows.length) >= { pts: 8, reb: 3, ast: 2, threes: 0.8, pra: 14 }[key];
    if (key === 'pass_yds' || key === 'pass_td') return avg('pass_att') >= 10;
    if (key === 'rec_yds' || key === 'rec') return rows.reduce((s, r) => s + K.tgtOf(r), 0) / Math.max(1, rows.length) >= 2;
    if (key === 'rush_yds') return avg('rush_att') >= 3;
    return avg('rush_att') + rows.reduce((s, r) => s + K.tgtOf(r), 0) / Math.max(1, rows.length) >= 2.5; // anytime TD, rush + rec
  }
  function upcomingSlice(sp) { return S.U[sp].slice().sort((a, b) => (a.date < b.date ? -1 : 1)).slice(0, sp === 'ncaaf' ? 60 : FB(sp) ? 16 : 30); }
  function gameBetRows(sp) { // moneyline, puck line / spread and totals for every upcoming game
    const M = S.M[sp]; const out = [];
    for (const g of upcomingSlice(sp)) {
      const gm = K.gameModel(M, g); const base = { kind: 'game', g, n: null, avg: null, hits: null };
      for (const team of [gm.away, gm.home]) {
        const r = K.betProb(M, gm, { type: 'win', team }); const ml = team === g.home ? g.home_ml : g.away_ml;
        out.push(Object.assign({}, base, { type: 'ml', typeLabel: 'Moneyline', team, who: team, bet: 'To win', prob: r.p, mkt: ml !== '' && ml != null ? +ml : null,
          add: 'data-add="win" data-sp="' + sp + '" data-game="' + esc(g.game_id) + '" data-team="' + esc(team) + '"' }));
      }
      if (!GAMEBETS(sp).includes('spread')) continue;
      const spreads = [];
      if (sp === 'nhl') { [gm.away, gm.home].forEach((team) => { spreads.push([team, -1.5], [team, 1.5]); }); }
      else if (gm.mktMargin != null) { [gm.away, gm.home].forEach((team) => { const l = team === gm.home ? -gm.mktMargin : gm.mktMargin; [l - 3, l, l + 3].forEach((x) => spreads.push([team, x])); }); }
      for (const [team, line] of spreads) {
        const r = K.betProb(M, gm, { type: 'spread', team, line });
        out.push(Object.assign({}, base, { type: 'spread', typeLabel: sp === 'nhl' ? 'Puck line' : 'Spread', team, who: team, bet: (sp === 'nhl' ? 'Puck line ' : 'Spread ') + (line > 0 ? '+' : '') + line, prob: r.p, mkt: null,
          add: 'data-add="spread" data-sp="' + sp + '" data-game="' + esc(g.game_id) + '" data-team="' + esc(team) + '" data-line="' + line + '"' }));
      }
      const mid = g.over_under !== '' && g.over_under != null ? +g.over_under : Math.round(gm.total * 2) / 2;
      const step = sp === 'nhl' ? 1 : sp === 'nba' ? 5 : 3;
      for (const line of [mid - step, mid, mid + step]) {
        for (const side of ['over', 'under']) {
          const r = K.betProb(M, gm, { type: 'total', side, line });
          out.push(Object.assign({}, base, { type: 'total', typeLabel: 'Total', team: null, who: 'Game total', bet: (side === 'over' ? 'Over ' : 'Under ') + line + (sp === 'nhl' ? ' goals' : ' points') + (line === mid && g.over_under !== '' ? ' (market)' : ''), prob: r.p, mkt: null,
            add: 'data-add="total" data-sp="' + sp + '" data-game="' + esc(g.game_id) + '" data-side="' + side + '" data-line="' + line + '"' }));
        }
      }
    }
    return out;
  }
  function propBetRows(sp) {
    const M = S.M[sp]; const out = [];
    for (const g of upcomingSlice(sp)) {
      const gm = K.gameModel(M, g);
      for (const p of Object.values(M.players)) {
        if (p.team !== g.home && p.team !== g.away) continue;
        const rows = K.eligibleRows(sp, p); if (rows.length < 2) continue;
        if (isOut(sp, p)) continue;
        const inj = injOf(sp, p);
        for (const [key, label, lines] of MILESTONES[sp]) {
          if (!propRelevant(sp, key, p, rows)) continue;
          if (key === 'saves' && goalieExcluded(g, p)) continue;
          const vals = rows.map((x) => K.statVal(sp, key, x)); const avg = K.mean(vals);
          // our standard milestones plus any DraftKings milestone with posted odds
          const msList = lines[0] == null ? [null] : Array.from(new Set(lines.concat(dkLadder(sp, g.game_id, p.id, key)))).sort((a, b) => a - b);
          const bookLine = dkLine(sp, g.game_id, p.id, key);
          for (const ms of msList) {
            const line = ms == null ? 0.5 : ms - 0.5; const r = K.propProb(M, p, key, 'over', line, gm);
            if (r.p == null || isNaN(r.p)) continue;
            const st = key === 'saves' ? starterFor(g, p.team) : null; const mkt = dkOdds(sp, g.game_id, p.id, key, ms), pxP = mkt != null ? pxChance(mkt) : null;
            out.push({ kind: 'prop', g, type: key, typeLabel: label, team: p.team, who: p.name, pos: p.pos, pl: p, inj, starter: st ? st.status || 'Projected' : null, bet: ms == null ? label : ms + '+ ' + label.toLowerCase().replace(/ yds$/, ' yards'), prob: pxP != null ? pxP : r.p, modelProb: r.p, src: pxP != null ? 'DK' : 'model', mkt, bookLine, n: rows.length, avg, ms,
              hits: vals.filter((v) => v >= (ms == null ? 1 : ms)).length,
              add: 'data-add="prop" data-sp="' + sp + '" data-game="' + esc(g.game_id) + '" data-pid="' + esc(p.id) + '" data-key="' + key + '" data-line="' + line + '"' + (ms != null ? ' data-ms="' + ms + '"' : '') });
          }
        }
      }
    }
    return out;
  }
  function renderProps() {
    const sp = S.sp, M = S.M[sp]; S.props = S.props || {}; S.betRows = S.betRows || {};
    if (!S.betRows[sp]) S.betRows[sp] = gameBetRows(sp).concat(propBetRows(sp));
    const all = S.betRows[sp];
    const games = upcomingSlice(sp);
    const F = S.props[sp] || (S.props[sp] = { key: '', game: '', team: '', min: 3, q: '' });
    const g0 = games.find((g) => g.game_id === F.game) || null; if (!g0) { F.game = ''; F.team = ''; }
    const q = F.q.trim().toLowerCase();
    const typeOk = (r) => !F.key || (F.key === 'game' ? r.kind === 'game' : F.key === 'props' ? r.kind === 'prop' : r.type === F.key);
    const list = all.filter((r) => typeOk(r) && (!F.game || r.g.game_id === F.game) && (!F.team || r.team === F.team) && (r.kind !== 'prop' || r.n >= F.min) &&
      (!q || r.who.toLowerCase().includes(q) || (r.team || '').toLowerCase().includes(q) || r.bet.toLowerCase().includes(q)));
    let h = '<div class="hero"><h2>' + (SPN[sp] + ' bets') + '<span>Pick a game and a bet type, then sort by any column</span></h2><div class="pills"><span class="pillc"><b>' + list.length.toLocaleString() + '</b> bets</span></div></div>';
    const spreadName = sp === 'nhl' ? 'Puck line' : 'Spread';
    h += '<div class="toolbar"><label class="f grow">Game<select id="pr-game">' + opt('', 'All upcoming games', !F.game) + games.map((g) => opt(g.game_id, abbr(M, g.away) + ' @ ' + abbr(M, g.home) + ' - ' + fmtET.format(new Date(g.date)) + ' ET', g.game_id === F.game)).join('') + '</select></label>' +
      '<label class="f">Bet type<select id="pr-key">' + opt('', 'All bets', !F.key) + '<optgroup label="Game bets">' + opt('game', 'All game bets', F.key === 'game') + opt('ml', 'Moneyline', F.key === 'ml') + (GAMEBETS(sp).includes('spread') ? opt('spread', spreadName, F.key === 'spread') + opt('total', 'Total', F.key === 'total') : '') + '</optgroup><optgroup label="Player props">' + opt('props', 'All player props', F.key === 'props') + MILESTONES[sp].map(([k, l]) => opt(k, l, k === F.key)).join('') + '</optgroup></select></label>' +
      (g0 ? '<label class="f">Team<select id="pr-team">' + opt('', 'Both teams', !F.team) + [g0.away, g0.home].map((t) => opt(t, t, t === F.team)).join('') + '</select></label>' : '') +
      '<label class="f">Props: min games<select id="pr-min">' + [2, 3, 4, 5, 6].map((n) => opt(n, n + '+ games', n === F.min)).join('') + '</select></label>' +
      '<label class="f grow">Search<input id="pr-q" type="search" placeholder="Player, team or bet" value="' + esc(F.q) + '"></label></div>';
    if (g0) {
      const gm = K.gameModel(M, g0); const favHome = gm.homeWin >= 0.5;
      h += '<div class="card gsum">' + teamRow(M, gm.away, gm.awayWin, !favHome) + teamRow(M, gm.home, gm.homeWin, favHome) + goalieLine(g0) +
        '<div class="g-proj"><span>' + esc(fmtET.format(new Date(g0.date))) + ' ET</span><span>Projected <b>' + esc(abbr(M, gm.away)) + ' ' + (PT(sp) ? gm.asB.toFixed(1) : gm.la.toFixed(2)) + ' &ndash; ' + esc(abbr(M, gm.home)) + ' ' + (PT(sp) ? gm.hsB.toFixed(1) : gm.lh.toFixed(2)) + '</b></span><span class="g-lines">' + lineTags(M, g0, gm) + '</span></div></div>';
    }
    const miss = -1e9;
    const cols = [
      { k: 'prob', h: 'Chance', n: 1, v: (r) => r.prob, html: 1, f: (r) => '<span class="pcell"' + (r.src ? ' title="' + (r.src === 'DK' ? 'From the DraftKings price, less their cut (same number as Live props)' : 'Model estimate (no DraftKings price for this one)') + '"' : '') + '><b>' + pc(r.prob) + '</b><i><s style="width:' + (r.prob * 100).toFixed(0) + '%"></s></i></span>' },
      { k: 'model', h: 'Model', n: 1, v: (r) => (r.modelProb == null ? r.prob : r.modelProb), f: (r) => pc(r.modelProb == null ? r.prob : r.modelProb) },
      { k: 'who', h: 'Pick', v: (r) => r.who, html: 1, f: (r) => '<span class="tcell">' + (r.team ? badge(M, r.team, true) : '<span class="mono sm">TOT</span>') + esc(r.who) + (r.pos ? ' <em class="ppos">' + esc(r.pos) + '</em>' : '') + (r.pl ? injTag(sp, r.pl) : '') + (r.starter ? ' <em class="inj st" title="Starting goalie: ' + esc(r.starter) + '">' + esc(/confirm/i.test(r.starter) ? 'STARTER' : 'LIKELY') + '</em>' : '') + '</span>' },
      { k: 'bet', h: 'Bet', v: (r) => r.bet, f: (r) => r.bet },
      { k: 'type', h: 'Type', v: (r) => (r.kind === 'game' ? '0' : '1') + r.typeLabel, html: 1, f: (r) => '<span class="ttag tg-' + r.kind + '">' + esc(r.typeLabel) + '</span>' },
      { k: 'game', h: 'Game', v: (r) => r.g.date + r.g.game_id, f: (r) => abbr(M, r.g.away) + ' @ ' + abbr(M, r.g.home) + ' ' + fmtShort.format(new Date(r.g.date)) },
      { k: 'fair', h: 'Fair odds', n: 1, v: (r) => r.prob, f: (r) => fairOdds(r.prob) },
      { k: 'book', h: 'DK line', n: 1, v: (r) => (r.bookLine == null ? miss : r.bookLine), f: (r) => (r.bookLine == null ? '-' : r.ms != null && r.ms !== r.bookLine + 0.5 ? '<span class="muted">O/U ' + r.bookLine + '</span>' : 'O/U ' + r.bookLine), html: 1 },
      { k: 'mkt', h: 'DK odds', n: 1, v: (r) => (r.mkt == null ? miss : -K.amToProb(r.mkt)), f: (r) => (r.mkt == null ? '-' : (r.mkt > 0 ? '+' : '') + r.mkt) },
      { k: 'edge', h: 'Edge', n: 1, v: (r) => (r.mkt == null ? miss : (r.modelProb != null ? r.modelProb : r.prob) - K.amToProb(r.mkt)), html: 1, f: (r) => { if (r.mkt == null) return '<span class="muted">-</span>'; const e = ((r.modelProb != null ? r.modelProb : r.prob) - K.amToProb(r.mkt)) * 100; return '<span class="' + (e >= 0 ? 'up' : 'dn') + '">' + (e >= 0 ? '+' : '') + e.toFixed(1) + '</span>'; } },
      { k: 'hits', h: 'Hit rate', n: 1, v: (r) => (r.n ? r.hits / r.n : miss), f: (r) => (r.n ? r.hits + ' of ' + r.n : '-') },
      { k: 'avg', h: 'Avg', n: 1, v: (r) => (r.avg == null ? miss : r.avg), f: (r) => (r.avg == null ? '-' : (r.ms == null ? r.avg.toFixed(2) : r.avg.toFixed(1))) },
      { k: 'add', h: 'Parlay', v: () => 0, html: 1, f: (r) => addBtn(r.add, '+ Add') }
    ];
    const tid = 'bets-' + sp; if (!S.players.sort[tid]) S.players.sort[tid] = { key: 'prob', dir: 'desc' };
    const st = S.players.sort[tid]; const c = cols.find((x) => x.k === st.key) || cols[0];
    const sorted = list.slice().sort((a, b) => { const x = c.v(a), y = c.v(b); const d = (typeof x === 'string' ? x.localeCompare(y) : x - y) * (st.dir === 'asc' ? 1 : -1); return d || (b.prob - a.prob); });
    const shown = sorted.slice(0, 300);
    h += table(tid, cols, shown, { [tid]: st, presorted: true }, 'props');
    if (sorted.length > shown.length) h += '<p class="note">Showing the top ' + shown.length + ' of ' + sorted.length.toLocaleString() + '. Pick a game or bet type to narrow it down.</p>';
    h += '<p class="note">Click any column header to sort, and click again to reverse. "DK odds" are DraftKings prices (moneylines for game bets; "X or more" odds for NHL and NBA props) For player props with a DraftKings price, "Chance" is that price less DraftKings\' cut, the same number Live props shows: tested on 34 days of saved prices, it beat our own model. "Model" is our own estimate from the player\'s games, and "Edge" is the model minus the price\'s implied chance, so a positive edge means the model likes it more than the price does. "DK line" is the player\'s main DraftKings over/under line for that stat (grey on rows for a different number). NFL prop odds are not in the free feed yet. Player props are "X or more" bets. Players ruled out on the ESPN injury report are left off, questionable ones are tagged, and NHL saves props only list the announced starter. Late scratches, snap counts and weather are not in the model.</p>';
    return h;
  }

  /* ---------- Accuracy: walk-forward backtest on games already played ---------- */
  function runBacktest(sp) {
    const R = S.raw[sp]; const games = R.games.slice().sort((a, b) => (a.date < b.date ? -1 : 1));
    const by = {}; games.forEach((g) => { const k = FB(sp) ? 'w' + String(g.week).padStart(2, '0') : dayKey(g.date); (by[k] = by[k] || []).push(g); });
    const slots = Object.keys(by).sort().map((k) => by[k]);
    const pgByGame = {}; R.player_games.forEach((r) => { (pgByGame[r.game_id] = pgByGame[r.game_id] || []).push(r); });
    const out = { win: [], winModel: [], winMkt: [], total: [], props: [], bets: [], sugg: [], nGames: 0, from: null, to: null, favRight: 0, mktFavRight: 0, mktN: 0 };
    const minPrior = sp === 'ncaaf' ? 200 : FB(sp) ? 32 : sp === 'nba' ? 100 : 64; // a few games per team before testing starts
    const prior = []; const ids = new Set();
    for (const slot of slots) {
      if (prior.length >= minPrior) {
        const Mb = K.buildSport(sp, prior, R.team_games.filter((r) => ids.has(r.game_id)), R.player_games.filter((r) => ids.has(r.game_id)));
        out.sugg.push(gradeSugg(sp, K.suggest(Mb, slot, { all: true }), pgByGame, Mb));   // Dec 19: what the Parlay tab would have suggested for this week / day
        for (const g of slot) {
          const gm = K.gameModel(Mb, g); const y = g.home_score > g.away_score ? 1 : 0;
          out.nGames++; out.from = out.from || g.date; out.to = g.date;
          out.win.push([gm.homeWin, y]); out.winModel.push([gm.modelHomeWin, y]);
          if ((gm.homeWin >= 0.5 ? 1 : 0) === y) out.favRight++;
          modelBets(sp, Mb, gm, g, out.bets);
          if (gm.mktHomeWin != null) { out.winMkt.push([gm.mktHomeWin, y]); out.mktN++; if ((gm.mktHomeWin >= 0.5 ? 1 : 0) === y) out.mktFavRight++; }
          if (g.over_under !== '' && g.over_under != null) { const line = +g.over_under, tot = g.home_score + g.away_score; if (tot !== line) out.total.push([K.betProb(Mb, gm, { type: 'total', side: 'over', line }).p, tot > line ? 1 : 0]); }
          for (const row of (pgByGame[g.game_id] || [])) {
            const p = Mb.players[row.player_id]; if (!p) continue;
            const prows = K.eligibleRows(sp, p); if (prows.length < 3) continue;
            for (const [key, , lines] of MILESTONES[sp]) {
              if (!propRelevant(sp, key, p, prows)) continue;
              if (key === 'saves' && !(row.shots_against > 0)) continue;
              if (sp === 'nhl' && key !== 'saves' && row.pos === 'G') continue;
              const actual = K.statVal(sp, key, row);
              for (const ms of lines) {
                const r = K.propProb(Mb, p, key, 'over', ms == null ? 0.5 : ms - 0.5, gm);
                if (r.p != null && !isNaN(r.p)) out.props.push([r.p, actual >= (ms == null ? 1 : ms) ? 1 : 0, key]);
              }
            }
          }
        }
      }
      slot.forEach((g) => { prior.push(g); ids.add(g.game_id); });
    }
    return out;
  }
  // grade one slot's suggestions: winners from the final score, scorers from the box score (TD / goal / 20+ points)
  function gradeSugg(sp, sg, pgByGame, M) {
    const L = K.lead(sp), date = (sg.wins[0] || sg.scorers[0] || { g: {} }).g.date;
    const wins = sg.wins.map((w) => { const g = w.g, hs = +g.home_score, as = +g.away_score, done = isFinite(hs) && isFinite(as) && (hs || as);
      return { name: abbr(M, w.team) + ' to win', sub: abbr(M, g.away) + ' @ ' + abbr(M, g.home), p: w.p, hit: done ? (w.team === g.home ? hs > as : as > hs) : null }; });
    const scorers = sg.scorers.map((x) => { const row = (pgByGame[x.g.game_id] || []).find((r) => String(r.player_id) === String(x.p.id));
      return { name: x.p.name, sub: abbr(M, x.p.team) + ' · ' + abbr(M, x.g.away) + ' @ ' + abbr(M, x.g.home), p: x.pr, hit: row ? K.statVal(sp, L.key, row) >= L.ms : null, played: !!row }; });
    const yards = (sg.yards || []).map((Y) => ({ key: Y.key, h: Y.short, list: Y.list.map((x) => { const row = (pgByGame[x.g.game_id] || []).find((r) => String(r.player_id) === String(x.p.id));
      return { name: x.p.name, sub: abbr(M, x.p.team) + ' · ' + abbr(M, x.g.away) + ' @ ' + abbr(M, x.g.home), p: x.pr, hit: row ? K.statVal(sp, Y.key, row) >= Y.ms : null, played: !!row, got: row ? K.statVal(sp, Y.key, row) : null }; }) }));
    return { date, wins, scorers, yards };
  }
  function suggRecord(sp, list) {
    const all = (k) => list.flatMap((s) => s[k]).filter((x) => x.hit != null);
    const rec = (a) => ({ n: a.length, w: a.filter((x) => x.hit).length, avg: a.length ? a.reduce((t, x) => t + x.p, 0) / a.length : 0 });
    const par = (k, n) => { const ok = list.filter((s) => s[k].length >= n && s[k].slice(0, n).every((x) => x.hit != null)); return { n: ok.length, w: ok.filter((s) => s[k].slice(0, n).every((x) => x.hit)).length }; };
    const yd = K.YARD_SUGG.map((Y) => ({ h: Y.short, r: rec(list.flatMap((s) => ((s.yards || []).find((y) => y.key === Y.key) || { list: [] }).list).filter((x) => x.hit != null)) })).filter((y) => y.r.n);
    return { sc: rec(all('scorers')), wi: rec(all('wins')), p3: par('wins', 3), p2: par('scorers', 2), yd };
  }
  // the lists really shown each morning (data/suggest_log.json, saved by snapshot.cjs from Dec 20), graded from the box scores; each pick counted once
  function savedSugg(sp) {
    const R = S.raw[sp], L = K.lead(sp), M = S.M[sp], seen = new Set(), G = {}, PG = {};
    R.games.forEach((g) => { G[String(g.game_id)] = g; }); R.player_games.forEach((r) => { PG[String(r.game_id) + '|' + String(r.player_id)] = r; });
    return (S.slog || []).filter((e) => e.sp === sp).map((e) => {
      const wins = e.wins.filter((w) => !seen.has('w' + w.gid + w.team) && seen.add('w' + w.gid + w.team)).map((w) => { const g = G[w.gid];
        return { name: w.ab + ' to win', sub: w.game, p: w.p, hit: g ? (w.team === g.home ? +g.home_score > +g.away_score : +g.away_score > +g.home_score) : null }; });
      const scorers = e.scorers.filter((x) => !seen.has('s' + x.gid + x.id) && seen.add('s' + x.gid + x.id)).map((x) => { const row = PG[x.gid + '|' + x.id], g = G[x.gid];
        return { name: x.name, sub: x.team + ' · ' + x.game, p: x.p, hit: row ? K.statVal(sp, L.key, row) >= L.ms : null, played: g ? !!row : true }; });
      const yards = (e.yards || []).map((Y) => ({ key: Y.key, h: (K.YARD_SUGG.find((z) => z.key === Y.key) || { short: Y.key }).short, list: Y.list.filter((x) => !seen.has(Y.key + x.gid + x.id) && seen.add(Y.key + x.gid + x.id)).map((x) => { const row = PG[x.gid + '|' + x.id], g = G[x.gid];
        return { name: x.name, sub: x.team + ' · ' + x.game, p: x.p, hit: row ? K.statVal(sp, Y.key, row) >= Y.ms : null, played: g ? !!row : true, got: row ? K.statVal(sp, Y.key, row) : null }; }) }));
      return { date: e.day + 'T12:00:00', wins, scorers, yards };
    }).filter((s) => s.wins.length || s.scorers.length || s.yards.some((y) => y.list.length));
  }
  function suggHtml(sp, B) {
    const saved = savedSugg(sp);
    return (saved.length ? suggBlock(sp, saved, true) : '') + suggBlock(sp, (B.sugg || []).filter((s) => s.date), false);
  }
  function suggBlock(sp, list, real) {
    const L = K.lead(sp), what = FB(sp) ? 'touchdown' : sp === 'nhl' ? 'goal' : '20+ points';
    if (!list.length) return '';
    const R = suggRecord(sp, list), slot = FB(sp) ? 'week' : 'day';
    const tile = (k, b, s) => '<div class="card tile"><span class="k">' + k + '</span><b>' + b + '</b><span>' + s + '</span></div>';
    const slotR = real ? 'morning' : slot;
    let h = '<section class="card acc"' + (real ? ' id="sugg-real"' : ' id="sugg-rec"') + '><h2>' + (real ? 'Saved each morning: the suggestions as shown' : 'Suggestions record: the likely ' + (FB(sp) ? 'TD scorers' : sp === 'nhl' ? 'goal scorers' : '20-point scorers') + ' and parlay legs') + '</h2>' +
      '<p class="note" style="margin-top:0">' + (real ? 'The exact lists the Parlay tab showed, saved at the 6 AM refresh since Dec 20 and graded from the box scores. A player picked again on a later morning counts once.' : 'Each ' + slot + ', the Parlay tab suggests the 6 most likely winners and the 6 most likely ' + what + ' scorers' + (FB(sp) ? ', plus the 6 most likely to reach 60+ receiving, 50+ rushing, 75+ rush + receiving and 250+ passing yards' : '') + '. Here is how those did, ' + slot + ' by ' + slot + ', this season.') + '</p>';
    h += '<section class="tiles">' + tile('Likely ' + (FB(sp) ? 'TD' : sp === 'nhl' ? 'goal' : '20-pt') + ' scorers', R.sc.w + '-' + (R.sc.n - R.sc.w), R.sc.n ? pc(R.sc.w / R.sc.n) + ' hit · model said ' + pc(R.sc.avg) : '') +
      tile('Likely winners', R.wi.w + '-' + (R.wi.n - R.wi.w), R.wi.n ? pc(R.wi.w / R.wi.n) + ' hit · model said ' + pc(R.wi.avg) : '') +
      tile('Top 3 winners parlay', R.p3.w + ' of ' + R.p3.n, R.p3.n ? pc(R.p3.w / R.p3.n) + ' of ' + slotR + 's hit' : '') +
      tile('Top 2 scorers parlay', R.p2.w + ' of ' + R.p2.n, R.p2.n ? pc(R.p2.w / R.p2.n) + ' of ' + slotR + 's hit' : '') +
      R.yd.map((y) => tile('Likely ' + y.h, y.r.w + '-' + (y.r.n - y.r.w), pc(y.r.w / y.r.n) + ' hit · model said ' + pc(y.r.avg))).join('') + '</section>';
    const mark = (x) => (x.hit == null ? '<span class="sg-m">·</span>' : x.hit ? '<span class="sg-m up">✓</span>' : '<span class="sg-m dn">✗</span>');
    const li = (x) => '<li>' + mark(x) + '<div><b>' + esc(x.name) + '</b><span>' + esc(x.sub) + ' · ' + pc(x.p) + (x.got != null ? ' · had ' + x.got : '') + (x.played === false && x.hit == null ? ' · no box score' : '') + '</span></div></li>';
    h += '<h3 class="mini">' + (FB(sp) ? 'Week' : 'Day') + ' by ' + slot + ', newest first</h3>' + list.slice().reverse().map((s, i) => {
      const r = suggRecord(sp, [s]);
      return '<details class="sg-day"' + (i ? '' : ' open') + '><summary><b>' + esc(FB(sp) && !real ? 'Week of ' + fmtShort.format(new Date(s.date)) : fmtShort.format(new Date(s.date))) + '</b> · scorers ' + r.sc.w + '-' + (r.sc.n - r.sc.w) + ' · winners ' + r.wi.w + '-' + (r.wi.n - r.wi.w) + r.yd.map((y) => ' · ' + y.h.replace(/^\d+\+ /, '') + ' ' + y.r.w + '-' + (y.r.n - y.r.w)).join('') + '</summary>' +
        '<div class="sg-cols"><div><h4 class="sg-h">' + (FB(sp) ? 'Anytime TD' : sp === 'nhl' ? 'Anytime goal' : '20+ points') + '</h4><ul class="sugg">' + s.scorers.map(li).join('') + '</ul></div><div><h4 class="sg-h">To win</h4><ul class="sugg">' + s.wins.map(li).join('') + '</ul></div>' +
        (s.yards || []).filter((y) => y.list.length).map((y) => '<div><h4 class="sg-h">' + esc(y.h) + '</h4><ul class="sugg">' + y.list.map(li).join('') + '</ul></div>').join('') + '</div></details>';
    }).join('');
    if (!real) h += '<p class="note">Rebuilt by replaying the model on past games: each ' + slot + ' uses only the games before it. It leaves out the injury and goalie news and the betting-line blend the live page uses for upcoming games, so the live suggestions can differ a little. The exact list shown each morning is saved from Dec 20 on.</p>';
    return h + '</section>';
  }
  /* ---------- Model Bets: the side the model would have bet in every game, graded ---------- */
  const VALUE_EDGE = 0.02; // a "value bet" = model chance at least 2 points above the price's implied chance
  function payout(odds) { return odds > 0 ? odds / 100 : 100 / -odds; }
  function modelBets(sp, M, gm, g, list) {
    const d = dayKey(g.date), game = abbr(M, g.away) + ' @ ' + abbr(M, g.home);
    const margin = g.home_score - g.away_score, tot = g.home_score + g.away_score;
    const add = (type, bet, team, p, price, res) => {
      const imp = K.amToProb(price);
      list.push({ d, date: g.date, gid: g.game_id, game, type, bet, team, p, price, res, edge: imp == null ? null : p - imp, units: res === 'W' ? payout(price) : res === 'L' ? -1 : 0 });
    };
    const hm = +g.home_ml, am = +g.away_ml;
    if (hm && am && isFinite(hm) && isFinite(am)) { // moneyline: the side the model makes more likely to win
      const home = gm.homeWin >= 0.5, team = home ? g.home : g.away;
      add('ml', abbr(M, team) + ' to win', team, home ? gm.homeWin : gm.awayWin, home ? hm : am, margin === 0 ? 'P' : (margin > 0) === home ? 'W' : 'L');
    }
    if (!GAMEBETS(sp).includes('spread')) return;
    if (PT(sp) && gm.mktMargin != null) { // spread at the DraftKings closing number, -110 assumed
      const hl = -gm.mktMargin;
      const ph = K.betProb(M, gm, { type: 'spread', team: g.home, line: hl }).p, pa = K.betProb(M, gm, { type: 'spread', team: g.away, line: -hl }).p;
      const home = ph >= pa, line = home ? hl : -hl, cov = (home ? margin : -margin) + line, team = home ? g.home : g.away;
      add('spread', abbr(M, team) + ' ' + (line > 0 ? '+' : '') + line, team, home ? ph : pa, -110, cov > 0 ? 'W' : cov < 0 ? 'L' : 'P');
    }
    if (g.over_under !== '' && g.over_under != null) { // total at the DraftKings closing number, -110 assumed
      const line = +g.over_under;
      const po = K.betProb(M, gm, { type: 'total', side: 'over', line }).p, pu = K.betProb(M, gm, { type: 'total', side: 'under', line }).p;
      const over = po >= pu, diff = tot - line;
      add('total', (over ? 'Over ' : 'Under ') + line, null, over ? po : pu, -110, diff === 0 ? 'P' : (diff > 0) === over ? 'W' : 'L');
    }
  }
  function betRec(list) {
    const w = list.filter((b) => b.res === 'W').length, l = list.filter((b) => b.res === 'L').length, p = list.length - w - l;
    const u = list.reduce((s, b) => s + b.units, 0);
    return { n: list.length, w, l, p, hit: w + l ? w / (w + l) : null, units: u, roi: list.length - p ? u / (list.length - p) : null };
  }
  const uTxt = (u) => '<span class="' + (u >= 0 ? 'up' : 'dn') + '">' + (u >= 0 ? '+' : '') + u.toFixed(2) + 'u</span>';
  const roiTxt = (r) => (r == null ? '-' : '<span class="' + (r >= 0 ? 'up' : 'dn') + '">' + (r >= 0 ? '+' : '') + (r * 100).toFixed(1) + '%</span>');
  const wlTxt = (r) => r.w + '-' + r.l + (r.p ? '-' + r.p : '');
  function recTable(head, rows) {
    return '<div class="tscroll"><table class="data"><thead><tr>' + [head, 'Bets', 'W-L-P', 'Hit %', 'Units', 'ROI'].map((x, i) => '<th class="' + (i ? 'n' : '') + '"><button type="button" tabindex="-1">' + esc(x) + '</button></th>').join('') + '</tr></thead><tbody>' +
      rows.filter(([, r]) => r.n).map(([label, r]) => '<tr><td>' + label + '</td><td class="n">' + r.n + '</td><td class="n">' + wlTxt(r) + '</td><td class="n">' + (r.hit == null ? '-' : pc(r.hit, 1)) + '</td><td class="n">' + uTxt(r.units) + '</td><td class="n">' + roiTxt(r.roi) + '</td></tr>').join('') + '</tbody></table></div>';
  }
  function ensureBt(sp, tab) {
    S.bt = S.bt || {};
    if (S.bt[sp]) return S.bt[sp];
    setTimeout(() => { try { S.bt[sp] = runBacktest(sp); } catch (e) { S.bt[sp] = { error: e.message }; } if (S.tab === tab && S.sp === sp) render(); }, 40);
    return null;
  }
  function renderTrack() {
    const sp = S.sp, M = S.M[sp], nfl = PT(sp);
    let h = '<div class="hero"><h2>Model bets tracker<span>Every ' + (sp === 'nba' ? 'moneyline' : nfl ? 'moneyline, spread and total' : 'moneyline and total') + ' the model would have bet, graded</span></h2></div>';
    h += '<p class="lede">For each ' + (FB(sp) ? 'week' : 'day') + ', the model is rebuilt from only the games before it, then it takes a side in every game against the DraftKings closing line: the side it gives the better chance. Each bet is 1 unit.</p>';
    const B = ensureBt(sp, 'track');
    if (!B) return h + '<p class="empty">Grading every game so far. This takes a few seconds...</p>';
    if (B.error) return h + '<p class="empty err">The tracker did not finish (' + esc(B.error) + ').</p>';
    const all = B.bets, val = all.filter((b) => b.edge != null && b.edge >= VALUE_EDGE);
    if (!all.length) return h + '<p class="empty">No graded bets yet.</p>';
    const A = betRec(all), V = betRec(val);
    const days = Array.from(new Set(all.map((b) => b.d))).sort().reverse();
    const last = days[0], L = betRec(all.filter((b) => b.d === last));
    const fmtD = (d) => fmtShort.format(new Date(d + 'T12:00:00Z'));
    h += '<section class="tiles">' +
      '<div class="card tile"><span class="k">All model bets</span><b>' + wlTxt(A) + '</b><span>' + (A.hit == null ? '' : pc(A.hit, 1) + ' hit') + ' &middot; ' + A.n + ' bets</span></div>' +
      '<div class="card tile"><span class="k">Units won/lost</span><b>' + uTxt(A.units) + '</b><span>ROI ' + roiTxt(A.roi) + '</span></div>' +
      '<div class="card tile"><span class="k">Value bets only</span><b>' + (V.n ? wlTxt(V) : '-') + '</b><span>' + (V.n ? uTxt(V.units) + ' &middot; ROI ' + roiTxt(V.roi) : 'none yet') + '</span></div>' +
      '<div class="card tile"><span class="k">Latest day (' + esc(fmtD(last)) + ')</span><b>' + wlTxt(L) + '</b><span>' + uTxt(L.units) + '</span></div></section>';
    const types = [['ml', 'Moneyline']].concat(sp === 'nba' ? [] : (nfl ? [['spread', 'Spread']] : []).concat([['total', 'Total']]));
    h += '<section class="card acc"><h2>By bet type</h2>' + recTable('Bet type', types.map(([k, l]) => [esc(l), betRec(all.filter((b) => b.type === k))])) +
      '<h3 class="mini">Value bets only (chance at least ' + (VALUE_EDGE * 100) + ' points above the price)</h3>' +
      (V.n ? recTable('Bet type', types.map(([k, l]) => [esc(l), betRec(val.filter((b) => b.type === k))])) : '<p class="note">None yet. The model leans heavily on the market, so it rarely finds a price it beats by that much.</p>') + '</section>';
    const buckets = [[0.5, 0.55], [0.55, 0.6], [0.6, 0.7], [0.7, 1.01]];
    h += '<section class="card acc"><h2>By model confidence</h2>' + recTable('Model chance', buckets.map(([a, b]) => [Math.round(a * 100) + (b > 1 ? '%+' : '-' + Math.round(b * 100) + '%'), betRec(all.filter((x) => x.p >= a && x.p < b))])) + '</section>';
    h += '<section class="card acc"><h2>By day</h2>' + recTable('Day', days.slice(0, 14).map((d) => [esc(fmtD(d)), betRec(all.filter((b) => b.d === d))])) + '</section>';
    const recent = all.filter((b) => days.slice(0, 3).includes(b.d)).sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
    const chip = (r) => '<span class="' + (r === 'W' ? 'up' : r === 'L' ? 'dn' : 'muted') + '"><b>' + ({ W: 'WIN', L: 'LOSS', P: 'PUSH' }[r]) + '</b></span>';
    h += '<section class="card acc"><h2>Recent bets</h2><div class="tscroll"><table class="data"><thead><tr>' + ['Day', 'Game', 'Bet', 'Chance', 'Price', 'Edge', 'Result', 'Units'].map((x, i) => '<th class="' + (i >= 3 && i !== 6 ? 'n' : '') + '"><button type="button" tabindex="-1">' + x + '</button></th>').join('') + '</tr></thead><tbody>' +
      recent.map((b) => '<tr><td>' + esc(fmtD(b.d)) + '</td><td>' + esc(b.game) + '</td><td><span class="tcell">' + (b.team ? badge(M, b.team, true) : '<span class="mono sm">TOT</span>') + esc(b.bet) + '</span></td><td class="n">' + pc(b.p) + '</td><td class="n">' + (b.price > 0 ? '+' : '') + b.price + '</td><td class="n">' + (b.edge == null ? '-' : '<span class="' + (b.edge >= 0 ? 'up' : 'dn') + '">' + (b.edge >= 0 ? '+' : '') + (b.edge * 100).toFixed(1) + '</span>') + '</td><td>' + chip(b.res) + '</td><td class="n">' + uTxt(b.units) + '</td></tr>').join('') + '</tbody></table></div></section>';
    h += '<p class="note">How it is graded: final scores from ESPN. Moneylines use the DraftKings closing price; ' + (sp === 'nba' ? 'spreads and totals are not tracked, because chances for them tested no better than a coin flip. ' : (nfl ? 'spreads and ' : '') + 'totals use the DraftKings closing number at an assumed -110, because the feed does not keep those prices. A tie on the number is a push (no units). ') + (nfl ? '' : 'Puck lines are not tracked because the feed has no puck-line prices. ') + 'The model weights the betting market heavily, so most moneyline picks are the favorite; the honest test of an edge is the value-bet line. Settings fitted on ' + (sp === 'nba' ? 'Dec 11' : 'Nov 2') + ' are used throughout, so games before then flatter the model a little. New games are added each time the data is refreshed.</p>';
    return h;
  }

  function calib(pairs) {
    const b = Array.from({ length: 10 }, () => ({ n: 0, p: 0, y: 0 })); let brier = 0, hits = 0;
    pairs.forEach(([p, y]) => { const i = Math.min(9, Math.floor(p * 10)); b[i].n++; b[i].p += p; b[i].y += y; brier += (p - y) ** 2; hits += y; });
    const n = pairs.length; const rate = n ? hits / n : 0; let base = 0; pairs.forEach(([, y]) => { base += (rate - y) ** 2; });
    return { n, brier: n ? brier / n : null, skill: n && base ? 1 - brier / base : null, rate, avgP: n ? pairs.reduce((s, x) => s + x[0], 0) / n : null,
      buckets: b.map((x, i) => ({ lo: i * 10, hi: i * 10 + 10, n: x.n, p: x.n ? x.p / x.n : null, y: x.n ? x.y / x.n : null })) };
  }
  function calibTable(c, unit) {
    const rows = c.buckets.filter((b) => b.n > 0);
    return '<div class="tscroll"><table class="data calib"><thead><tr><th><button type="button" tabindex="-1">Model said</button></th><th class="n"><button type="button" tabindex="-1">Avg chance</button></th><th class="n"><button type="button" tabindex="-1">Actually hit</button></th><th><button type="button" tabindex="-1">Predicted vs actual</button></th><th class="n"><button type="button" tabindex="-1">' + esc(unit) + '</button></th></tr></thead><tbody>' +
      rows.map((b) => { const gap = (b.y - b.p) * 100; return '<tr><td>' + b.lo + '-' + b.hi + '%</td><td class="n">' + pc(b.p) + '</td><td class="n ' + (Math.abs(gap) <= 5 ? 'up' : Math.abs(gap) <= 10 ? '' : 'dn') + '">' + pc(b.y) + '</td><td><span class="cbar"><i style="width:' + (b.p * 100).toFixed(0) + '%"></i><s style="width:' + (b.y * 100).toFixed(0) + '%"></s></span></td><td class="n">' + b.n.toLocaleString() + '</td></tr>'; }).join('') + '</tbody></table></div>';
  }
  function verdictLine(c) {
    const best = c.buckets.filter((b) => b.n >= 20 && b.lo >= 50).sort((a, b) => b.n - a.n)[0];
    if (!best) return '';
    return 'When it said ' + best.lo + '-' + best.hi + '%, those bets hit ' + pc(best.y) + ' of the time (' + best.n.toLocaleString() + ' bets).';
  }
  function skillText(s) { if (s == null) return '-'; return (s >= 0 ? '+' : '') + (s * 100).toFixed(1) + '%'; }
  function renderAcc() {
    const sp = S.sp;
    let h = '<div class="hero"><h2>How accurate is it?<span>A test on ' + SPN[sp] + ' games already played</span></h2></div>';
    h += '<p class="lede">For each ' + (FB(sp) ? 'week' : 'day') + ', the model is rebuilt using only the games before it, then its chances are checked against what happened. A well-calibrated model\'s 70% bets hit about 70% of the time.</p>';
    const B = ensureBt(sp, 'acc');
    if (!B) return h + '<p class="empty">Running the test on every game so far. This takes a few seconds...</p>'; if (B.error) return h + '<p class="empty err">The test did not finish (' + esc(B.error) + ').</p>';
    const cw = calib(B.win), cm = calib(B.winModel), ck = calib(B.winMkt), ct = calib(B.total), cp = calib(B.props);
    h += suggHtml(sp, B);
    h += '<section class="tiles">' +
      '<div class="card tile"><span class="k">Games tested</span><b>' + B.nGames + '</b><span>' + (B.from ? esc(fmtShort.format(new Date(B.from))) + ' to ' + esc(fmtShort.format(new Date(B.to))) : '') + '</span></div>' +
      '<div class="card tile"><span class="k">Picked the winner</span><b>' + pc(B.favRight / Math.max(1, B.nGames)) + '</b><span>Market favorite: ' + (B.mktN ? pc(B.mktFavRight / B.mktN) : '-') + '</span></div>' +
      '<div class="card tile"><span class="k">Props tested</span><b>' + cp.n.toLocaleString() + '</b><span>' + (cp.n ? 'Avg chance ' + pc(cp.avgP) + ', hit ' + pc(cp.rate) : '') + '</span></div>' +
      '<div class="card tile"><span class="k">Prop skill score</span><b>' + skillText(cp.skill) + '</b><span>Above 0 beats guessing the average</span></div></section>';
    h += '<section class="card acc"><h2>Game winners</h2><p class="note" style="margin-top:0">' + esc(verdictLine(cw)) + ' Skill scores (higher is better, 0 = no better than always guessing the home-win rate): blended <b>' + skillText(cw.skill) + '</b>, model alone <b>' + skillText(cm.skill) + '</b>, betting market alone <b>' + skillText(ck.skill) + '</b>.</p>' + calibTable(cw, 'Games') + '</section>';
    if (ct.n && GAMEBETS(sp).includes('total')) h += '<section class="card acc"><h2>Totals: over the closing line</h2><p class="note" style="margin-top:0">' + esc(verdictLine(ct) || 'Totals sit close to 50% because the line is set to split the action.') + ' Skill score <b>' + skillText(ct.skill) + '</b> on ' + ct.n + ' games.</p>' + calibTable(ct, 'Games') + '</section>';
    h += '<section class="card acc"><h2>Player props ("X or more")</h2><p class="note" style="margin-top:0">' + esc(verdictLine(cp)) + '</p>' + calibTable(cp, 'Bets');
    const keys = {}; B.props.forEach(([p, y, k]) => { (keys[k] = keys[k] || []).push([p, y]); });
    h += '<h3 class="mini">By prop type</h3><div class="tscroll"><table class="data"><thead><tr><th><button type="button" tabindex="-1">Prop</button></th><th class="n"><button type="button" tabindex="-1">Bets</button></th><th class="n"><button type="button" tabindex="-1">Avg chance</button></th><th class="n"><button type="button" tabindex="-1">Actually hit</button></th><th class="n"><button type="button" tabindex="-1">Skill</button></th></tr></thead><tbody>' +
      MILESTONES[sp].filter(([k]) => keys[k]).map(([k, l]) => { const c = calib(keys[k]); const gap = Math.abs(c.rate - c.avgP) * 100; return '<tr><td>' + esc(l) + '</td><td class="n">' + c.n.toLocaleString() + '</td><td class="n">' + pc(c.avgP) + '</td><td class="n ' + (gap <= 3 ? 'up' : gap > 7 ? 'dn' : '') + '">' + pc(c.rate) + '</td><td class="n">' + skillText(c.skill) + '</td></tr>'; }).join('') + '</tbody></table></div></section>';
    h += (sp === 'nba' ? '<p class="note"><b>What this test changed (Dec 11):</b> the blended win chances beat guessing the home-win rate and matched the DraftKings closing line, but did not beat it. Spreads and totals tested no better than a coin flip, so no chances are shown for them. Player props beat guessing the usual hit rate. The settings were chosen on these same games, so the honest check is how it does on games still to come.</p>' : '<p class="note"><b>Adjustments made from this test (Nov 2):</b> the betting market now gets 85% of the weight for winners and totals (up from 60%), and prop chances include a calibration step fitted from this test, because raw 40-85% props were landing 5-8 points lower than predicted. Because that step was fitted on these same games, the props section here looks somewhat better than a fresh test would; the honest check is how it does on games still to come.</p>') +
      '<p class="note">How to read this: green "actually hit" figures are within 5 points of what the model said; red ones are more than 10 points off. The test uses closing betting lines for the market blend, and the injury and goalie data only exists for upcoming games, so it is not part of this test.' + (FB(sp) ? ' NFL box scores only list players who recorded a stat, so players who were shut out entirely are missing, which flatters NFL props a little.' : '') + ' ' + B.nGames + ' games is still a small sample; the picture firms up as the season goes on.</p>';
    return h;
  }

  /* ---------- generic sortable table ---------- */
  function table(id, cols, rows, sortState, cls) {
    const st = sortState[id] || {}; let data = rows.slice();
    if (st.key && !sortState.presorted) { const c = cols.find((x) => x.k === st.key); if (c) data.sort((a, b) => { const x = c.v(a), y = c.v(b); return (typeof x === 'string' ? x.localeCompare(y) : x - y) * (st.dir === 'asc' ? 1 : -1); }); }
    return '<div class="tscroll"><table class="data ' + (cls || '') + '" data-tid="' + id + '"><thead><tr>' + cols.map((c) => '<th scope="col" data-k="' + c.k + '" class="' + (c.n ? 'n' : '') + (st.key === c.k ? ' on' : '') + '" aria-sort="' + (st.key === c.k ? (st.dir === 'asc' ? 'ascending' : 'descending') : 'none') + '"><button type="button">' + esc(c.h) + '</button></th>').join('') + '</tr></thead><tbody>' + data.map((r) => '<tr' + (r._attr ? ' ' + r._attr : '') + '>' + cols.map((c) => '<td class="' + (c.n ? 'n' : '') + '">' + (c.html ? c.f(r) : esc(c.f ? c.f(r) : c.v(r))) + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>';
  }

  /* ---------- Teams ---------- */
  function renderTeams() {
    const M = S.M[S.sp]; const nfl = PT(S.sp); const d = nfl ? 1 : 2;
    const cols = [
      { k: 'rank', h: '#', n: 1, v: (t) => t.rank, html: 1, f: (t) => '<span class="rk">' + t.rank + '</span>' },
      { k: 'name', h: 'Team', v: (t) => t.name, html: 1, f: (t) => '<span class="tcell">' + badge(M, t.name, true) + esc(t.name) + '</span>' },
      { k: 'rec', h: 'Record', n: 1, v: (t) => t.w * 10 + (nfl ? 0 : t.otl), f: (t) => K.recText(S.sp, t) },
      { k: 'pfg', h: nfl ? 'Pts/G' : 'Goals/G', n: 1, v: (t) => t.pfg, f: (t) => t.pfg.toFixed(d) }, { k: 'pag', h: nfl ? 'Opp pts/G' : 'Opp goals/G', n: 1, v: (t) => -t.pag, f: (t) => t.pag.toFixed(d) },
      { k: 'off', h: 'Offence rating', n: 1, v: (t) => t.off, f: (t) => (t.off >= 0 ? '+' : '') + t.off.toFixed(d) }, { k: 'def', h: 'Defence rating', n: 1, v: (t) => -t.def, f: (t) => (t.def <= 0 ? '+' : '') + (-t.def).toFixed(d) },
      { k: 'net', h: 'Net rating', n: 1, v: (t) => t.net, f: (t) => (t.net >= 0 ? '+' : '') + t.net.toFixed(d) }
    ];
    // Dec 19 (Keith): NFL efficiency from nflverse play-by-play (what rbsdm.com shows). Defense: lower EPA allowed is better.
    const E = (t) => (S.eff || {})[abbr(M, t.name)], ev = (k) => (t) => { const e = E(t); return e ? +e[k] : -99; }, sg = (x, dd) => (x >= 0 ? '+' : '\u2212') + Math.abs(x).toFixed(dd);
    if (S.sp === 'nfl' && S.eff) cols.push(
      { k: 'oepa', h: 'Off EPA/play', n: 1, v: ev('off_epa'), f: (t) => E(t) ? sg(+E(t).off_epa, 3) : '' },
      { k: 'osr', h: 'Off success %', n: 1, v: ev('off_sr'), f: (t) => E(t) ? (100 * E(t).off_sr).toFixed(1) : '' },
      { k: 'depa', h: 'Def EPA/play', n: 1, v: (t) => (E(t) ? -E(t).def_epa : -99), f: (t) => E(t) ? sg(+E(t).def_epa, 3) : '' },
      { k: 'dsr', h: 'Def success %', n: 1, v: (t) => (E(t) ? -E(t).def_sr : -99), f: (t) => E(t) ? (100 * E(t).def_sr).toFixed(1) : '' },
      { k: 'cpoe', h: 'QB CPOE', n: 1, v: ev('cpoe'), f: (t) => E(t) ? sg(+E(t).cpoe, 1) : '' },
      { k: 'l4', h: 'Off EPA last 4', n: 1, v: ev('l4_off_epa'), f: (t) => E(t) ? sg(+E(t).l4_off_epa, 3) : '' });
    return '<p class="lede">Ratings measure how many ' + (nfl ? 'points' : 'goals') + ' a team adds to (offence) or takes from (defence) the league average in a typical game, after adjusting for opponents and home advantage. They are pulled toward zero because about ' + Math.round(M.goals.n * 2 / M.teams.length) + ' games per team is still a small sample.' + (S.sp === 'nfl' && S.eff ? ' <b>EPA/play</b> = points added per pass or run play vs an average play; <b>success %</b> = plays that kept the offense on schedule; <b>CPOE</b> = completion % above expected (all from nflverse play-by-play, regular season).' : '') + '</p>' + table('teams', cols, (S.sp === 'ncaaf' ? M.teams.filter((t) => t.gp >= 3) : M.teams), S.players.sort, 'teams');
  }

  /* ---------- Players ---------- */
  const PCATS = {
    nfl: {
      rec: { label: 'Receiving', cols: ['gp', 'tgt', 'rec', 'recy', 'rectd', 'ypr'] }, rush: { label: 'Rushing', cols: ['gp', 'att', 'rushy', 'ypa', 'rushtd'] },
      pass: { label: 'Passing', cols: ['gp', 'cmp', 'att2', 'passy', 'passtd', 'int'] }, td: { label: 'Touchdowns', cols: ['gp', 'tds', 'rushtd', 'rectd', 'tdpg'] },
      use: { label: 'Usage', adv: 1, cols: ['xgp', 'xtsh', 'xwopr', 'xays', 'xtouch', 'xrecepa', 'xrushepa', 'xtds', 'xl4', 'xtdp'] }
    },
    nhl: { trend: { label: '\ud83d\udd25 Trending', trend: 1 }, sk: { label: 'Skaters', cols: ['gp', 'g', 'a', 'pts', 'sh', 'shp', 'toi'] }, gk: { label: 'Goalies', cols: ['gp', 'sv', 'sa', 'svp', 'ga'] },
      shoot: { label: 'Shooting', adv: 1, cols: ['xgp', 'xg', 'xsh', 'xshpg', 'xshp', 'xppg', 'xtoi', 'xgoalp'] }, xsk: { label: 'Expected goals', xg: 'sk' }, xgo: { label: 'Goalie xG', xg: 'go' } }
  };
  PCATS.nba = { avg: { label: 'Per game', cols: ['gp', 'nmin', 'npts', 'nreb', 'nast', 'n3', 'nstl', 'nblk', 'ntov'] }, shot: { label: 'Shooting', cols: ['gp', 'npts', 'nfga', 'nfgp', 'n3', 'n3a', 'n3p', 'nfta', 'nftp'] } };
  PCATS.ncaaf = { rec: PCATS.nfl.rec, rush: PCATS.nfl.rush, pass: PCATS.nfl.pass, td: PCATS.nfl.td };   // no nflverse usage feed for college
  const CD = {
    gp: { h: 'GP', f: (a) => a.gp }, tgt: { h: 'Targets', f: (a) => a.tgt }, rec: { h: 'Rec', f: (a) => a.rec }, recy: { h: 'Rec yds', f: (a) => a.recy }, rectd: { h: 'Rec TD', f: (a) => a.rectd }, ypr: { h: 'Yds/rec', f: (a) => a.rec ? a.recy / a.rec : 0, d: 1 },
    att: { h: 'Carries', f: (a) => a.att }, rushy: { h: 'Rush yds', f: (a) => a.rushy }, ypa: { h: 'Yds/carry', f: (a) => a.att ? a.rushy / a.att : 0, d: 1 }, rushtd: { h: 'Rush TD', f: (a) => a.rushtd },
    cmp: { h: 'Comp', f: (a) => a.cmp }, att2: { h: 'Att', f: (a) => a.patt }, passy: { h: 'Pass yds', f: (a) => a.passy }, passtd: { h: 'Pass TD', f: (a) => a.passtd }, int: { h: 'INT', f: (a) => a.ints },
    tds: { h: 'Total TD', f: (a) => a.tds }, tdpg: { h: 'TD/game', f: (a) => a.gp ? a.tds / a.gp : 0, d: 2 },
    g: { h: 'Goals', f: (a) => a.g }, a: { h: 'Assists', f: (a) => a.a }, pts: { h: 'Points', f: (a) => a.g + a.a }, sh: { h: 'Shots', f: (a) => a.sh }, shp: { h: 'Shot %', f: (a) => a.sh ? 100 * a.g / a.sh : 0, d: 1 }, toi: { h: 'TOI/G', f: (a) => a.gp ? a.toi / a.gp : 0, d: 1 },
    // advanced (nflverse / NHL stats API rows; a = raw CSV row)
    xgp: { h: 'GP', f: (a) => +a.gp }, xtsh: { h: 'Target share', f: (a) => 100 * (+a.target_share || 0), d: 1 }, xwopr: { h: 'WOPR', f: (a) => +a.wopr || 0, d: 2 },
    xays: { h: 'Air yds share', f: (a) => 100 * (+a.air_yards_share || 0), d: 1 }, xtouch: { h: 'Touches/G', f: (a) => (+a.targets + +a.carries) / Math.max(1, +a.gp), d: 1 },
    xrecepa: { h: 'Rec EPA', f: (a) => +a.rec_epa || 0, d: 1 }, xrushepa: { h: 'Rush EPA', f: (a) => +a.rush_epa || 0, d: 1 }, xtds: { h: 'TD', f: (a) => +a.tds },
    xl4: { h: 'TD last 4', f: (a) => +a.l4_tds }, xtdp: { h: 'TD chance', f: (a) => 100 * (1 - Math.exp(-(+a.tds + 0.5 * (+a.l4_tds) + 0.3) / (+a.gp + 0.5 * (+a.l4_gp) + 2))), d: 0 },
    xg: { h: 'Goals', f: (a) => +a.goals }, xsh: { h: 'Shots', f: (a) => +a.shots }, xshpg: { h: 'Shots/G', f: (a) => +a.shots / Math.max(1, +a.gp), d: 1 },
    xshp: { h: 'Shot %', f: (a) => +a.shots ? 100 * +a.goals / +a.shots : 0, d: 1 }, xppg: { h: 'PP goals', f: (a) => +a.pp_goals }, xtoi: { h: 'TOI/G', f: (a) => +a.toi_pg, d: 1 },
    xgoalp: { h: 'Goal chance', f: (a) => 100 * (1 - Math.exp(-(+a.shots / Math.max(1, +a.gp)) * ((+a.goals + 2) / (+a.shots + 20)))), d: 0 },
    nmin: { h: 'Min', f: (a) => a.min / a.gp, d: 1 }, npts: { h: 'Points', f: (a) => a.pts / a.gp, d: 1 }, nreb: { h: 'Reb', f: (a) => a.reb / a.gp, d: 1 }, nast: { h: 'Ast', f: (a) => a.ast / a.gp, d: 1 }, n3: { h: 'Threes', f: (a) => a.threes / a.gp, d: 1 },
    nstl: { h: 'Steals', f: (a) => a.stl / a.gp, d: 1 }, nblk: { h: 'Blocks', f: (a) => a.blk / a.gp, d: 1 }, ntov: { h: 'Turnovers', f: (a) => a.tov / a.gp, d: 1 }, nfga: { h: 'Shots', f: (a) => a.fga / a.gp, d: 1 }, nfgp: { h: 'FG %', f: (a) => a.fga ? 100 * a.fgm / a.fga : 0, d: 1 },
    n3a: { h: '3-pt shots', f: (a) => a.tpa / a.gp, d: 1 }, n3p: { h: '3-pt %', f: (a) => a.tpa ? 100 * a.threes / a.tpa : 0, d: 1 }, nfta: { h: 'Free throws', f: (a) => a.fta / a.gp, d: 1 }, nftp: { h: 'FT %', f: (a) => a.fta ? 100 * a.ftm / a.fta : 0, d: 1 },
    sv: { h: 'Saves', f: (a) => a.sv }, sa: { h: 'Shots against', f: (a) => a.sa }, svp: { h: 'Save %', f: (a) => a.sa ? a.sv / a.sa : 0, d: 3 }, ga: { h: 'GA', f: (a) => a.ga }
  };
  function aggPlayer(M, p) {
    const rows = K.eligibleRows(M.sp, p); const a = { gp: rows.length };
    const sum = (k) => rows.reduce((s, r) => s + (r[k] || 0), 0);
    if (FB(M.sp)) Object.assign(a, { tgt: S.sp === 'ncaaf' ? sum('rec') : sum('targets'), rec: sum('rec'), recy: sum('rec_yds'), rectd: sum('rec_td'), att: sum('rush_att'), rushy: sum('rush_yds'), rushtd: sum('rush_td'), cmp: sum('pass_cmp'), patt: sum('pass_att'), passy: sum('pass_yds'), passtd: sum('pass_td'), ints: sum('ints'), tds: sum('tot_td') });
    else if (M.sp === 'nba') ['min', 'pts', 'reb', 'ast', 'threes', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpa', 'ftm', 'fta'].forEach((k) => { a[k] = sum(k); });
    else Object.assign(a, { g: sum('goals'), a: sum('assists'), sh: sum('shots'), toi: sum('toi'), sv: sum('saves'), sa: sum('shots_against'), ga: sum('goals_against') });
    return a;
  }
  function renderPlayers() {
    const sp = S.sp, M = S.M[sp]; const cats = PCATS[sp]; const cat = S.players.cat[sp] || Object.keys(cats)[0]; S.players.cat[sp] = cat;
    const q = S.players.q.trim().toLowerCase();
    if (cats[cat].trend) return renderTrend(M, cats, cat, q);
    if (cats[cat].xg) return renderXg(cats[cat].xg, '<div class="seg-ctl" role="tablist">' + Object.keys(cats).map((k) => '<button type="button" data-cat="' + k + '" class="' + (k === cat ? 'on' : '') + '">' + cats[k].label + '</button>').join('') + '</div>');
    if (cats[cat].adv) return renderAdvPlayers(sp, cats, cat, q);
    let list = Object.values(M.players).map((p) => ({ p, a: aggPlayer(M, p) }));
    list = list.filter((x) => {
      if (q && !(x.p.name.toLowerCase().includes(q) || x.p.team.toLowerCase().includes(q))) return false;
      if (FB(sp)) { if (cat === 'rec') return x.a.tgt > 0; if (cat === 'rush') return x.a.att > 0; if (cat === 'pass') return x.a.patt > 0; return x.a.tds > 0; }
      if (sp === 'nba') return x.a.gp > 0;
      return cat === 'gk' ? x.p.pos === 'G' && x.a.sa > 0 : x.p.pos !== 'G';
    });
    const cols = [{ k: 'name', h: 'Player', v: (r) => r.p.name, f: (r) => r.p.name }, { k: 'team', h: 'Team', v: (r) => (M.abbr[r.p.team] || r.p.team), f: (r) => M.abbr[r.p.team] || r.p.team }].concat(cats[cat].cols.map((c) => ({ k: c, h: CD[c].h, n: 1, v: (r) => CD[c].f(r.a), f: (r) => { const v = CD[c].f(r.a); return CD[c].d ? v.toFixed(CD[c].d) : v; } })));
    const tid = 'players-' + sp + cat; if (!S.players.sort[tid]) S.players.sort[tid] = { key: cats[cat].cols[cats[cat].cols.indexOf(cats[cat].cols.find((c) => c !== 'gp'))], dir: 'desc' };
    const st = S.players.sort[tid]; list.forEach((r) => { r._attr = 'data-pid="' + esc(r.p.id) + '"'; });
    let h = '<div class="toolbar"><div class="seg-ctl" role="tablist">' + Object.keys(cats).map((k) => '<button type="button" data-cat="' + k + '" class="' + (k === cat ? 'on' : '') + '">' + cats[k].label + '</button>').join('') + '</div><label class="f grow">Search<input id="p-q" type="search" placeholder="Player or team" value="' + esc(S.players.q) + '"></label></div>';
    if (S.players.sel && M.players[S.players.sel]) h += playerPanel(M, M.players[S.players.sel]);
    list = list.slice(0, 400);
    h += table(tid, cols, list, S.players.sort, 'players');
    return h;
  }
  // Dec 28 (Keith): who is hot: shots on goal and goals over the last 10 days, against his season average
  function renderTrend(M, cats, cat, q) {
    const last = M.playerRows.reduce((m, r) => (r.date > m ? r.date : m), ''), from = new Date(new Date(last).getTime() - 10 * 864e5).toISOString();
    const tdy = dayKey(new Date().toISOString()), nt = ((S.top && S.top.nights) || []).find((n) => n.day === tdy && (n.games || []).length);
    const fix = { LAK: 'LA', SJS: 'SJ', TBL: 'TB', NJD: 'NJ' }, tonight = new Set(nt ? nt.games.flatMap((g) => [g.away, g.home]).map((t) => fix[t] || t) : []), only = !!nt && S.xgv.tall !== '1';
    const L = Object.values(M.players).filter((p) => p.pos !== 'G' && (!q || p.name.toLowerCase().includes(q) || p.team.toLowerCase().includes(q))).map((p) => {
      const R10 = p.rows.filter((r) => r.date > from), gp = p.rows.length;
      if (R10.length < 2 || !gp) return null;
      const sog = R10.reduce((s, r) => s + (r.shots || 0), 0), g = R10.reduce((s, r) => s + (r.goals || 0), 0), ss = p.rows.reduce((s, r) => s + (r.shots || 0), 0), sg = p.rows.reduce((s, r) => s + (r.goals || 0), 0);
      return { p, ab: M.abbr[p.team] || p.team, n: R10.length, sog, spg: sog / R10.length, sseas: ss / gp, g, gpg: g / R10.length, gseas: sg / gp, list: R10.slice().reverse() };
    }).filter((x) => x && (!only || tonight.has(x.ab)));
    const arrow = (now, seas, d) => { const df = now - seas; return '<span class="' + (df > 0.05 ? 'pos' : df < -0.05 ? 'neg' : '') + '">' + (df > 0.05 ? '\u25b2 +' : df < -0.05 ? '\u25bc ' : '') + df.toFixed(d) + '</span>'; };
    const games = (x, k) => '<small class="glog">' + x.list.map((r) => r[k] || 0).join(' \u00b7 ') + '</small>';
    const row = (x, i, a, b) => '<tr data-pid="' + esc(x.p.id) + '" class="click"><td>' + (i + 1) + '</td><td><b>' + esc(x.p.name) + '</b> <small>' + esc(x.ab + (x.p.pos ? ' ' + x.p.pos : '')) + '</small>' + (tonight.has(x.ab) ? ' <span class="count-pill">tonight</span>' : '') + '</td><td class="n">' + x.n + '</td>' + a + b + '</tr>';
    const S1 = L.slice().sort((a, b) => b.spg - a.spg || b.sog - a.sog).slice(0, 25), G1 = L.filter((x) => x.g > 0).sort((a, b) => b.g - a.g || b.gpg - a.gpg).slice(0, 25);
    let h = '<div class="toolbar"><div class="seg-ctl" role="tablist">' + Object.keys(cats).map((k) => '<button type="button" data-cat="' + k + '" class="' + (k === cat ? 'on' : '') + '">' + cats[k].label + '</button>').join('') + '</div>' +
      (nt ? '<div class="seg-ctl"><button type="button" data-xg="tall:0" class="' + (only ? 'on' : '') + '" aria-pressed="' + only + '">Playing tonight</button><button type="button" data-xg="tall:1" class="' + (only ? '' : 'on') + '" aria-pressed="' + !only + '">Everyone</button></div>' : '') +
      '<label class="f grow">Search<input id="p-q" type="search" placeholder="Player or team" value="' + esc(S.players.q) + '"></label></div>';
    if (S.players.sel && M.players[S.players.sel]) h += playerPanel(M, M.players[S.players.sel]);
    h += '<p class="lede">Who is hot over the <b>last 10 days</b> (games since ' + esc(fmtShort.format(new Date(from))) + '), against his own season average. \u25b2 means he is above his season pace. Tap a player for his game log.' + (only ? ' Showing teams that play tonight.' : '') + '</p>';
    h += '<div class="trend2"><div><h3>\ud83c\udfaf Shots on goal</h3><div class="tscroll"><table class="data"><thead><tr><th>#</th><th>Player</th><th class="n">GP</th><th class="n">SOG/game</th><th class="n">vs season</th><th>Each game (newest first)</th></tr></thead><tbody>' +
      (S1.map((x, i) => row(x, i, '<td class="n"><b>' + x.spg.toFixed(1) + '</b></td><td class="n">' + arrow(x.spg, x.sseas, 1) + '</td>', '<td>' + games(x, 'shots') + '</td>')).join('') || '<tr><td colspan="6">Nobody yet.</td></tr>') + '</tbody></table></div></div>' +
      '<div><h3>\ud83d\udea8 Goals</h3><div class="tscroll"><table class="data"><thead><tr><th>#</th><th>Player</th><th class="n">GP</th><th class="n">Goals</th><th class="n">Per game vs season</th><th>Each game (newest first)</th></tr></thead><tbody>' +
      (G1.map((x, i) => row(x, i, '<td class="n"><b>' + x.g + '</b></td><td class="n">' + x.gpg.toFixed(2) + ' ' + arrow(x.gpg, x.gseas, 2) + '</td>', '<td>' + games(x, 'goals') + '</td>')).join('') || '<tr><td colspan="6">Nobody yet.</td></tr>') + '</tbody></table></div></div></div>';
    return h + '<p class="note">Hot streaks are real but short: a player\'s season rate still predicts his next game better than his last 10 days alone, which is why the model blends both.</p>';
  }
  // Usage (nflverse) and Shooting (NHL stats API) views: season rows straight from the extra data files
  function renderAdvPlayers(sp, cats, cat, q) {
    const rows = (S.adv && S.adv[sp]) || [];
    let list = rows.map((r) => ({ p: { name: r.name, team: r.team, pos: r.pos }, a: r }));
    if (q) list = list.filter((x) => (x.p.name || '').toLowerCase().includes(q) || (x.p.team || '').toLowerCase().includes(q));
    if (FB(sp)) list = list.filter((x) => x.p.pos !== 'QB' || +x.a.carries >= 20);
    const cols = [{ k: 'name', h: 'Player', v: (r) => r.p.name, f: (r) => r.p.name }, { k: 'team', h: 'Team', v: (r) => r.p.team, f: (r) => r.p.team + (r.p.pos ? ' ' + r.p.pos : '') }].concat(cats[cat].cols.map((c) => ({ k: c, h: CD[c].h, n: 1, v: (r) => CD[c].f(r.a), f: (r) => { const v = CD[c].f(r.a); return CD[c].d != null ? v.toFixed(CD[c].d) + (/chance|share/i.test(CD[c].h) ? '%' : '') : v; } })));
    const tid = 'players-' + sp + cat; if (!S.players.sort[tid]) S.players.sort[tid] = { key: FB(sp) ? 'xtdp' : 'xgoalp', dir: 'desc' };
    let h = '<div class="toolbar"><div class="seg-ctl" role="tablist">' + Object.keys(cats).map((k) => '<button type="button" data-cat="' + k + '" class="' + (k === cat ? 'on' : '') + '">' + cats[k].label + '</button>').join('') + '</div><label class="f grow">Search<input id="p-q" type="search" placeholder="Player or team" value="' + esc(S.players.q) + '"></label></div>';
    if (!rows.length) return h + '<p class="lede">This data has not loaded yet. It refreshes with the rest of the stats each morning and afternoon.</p>';
    h += '<p class="lede">' + (FB(sp)
      ? 'Season usage from nflverse (free open NFL data). Target share and WOPR show how much of the passing game runs through a player; EPA is expected points added. TD chance is a rough per-game estimate from season and last-4-game touchdowns, pulled toward average early in the season.'
      : 'Season shooting from the NHL\'s own stats. Goal chance is a rough per-game estimate: shots per game times shooting %, with shooting % pulled toward the league norm because it swings a lot over small samples.') + '</p>';
    h += table(tid, cols, list.slice(0, 400), S.players.sort, 'players');
    return h;
  }
  /* ---------- Expected goals (Dec 13): our own numbers from the NHL's public shot data, data/nhl_xg.json from routine/nhl_picks.py ---------- */
  /* ---------- Top 10 (Dec 24, Keith): most expected shots on goal and likeliest goal scorers tonight, from the Rox Locks shots model + Goal Test ---------- */
  // Dec 26 (Keith): tap a shooter for his whole range: the chance of 1+ to 6+ shots with a fair price for each, and each exact count.
  // Same negative binomial the model uses (mean = expected shots, size r from the night's file), so 2+/3+/4+ match the table.
  function shotLadder(s, r, cols) {
    const mu = s.xs, R = r || 19, q = R / (R + mu), pm = [Math.pow(q, R)];
    for (let k = 1; k <= 12; k++) pm.push(pm[k - 1] * (k - 1 + R) / k * (1 - q));
    const atl = (k) => 1 - pm.slice(0, k).reduce((a, v) => a + v, 0), pc = (v) => (v > 0.995 ? '99+' : v < 0.005 ? '<1' : Math.round(100 * v)) + '%';
    const fair = (p) => (p >= 0.995 || p <= 0.005 ? '\u2013' : p >= 0.5 ? '\u2212' + Math.round(100 * p / (1 - p)) : '+' + Math.round(100 * (1 - p) / p));
    const top = pm.slice(0, 8).reduce((b, v, k) => (v > pm[b] ? k : b), 0), dk = s.line && s.line.need, sog = s.sog;
    // Dec 26 (Keith): how often he really got there this season (saved with the list, before the game)
    const H = s.hist && s.hist.gp ? s.hist : null, hr = (L, k) => L.filter((v) => v >= k).length + '/' + L.length;
    let h = '<tr class="xrow"><td colspan="' + cols + '"><div class="ladder"><div><h4>Chance of at least</h4><table class="data mini"><thead><tr><th>Shots</th><th>Bet</th><th class="n">Chance</th><th class="n">Fair odds</th>' + (H ? '<th class="n">Last 5</th><th class="n">Last 10</th>' + (H.l20 ? '<th class="n">Last 20</th>' : '') + '<th class="n">Season</th>' : '') + '</tr></thead><tbody>';
    for (let k = 1; k <= 6; k++) h += '<tr' + (k === dk ? ' class="dk"' : '') + '><td>' + k + '+</td><td>Over ' + (k - 0.5) + (k === dk ? ' <span class="count-pill">DK ' + esc(s.line.odds) + '</span>' : '') + '</td><td class="n"><b>' + pc(atl(k)) + '</b></td><td class="n">' + fair(atl(k)) + '</td>' + (H ? '<td class="n">' + hr(H.last.slice(-5), k) + '</td><td class="n">' + hr(H.last, k) + '</td>' + (H.l20 ? '<td class="n">' + hr(H.l20, k) + '</td>' : '') + '<td class="n">' + H.atl[k - 1] + '/' + H.gp + ' <small>' + Math.round(100 * H.atl[k - 1] / H.gp) + '%</small></td>' : '') + '</tr>';
    h += '</tbody></table>' + (H ? '<p class="note">Last ' + H.last.length + ' games, oldest to newest: <b>' + H.last.join(', ') + '</b> shots. Season: ' + ((H.sog != null ? H.sog : H.atl.reduce((a, v) => a + v, 0)) / H.gp).toFixed(1) + ' a game over ' + H.gp + ' games.</p>' : '') + '</div><div><h4>Exactly</h4><div class="bars">';
    const ex = pm.slice(0, 7).concat([atl(7)]);
    ex.forEach((v, k) => { h += '<div class="bar' + (sog != null && (k === sog || (k === 7 && sog >= 7)) ? ' got' : '') + '"><span class="bk">' + (k === 7 ? '7+' : k) + '</span><span class="bt"><i style="width:' + Math.round(100 * v / ex[top]) + '%"></i></span><span class="bv">' + pc(v) + '</span></div>'; });
    h += '</div></div></div><p class="note">' + esc(s.name) + '\'s ' + mu.toFixed(1) + ' expected shots is his average over many nights like this one, not a forecast of one number. His single likeliest count is ' + top + ' (' + pc(pm[top]) + '), and he gets ' + Math.floor(mu) + '+ ' + pc(atl(Math.floor(mu))) + ' of the time. Fair odds = the price where a bet breaks even' + (dk ? '; a DraftKings price longer than that is value' : '') + '.' + (sog != null ? ' He had <b>' + sog + '</b> (highlighted).' : '') + '</p></td></tr>';
    return h;
  }
  /* ---------- Dec 27 (Keith): live grading on Tonight. ESPN box scores every minute while tonight's games are on; our picks turn
     green with HIT, pulse gold when one away, and a goal / TD pops up. Display only: the next-morning grading stays the record. ---------- */
  const LPATH = { nhl: 'hockey/nhl', nfl: 'football/nfl', ncaaf: 'football/college-football', nba: 'basketball/nba' }, LIVE = { nhl: {}, nfl: {}, ncaaf: {}, nba: {} };
  const nkey = (n) => K.normName(String(n || '').replace(/\s+(jr|sr|ii|iii|iv|v)\.?$/i, ''));
  const liveDayParam = (() => { const m = location.search.match(/[?&]liveday=(\d{8})/); return m ? m[1] : null; })();   // testing: replay a finished night
  const topOf = (sp) => ({ nfl: S.topNfl, ncaaf: S.topNcaaf, nba: S.topNba }[sp] || S.top);
  const FBS = (sp) => sp === 'nfl' || sp === 'ncaaf';
  function liveNight(sp) {
    const T = topOf(sp), all = (T && (T.nights || [T])) || [];
    if (liveDayParam) { const d = liveDayParam.slice(0, 4) + '-' + liveDayParam.slice(4, 6) + '-' + liveDayParam.slice(6); return all.find((n) => n.day === d) || null; }
    const tdy = dayKey(new Date().toISOString()); return all.find((n) => n.day === tdy && !n.graded && n.status !== 'preview') || null;
  }
  async function liveTick(sp) {
    const L = LIVE[sp]; clearTimeout(L.timer); L.timer = null;
    const T = liveNight(sp); if (!T) return;
    if (document.hidden) { L.waiting = true; return; }
    const get = (u) => fetch('https://site.api.espn.com/apis/site/v2/sports/' + LPATH[sp] + '/' + u, { cache: 'no-store' }).then((r) => r.json());
    let more = false;
    try {
      const sb = await get('scoreboard?dates=' + (liveDayParam || T.day.replace(/-/g, '')));
      L.stats = L.stats || {}; L.byId = L.byId || {}; L.games = L.games || {}; L.done = L.done || {};
      await Promise.all((sb.events || []).map(async (e) => {
        const st = e.status && e.status.type ? e.status.type.state : 'pre', short = (e.status && e.status.type && e.status.type.shortDetail) || '';
        L.games[e.id] = { st, short };
        if (st !== 'post') more = true;
        if (st === 'pre' || L.done[e.id]) return;
        const j = await get('summary?event=' + e.id);
        ((j.boxscore && j.boxscore.players) || []).forEach((tp) => (tp.statistics || []).forEach((g) => {
          const keys = g.keys || [];
          (g.athletes || []).forEach((a) => {
            const v = (k) => { const i = keys.indexOf(k); return i < 0 ? null : parseFloat(a.stats[i]) || 0; };
            const id = a.athlete && a.athlete.id, nm = nkey(a.athlete && a.athlete.displayName), o = L.stats[nm] || (L.stats[nm] = { eid: e.id });
            o.eid = e.id;
            if (sp === 'nhl') { if (v('shotsTotal') != null) o.sog = v('shotsTotal'); if (v('goals') != null) o.g = v('goals'); }
            else if (sp === 'nba') { if (v('points') != null) { o.pts = v('points'); o.reb = v('rebounds'); o.ast = v('assists'); o.threes = v('threePointFieldGoalsMade-threePointFieldGoalsAttempted') || 0; } }
            else { if (v('passingYards') != null) o.pass = v('passingYards');
              if (v('receivingYards') != null) { o.rec = v('receivingYards'); o.rtd = v('receivingTouchdowns'); } if (v('rushingYards') != null) { o.rush = v('rushingYards'); o.utd = v('rushingTouchdowns'); }
              if (v('kickReturnTouchdowns') != null) o.ktd = v('kickReturnTouchdowns'); if (v('puntReturnTouchdowns') != null) o.ptd = v('puntReturnTouchdowns');
              o.td = (o.rtd || 0) + (o.utd || 0) + (o.ktd || 0) + (o.ptd || 0); }
            if (id) L.byId[id] = o;
          });
        }));
        if (st === 'post') L.done[e.id] = 1;
      }));
      L.at = Date.now(); L.err = null;
    } catch (err) { L.err = err.message; more = true; }
    livePops(sp, T);
    if (S.sp === sp && S.tab === 'xg') { const y = window.scrollY; render(); window.scrollTo(0, y); }
    if (more) L.timer = setTimeout(() => liveTick(sp), 60000);
  }
  function liveStart(sp) { const L = LIVE[sp]; if (L.timer || L.busy || !LPATH[sp] || !liveNight(sp)) return; if (L.at && Date.now() - L.at < 55000) { L.timer = setTimeout(() => liveTick(sp), 60000 - (Date.now() - L.at)); return; } L.busy = true; liveTick(sp).finally(() => { L.busy = false; }); }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) Object.keys(LIVE).forEach((sp) => { if (LIVE[sp].waiting) { LIVE[sp].waiting = false; liveTick(sp); } }); });
  const NEED1 = (k) => k.kind === 'goal' || k.kind === 'td';
  function liveOf(sp, k) { // -> null (no live data) or {st: live|one|hit|miss, v, short}
    const L = LIVE[sp]; if (!L.stats) return null;
    const s = (sp !== 'nhl' && k.pid && L.byId[k.pid]) || L.stats[nkey(k.name)]; if (!s) return null;
    const g = L.games[s.eid] || {}, kind = k.kind || (sp === 'nhl' ? 'shots' : 'td');
    const v = sp === 'nhl' ? (kind === 'goal' ? s.g : s.sog) : sp === 'nba' ? s[kind] : kind === 'td' ? s.td : kind === 'rec' ? s.rec : kind === 'pass' ? s.pass : kind === 'rr' ? (s.rush != null || s.rec != null ? (s.rush || 0) + (s.rec || 0) : undefined) : s.rush;
    if (v == null) return g.st === 'post' ? { st: 'miss', v: 0, short: g.short } : null;
    const need = NEED1(k) ? 1 : k.need || 1, out = { v, short: g.short };
    if (v >= need) out.st = 'hit'; else if (g.st === 'post') out.st = 'miss'; else if (g.st === 'in') out.st = (sp === 'nhl' ? kind === 'shots' && need - v === 1 : sp === 'nba' ? need - v <= (kind === 'pts' ? 3 : 1) : kind !== 'td' && need - v <= 10) ? 'one' : 'live'; else return null;
    return out;
  }
  const UNIT = { shots: 'SOG', goal: 'G', td: 'TD', rec: 'rec yds', rush: 'rush yds', pass: 'pass yds', rr: 'rush+rec yds', pts: 'pts', reb: 'reb', ast: 'ast', threes: '3PM' };
  function livePops(sp, T) {
    const L = LIVE[sp], key = 'ss-pop-' + sp + '-' + T.day; let seen = {};
    try { seen = JSON.parse(sessionStorage.getItem(key) || '{}'); } catch (e) { /* ignore */ }
    const first = !L.primed; L.primed = true; L.fresh = L.fresh || {};
    (T.picks || []).forEach((k) => {
      const lv = liveOf(sp, k), id = k.kind + '|' + (k.pid || k.name); if (!lv || lv.st !== 'hit' || seen[id]) return;
      seen[id] = 1; if (first) return;
      L.fresh[id] = Date.now();
      if (NEED1(k)) popUp((sp === 'nhl' ? '\ud83d\udea8 GOAL! ' : '\ud83c\udfc8 TOUCHDOWN! ') + k.name, (sp === 'nhl' ? 'Anytime goal ' : 'Anytime TD ') + (k.odds || '') + ' \u2705 HIT', sp === 'nhl');
      else popUp('\u2705 HIT: ' + k.name, k.need + '+ ' + UNIT[k.kind] + ' ' + (k.odds || '') + ' (has ' + lv.v + ')');
    });
    try { sessionStorage.setItem(key, JSON.stringify(seen)); } catch (e) { /* ignore */ }
  }
  // Jan 1 2027 (Keith): an anytime GOAL hit gets a red flashing police light (goal = true)
  function popUp(title, sub, goal) {
    let box = document.getElementById('lpops'); if (!box) { box = document.createElement('div'); box.id = 'lpops'; box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
    const d = document.createElement('div'); d.className = 'lpop' + (goal ? ' goal' : ''); d.innerHTML = '<b>' + (goal ? '<span class="siren" aria-hidden="true"></span>' : '') + esc(title) + '</b><span>' + esc(sub) + '</span>'; box.appendChild(d);
    setTimeout(() => { d.classList.add('out'); setTimeout(() => d.remove(), 600); }, 7000);
  }
  function liveBadge(lv, k) {
    if (!lv) return '';
    const u = UNIT[k.kind] || '', n = lv.v + (u ? ' ' + u : '');
    return ' <span class="lvb lv-' + lv.st + '">' + (lv.st === 'hit' ? '\u2705 HIT \u00b7 ' + n : lv.st === 'one' ? '\ud83d\udd25 ONE TO GO \u00b7 ' + n : lv.st === 'miss' ? '\u274c ' + n + ' \u00b7 final' : 'LIVE \u00b7 ' + n + (lv.short ? ' \u00b7 ' + esc(lv.short) : '')) + '</span>';
  }

  // Dec 26 (Keith): tonight's picks, as if selling them: picked by rules (model chance vs the price, checked against his real
  // hit rates), locked at the final look, graded the next morning (Accuracy). Dec 27: NFL picks too, and live states
  const BOOKN = { draftkings: 'DraftKings', fanduel: 'FanDuel', betmgm: 'BetMGM', caesars: 'Caesars', fanatics: 'Fanatics', betrivers: 'BetRivers', espnbet: 'ESPN BET', espn: 'ESPN line', thescorebet: 'theScore', bet365: 'bet365', hardrock: 'Hard Rock' };
  const BETN = { shots: (k) => k.need + '+ shots on goal', goal: () => 'Anytime goal', td: () => 'Anytime TD', rec: (k) => k.need + '+ receiving yards', rush: (k) => k.need + '+ rushing yards',
    pass: (k) => k.need + '+ passing yards', rr: (k) => k.need + '+ rush + rec yards', ml: (k) => k.team + ' to win', total: (k) => (k.side === 'over' ? 'Over ' : 'Under ') + k.line + ' points',
    pts: (k) => k.need + '+ points', reb: (k) => k.need + '+ rebounds', ast: (k) => k.need + '+ assists', threes: (k) => k.need + '+ threes made' };
  function pickLine(k, sp) {
    sp = sp || 'nhl';
    const pc = (v) => Math.round(100 * v) + '%', fr = (a) => a[0] + ' of ' + (a[1] === 5 || a[1] === 10 ? 'his last ' + a[1] : a[1]);
    const bet = (BETN[k.kind] || BETN.shots)(k), u = UNIT[k.kind] || '';
    const res = k.hit == null ? (k.got === undefined ? '' : ' <span class="count-pill">no game</span>') : ' <b class="' + (k.hit ? 'pos' : 'neg') + '">' + (k.hit ? '\u2705 ' : '\u274c ') + k.got + ' ' + (u === 'G' ? 'G' : u === 'SOG' ? 'shots' : u) + '</b>';
    const lv = k.hit == null && k._live !== undefined ? k._live : null;
    const why = k.kind === 'goal' ? 'Our chance ' + pc(k.p) + ' vs the price\'s ' + pc(k.price) + (k.g10 ? '. ' + k.g10[0] + ' goals in his last ' + k.g10[1] : '') + (k.gt ? '. Goal Test pick' : '')
      : k.kind === 'shots' || !k.kind ? 'Our chance ' + pc(k.p) + ' vs the price\'s ' + pc(k.price) + ' (' + (k.xs || 0).toFixed(1) + ' expected shots). Hit it in ' + fr(k.r5) + ', ' + fr(k.r10) + (k.rs ? ', and ' + k.rs[0] + ' of ' + k.rs[1] + ' games this season' : '')
      : 'Our chance ' + pc(k.p) + ' vs the price\'s ' + pc(k.price) + '. ' + (k.kind === 'td' ? 'Scored' : 'Reached it') + ' in ' + fr(k.r5 || [0, 0]) + ', ' + fr(k.r10 || [0, 0]) + (k.rs ? ', and ' + k.rs[0] + ' of ' + k.rs[1] + ' games this season' : '') + (k.inj ? '. Listed ' + k.inj : '');
    const when = sp !== 'nhl' && k.start ? ' \u00b7 ' + fmtTime.format(new Date(k.start)) : '';
    const id = k.kind + '|' + (k.pid || k.name), fresh = lv && LIVE[sp].fresh && Date.now() - (LIVE[sp].fresh[id] || 0) < 9000;
    return '<li class="pk' + (lv ? ' lv-' + lv.st : '') + (fresh ? ' justhit' : '') + '"><div class="pk-h"><b>' + esc(k.name) + '</b> <span class="pk-g">' + esc(k.team + (k.opp ? (k.home === false ? ' @ ' : ' v ') + k.opp : '')) + when + '</span></div><div class="pk-b"><span class="pk-bet">' + bet + '</span> <span class="pk-o">' + esc(k.odds) + '</span> <small>' + esc(BOOKN[k.book] || k.book || '') + '</small>' + (pay20(k.odds) ? ' <span class="pk-pay">$' + STAKE + ' pays ' + money(pay20(k.odds)) + '</span>' : '') + res + liveBadge(lv, k) + '</div><div class="pk-w">' + esc(why) + '.</div></li>';
  }
  // Dec 31 (Keith): hockey game picks, a paper trial: totals where our model's own chance beats the best price by 5%+, and the 3 likeliest winners as leans
  const GP_CARDS = [['total', '\ud83d\udcca Totals (trial)', 'Over or under the book total where our model\'s own goal total says the price is off by 5%+. Up to 3 a night.'],
    ['lean', '\ud83c\udfd2 Moneyline leans', 'The 3 likeliest winners tonight by our chance. Likeliest, not value: they are usually favourites.']];
  // Jan 1 2027 (Keith): football game picks too (totals, moneyline value and leans), the same trial
  const GP_CARDS_FB = [['total', '\ud83d\udcca Totals (trial)', 'Over or under the book total where our model\'s own projected total says the price is off by 5%+. Up to 3 a day.'],
    ['ml', '\ud83d\udcb5 Moneyline value (trial)', 'Teams our own ratings give a better chance than the best price by 5%+ (priced -250 to +250). Usually underdogs: the market disagrees with us.'],
    ['lean', '\ud83c\udfc8 Moneyline leans', 'The 3 likeliest winners by our blended chance. Likeliest, not value: they are usually favourites, handy as parlay legs.']];
  const GPC = (sp) => (FBS(sp) ? GP_CARDS_FB : GP_CARDS), GPU = (sp) => (FBS(sp) ? 'points' : 'goals');
  function gameLine(k, unit) {
    unit = unit || k._u || 'goals';
    const pc = (v) => Math.round(100 * v) + '%', g = k.away + ' @ ' + k.home;
    const bet = k.kind === 'ml' ? esc(k.team) + ' to win' : (k.side === 'over' ? 'Over ' : 'Under ') + k.line + ' ' + unit;
    const res = k.hit == null ? (k.got != null ? ' <span class="count-pill">push</span>' : '') : ' <b class="' + (k.hit ? 'pos' : 'neg') + '">' + (k.hit ? '\u2705 ' : '\u274c ') + esc(k.kind === 'ml' ? k.got + ' final' : k.got + ' ' + unit) + '</b>';
    const why = 'Our chance ' + pc(k.p) + ' vs the price\'s ' + pc(k.price) + (k.kind === 'total' && k.tot ? ' (our total ' + k.tot.toFixed(1) + ' ' + unit + ')' : '');
    return '<li class="pk"><div class="pk-h"><b>' + bet + '</b> <span class="pk-g">' + esc(g) + (k.day ? ' \u00b7 ' + esc(fmtShort.format(new Date(k.day + 'T12:00:00Z'))) : '') + '</span></div><div class="pk-b"><span class="pk-o">' + esc(k.odds) + '</span> <small>' + esc(BOOKN[k.book] || k.book || '') + '</small>' + res + '</div><div class="pk-w">' + why + '</div></li>';
  }
  const gpRec = (L) => { const d = (a) => { a = parseInt(String(a).replace('\u2212', '-'), 10); return a > 0 ? 1 + a / 100 : 1 + 100 / -a; }, G = L.filter((k) => k.hit != null), w = G.filter((k) => k.hit).length; return { n: G.length, w, u: G.reduce((x, k) => x + (k.hit ? d(k.odds) - 1 : -1), 0) }; };
  const gpUnits = (u) => '<b class="' + (u >= 0 ? 'pos' : 'neg') + '">' + (u >= 0 ? '+' : '\u2212') + Math.abs(u).toFixed(2) + 'u</b>';
  function gameCard(T, sp) {
    sp = sp || 'nhl';
    const P = T.game_picks; if (!P) return '';
    const R = ((topOf(sp) || {}).record || {}).game_picks || [], u = GPU(sp);
    return '<div class="plc gpc"><h4>' + (FBS(sp) ? '\ud83c\udfc8' : '\ud83c\udfd2') + ' Game picks <span class="ourpick">TRIAL</span> <span class="pc-s">moneylines and totals, their own record, not in the email</span></h4><div class="pcards">' + GPC(sp).map(([t, l, d]) => {
      const G = P.filter((k) => k.tier === t), r = gpRec(R.filter((k) => k.tier === t));
      return '<div class="pc1 pc-' + t + '"><h4>' + l + '</h4><p class="pc-d">' + esc(d) + '</p>' + (G.length ? '<ul class="pks">' + G.map((k) => gameLine(k, u)).join('') + '</ul>' : '<p class="note">' + (t === 'lean' ? 'No prices yet.' : 'Nothing passes the rule today.') + '</p>') + (r.n ? '<p class="pc-r">So far: ' + r.w + '-' + (r.n - r.w) + ', ' + gpUnits(r.u) + '</p>' : '') + '</div>';
    }).join('') + '</div>' + (T.game_rules ? '<details class="note"><summary>How game picks work</summary>' + esc(T.game_rules) + ' Graded the next morning from the final scores (overtime' + (FBS(sp) ? '' : ' and shootouts') + ' count' + (FBS(sp) ? 's' : '') + ', a total landing on the line is a push).</details>' : '') + '</div>';
  }
  function pickCard(T, done, sp) {
    sp = sp || 'nhl';
    const P = T.picks;
    if (!P) return '';
    const nfl = sp !== 'nhl';
    const won = P.filter((k) => k.hit === true).length, gr = P.filter((k) => k.hit != null).length;
    const liveOn = (liveDayParam || !done) && LIVE[sp].stats && liveNight(sp) === T;
    const L = P.map((k) => Object.assign({}, k, liveOn ? { _live: liveOf(sp, k), hit: undefined, got: undefined } : {}));
    let cnt = '';
    if (liveOn) { const c = { hit: 0, one: 0, live: 0, miss: 0 }; L.forEach((k) => { if (k._live) c[k._live.st]++; }); const pend = L.length - c.hit - c.miss; const allF = Object.values(LIVE[sp].games || {}).every((g) => g.st === 'post'); cnt = '<span class="lvcount">' + (allF ? 'Results:' : '<i class="dot" aria-hidden="true"></i> Live:') + ' <b class="pos">' + c.hit + ' hit</b>' + (c.one ? ', <b class="gold">' + c.one + ' one to go</b>' : '') + ', ' + pend + ' to go' + (c.miss ? ', ' + c.miss + ' missed' : '') + '</span>'; }
    const stat = done ? 'Graded: ' + won + ' of ' + gr + ' hit' : nfl ? (T.status === 'final' ? 'Final: every game\'s picks are locked' : 'Each game\'s picks lock about an hour before its ' + (sp === 'nba' ? 'tip-off' : 'kickoff') + '; until then they are redone every half hour') : T.status === 'final' ? 'Final: locked at the last look before puck drop' : 'Not final yet: redone every hour until about an hour before the first puck drop';
    let h = '<section class="card pcard"><div class="pc-h"><h2>Tonight\'s picks <span class="ourpick big">OUR PICKS</span></h2><span>' + stat + '</span>' + cnt + '</div>';
    if (!P.length) return h + '<p class="note">No bets pass the rules tonight. That happens: the prices are close to our numbers.</p>' + (sp === 'nhl' || FBS(sp) ? gameCard(T, sp) : '') + '</section>';
    h += nhlCards(L, T, sp);
    if (sp === 'nhl' || sp === 'nba') h += parlayCard(T.day);
    if (sp === 'nhl' || FBS(sp)) h += gameCard(T, sp);
    return h + (T.pick_rules ? '<details class="note"><summary>How they are picked</summary>' + esc(T.pick_rules) + ' Each pick is graded the next morning in Accuracy, 1 unit a bet.' + (liveOn || !done ? ' During the games they update live from ESPN\'s box scores.' : '') + '</details>' : '') + '</section>';
  }
  // Dec 28 (Keith): hockey picks as cards of 3-4 players: most likely SOG and anytime goal every night, SOG value on nights with 8+ games
  const NHL_CARDS = [
    ['likely', '\ud83c\udfaf Most SOG\'s', 'Our safest shots-on-goal bets: the players likeliest to reach their number tonight. Short prices (about -250 to +100), where our chance still beats the book\'s and his real games back it up.'],
    ['goal', '\ud83d\udea8 Anytime goals', 'The same list as the main page: up to 5 players a night where our goal model beats the price by 3%+, at +400 or shorter. Goal bets miss more often than they hit, so this card is about the payout.'],
    ['value', '\ud83d\udcb2 SOG value', 'Longer shots bets (about +100 to +400) where our chance beats the price by 6% or more. They hit less often than the most likely card but pay more when they do. Only on nights with 8+ games.']];
  // Dec 28: the same cards for football and the NBA
  const FB_CARDS = [
    ['likely', '\ud83c\udfaf Most likely', 'Our safest yardage bets: short prices (about -250 to +100) where our chance beats the book\'s and his real games back it up.'],
    ['td', '\ud83c\udfc8 Anytime TD', 'Players we give a 25%+ chance to score, where our chance beats the price and he has been scoring. TD bets miss more often than they hit, so this card is about the payout.'],
    ['value', '\ud83d\udcb2 Value', 'Longer yardage bets (about +100 to +400) where our chance beats the price by 6% or more. They hit less often but pay more.'],
    ['game', '\ud83c\udfdf\ufe0f Game bets', 'Moneylines and totals where our own model beats the best price by 5%+. Only bet types that passed the backtest at closing prices show here.']];
  const NBA_CARDS = [
    ['likely', '\ud83c\udfaf Most likely', 'Our safest points, rebounds and assists bets: short prices (about -250 to +100) where our chance beats the book\'s and his real games back it up.'],
    ['threes', '\ud83c\udfc0 Threes', 'Made-threes bets where our chance beats the price and his shooting this season backs it up. Threes swing a lot, so expect some misses.'],
    ['value', '\ud83d\udcb2 Value bets', 'Longer bets (about +100 to +400) where our chance beats the price by 6% or more. Only on nights with 6+ games.']];
  // Dec 31 (Keith): every pick as a simulated $20 bet; the NBA "most likely" card named after the stats in it (like the email)
  const STAKE = 20, pay20 = (o) => { const a = parseInt(String(o).replace('\u2212', '-'), 10); if (!a) return null; const d = a > 0 ? 1 + a / 100 : 1 + 100 / -a; return STAKE * d; };
  const money = (x) => (Math.abs(x - Math.round(x)) < 0.005 ? '$' + Math.round(x) : '$' + x.toFixed(2));
  const NBA_STATN = { pts: 'Points', reb: 'Rebounds', ast: 'Assists', threes: 'Threes' };
  function nbaLikelyTitle(G) { const ks = [...new Set(G.map((k) => NBA_STATN[k.kind] || k.kind))]; return '\ud83c\udfaf ' + (!ks.length ? 'Points' : ks.length <= 2 ? ks.join(' & ') : 'Points, rebounds & assists'); }
  function parlayCard(day) {
    const E = (S.parlays || []).find((e) => e.date === day);
    if (!E || !(E.parlays || []).length) return '<div class="plc"><h4>\ud83c\udfb2 Tonight\'s parlays <span class="pc-s">$20 each</span></h4><p class="note">Our two parlays and the YOLO come with tonight\'s Rox Locks Picks email and show here once it is out.</p></div>';
    const NM = { '2-leg': 'Safer 2-leg', '3-leg': 'Bigger 3-leg', yolo: 'YOLO' };
    return '<div class="plc"><h4>\ud83c\udfb2 Tonight\'s parlays <span class="pc-s">$20 each, the same as the email</span></h4><div class="pl-grid">' + E.parlays.map((p) =>
      '<div class="pl1 pl-' + esc(p.kind) + '"><div class="pl-h"><b>' + esc(NM[p.kind] || p.kind) + (p.kind === 'yolo' ? ' ' + p.legs.length + '-leg' : '') + '</b><span class="pl-o">' + esc(p.odds) + '</span></div>' +
      '<div class="pl-s">' + Math.round(100 * p.p) + '% chance by our numbers \u00b7 <b>$' + (p.stake || STAKE) + ' pays ' + money(p.pays) + '</b></div><ul class="pl-legs">' +
      p.legs.map((l) => '<li><span class="spdot sp-' + esc(l.sp) + '"></span><b>' + esc(l.name) + '</b> <span class="pk-bet">' + esc(l.bet) + '</span> <span class="pk-o">' + esc(l.odds) + '</span>' + (l.src ? ' <small>' + esc(l.src.join(' + ')) + '</small>' : '') + '</li>').join('') + '</ul></div>').join('') +
      '</div><p class="note">The YOLO mixes our picks with KingCap\'s and the cappers\' bets that night (agreement counts). Parlays are graded in the next morning\'s results email.</p></div>';
  }
  const CARDS_OF = (sp) => (sp === 'nba' ? NBA_CARDS : FBS(sp) ? FB_CARDS : NHL_CARDS);
  function cardRec(tier, sp) {
    if (tier === 'goal' && (sp || 'nhl') === 'nhl' && S.gpicks && Array.isArray(S.gpicks.bets)) {   // Dec 29: our anytime goals' record (since its Dec 18 restart), as on the main page
      const B = S.gpicks.bets.filter((b) => b.date >= (S.gpicks.from || '') && (b.res === 'win' || b.res === 'loss'));
      if (!B.length) return '';
      const w = B.filter((b) => b.res === 'win').length, u = B.reduce((x, b) => x + (b.profit || 0) / (b.stake || 10), 0);
      return '<p class="pc-r">Our anytime goals since ' + esc(['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+String(S.gpicks.from).slice(5, 7) - 1] + ' ' + +String(S.gpicks.from).slice(8, 10)) + ': ' + w + '-' + (B.length - w) + ', <b class="' + (u >= 0 ? 'pos' : 'neg') + '">' + (u >= 0 ? '+' : '\u2212') + Math.abs(u).toFixed(2) + 'u</b></p>';
    }
    const P = ((topOf(sp || 'nhl') || {}).record || {}).picks || [], L = P.filter((k) => k.tier === tier && k.hit != null);
    if (!L.length) return '';
    const w = L.filter((k) => k.hit).length, d = (a) => { a = parseInt(a, 10); return a > 0 ? 1 + a / 100 : 1 + 100 / -a; }, u = L.reduce((x, k) => x + (k.hit ? d(k.odds) - 1 : -1), 0);
    return '<p class="pc-r">This card so far: ' + w + '-' + (L.length - w) + ', <b class="' + (u >= 0 ? 'pos' : 'neg') + '">' + (u >= 0 ? '+' : '\u2212') + Math.abs(u).toFixed(2) + 'u</b></p>';
  }
  function nhlCards(L, T, sp) {
    sp = sp || 'nhl';
    const n = (T.games || []).length, big = sp === 'nhl' ? n >= 8 : sp === 'nba' ? n >= 6 : true;
    const trial = FBS(sp) ? '<p class="note"><b>On trial.</b> Football picks started 3-15 (NFL) and 1-5 (college), so we\'re testing them on this season\'s past games before they count. Not in the Rox Locks Picks email until they pass.</p>' : '';   // Dec 29 (Keith)
    return trial + '<div class="pcards">' + CARDS_OF(sp).filter(([t]) => (t !== 'value' || big || L.some((k) => k.tier === t)) && (t !== 'game' || L.some((k) => k.tier === t))).map(([t, l, d]) => {
      const G = L.filter((k) => k.tier === t);
      if (sp === 'nba' && t === 'likely' && G.length) l = nbaLikelyTitle(G);
      return '<div class="pc1 pc-' + t + '"><h4>' + l + '</h4><p class="pc-d">' + esc(d) + '</p>' + (G.length ? '<ul class="pks">' + G.map((k) => (k.tier === 'game' ? gameLine(k, GPU(sp)) : pickLine(k, sp))).join('') + '</ul>' : '<p class="note">' + (t === 'goal' && !(T.goals || []).length ? 'No goal prices yet tonight, so no goal bets.' : 'Nothing passes the rules tonight: the prices are close to our numbers.') + '</p>') + cardRec(t, sp) + '</div>';
    }).join('') + '</div>';
  }
  // Dec 28 (Keith): SOG Projections board, a player panel on tap, and game matchup cards (projected team shots, win chance, total)
  const NHL_FIX = { LAK: 'LA', SJS: 'SJ', TBL: 'TB', NJD: 'NJ' };
  function nhlPos(name) {
    const M = S.M.nhl; if (!M) return '';
    if (!M._pos) { M._pos = {}; Object.values(M.players).forEach((p) => { M._pos[K.normName(p.name)] = p.pos; }); }
    return M._pos[K.normName(name)] || '';
  }
  const headshot = (x) => '<img class="hs" loading="lazy" alt="" src="https://assets.nhle.com/mugs/nhl/20262027/' + esc(x.team) + '/' + esc(x.pid) + '.png" onerror="this.style.visibility=\'hidden\'">';
  const am2p = (o) => { o = parseInt(o, 10); return o > 0 ? 100 / (o + 100) : -o / (-o + 100); };
  function bestLine(x) {
    // the main line (or the closest to even) at the best price across the books, with our edge
    const B = x.books || [], need = x.line ? x.line.need : null;
    const at = (n) => B.filter((b) => b[0] === n).sort((a, b) => am2p(a[2]) - am2p(b[2]))[0];
    let b = need != null ? at(need) : null;
    if (!b && B.length) b = B.slice().sort((a, c) => Math.abs(am2p(a[2]) - 0.5) - Math.abs(am2p(c[2]) - 0.5))[0];
    if (!b) return null;
    const p = b[0] === 2 ? x.p2 : b[0] === 3 ? x.p3 : b[0] === 4 ? x.p4 : x.line && x.line.need === b[0] ? x.line.p : null;
    return { need: b[0], book: b[1], odds: b[2], p, edge: p == null ? null : p / am2p(b[2]) - 1 };
  }
  function opportunity(x) {
    if (x.toi == null || x.toi_l == null) return '';
    const d = x.toi - x.toi_l, l = d >= 1 ? ['Big gain', 'up'] : d >= 0.4 ? ['Minor gain', 'up'] : d <= -1 ? ['Big loss', 'dn'] : d <= -0.4 ? ['Minor loss', 'dn'] : ['Stable', ''];
    return '<span class="opp ' + l[1] + '" title="Recent ice time ' + x.toi + ' min vs ' + x.toi_l + ' min over the longer run">' + l[0] + '</span>';
  }
  // Dec 29 (Keith): Heat Check = tonight's projection vs his usual (season SOG a game), with the main reasons
  function heat(x) {
    const H = x.hist || {};
    if (!H.gp || H.gp < 5) return null;
    const base = H.sog / H.gp, d = x.xs - base, pc = base > 0 ? d / base : 0;
    const lv = pc >= 0.15 ? ['\ud83d\udd25 Hot', 'h2', 2] : pc >= 0.05 ? ['Warm', 'h1', 1] : pc <= -0.15 ? ['\u2744\ufe0f Cold', 'c2', -2] : pc <= -0.05 ? ['Cool', 'c1', -1] : ['Steady', 'h0', 0];
    const why = [];   // [sign, text]: only reasons pointing the same way as the label are shown
    if (x.toi != null && x.toi_l != null && Math.abs(x.toi - x.toi_l) >= 0.5) why.push([x.toi > x.toi_l ? 1 : -1, 'ice time ' + (x.toi > x.toi_l ? '+' : '\u2212') + Math.abs(x.toi - x.toi_l).toFixed(1) + ' min']);
    if (x.sar && (x.sar <= 8 || x.sar >= 25)) why.push(x.sar <= 8 ? [1, 'soft matchup (opp #' + x.sar + ' in shots allowed)'] : [-1, 'tough matchup (opp #' + x.sar + ' in shots allowed)']);
    if (H.last && H.last.length >= 5) { const l10 = H.last.reduce((a, v) => a + v, 0) / H.last.length; if (Math.abs(l10 - base) >= 0.5) why.push([l10 > base ? 1 : -1, 'last ' + H.last.length + ' avg ' + l10.toFixed(1)]); }
    if (x.ppu === 1) why.push([1, 'PP1']);
    const sg = Math.sign(d), keep = why.filter((w) => (lv[2] === 0 ? w[0] !== 1 || w[1] !== 'PP1' : w[0] === sg)).map((w) => w[1]);
    return { base, d, pc, label: lv[0], cls: lv[1], lvl: lv[2], why: keep.slice(0, 2).join(', ') };
  }
  function heatChip(x, full) {
    const t = heat(x); if (!t) return '<small>\u2013</small>';
    return '<span class="heat ' + t.cls + '" title="Tonight ' + x.xs.toFixed(2) + ' vs his usual ' + t.base.toFixed(2) + ' SOG a game">' + t.label + ' <small>' + (t.d >= 0 ? '+' : '\u2212') + Math.abs(t.d).toFixed(2) + '</small></span>' + (full && t.why ? '<small class="hwhy">' + esc(t.why) + '</small>' : '');
  }
  // Dec 31 (Keith): the opponent's penalties (rank 1 = hands out the most power plays) and the team's power play (rank 1 = most PP goals)
  const penChip = (x) => (x.openr && x.openr <= 8 ? ' <span class="sar up" title="' + esc(x.opp) + ' ranks #' + x.openr + ' for power plays handed out (last 60 days)">opp #' + x.openr + ' in penalties</span>' : '');
  const sarChip = (x) => (x.sar ? '<span class="sar ' + (x.sar <= 8 ? 'up' : x.sar >= 25 ? 'dn' : '') + '" title="Rank of ' + esc(x.opp) + ' in shots allowed: #1 allows the most">opp #' + x.sar + ' shots allowed</span>' : '');
  function matchupTxt(T, x) { const g = (T.games || []).find((e) => e.id === x.eid), home = g ? g.home === x.team : null; return esc(x.team + (home === false ? ' @ ' : ' vs ') + x.opp) + (home == null ? '' : ' \u00b7 ' + (home ? 'Home' : 'Away')); }
  function playerCard(T, x, rank, gp) {
    const pos = nhlPos(x.name) || (x.d ? 'D' : 'F'), H = x.hist || {}, seas = H.gp ? H.sog / H.gp : null, l10 = (H.last || []).length ? H.last.reduce((a, v) => a + v, 0) / H.last.length : null;
    const df = seas != null ? x.xs - seas : null, lab = df == null ? '' : Math.abs(df) < 0.25 ? 'Near average' : df > 0 ? 'Above average' : 'Below average';
    const bl = bestLine(x), pct = (v) => Math.round(100 * v) + '%', B = (x.books || []).slice().sort((a, b) => a[0] - b[0] || am2p(a[2]) - am2p(b[2]));
    const cell = (k, v) => '<div><span class="k">' + k + '</span><b>' + v + '</b></div>';
    return '<div class="pcardx"><div class="pcx-h">' + headshot(x) + '<div><span class="pcx-m">' + matchupTxt(T, x) + '</span><h3>' + esc(x.name) + '</h3><span class="pcx-s">' + esc(pos) + ' \u00b7 SOG rank #' + rank + '</span></div><div class="pcx-big"><span>Shots on goal</span><b>' + x.xs.toFixed(2) + '</b></div></div>' +
      (seas != null ? '<div class="pcx-avg"><div><span class="k">Vs season average</span><b>' + lab + '</b><small>Season rate ' + seas.toFixed(2) + ' SOG a game, ' + H.gp + ' games' + (l10 != null ? '; last 10: ' + l10.toFixed(1) : '') + (H.l20 && H.l20.length ? '; last 20: ' + (H.l20.reduce((a, v) => a + v, 0) / H.l20.length).toFixed(1) : '') + '</small></div><b class="' + (df >= 0 ? 'pos' : 'neg') + '">' + (df >= 0 ? '+' : '\u2212') + Math.abs(df).toFixed(2) + ' SOG (' + (df >= 0 ? '+' : '\u2212') + Math.abs(100 * df / seas).toFixed(1) + '%)</b></div>' : '') +
      '<div class="pcx-grid">' + cell('Matchup', matchupTxt(T, x)) + cell('Position', esc(pos)) + cell('Power play', x.ppu ? 'PP' + x.ppu + (x.ppm != null ? ' <small>' + x.ppm + ' min</small>' : '') : '\u2013') +
      cell('Expected TOI', x.toi != null ? x.toi + ' min' : '\u2013') + cell('Opponent shots allowed', x.sar ? '#' + x.sar + ' <small>' + (x.oppsa >= 1 ? '+' : '\u2212') + Math.abs(Math.round(100 * (x.oppsa - 1))) + '% vs avg</small>' : '\u2013') + cell('Goal probability', gp != null ? pct(gp) : '\u2013') +
      cell('Opponent penalties', x.openr ? '#' + x.openr + ' <small>most power plays handed out</small>' : '\u2013') + cell('Team power play', x.tppr ? '#' + x.tppr + ' <small>in PP goals</small>' : '\u2013') +
      cell('2+ / 3+ / 4+ shots', pct(x.p2) + ' / ' + pct(x.p3) + ' / ' + pct(x.p4)) + cell('Season SOG / game', seas != null ? seas.toFixed(2) : '\u2013') + cell('Heat Check', heat(x) ? heatChip(x, true) : '\u2013') + cell('Ice time trend', opportunity(x) || '\u2013') + '</div>' +
      (bl ? '<div class="pcx-line"><span class="k">Best available line</span><b>' + bl.need + '+ shots ' + esc(bl.odds) + '</b> <small>' + esc(BOOKN[bl.book] || bl.book) + (bl.edge != null ? ' \u00b7 <span class="' + (bl.edge >= 0 ? 'pos' : 'neg') + '">' + (bl.edge >= 0 ? '+' : '\u2212') + Math.abs(100 * bl.edge).toFixed(1) + '% edge</span>' : '') + '</small>' +
        (B.length ? '<details class="allbooks"><summary>Compare all books</summary><table class="data mini"><thead><tr><th>Bet</th><th>Book</th><th class="n">Price</th><th class="n">Needs</th></tr></thead><tbody>' + B.map((b) => '<tr><td>' + b[0] + '+ shots</td><td>' + esc(BOOKN[b[1]] || b[1]) + '</td><td class="n">' + esc(b[2]) + '</td><td class="n">' + pct(am2p(b[2])) + '</td></tr>').join('') + '</tbody></table></details>' : '') + '</div>' : '') +
      '</div>';
  }
  // NB chance of k+ shots from expected shots mu (same curve as the ladder)
  function atLeast(mu, k, r) { const R = r || 19, q = R / (R + mu); let pm = Math.pow(q, R), cum = 0; for (let i = 0; i < k; i++) { cum += pm; pm = pm * (i + R) / (i + 1) * (1 - q); } return 1 - cum; }
  function sogBoard(T, done, lvOn, ourS) {
    // Dec 28 (Keith): three rankings: most shots, most likely to reach his line, best value against the books
    const srt = ['xs', 'likely', 'value', 'hot', 'cold'].includes(S.xgv.bs) ? S.xgv.bs : 'xs';
    const base = (T.board || []).map((x, i) => Object.assign({}, x, { _rk: i + 1, _bl: bestLine(x) }));
    const HB = (x) => { const t = heat(x); return t ? t.d : null; };
    const all = srt === 'xs' ? base : srt === 'hot' ? base.filter((x) => HB(x) != null).sort((a, b) => HB(b) - HB(a)) : srt === 'cold' ? base.filter((x) => HB(x) != null && x.xs >= 1.5).sort((a, b) => HB(a) - HB(b)) : srt === 'likely' ? base.filter((x) => x._bl && x._bl.p != null).sort((a, b) => b._bl.p - a._bl.p) : base.filter((x) => x._bl && x._bl.edge != null).sort((a, b) => b._bl.edge - a._bl.edge);
    const open = S.xgv.bx || '', n = S.xgv.ball === '1' ? all.length : 10, goalP = {};
    (T.goals || []).forEach((g) => { goalP[g.pid] = g.p; });
    if (S.xg && S.xg.day === T.day) (S.xg.tonight || []).forEach((o) => { if (goalP[o.id] == null) goalP[o.id] = o.p; });
    const pct = (v) => Math.round(100 * v) + '%', cols = 12 + (lvOn || done ? 1 : 0);
    const sb = '<div class="seg-ctl">' + [['xs', 'Most shots'], ['likely', 'Most likely'], ['value', 'Best value'], ['hot', '\ud83d\udd25 Heating up'], ['cold', '\u2744\ufe0f Cooling off']].map(([k, l]) => '<button type="button" data-xg="bs:' + k + '" class="' + (srt === k ? 'on' : '') + '" aria-pressed="' + (srt === k) + '">' + l + '</button>').join('') + '</div>';
    const why = { xs: 'Ranked by expected shots on goal.', likely: 'Ranked by the chance he reaches his main betting line (the likeliest bets, whatever the number).', value: 'Ranked by how much our chance beats the best price for his main line. A big projection isn\'t always the best bet.', hot: 'Ranked by how far tonight\'s projection is above his usual shots a game (more ice time, a soft matchup, a hot run). A hotter number alone doesn\'t make a better bet: check the line.', cold: 'Ranked by how far tonight\'s projection is below his usual shots a game (players projected 1.5+ shots). Worth a look before betting his over.' }[srt];
    const lg = [['Proj. SOG', 'Shots on goal we expect him to get tonight.'], ['2+ to 5+', 'His chance of getting at least that many shots. The outlined one is his main betting line.'],
      ['Best line', 'The best sportsbook price for his main line (3+ \u2212120 means over 2.5 shots at \u2212120), the book, and our edge: green means our chance beats the price.'],
      ['PP', 'Power-play unit. PP1 is the top unit and gets the most chances.'], ['TOI', 'Time on ice: minutes we expect him to play.'],
      ['Heat Check', 'Tonight vs his usual shots a game: \ud83d\udd25 Hot (15%+ above), Warm, Steady, Cool, \u2744\ufe0f Cold (15%+ below), with the main reasons. Already in the projection.']];
    let h = '<h3>SOG Projections</h3><div class="toolbar">' + sb + '</div><p class="note"><b>' + why + '</b> Tap a player for his full card.</p>' +
      '<dl class="blegend">' + lg.map(([k, v]) => '<div><dt>' + k + '</dt><dd>' + v + '</dd></div>').join('') + '</dl>' +
      '<div class="tscroll"><table class="data board"><thead><tr><th>#</th><th>Player</th><th>Matchup</th><th class="c" title="Shots on goal we expect tonight">Proj.<br>SOG</th><th class="c" title="Chance of 2+ shots">2+</th><th class="c" title="Chance of 3+ shots">3+</th><th class="c" title="Chance of 4+ shots">4+</th><th class="c" title="Chance of 5+ shots">5+</th><th class="c">Best line</th><th class="c" title="Power-play unit">PP</th><th class="c" title="Time on ice (minutes)">TOI<br><small>min</small></th><th class="c">Heat Check</th>' + (lvOn ? '<th class="c">Now</th>' : done ? '<th class="c">Shots</th>' : '') + '</tr></thead><tbody>';
    all.slice(0, n).forEach((x, i) => {
      const o = open === String(x.pid), bl = x._bl, ours = ourS.has(String(x.pid)), pos = nhlPos(x.name) || (x.d ? 'D' : '');
      let tail = '';
      if (lvOn) { const pk = (T.picks || []).find((k) => k.kind === 'shots' && String(k.pid) === String(x.pid)); const lv = liveOf('nhl', { name: x.name, kind: 'shots', need: pk ? pk.need : 3 }); tail = '<td class="c">' + (lv ? '<b class="lvn lv-' + lv.st + '">' + lv.v + '</b>' : '\u2013') + '</td>'; }
      else if (done) tail = '<td class="c">' + (x.sog == null ? '\u2013' : '<b>' + x.sog + '</b>') + '</td>';
      h += '<tr class="brow' + (o ? ' xopen' : '') + (ours ? ' ours' : '') + '"><td>#' + (i + 1) + (srt !== 'xs' ? '<small class="rk2" title="Rank by expected shots">#' + x._rk + ' SOG</small>' : '') + '</td><td><button type="button" class="xbtn bplayer" data-xg="bx:' + (o ? '' : x.pid) + '" aria-expanded="' + o + '">' + headshot(x) + '<span><b>' + esc(x.name) + '</b><small>' + esc(x.team + (pos ? ' \u00b7 ' + pos : '')) + '</small></span></button>' + (ours ? ' <span class="ourpick">OUR PICK</span>' : '') + '</td>' +
        '<td>' + matchupTxt(T, x) + '<br>' + sarChip(x) + penChip(x) + '</td><td class="c"><b class="bsog">' + x.xs.toFixed(2) + '</b></td>' + [2, 3, 4, 5].map((k) => '<td class="c' + (bl && bl.need === k ? ' bline' : '') + '">' + pct(atLeast(x.xs, k, T.r)) + '</td>').join('') +
        '<td class="c">' + (bl ? '<b>' + bl.need + '+ ' + esc(bl.odds) + '</b><small class="bk">' + esc(BOOKN[bl.book] || bl.book) + '</small>' + (bl.edge != null ? '<small class="' + (bl.edge >= 0 ? 'pos' : 'neg') + '">' + (bl.edge >= 0 ? '+' : '\u2212') + Math.abs(100 * bl.edge).toFixed(1) + '% edge</small>' : '') : '<small>no line yet</small>') + '</td>' +
        '<td class="c">' + (x.ppu ? 'PP' + x.ppu : '\u2013') + '</td><td class="c">' + (x.toi != null ? x.toi : '\u2013') + '</td><td class="c">' + heatChip(x, true) + '</td>' + tail + '</tr>';
      if (o) h += '<tr class="xrow"><td colspan="' + cols + '">' + playerCard(T, x, x._rk, goalP[x.pid]) + '</td></tr>' + shotLadder(x, T.r, cols);
    });
    h += '</tbody></table></div>';
    if (all.length > 10) h += '<p><button type="button" class="linkbtn" data-xg="ball:' + (S.xgv.ball === '1' ? '0' : '1') + '">' + (S.xgv.ball === '1' ? 'Show the top 10' : 'Show all ' + all.length) + '</button></p>';
    return h;
  }
  function matchupCards(T) {
    const G = (T.games || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1));
    if (!G.length) return '<p class="empty">No games on this night.</p>';
    const ranked = G.flatMap((g) => [g.sh, g.sa]).filter((v) => v != null).sort((a, b) => b - a), rk = (v) => (v == null ? '' : '#' + (ranked.indexOf(v) + 1) + ' of ' + ranked.length);
    const M = S.M.nhl, full = {}; if (M) Object.keys(M.abbr).forEach((n) => { full[M.abbr[n]] = n; });
    const nm = (a) => full[NHL_FIX[a] || a] || a, pc = (v) => Math.round(100 * v) + '%', B = T.board || [];
    const top = (t) => B.filter((x) => x.team === t).slice(0, 2).map((x) => esc(x.name) + ' ' + x.xs.toFixed(1)).join(', ');
    return '<p class="lede">Every game tonight: each team\'s projected shots on goal (the sum of its players\' expected shots), the win chance and goal total from the betting market, and each team\'s expected goals.</p><div class="mcards">' + G.map((g) => {
      const tot = g.sh != null && g.sa != null ? g.sa + g.sh : null, sa = tot ? g.sa / tot : 0.5, edge = tot ? g.sh - g.sa : null;
      return '<div class="mcard"><div class="mc-h"><div><b>' + esc(nm(g.away)) + ' at ' + esc(nm(g.home)) + '</b><small>' + esc(g.away + ' @ ' + g.home) + '</small></div><span>' + esc(fmtTime.format(new Date(g.start))) + '</span></div>' +
        '<div class="mc-sog"><div class="t"><b>' + esc(g.away) + '</b><small>' + rk(g.sa) + '</small></div><b class="big">' + (g.sa != null ? g.sa.toFixed(1) : '\u2013') + '</b><div class="mid"><small>Projected</small><b>Team SOG</b>' + (edge != null ? '<small>' + esc(edge >= 0 ? g.home : g.away) + ' +' + Math.abs(edge).toFixed(1) + '</small>' : '') + '</div><b class="big">' + (g.sh != null ? g.sh.toFixed(1) : '\u2013') + '</b><div class="t r"><b>' + esc(g.home) + '</b><small>' + rk(g.sh) + '</small></div></div>' +
        (tot ? '<div class="mc-share"><span>' + esc(g.away) + ' ' + pc(sa) + '</span><small>Projected shot share</small><span>' + esc(g.home) + ' ' + pc(1 - sa) + '</span></div><div class="mc-bar"><i style="width:' + (100 * sa).toFixed(1) + '%"></i></div>' : '') +
        '<div class="mc-tiles"><div><span class="k">Game total shots</span><b>' + (tot ? tot.toFixed(1) : '\u2013') + '</b></div><div><span class="k">Win chance</span><b>' + (g.ph != null ? esc(g.away) + ' ' + pc(1 - g.ph) + ' \u00b7 ' + esc(g.home) + ' ' + pc(g.ph) : '\u2013') + '</b></div>' +
        '<div><span class="k">Goals</span><b>' + (g.ou != null ? 'O/U ' + g.ou : '\u2013') + '</b>' + (g.xa != null ? '<small>' + esc(g.away) + ' ' + g.xa.toFixed(1) + ' \u00b7 ' + esc(g.home) + ' ' + g.xh.toFixed(1) + ' expected</small>' : '') + '</div>' +
        overTile('nhl', g) + ourTile(g) + '</div>' + simBox('nhl', g) +
        (B.length ? '<p class="mc-top"><span class="k">Top shooters</span> ' + esc(g.away) + ': ' + (top(g.away) || '\u2013') + ' \u00b7 ' + esc(g.home) + ': ' + (top(g.home) || '\u2013') + '</p>' : '') + mgButton(T, 'nhl', g) + '</div>';
    }).join('') + '</div><p class="note">Win chance and goals come from the betting market (moneyline and total, vig removed). Expected goals split that total by the win chance. Projected team shots are ours. The over chance comes from those expected goals, so it stays close to the market\'s own view. <b>Our model</b> is our own team ratings and starting goalies (not blended with the market): it is what the game picks trial uses.</p>';
  }
  // Jan 1 2027 (Keith): the pre-game simulation on every Matchups card. Football: 10,000 runs of the game (score and each top player's yards
  // move together); hockey: every possible score from the goal model, with its chance
  const SIMU = { pass: 'pass yds', rec: 'rec yds', rush: 'rush yds', rr: 'rush+rec yds' };
  function simBox(sp, g) {
    const s = sp === 'nhl' ? (g.gm || {}).sim : g.sim; if (!s || !s.story) return '';
    const pc = (v) => Math.round(100 * v) + '%';
    let more = '';
    if (sp === 'nhl') more = (s.top || []).length ? '<p class="note">Likeliest final scores (' + esc(g.home) + ' first): ' + s.top.slice(0, 4).map((t) => t[0] + '-' + t[1] + ' ' + pc(t[2])).join(' \u00b7 ') + '. ' + (s.scorers || []).map((x) => esc(x.name) + ' scores ' + pc(x.p)).join(', ') + '</p>' : '';
    else if ((s.players || []).length) more = '<table class="data mini"><thead><tr><th>Player</th><th class="n">Sim median</th><th class="n">Middle half</th><th class="n">TD</th></tr></thead><tbody>' +
      s.players.map((x) => '<tr><td><b>' + esc(x.name) + '</b> <small>' + esc(x.team) + '</small></td><td class="n">' + x.med + ' <small>' + esc(SIMU[x.k] || '') + '</small></td><td class="n">' + x.lo + '\u2013' + x.hi + '</td><td class="n">' + (x.td != null ? pc(x.td) : '\u2013') + '</td></tr>').join('') + '</tbody></table>';
    return '<details class="simb"><summary><span class="k">\ud83c\udfb2 Game sim</span> ' + esc(s.story) + '</summary>' + more +
      '<p class="note">' + (sp === 'nhl' ? 'Every possible score from our goal model (scaled to the blended total), with overtime going 51% to the home team.' : 'The game played ' + (s.n || 10000).toLocaleString() + ' times from our game line. Each player\'s yards rise and fall with his team\'s simulated points. "Middle half" = half the runs landed in this range.') + ' A picture of what is likely, not a pick.</p></details>';
  }
  function ourTile(g) {   // Dec 31 (Keith): our own model next to the market's numbers
    const m = g.gm; if (!m) return '';
    const pc = (v) => Math.round(100 * v) + '%';
    return '<div class="ovt"><span class="k">Our model</span><b>' + esc(g.away) + ' ' + pc(1 - m.mhm) + ' \u00b7 ' + esc(g.home) + ' ' + pc(m.mhm) + '</b><small>' + m.totm.toFixed(1) + ' goals' + (m.po != null && g.ou != null ? ' \u00b7 over ' + g.ou + ': ' + pc(m.po) : '') + '</small></div>';
  }
  function renderTop(segHtml, gamesView) {
    // Dec 24 (Keith): several nights (last graded, tonight, previews of the next game days); pick one with the day buttons
    const tdy = dayKey(new Date().toISOString()), all = three((S.top && (S.top.nights || [S.top])) || [], tdy);
    if (S.xgv.d == null || !all.some((n) => n.day === S.xgv.d)) S.xgv.d = (all.find((n) => n.day >= tdy) || all[all.length - 1] || {}).day;
    const T = all.find((n) => n.day === S.xgv.d), pc = (v) => Math.round(100 * v) + '%', chip = '<span class="count-pill" title="Our chance is worth more than the DraftKings price">\ud83d\udcb2 value</span>';
    const units = (v) => (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(2) + 'u';
    const dayLbl = (d) => (d === tdy ? 'Tonight' : new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'numeric', day: 'numeric', timeZone: 'UTC' }));
    const ST = { preview: ['Preview', 'Made before the game day from each team\'s last lineup, without prices. It is redone on game day with DraftKings prices, tonight\'s lineups and goalies.'],
      today: ['Updating', 'Remade every hour with the latest prices and lineups. One last look about an hour before the first puck drop makes it final.'],
      final: ['Final', 'The last look before the first puck drop. This is the list that gets graded.'] };
    const days = all.length > 1 ? '<div class="seg-ctl">' + all.map((n) => '<button type="button" data-xg="d:' + n.day + '" class="' + (n.day === S.xgv.d ? 'on' : '') + '" aria-pressed="' + (n.day === S.xgv.d) + '">' + esc(dayLbl(n.day)) + '</button>').join('') + '</div>' : '';
    let h = '<div class="toolbar">' + segHtml + days + '</div>';
    if (!T || !T.day) return h + '<p class="empty">The Top 10 hasn\'t been made yet. It is saved on NHL game days from about 9 AM ET, with a preview a day or two ahead.</p>';
    const today = T.day === tdy, done = !!T.graded, pre = T.status === 'preview', st = done ? ['Graded', 'Results from the box scores.'] : ST[T.status] || ST.today;
    h += '<p class="lede"><span class="count-pill" title="' + esc(st[1]) + '">' + st[0] + '</span> ' + esc(dayLbl(T.day)) + ' (' + (T.games || []).length + ' games): the 10 players with the most <b>expected shots on goal</b>, and the 10 likeliest <b>goal scorers</b>. Made ' + esc(fmtShort.format(new Date(T.made))) + ' at ' + esc(fmtTime.format(new Date(T.made))) + ' ET. ' + esc(st[1]) + (pre ? '' : ' ' + chip + ' means our chance beats the DraftKings price.') + '</p>';
    const got = (v, need) => (v == null ? '' : '<b class="' + (need != null ? (v >= need ? 'pos' : 'neg') : '') + '">' + v + '</b>');
    if (gamesView) return h + matchupCards(T);
    if (!pre) h += pickCard(T, done, 'nhl') + valueBoard('nhl');
    // Dec 27 (Keith): our picks stand out in the lists, and the lists show tonight's live counts
    const PK = T.picks || [], ourS = new Set(PK.filter((k) => k.kind === 'shots').map((k) => String(k.pid))), ourG = new Set(PK.filter((k) => k.kind === 'goal').map((k) => String(k.pid)));
    const our = (on) => (on ? ' <span class="ourpick">OUR PICK</span>' : ''), lvOn = !!(LIVE.nhl.stats && liveNight('nhl') === T && (liveDayParam || !done));
    const now = (x, kind, need) => { const lv = liveOf('nhl', { name: x.name, kind, need }); return '<td class="n">' + (lv ? '<b class="lvn lv-' + lv.st + '">' + lv.v + '</b>' : '\u2013') + '</td>'; };
    if (!pre && (!done || liveDayParam)) liveStart('nhl');
    if (T.board && T.board.length) h += sogBoard(T, done, lvOn, ourS);
    else h += '<h3>Shots on goal: Top 10</h3><p class="note">The 10 players we expect to put the most shots on goal tonight, with our chance of 2+, 3+ and 4+. These are a list, not bets: the bets are on the cards above.</p><div class="tscroll"><table class="data"><thead><tr><th>#</th><th>Player</th><th>Game</th><th class="n">Expected shots</th><th class="n">2+</th><th class="n">3+</th><th class="n">4+</th><th class="n">DraftKings</th><th class="n">Our chance vs price</th>' + (done && !lvOn ? '<th class="n">Shots</th>' : '') + (lvOn ? '<th class="n">Now</th>' : '') + '</tr></thead><tbody>' +
      (T.shots || []).map((s, i) => '<tr class="' + (S.xgv.x === String(s.pid) ? 'xopen' : '') + (ourS.has(String(s.pid)) ? ' ours' : '') + '"><td>' + (i + 1) + '</td><td><button type="button" class="xbtn" data-xg="x:' + (S.xgv.x === String(s.pid) ? '' : s.pid) + '" aria-expanded="' + (S.xgv.x === String(s.pid)) + '" title="Chance of 1, 2, 3, 4, 5 and 6+ shots">' + esc(s.name) + ' <span aria-hidden="true">' + (S.xgv.x === String(s.pid) ? '\u25b4' : '\u25be') + '</span></button>' + our(ourS.has(String(s.pid))) + (s.value ? ' ' + chip : '') + '</td><td>' + esc(s.team + ' v ' + s.opp) + '</td><td class="n"><b>' + s.xs.toFixed(1) + '</b></td><td class="n">' + pc(s.p2) + '</td><td class="n"><b>' + pc(s.p3) + '</b></td><td class="n">' + pc(s.p4) + '</td><td class="n">' + (s.line ? s.line.need + '+ ' + esc(s.line.odds) : '\u2013') + '</td><td class="n">' + (s.line ? pc(s.line.p) + ' vs ' + pc(s.line.price) : '\u2013') + '</td>' + (done && !lvOn ? '<td class="n">' + got(s.sog, 3) + '</td>' : '') + (lvOn ? now(s, 'shots', (PK.find((k) => k.kind === 'shots' && String(k.pid) === String(s.pid)) || {}).need || 3) : '') + '</tr>' + (S.xgv.x === String(s.pid) ? shotLadder(s, T.r, done || lvOn ? 10 : 9) : '')).join('') + '</tbody></table></div>';
    const sv = T.shots_value || [];
    if (pre) h += '<p class="note">No prices yet, so no value picks. Goal chances are the model alone until game day, and they tend to run a little high without the price; the fair price is the odds where the bet breaks even.</p>';
    else h += '<h3>Every SOG value spot ' + chip + '</h3><p class="note">Every shots line tonight where our chance beats the price by 6% or more, best first. The \ud83d\udcb2 SOG value card picks from these after checking his real hit rates.</p>' + (sv.length ? '<ul class="plain">' + sv.map((s) => '<li><b>' + esc(s.name) + '</b> ' + s.value.need + '+ shots ' + esc(s.value.odds) + ' &middot; our ' + pc(s.value.p) + ' vs price ' + pc(s.value.price) + ' (' + esc(s.team + ' v ' + s.opp) + ', ' + s.xs.toFixed(1) + ' expected)' + (s.sog != null ? ' &middot; ' + got(s.sog, s.value.need) + ' shots ' + (s.value.hit ? '\u2705' : '\u274c') : '') + '</li>').join('') + '</ul>' : '<p class="note">None tonight: no shots line where our chance beats the DraftKings price by 6% or more.</p>');
    h += '<h3>Anytime goal: Top 10</h3><p class="note">The 10 players likeliest to score tonight by the Goal Test model, with the DraftKings price. Tap <b>All goal prices</b> above for every player with a price.</p>' + ((T.goals || []).length ? '<div class="tscroll"><table class="data"><thead><tr><th>#</th><th>Player</th><th>Team</th><th class="n">Goal odds</th><th class="n">Our chance</th><th class="n">Price needs</th>' + (done && !lvOn ? '<th class="n">Goals</th>' : '') + (lvOn ? '<th class="n">Now</th>' : '') + '</tr></thead><tbody>' +
      T.goals.map((g, i) => '<tr class="' + (ourG.has(String(g.pid)) ? 'ours' : '') + '"><td>' + (i + 1) + '</td><td>' + esc(g.name) + our(ourG.has(String(g.pid))) + (g.value ? ' ' + chip : '') + '</td><td>' + esc(g.team) + '</td><td class="n">' + (g.odds ? esc(g.odds) : '\u2013') + '</td><td class="n"><b>' + pc(g.p) + '</b></td><td class="n">' + (g.price != null ? pc(g.price) : (g.fair ? 'fair ' + esc(g.fair) : '\u2013')) + '</td>' + (done && !lvOn ? '<td class="n">' + got(g.g, 1) + '</td>' : '') + (lvOn ? now(g, 'goal', 1) : '') + '</tr>').join('') + '</tbody></table></div>' : '<p class="note">No goal list yet: it comes from the Goal Test\'s morning prices.</p>');
    const R = T.record || {}, o = R.tot || {};
    if (R.nights) {
      h += '<h3>Record since ' + esc(fmtShort.format(new Date(R.since + 'T12:00:00Z'))) + ' (' + R.nights + ' night' + (R.nights > 1 ? 's' : '') + ')</h3><ul class="plain">' +
        '<li>Top 10 shooters: <b>' + (o.top_n ? (o.top_shots / o.top_n).toFixed(2) : '0') + '</b> shots each (we expected ' + (o.top_n ? (o.top_expected / o.top_n).toFixed(2) : '0') + '), ' + (o.top_n ? pc(o.top_3plus / o.top_n) : '0%') + ' got 3+</li>' +
        '<li>Shots value picks: ' + (o.value_hits || 0) + '-' + ((o.value_bets || 0) - (o.value_hits || 0)) + ', <b>' + units(o.value_profit || 0) + '</b> (1 unit a pick)</li>' +
        '<li>Goal list: ' + (o.goal_hits || 0) + ' scored of ' + (o.goal_n || 0) + ' (we expected ' + (o.goal_expected || 0).toFixed(1) + ')' + (o.goal_value_bets ? ', value picks <b>' + units(o.goal_value_profit || 0) + '</b> on ' + o.goal_value_bets : '') + '</li></ul>';
    }
    return h + '<p class="note">How it works: expected shots come from each player\'s shot rate and recent ice time, his power-play role, shot attempts, the opponent, both teams\' pace, the arena\'s shot counters, the betting line and his linemates. Shots swing a lot from night to night: a 3.5-shot player still gets 3+ only about two nights in three. The value picks are a paper trial: in our test they beat DraftKings\' prices this season (+18% on 268 picks) but lost against last season\'s ESPN BET prices, so nothing is proven yet. The goal list is the Goal Test\'s chance, which already includes the price.</p>';
  }
  /* ---------- Dec 27 (Keith): NFL Tonight, the same format as hockey: picks card, Top 10 anytime TD, receiving and rushing yards ---------- */
  const BKS = (b) => ({ draftkings: 'DK', fanduel: 'FD' }[b] || (b || '').slice(0, 3));
  function yardLadder(x, cols, unit) {
    unit = unit || 'yards'; const U = unit.charAt(0).toUpperCase() + unit.slice(1);
    const pc = (v) => (v > 0.995 ? '99+' : v < 0.005 ? '<1' : Math.round(100 * v)) + '%', fair = (p) => (p >= 0.995 || p <= 0.005 ? '\u2013' : p >= 0.5 ? '\u2212' + Math.round(100 * p / (1 - p)) : '+' + Math.round(100 * (1 - p) / p));
    const V = x.vals || [], hr = (L, m) => L.filter((v) => v >= m).length + '/' + L.length;
    let h = '<tr class="xrow"><td colspan="' + cols + '"><div class="ladder"><div><h4>Chance of at least</h4><table class="data mini"><thead><tr><th>' + U + '</th><th>Bet</th><th class="n">Chance</th><th class="n">Fair odds</th><th class="n">Best price</th><th class="n">Last 5</th><th class="n">Last 10</th><th class="n">Season</th></tr></thead><tbody>';
    (x.lad || []).forEach(([m, p, o, b]) => { h += '<tr' + (x.line && x.line.line === m - 0.5 ? ' class="dk"' : '') + '><td>' + m + '+</td><td>Over ' + (m - 0.5) + '</td><td class="n"><b>' + pc(p) + '</b></td><td class="n">' + fair(p) + '</td><td class="n">' + (o ? esc(o) + ' <small>' + esc(BKS(b)) + '</small>' : '\u2013') + '</td><td class="n">' + hr(V.slice(-5), m) + '</td><td class="n">' + hr(V.slice(-10), m) + '</td><td class="n">' + hr(V, m) + (V.length ? ' <small>' + Math.round(100 * V.filter((v) => v >= m).length / V.length) + '%</small>' : '') + '</td></tr>'; });
    return h + '</tbody></table></div><div><h4>His games this season</h4><p class="note">Oldest to newest: <b>' + (V.join(', ') || 'none') + '</b> yards. Average ' + (x.avg || 0) + ' over ' + V.length + ' games.</p><p class="note">' + esc(x.name) + '\'s ' + x.mu + ' projected yards is his average over many games like this one. Yards swing a lot: a 60-yard receiver goes under 40 about one game in four. Fair odds = the price where a bet breaks even; a book price longer than that is value.' + (x.got != null ? ' He had <b>' + x.got + '</b>.' : '') + '</p></div></div></td></tr>';
  }
  // Dec 28 (Keith): NFL, college football and NBA Tonight in one: picks cards, the lists (with chance columns and three rankings),
  // Matchups (every game's win chance, projected score and total, and its top players), live grading during the games
  const FB_LISTS = [['rec', 'Receiving yards', 'yards'], ['rush', 'Rushing yards', 'yards'], ['rr', 'Rush + receiving yards', 'yards'], ['pass', 'Passing yards', 'yards']];   // Jan 1 2027: + rush/rec, passing
  // Dec 29 (Keith): the NHL board format for NBA / NFL / college: headshots, Heat Check, legend, centered columns
  const ESPN_LG = { nba: 'nba', nfl: 'nfl', ncaaf: 'college-football' };
  const espnShot = (sp, x) => '<img class="hs" loading="lazy" alt="" src="https://a.espncdn.com/i/headshots/' + ESPN_LG[sp] + '/players/full/' + esc(x.pid) + '.png" onerror="this.style.visibility=\'hidden\'">';
  function heatG(x, unit) {
    const V = x.vals || [], base = x.avg;
    if (base == null || V.length < 4 || !(base > 0)) return null;
    const d = x.mu - base, pc = d / base;
    const lv = pc >= 0.15 ? ['\ud83d\udd25 Hot', 'h2', 2] : pc >= 0.05 ? ['Warm', 'h1', 1] : pc <= -0.15 ? ['\u2744\ufe0f Cold', 'c2', -2] : pc <= -0.05 ? ['Cool', 'c1', -1] : ['Steady', 'h0', 0];
    const why = [], l5 = V.slice(-5), a5 = l5.reduce((a, v) => a + v, 0) / l5.length;
    if (Math.abs(a5 - base) >= 0.12 * base) why.push([a5 > base ? 1 : -1, 'last 5 avg ' + (a5 >= 10 ? Math.round(a5) : a5.toFixed(1))]);
    if (x.inj) why.push([-1, 'injury tag: ' + String(x.inj).toLowerCase()]);
    const sg = Math.sign(d), keep = why.filter((w) => (lv[2] === 0 ? true : w[0] === sg)).map((w) => w[1]);
    return { base, d, label: lv[0], cls: lv[1], why: keep.slice(0, 2).join(', '), unit };
  }
  function heatChipG(x, unit) {
    const t = heatG(x, unit); if (!t) return '<small>\u2013</small>';
    const f = (v) => (Math.abs(v) >= 10 ? v.toFixed(0) : v.toFixed(1));
    return '<span class="heat ' + t.cls + '" title="Tonight ' + x.mu + ' vs his usual ' + t.base + ' ' + esc(unit) + '">' + t.label + ' <small>' + (t.d >= 0 ? '+' : '\u2212') + f(Math.abs(t.d)) + '</small></span>' + (t.why ? '<small class="hwhy">' + esc(t.why) + '</small>' : '');
  }
  function fbLegend(sp) {
    const nba = sp === 'nba', lg = [['Proj.', 'What we expect him to get tonight (' + (nba ? 'points, rebounds, assists or threes' : 'yards') + ').'], ['15+ \u2026', 'Columns like ' + (nba ? '20+' : '60+') + ' are his chance of getting at least that many. The outlined one is closest to his main betting line.'],
      ['Best line', 'His main sportsbook line and price (o' + (nba ? '24.5' : '59.5') + ' \u2212115 means over ' + (nba ? '24.5 points' : '59.5 yards') + ' at \u2212115), our chance of going over, and our edge: green means our chance beats the price.'],
      ['Season avg', 'What he has averaged per game this season.'], ['Heat Check', 'Tonight vs his usual: \ud83d\udd25 Hot (15%+ above), Warm, Steady, Cool, \u2744\ufe0f Cold (15%+ below), with the main reasons. Already in the projection.']];
    if (!nba) lg.push(['Anytime TD', '"Our chance" is our chance he scores; "Price needs" is the chance the best price asks for. If ours is higher, the price is good.']);
    return '<dl class="blegend">' + lg.map(([k, v]) => '<div><dt>' + k + '</dt><dd>' + v + '</dd></div>').join('') + '</dl>';
  }
  const NBA_LISTS = [['pts', 'Points', 'points'], ['reb', 'Rebounds', 'rebounds'], ['ast', 'Assists', 'assists'], ['threes', 'Threes made', 'threes']];
  function renderTopNfl() { return renderTopFb(S.sp); }
  function fbLineRow(x) { // his main book line: our chance there and the edge at the best price
    if (!x.line) return null;
    const ms = x.line.line + 0.5, e = (x.lad || []).find((r) => r[0] === ms), o = parseInt((e && e[2]) || x.line.odds, 10), d = o > 0 ? 1 + o / 100 : 1 + 100 / -o;
    const p = e ? e[1] : null; return p == null ? null : { ms, p, edge: p * d - 1, odds: (e && e[2]) || x.line.odds };
  }
  // Dec 29 (Keith): every game card states the chance the game goes over / under the book total,
  // and a button opens that game's best picks (our picks, the best props at each player's main line, value spots, the game bets)
  const SD_TOT = { nfl: 10.3, ncaaf: 16.4, nba: 18.0 };
  function overOf(sp, g) {
    const erf = (x) => { const t = 1 / (1 + 0.3275911 * Math.abs(x)), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x); return x >= 0 ? y : -y; };
    const Phi = (z) => 0.5 * (1 + erf(z / Math.SQRT2));
    if (sp === 'nhl') {   // Poisson on both teams' expected goals
      const L = g.ou, lam = (g.xa || 0) + (g.xh || 0); if (L == null || !(lam > 0)) return null;
      let pm = Math.exp(-lam), cdf = [], c = 0; for (let k = 0; k <= Math.floor(L) + 1; k++) { c += pm; cdf.push(c); pm = pm * lam / (k + 1); }
      const whole = L % 1 === 0, po = 1 - cdf[Math.floor(L)], pu = whole ? cdf[L - 1] : 1 - po;
      return { L, po, pu, tot: lam };
    }
    const m = g.gm || {}, L = m.mt; if (L == null || m.tot == null) return null;
    const sd = SD_TOT[sp] || 13, whole = L % 1 === 0;
    const po = m.po != null ? m.po : whole ? 1 - Phi((L + 0.5 - m.tot) / sd) : 1 - Phi((L - m.tot) / sd);
    const pu = m.pu != null ? m.pu : whole ? Phi((L - 0.5 - m.tot) / sd) : 1 - po;
    return { L, po, pu, tot: m.tot };
  }
  function overTile(sp, g) {
    const o = overOf(sp, g), pc = (v) => Math.round(100 * v) + '%';
    if (!o) return '<div><span class="k">Over chance</span><b>\u2013</b><small>no book total yet</small></div>';
    const push = 1 - o.po - o.pu, lean = o.po >= 0.55 ? 'o' : o.pu >= 0.55 ? 'u' : '';
    return '<div class="ovt' + (lean ? ' lean' : '') + '"><span class="k">Over chance</span><b>Over ' + o.L + ': <span class="' + (lean === 'o' ? 'pos' : '') + '">' + pc(o.po) + '</span></b><small>Under ' + o.L + ': <span class="' + (lean === 'u' ? 'pos' : '') + '">' + pc(o.pu) + '</span>' + (push >= 0.005 ? ' \u00b7 push ' + pc(push) : '') + '</small></div>';
  }
  function gameValue(sp, g, T) {   // Value finder flags on this game: same start time, and the home team matches (or it is the only game then)
    const V = S.value; if (!V) return [];
    const M = S.M[sp], min = (t) => new Date(t).toISOString().slice(0, 16), at = (f) => min(f.start) === min(g.start);
    const alone = (T.games || []).filter((e) => min(e.start) === min(g.start)).length === 1;
    return (V.flags || []).concat(V.props || []).filter((f) => {
      if (f.sport !== sp || !at(f)) return false;
      const ab = M && M.abbr ? M.abbr[f.home] : null, gh = sp === 'nhl' ? NHL_FIX[g.home] || g.home : g.home;
      return ab ? ab === gh : alone;
    });
  }
  function gamePicksPanel(T, sp, g) {
    const nhl = sp === 'nhl', nba = sp === 'nba', pc = (v) => Math.round(100 * v) + '%', id = String(g.id), teams = [g.away, g.home];
    const edgeB = (e) => (e == null ? '' : ' <b class="' + (e >= 0 ? 'pos' : 'neg') + '">' + (e >= 0 ? '+' : '\u2212') + Math.round(100 * Math.abs(e)) + '% edge</b>');
    const PK = (T.picks || []).filter((k) => (nhl ? (k.eid ? String(k.eid) === id : teams.includes(k.team)) : String(k.gid) === id));
    const ourK = new Set(PK.map((k) => k.kind + ':' + k.pid));
    let h = '<div class="mgp"><h4>Our picks on this game</h4>' + (PK.length ? (FBS(sp) ? '<p class="note"><b>On trial</b> (football picks are still being tested).</p>' : '') + '<ul class="pks">' + PK.map((k) => pickLine(k, sp)).join('') + '</ul>' : '<p class="note">' + (T.status === 'preview' ? 'Picks come on game day, with the prices.' : 'No official picks on this game: nothing here passed the rules.') + '</p>');
    const rows = [];
    if (nhl) {
      (T.board || []).filter((x) => String(x.eid) === id).forEach((x) => { const b = bestLine(x); if (b && b.p != null) rows.push({ x, k: 'shots', p: b.p, e: b.edge, t: b.need + '+ shots on goal', o: b.odds, b: b.book }); });
      (T.goals || []).filter((x) => teams.includes(x.team) && x.odds).sort((a, b) => b.p - a.p).slice(0, 2).forEach((x) => rows.push({ x, k: 'goal', p: x.p, e: x.price ? x.p / x.price - 1 : null, t: 'anytime goal', o: x.odds, b: 'draftkings', g: 1 }));
    } else if (T.gp && T.gp[id]) {   // Dec 29: each game's own best props (saved by the job, beyond the top-10 lists)
      const U = { pts: 'pts', reb: 'reb', ast: 'ast', threes: 'threes', rec: 'rec yds', rush: 'rush yds', pass: 'pass yds', rr: 'rush+rec yds' };
      T.gp[id].forEach((r) => rows.push({ x: r, k: r.k, p: r.p, e: r.e, t: r.k === 'td' ? 'anytime TD' : 'over ' + r.ln + ' ' + (U[r.k] || r.k), o: r.o, b: r.b, g: r.k === 'td' ? 1 : 0 }));
    } else {
      (nba ? NBA_LISTS : FB_LISTS).forEach(([k, , unit]) => (T[k] || []).filter((x) => String(x.gid) === id).forEach((x) => {
        const r = fbLineRow(x); if (!r) return; const e = (x.lad || []).find((q) => q[0] === r.ms);
        rows.push({ x, k, p: r.p, e: r.edge, t: 'over ' + x.line.line + ' ' + ({ points: 'pts', rebounds: 'reb', assists: 'ast', threes: 'threes', yards: UNIT[k] || 'yds' }[unit] || unit), o: r.odds, b: (e && e[3]) || x.line.book });
      }));
      if (!nba) (T.td || []).filter((x) => String(x.gid) === id && x.odds).sort((a, b) => b.p - a.p).slice(0, 2).forEach((x) => rows.push({ x, k: 'td', p: x.p, e: x.price ? x.p / x.price - 1 : null, t: 'anytime TD', o: x.odds, b: x.book, g: 1 }));
    }
    const main = rows.filter((r) => !r.g).sort((a, b) => b.p - a.p).slice(0, 5), extra = rows.filter((r) => r.g);
    const li = (r) => '<li><b>' + esc(r.x.name) + '</b> <small>' + esc(r.x.team) + '</small>' + (ourK.has(r.k + ':' + r.x.pid) ? ' <span class="ourpick">OUR PICK</span>' : '') + '<br>' + esc(r.t) + ' <b>' + esc(r.o) + '</b> <small>' + esc(BKS(r.b)) + '</small> \u00b7 our chance <b>' + pc(r.p) + '</b>' + edgeB(r.e) + '</li>';
    h += '<h4>Best props in this game</h4>' + (main.length ? '<p class="note">Each player\'s main book line, likeliest first. Green edge = our chance beats the price.</p><ul class="mgl">' + main.map(li).join('') + '</ul>' : '<p class="note">No book lines for this game yet.</p>') +
      (extra.length ? '<h4>' + (nhl ? 'Likeliest goal scorers' : 'Likeliest TD scorers') + '</h4><ul class="mgl">' + extra.map(li).join('') + '</ul>' : '');
    const VS = nhl ? (T.shots_value || []).filter((x) => String(x.eid) === id) : [], VF = gameValue(sp, g, T);
    if (VS.length || VF.length) h += '<h4>\ud83d\udcb2 Value spots</h4><ul class="mgl">' + VS.map((x) => '<li><b>' + esc(x.name) + '</b> ' + x.value.need + '+ shots <b>' + esc(x.value.odds) + '</b> \u00b7 our ' + pc(x.value.p) + ' vs price ' + pc(x.value.price) + '</li>').join('') +
      VF.map((f) => '<li><b>' + esc(f.player ? f.player + ' ' + (f.pick || '') : f.market === 'h2h' ? f.pick + ' to win' : f.market === 'spreads' ? f.pick + ' ' + (f.point > 0 ? '+' : '') + f.point : f.pick + ' ' + f.point) + '</b> <b>' + esc(f.odds) + '</b> <small>' + esc(f.book) + '</small> \u00b7 ' + Math.round(1000 * f.edge) / 10 + '% over Pinnacle\'s fair price</li>').join('') + '</ul>';
    const o = overOf(sp, g), ph = nhl ? g.ph : (g.gm || {}).ph, gb = [];
    if (o) gb.push((o.po >= o.pu ? 'Over ' : 'Under ') + o.L + ': <b>' + pc(Math.max(o.po, o.pu)) + '</b>' + (Math.max(o.po, o.pu) < 0.55 ? ' <small>(close to a coin flip)</small>' : ''));
    if (ph != null) gb.push(esc(ph >= 0.5 ? g.home : g.away) + ' to win: <b>' + pc(Math.max(ph, 1 - ph)) + '</b>');
    if (gb.length) h += '<h4>Game bets</h4><ul class="mgl">' + gb.map((x) => '<li>' + x + '</li>').join('') + '</ul>';
    const GPk = (T.game_picks || []).filter((k) => String(k.gid) === id);
    if (GPk.length) h += '<h4>' + (nhl ? '\ud83c\udfd2' : '\ud83c\udfc8') + ' Game picks (trial)</h4><ul class="pks">' + GPk.map((k) => gameLine(k, GPU(sp))).join('') + '</ul>';
    return h + '</div>';
  }
  function mgButton(T, sp, g) {
    const open = S.xgv.mg === String(g.id);
    return '<button type="button" class="mgbtn" data-xg="mg:' + (open ? '' : esc(g.id)) + '" aria-expanded="' + open + '">\ud83c\udfaf Best picks for this game <span aria-hidden="true">' + (open ? '\u25b4' : '\u25be') + '</span></button>' + (open ? gamePicksPanel(T, sp, g) : '');
  }
  function fbMatchups(T, sp) {
    const G = (T.games || []).slice().sort((a, b) => (a.start < b.start ? -1 : 1)), pc = (v) => Math.round(100 * v) + '%', nba = sp === 'nba';
    if (!G.length) return '<p class="empty">No games on this day.</p>';
    const tops = (g, t) => { const L = nba ? [['pts', 'pts'], ['reb', 'reb'], ['ast', 'ast']] : [['pass', 'pass yds'], ['rec', 'rec yds'], ['rush', 'rush yds']]; const out = [];
      L.forEach(([k, u]) => { const x = (T[k] || []).find((r) => r.gid === g.id && r.team === t); if (x) out.push(esc(x.name) + ' ' + x.mu + ' ' + u); });
      if (!nba) { const x = (T.td || []).find((r) => r.gid === g.id && r.team === t); if (x) out.push(esc(x.name) + ' TD ' + pc(x.p)); }
      return out.slice(0, 3).join(', ') || '\u2013'; };
    return '<p class="lede">Every game: the win chance and projected score from our model (blended with the betting market where a line exists), the total against the book\'s, and each team\'s top projected players.</p><div class="mcards">' + G.map((g) => {
      const m = g.gm || {}, ph = m.ph != null ? m.ph : null, diff = m.tot != null && m.mt != null ? m.tot - m.mt : null;
      return '<div class="mcard"><div class="mc-h"><div><b>' + esc(g.away + ' at ' + g.home) + '</b>' + (g.locked ? '<small>\ud83d\udd12 picks locked</small>' : '') + '</div><span>' + esc(fmtTime.format(new Date(g.start))) + '</span></div>' +
        '<div class="mc-sog"><div class="t"><b>' + esc(g.away) + '</b><small>' + (ph != null ? pc(1 - ph) + ' to win' : '') + '</small></div><b class="big">' + (m.as != null ? m.as.toFixed(1) : '\u2013') + '</b><div class="mid"><small>Projected</small><b>Score</b>' + (m.hs != null ? '<small>' + esc(m.hs >= m.as ? g.home : g.away) + ' by ' + Math.abs(m.hs - m.as).toFixed(1) + '</small>' : '') + '</div><b class="big">' + (m.hs != null ? m.hs.toFixed(1) : '\u2013') + '</b><div class="t r"><b>' + esc(g.home) + '</b><small>' + (ph != null ? pc(ph) + ' to win' : '') + '</small></div></div>' +
        (ph != null ? '<div class="mc-share"><span>' + esc(g.away) + ' ' + pc(1 - ph) + '</span><small>Win chance</small><span>' + esc(g.home) + ' ' + pc(ph) + '</span></div><div class="mc-bar"><i style="width:' + (100 * (1 - ph)).toFixed(1) + '%"></i></div>' : '') +
        '<div class="mc-tiles"><div><span class="k">Projected total</span><b>' + (m.tot != null ? m.tot.toFixed(1) : '\u2013') + '</b>' + (diff != null ? '<small>ours vs book ' + (diff >= 0 ? '+' : '\u2212') + Math.abs(diff).toFixed(1) + '</small>' : '') + '</div><div><span class="k">Book total</span><b>' + (m.mt != null ? m.mt : '\u2013') + '</b></div>' + overTile(sp, g) +
        '<div><span class="k">' + (nba ? 'Tip-off' : 'Kickoff') + '</span><b>' + esc(fmtTime.format(new Date(g.start))) + '</b></div></div>' +
        simBox(sp, g) + '<p class="mc-top"><span class="k">Top players</span> ' + esc(g.away) + ': ' + tops(g, g.away) + ' \u00b7 ' + esc(g.home) + ': ' + tops(g, g.home) + '</p>' + mgButton(T, sp, g) + '</div>';
    }).join('') + '</div><p class="note">Over chance: our chance the game goes over the book\'s total. Our projected total leans on the book\'s (the market is hard to beat), so most games read 45-55%; a game at 55%+ is worth a look, not a bet by itself.</p>';
  }
  function renderTopFb(sp) {
    const TT = topOf(sp), tdy = dayKey(new Date().toISOString()), all = three((TT && (TT.nights || [TT])) || [], tdy), fb = FBS(sp), nba = sp === 'nba';
    if (S.xgv.dn == null || !all.some((n) => n.day === S.xgv.dn)) S.xgv.dn = (all.find((n) => n.day >= tdy) || all[all.length - 1] || {}).day;
    const T = all.find((n) => n.day === S.xgv.dn), pc = (v) => Math.round(100 * v) + '%', chip = '<span class="count-pill" title="Our chance beats the best FanDuel or DraftKings price">\ud83d\udcb2 value</span>';
    const units = (v) => (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(2) + 'u';
    const dayLbl = (d) => (d === tdy ? 'Today' : new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'numeric', day: 'numeric', timeZone: 'UTC' }));
    const fv = S.xgv.fv === 'games' ? 'games' : 'top';
    const segV = '<div class="seg-ctl">' + [['top', 'Picks & lists'], ['games', 'Matchups']].map(([k, l]) => '<button type="button" data-xg="fv:' + k + '" class="' + (fv === k ? 'on' : '') + '" aria-pressed="' + (fv === k) + '">' + l + '</button>').join('') + '</div>';
    let h = '<div class="toolbar">' + segV + (all.length > 1 ? '<div class="seg-ctl">' + all.map((n) => '<button type="button" data-xg="dn:' + n.day + '" class="' + (n.day === S.xgv.dn ? 'on' : '') + '" aria-pressed="' + (n.day === S.xgv.dn) + '">' + esc(dayLbl(n.day)) + '</button>').join('') + '</div>' : '') + '</div>';
    if (!T || !T.day) return h + '<p class="empty">The ' + SPN[sp] + ' lists haven\'t been made yet. They are saved on game days from about 9 AM ET.</p>';
    if (fv === 'games') return h + fbMatchups(T, sp);
    const done = !!T.graded, pre = T.status === 'preview', st = done ? ['Graded', 'Results from the box scores.'] : pre ? ['Preview', 'Made before game day. Prices and picks come on game day.'] : T.status === 'final' ? ['Final', 'Every game\'s picks are locked.'] : ['Updating', 'Redone every half hour with the latest prices and injury news; each game locks about an hour before it starts.'];
    const G = T.games || [], gl = G.map((g) => esc(g.away + ' @ ' + g.home) + ' ' + esc(fmtTime.format(new Date(g.start))) + (g.locked ? ' \ud83d\udd12' : '')).join(' \u00b7 ');
    h += '<p class="lede"><span class="count-pill" title="' + esc(st[1]) + '">' + st[0] + '</span> ' + esc(dayLbl(T.day)) + ' (' + G.length + ' game' + (G.length === 1 ? '' : 's') + '): ' + (nba ? 'the 10 players with the most projected <b>points</b>, <b>rebounds</b>, <b>assists</b> and <b>threes</b>' : 'the 10 likeliest <b>touchdown scorers</b> and the 10 players with the most projected <b>receiving</b>, <b>rushing</b>, <b>rush + receiving</b> and <b>passing yards</b>') + '. Made ' + esc(fmtShort.format(new Date(T.made))) + ' at ' + esc(fmtTime.format(new Date(T.made))) + ' ET. ' + esc(st[1]) + '</p><p class="note">' + gl + '</p>';
    if (!pre) h += pickCard(T, done, sp) + valueBoard(sp);
    const PK = T.picks || [], ours = (kind) => new Set(PK.filter((k) => k.kind === kind).map((k) => k.pid)), oT = ours('td');
    const our = (on) => (on ? ' <span class="ourpick">OUR PICK</span>' : ''), lvOn = !!(LIVE[sp].stats && liveNight(sp) === T && (liveDayParam || !done));
    if (!pre && (!done || liveDayParam)) liveStart(sp);
    const nowC = (x, kind, need) => { const lv = liveOf(sp, { name: x.name, pid: x.pid, kind, need }); return '<td class="c">' + (lv ? '<b class="lvn lv-' + lv.st + '">' + lv.v + '</b>' : '\u2013') + '</td>'; };
    const gotC = (v, need) => '<td class="c">' + (v == null ? '\u2013' : '<b class="' + (v >= need ? 'pos' : 'neg') + '">' + v + '</b>') + '</td>';
    const game = (x) => esc(x.team + (x.home ? ' v ' : ' @ ') + x.opp) + ' <small>' + esc(fmtTime.format(new Date(x.start))) + '</small>';
    const tail = (x, kind, need) => (lvOn ? nowC(x, kind, need) : done ? gotC(x.got, need) : '');
    const tailH = (l) => (lvOn ? '<th class="c">Now</th>' : done ? '<th class="c">' + l + '</th>' : '');
    const injT = (x) => (x.inj ? ' <em class="inj">' + esc(x.inj.toUpperCase()) + '</em>' : '');
    h += '<h3>Player projections</h3>' + fbLegend(sp);
    if (fb) h += '<h4 class="sub">Anytime touchdown</h4><div class="tscroll"><table class="data board"><thead><tr><th>#</th><th>Player</th><th>Game</th><th class="c">Our<br>chance</th><th class="c">Best price</th><th class="c">Price<br>needs</th><th class="c">TD games</th>' + tailH('TD') + '</tr></thead><tbody>' +
      (T.td || []).map((x, i) => { const v = x.price != null && x.p > x.price; return '<tr class="' + (oT.has(x.pid) ? 'ours' : '') + '"><td>' + (i + 1) + '</td><td><span class="bplayer">' + espnShot(sp, x) + '<span><b>' + esc(x.name) + '</b><small>' + esc(x.team + (x.pos ? ' \u00b7 ' + x.pos : '')) + '</small></span></span>' + injT(x) + our(oT.has(x.pid)) + (v ? ' ' + chip : '') + '</td><td>' + game(x) + '</td><td class="c"><b class="bsog">' + pc(x.p) + '</b></td><td class="c">' + (x.odds ? '<b>' + esc(x.odds) + '</b><small>' + esc(BKS(x.book)) + '</small>' : '\u2013') + '</td><td class="c">' + (x.price != null ? pc(x.price) : '\u2013') + '</td><td class="c">' + x.tdg + '/' + x.gp + '</td>' + tail(x, 'td', 1) + '</tr>'; }).join('') + '</tbody></table></div>';
    (fb ? FB_LISTS : NBA_LISTS).forEach(([L, title, unit]) => {
      const set = ours(L), mk = ((T[L] || [])[0] && T[L][0].marks) || [], cols = 7 + mk.length + (lvOn || done ? 1 : 0), so = ['mu', 'likely', 'value', 'hot', 'cold'].includes(S.xgv['fs' + L]) ? S.xgv['fs' + L] : 'mu';
      let rows = (T[L] || []).map((x, i) => Object.assign({}, x, { _rk: i + 1, _ml: fbLineRow(x) }));
      if (so === 'likely') rows = rows.filter((x) => x._ml).sort((a, b) => b._ml.p - a._ml.p); else if (so === 'value') rows = rows.filter((x) => x._ml).sort((a, b) => b._ml.edge - a._ml.edge);
      else if (so === 'hot' || so === 'cold') { const hd = (x) => { const t = heatG(x, unit); return t ? t.d / t.base : null; }; rows = rows.filter((x) => hd(x) != null).sort((a, b) => (so === 'hot' ? hd(b) - hd(a) : hd(a) - hd(b))); }
      const sb = '<span class="seg-ctl inl">' + [['mu', 'Most ' + unit], ['likely', 'Most likely'], ['value', 'Best value'], ['hot', '\ud83d\udd25 Heating up'], ['cold', '\u2744\ufe0f Cooling off']].map(([k, l]) => '<button type="button" data-xg="fs' + L + ':' + k + '" class="' + (so === k ? 'on' : '') + '" aria-pressed="' + (so === k) + '">' + l + '</button>').join('') + '</span>';
      h += '<h4 class="sub">' + title + ' ' + sb + '</h4>' + (so !== 'mu' ? '<p class="note">' + ({ likely: 'Ranked by our chance at his main book line. Only players with a book line.', value: 'Ranked by how much our chance beats the best price at his main line. Only players with a book line.', hot: 'Ranked by how far tonight\'s projection is above his season average.', cold: 'Ranked by how far tonight\'s projection is below his season average.' })[so] + '</p>' : '') + '<div class="tscroll"><table class="data board"><thead><tr><th>#</th><th>Player</th><th>Game</th><th class="c">Proj.<br><small>' + esc(unit) + '</small></th>' + mk.map(([m]) => '<th class="c" title="Chance of ' + m + '+ ' + esc(unit) + '">' + m + '+</th>').join('') + '<th class="c">Best line</th><th class="c">Season<br>avg</th><th class="c">Heat Check</th>' + tailH(title.split(' ')[0]) + '</tr></thead><tbody>' +
        rows.map((x, i) => { const key = L + '_' + x.pid, open = S.xgv.x === key, pk = PK.find((k) => k.kind === L && k.pid === x.pid), ml = x._ml; return '<tr class="' + (open ? 'xopen' : '') + (set.has(x.pid) ? ' ours' : '') + '"><td>' + (i + 1) + (so !== 'mu' ? '<small class="rk2">#' + x._rk + ' ' + esc(unit) + '</small>' : '') + '</td><td><button type="button" class="xbtn bplayer" data-xg="x:' + (open ? '' : key) + '" aria-expanded="' + open + '" title="His full ladder and games">' + espnShot(sp, x) + '<span><b>' + esc(x.name) + '</b><small>' + esc(x.team + (x.pos ? ' \u00b7 ' + x.pos : '')) + '</small></span></button>' + injT(x) + our(set.has(x.pid)) + (ml && ml.edge > 0 ? ' ' + chip : '') + '</td><td>' + game(x) + '</td><td class="c"><b class="bsog">' + x.mu + '</b></td>' + (x.marks || []).map(([m, p]) => '<td class="c' + (ml && ml.ms === m ? ' bline' : '') + '">' + pc(p) + '</td>').join('') + '<td class="c">' + (x.line ? '<b>o' + x.line.line + ' ' + esc(ml ? ml.odds : x.line.odds) + '</b>' + (ml ? '<small>our ' + pc(ml.p) + '</small><small class="' + (ml.edge >= 0 ? 'pos' : 'neg') + '">' + (ml.edge >= 0 ? '+' : '\u2212') + Math.abs(100 * ml.edge).toFixed(1) + '% edge</small>' : '') : '<small>no line yet</small>') + '</td><td class="c">' + x.avg + '</td><td class="c">' + heatChipG(x, unit) + '</td>' + tail(x, L, pk ? pk.need : mk.length ? mk[1][0] : 1) + '</tr>' + (open ? yardLadder(x, cols, unit) : ''); }).join('') + '</tbody></table></div>';
    });
    const R = (TT && TT.record) || {}, o = R.tot || {};
    if (R.nights) h += '<h3>Record since ' + esc(fmtShort.format(new Date(R.since + 'T12:00:00Z'))) + ' (' + R.nights + ' game day' + (R.nights > 1 ? 's' : '') + ')</h3><ul class="plain"><li>Picks: ' + (o.pick_hits || 0) + '-' + ((o.pick_n || 0) - (o.pick_hits || 0)) + ', <b>' + units(o.pick_profit || 0) + '</b> (1 unit a pick). By card in Accuracy.</li>' +
      (fb && o.td_n ? '<li>TD list: ' + (o.td_hits || 0) + ' scored of ' + (o.td_n || 0) + ' (we expected ' + (o.td_expected || 0).toFixed(1) + ')</li>' : '') +
      (fb ? FB_LISTS : NBA_LISTS).filter(([L]) => o[L + '_n']).map(([L, title]) => '<li>' + title + ': ' + ((o[L + '_yds'] != null ? o[L + '_yds'] : o[L + '_got'] || 0) / o[L + '_n']).toFixed(1) + ' a player (we projected ' + (o[L + '_expected'] / o[L + '_n']).toFixed(1) + ')</li>').join('') + '</ul>';
    return h + '<p class="note">How it works: the same model as the rest of Sharp Sheet. ' + (nba ? 'Points, rebounds, assists and threes come from each player\'s minutes and recent-weighted and season rates, his own record at each mark, and the game\'s projected pace and score.' : 'Touchdown chances come from each player\'s carries, targets and touchdowns, blended with typical rates for that usage and scaled by his team\'s projected points. Yards come from his recent-weighted and season averages, his own record at each mark, and the game\'s projected scoring.') + ' Prices are the best of FanDuel and DraftKings. The picks are a paper trial: nothing is proven yet, and in our Dec 20 test the books\' prices were sharper than the model on props.</p>';
  }
  // Dec 26: Tonight = Top 10 (with the picks card) or every goal price; the Players / Teams / Goalies xG tables now live in the
  // Players and Teams tabs, which call this with the view and their own buttons (pre)
  function renderXg(force, pre) {
    const X = S.xg, V = Object.assign({}, S.xgv, { v: force || (S.xgv.v === 'tonight' || S.xgv.v === 'games' ? S.xgv.v : 'top') }), views = [['top', 'Picks & SOG'], ['games', 'Matchups'], ['tonight', 'All goal prices']];
    const segTop = '<div class="seg-ctl">' + views.map(([k, l]) => '<button type="button" data-xg="v:' + k + '" class="' + (V.v === k ? 'on' : '') + '" aria-pressed="' + (V.v === k) + '">' + l + '</button>').join('') + '</div>';
    if (V.v === 'top' || V.v === 'games') return renderTop(segTop, V.v === 'games');
    if (!X || !X.skaters) return (pre || '') + '<p class="empty">The expected-goals numbers have not loaded yet. Check back later today.</p>';
    const tonight = X.day === dayKey(new Date().toISOString()) && X.tonight.length;
    const seg = (key, opts) => '<div class="seg-ctl">' + opts.map(([k, l]) => '<button type="button" data-xg="' + key + ':' + k + '" class="' + (V[key] === k ? 'on' : '') + '" aria-pressed="' + (V[key] === k) + '">' + l + '</button>').join('') + '</div>';
    const sgn = (v, d) => (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(d), q = S.players.q.trim().toLowerCase(), find = (r) => !q || r.n.toLowerCase().includes(q) || r.t.toLowerCase().includes(q);
    const search = '<label class="f grow">Search<input id="p-q" type="search" placeholder="Player or team" value="' + esc(S.players.q) + '"></label>';
    const win = V.v === 'te' || V.v === 'go' ? (V.w === '5' ? '10' : V.w) : V.w, num = (k, h, d, f) => ({ k, h, n: 1, v: (r) => r[k], f: (r) => (f ? f(r[k]) : r[k].toFixed(d || 0)) });
    const sk = (s, w) => { const z = s[w === '5' ? 4 : w === '10' ? 5 : 6]; return { id: s[0], n: s[1], t: s[2], pos: s[3], gp: z[0], xg: z[1], g: z[2], due: z[1] - z[2], sog: z[3] / z[0], att: z[4] / z[0], big: z[5], toi: z[6], pp: z[7] }; };
    const who = { k: 'n', h: 'Player', v: (r) => r.n, f: (r) => r.n }, team = { k: 't', h: 'Team', v: (r) => r.t, f: (r) => r.t };
    let h = '', rows, cols, id = 'xg-' + V.v, first;
    if (V.v === 'tonight') {
      const by = {}; X.skaters.forEach((s) => { by[s[0]] = s; });
      rows = (tonight ? X.tonight : []).filter((o) => by[o.id]).map((o) => { const a = parseInt(o.odds, 10); return Object.assign(sk(by[o.id], '10'), { odds: a, p: 100 * o.p, need: 100 * (a > 0 ? 100 / (a + 100) : -a / (100 - a)), pick: o.pick, t: by[o.id][2] + (o.home ? ' v ' : ' at ') + o.opp }); }).filter(find);
      cols = [{ k: 'n', h: 'Player', v: (r) => r.n, f: (r) => r.n + (r.pick ? ' \u2605' : '') }, num('due', 'Due', 1, (v) => sgn(v, 1)),
        { k: 'odds', h: 'Goal odds', n: 1, v: (r) => -r.need, f: (r) => (r.odds > 0 ? '+' : '') + r.odds }, num('need', 'Price needs', 0, (v) => v.toFixed(0) + '%'), num('p', 'Our chance', 0, (v) => v.toFixed(0) + '%'), num('xg', 'xG last 10', 1), num('g', 'Goals last 10'), num('pp', 'PP min/G', 1), { k: 't', h: 'Game', v: (r) => r.t, f: (r) => r.t }];
      first = 'due'; h = '<p class="lede">Every player with a DraftKings anytime goal price tonight, saved at ' + esc(fmtTime.format(new Date(X.updated))) + ' ET. <b>Price needs</b> is the chance the odds ask for; when <b>our chance</b> is higher, the bet is worth it. <b>Due</b> is expected goals minus real goals over the last 10 games, the kind of player Top Cheddar likes. A \u2605 is one of today\'s Goal Test picks.</p><p class="note">Being due isn\'t enough by itself. Betting every high-xG, low-goal player at long odds lost 6% in our test of this season and last.</p>';
    } else if (V.v === 'sk') {
      rows = X.skaters.map((s) => sk(s, win)).filter(find); first = 'xg';
      cols = [who, { k: 't', h: 'Team', v: (r) => r.t, f: (r) => r.t + ' ' + r.pos }, num('gp', 'GP'), num('xg', 'xG', 1), num('g', 'Goals'), num('due', 'Due', 1, (v) => sgn(v, 1)), num('big', 'Big chances'), num('sog', 'Shots/G', 1), num('att', 'Attempts/G', 1), num('toi', 'TOI/G', 1), num('pp', 'PP min/G', 1)];
      h = '<p class="lede">How many goals each player\'s shots should have produced. <b>Due</b> is expected minus real goals: plus means he has been unlucky, minus means he has been hot. A big chance is a shot that goes in 15% of the time or more. Empty-net goals count as goals but have no xG.</p>';
    } else if (V.v === 'te') {
      rows = X.teams.map((s) => { const z = s[win === '10' ? 1 : 2]; return { n: s[0], t: s[0], gp: z[0], sf: z[1], xgf: z[2], bf: z[3], sa: z[4], xga: z[5], ba: z[6] }; }).filter(find); first = 'xga';
      cols = [{ k: 'n', h: 'Team', v: (r) => r.n, f: (r) => r.n }, num('gp', 'GP'), num('sa', 'Shots allowed', 1), num('xga', 'xG allowed', 2), num('ba', 'Big chances allowed', 1), num('sf', 'Shots', 1), num('xgf', 'xG', 2), num('bf', 'Big chances', 1)];
      h = '<p class="lede">Per game. The teams at the top give up the most expected goals, so their opponents get the best looks.</p>';
    } else {
      rows = X.goalies.map((s) => { const z = s[win === '10' ? 3 : 4]; return { n: s[1], t: s[2], gp: z[0], xga: z[1], ga: z[2], sv: z[2] + z[3] ? z[3] / (z[2] + z[3]) : 0, gsax: z[1] - z[2] }; }).filter(find); first = 'gsax';
      cols = [who, team, num('gp', 'GP'), num('gsax', 'Goals saved above expected', 1, (v) => sgn(v, 1)), num('xga', 'xG faced', 1), num('ga', 'Goals allowed'), num('sv', 'Save %', 3)];
      h = '<p class="lede">Goals saved above expected compares each goalie with an average one facing the same shots. Plus is good. Empty-net goals don\'t count against him.</p>';
    }
    if (!S.players.sort[id]) S.players.sort[id] = { key: first, dir: 'desc' };
    const wins = V.v === 'tonight' ? '' : seg('w', (V.v === 'sk' ? [['5', 'Last 5']] : []).concat([['10', 'Last 10'], ['0', 'Season']])).replace(/class="" aria-pressed="false"(?=>Last 10)/, V.w === '5' && V.v !== 'sk' ? 'class="on" aria-pressed="true"' : '$&');
    return '<div class="toolbar">' + (pre != null ? pre : seg('v', views)) + wins + search + '</div>' + h + (rows.length ? table(id, cols, rows, S.players.sort, '') : '<p class="empty">' + (q ? 'Nobody matches that search.' : 'No goal prices for today yet. They are saved around 9 AM ET on game days.') + '</p>') +
      '<p class="note">Our own expected goals, worked out from the NHL\'s public shot data: distance, angle, shot type, rebounds and power plays. ' + X.games + ' games through ' + esc(fmtShort.format(new Date(X.through + 'T12:00:00Z'))) + '. Other sites use their own formulas, so their numbers differ a little. Top Cheddar also uses <a href="https://hockeystats.com" target="_blank" rel="noopener">HockeyStats</a>, <a href="https://moneypuck.com" target="_blank" rel="noopener">MoneyPuck</a> and <a href="https://www.naturalstattrick.com" target="_blank" rel="noopener">Natural Stat Trick</a>.</p>';
  }
  function playerPanel(M, p) {
    const rows = K.eligibleRows(M.sp, p); const nfl = FB(M.sp), nba = M.sp === 'nba';
    const head = nba ? ['Date', 'Opp', 'Min', 'Points', 'Reb', 'Ast', 'Threes', 'Steals', 'Blocks', 'FG', '+/-'] : nfl ? ['Date', 'Opp', 'Rec', 'Rec yds', 'Rush', 'Rush yds', 'Pass yds', 'TD'] : (p.pos === 'G' ? ['Date', 'Opp', 'Saves', 'SA', 'GA'] : ['Date', 'Opp', 'G', 'A', 'Shots', 'TOI']);
    const body = rows.map((r) => (nba ? [r.min, r.pts, r.reb, r.ast, r.threes, r.stl, r.blk, r.fgm + '-' + r.fga, (r.plus_minus > 0 ? '+' : '') + r.plus_minus] : nfl ? [r.rec, r.rec_yds, r.rush_att, r.rush_yds, r.pass_yds, r.tot_td] : (p.pos === 'G' ? [r.saves, r.shots_against, r.goals_against] : [r.goals, r.assists, r.shots, (r.toi || 0).toFixed(1)])).reduce((s, v) => s + '<td class="n">' + esc(v) + '</td>', '<td>' + esc(fmtShort.format(new Date(r.date))) + '</td><td>' + esc(M.abbr[r.opp] || r.opp) + '</td>'));
    return '<section class="card ppanel"><div class="pp-h"><h2>' + esc(p.name) + '</h2><span>' + esc(p.team) + (p.pos ? ' &middot; ' + esc(p.pos) : '') + '</span><button type="button" id="p-close" aria-label="Close player">Close</button></div><div class="tscroll"><table class="data"><thead><tr>' + head.map((x, i) => '<th class="' + (i > 1 ? 'n' : '') + '">' + x + '</th>').join('') + '</tr></thead><tbody>' + body.map((r) => '<tr>' + r + '</tr>').join('') + '</tbody></table></div></section>';
  }

  /* ---------- Dec 26 (Keith): hockey Teams (stats, xG, recent games) and Accuracy (picks record first) ---------- */
  function nhlSeg(key, opts, def) {
    const cur = S.xgv[key] || def;
    return [cur, '<div class="seg-ctl">' + opts.map(([k, l]) => '<button type="button" data-xg="' + key + ':' + k + '" class="' + (cur === k ? 'on' : '') + '" aria-pressed="' + (cur === k) + '">' + l + '</button>').join('') + '</div>'];
  }
  function renderNhlTeams() {
    const [v, seg] = nhlSeg('tv', S.sp !== 'nhl' ? [['stats', 'Team stats'], ['games', 'Recent games']] : [['stats', 'Team stats'], ['xg', 'Expected goals'], ['games', 'Recent games']], 'stats');
    if (v === 'xg') return renderXg('te', seg);
    return '<div class="toolbar">' + seg + '</div>' + (v === 'games' ? renderGames() : renderTeams());
  }
  // Dec 28 (Keith): Accuracy is only about our picks: a record per card (tap one to see its picks), night-by-night history, every pick.
  // The game model test / model bets back-tests were dropped for hockey and NFL (other sports keep them)
  const NFL_CARDS = [['likely', '\ud83c\udfaf Most likely'], ['value', '\ud83d\udcb2 Value'], ['td', '\ud83c\udfc8 Anytime TD']];
  // Dec 28 (Keith): how good are the projections themselves, every player every night (not just our picks)
  function projAcc(P) {
    const A = P.all || {}, n = A.n || 0;
    if (!n) return '';
    const pc = (v) => Math.round(100 * v) + '%', sg = (v, d) => (v >= 0 ? '+' : '\u2212') + Math.abs(v).toFixed(d);
    const th = ['2', '3', '4', '5'].includes(S.xgv.pt) ? S.xgv.pt : '3', T = P.th[th];
    let h = '<h3>How good are the projections?</h3><p class="note">Every player we projected, every night, against what he really did. Not just our picks: ' + n.toLocaleString() + ' player games over ' + (P.nights || []).length + ' night' + ((P.nights || []).length === 1 ? '' : 's') + '.</p>' +
      '<section class="tiles"><div class="card tile"><span class="k">Average miss</span><b>' + (A.ae / n).toFixed(2) + '</b><span>shots a player (shots swing a lot: about 1 is normal)</span></div>' +
      '<div class="card tile"><span class="k">Projected vs real</span><b>' + (A.xs / n).toFixed(2) + ' / ' + (A.sog / n).toFixed(2) + '</b><span>shots a player; ' + (Math.abs(A.err / n) < 0.05 ? 'no lean either way' : A.err > 0 ? 'we ran ' + (A.err / n).toFixed(2) + ' low' : 'we ran ' + (-A.err / n).toFixed(2) + ' high') + '</span></div>' +
      ['2', '3', '4', '5'].map((t) => '<div class="card tile"><span class="k">' + t + '+ shots</span><b>' + pc(P.th[t].p / n) + ' / ' + pc(P.th[t].hit / n) + '</b><span>we said / it happened</span></div>').join('') + '</section>';
    h += '<h4 class="sub">Did our chances come true? <span class="seg-ctl inl">' + ['2', '3', '4', '5'].map((t) => '<button type="button" data-xg="pt:' + t + '" class="' + (th === t ? 'on' : '') + '" aria-pressed="' + (th === t) + '">' + t + '+</button>').join('') + '</span></h4>' +
      '<div class="tscroll"><table class="data"><thead><tr><th>We said</th><th class="n">Players</th><th class="n">Average chance</th><th class="n">Really got ' + th + '+</th><th class="trend">Said vs happened</th></tr></thead><tbody>' +
      T.bins.map((b, i) => (b[0] ? '<tr><td>' + (i * 10) + '\u2013' + (i * 10 + 10) + '%</td><td class="n">' + b[0] + '</td><td class="n">' + pc(b[1] / b[0]) + '</td><td class="n"><b>' + pc(b[2] / b[0]) + '</b></td><td class="trend"><span class="cal"><i class="said" style="width:' + (100 * b[1] / b[0]).toFixed(0) + '%"></i><i class="got" style="width:' + (100 * b[2] / b[0]).toFixed(0) + '%"></i></span></td></tr>' : '')).join('') +
      '</tbody></table></div><p class="note">If our chances are honest, each row\'s "really got" lands near its average chance (the thin line is what we said, the thick bar what happened). Small rows swing a lot.</p>';
    const G = P.grp || {}, order = ['F', 'D', 'PP1', 'PP2', 'No PP'].filter((k) => G[k] && G[k].n), lab = { F: 'Forwards', D: 'Defensemen', PP1: 'Power play unit 1', PP2: 'Power play unit 2', 'No PP': 'No power play' };
    if (order.length) h += '<h4 class="sub">By position and power play</h4><div class="tscroll"><table class="data"><thead><tr><th>Players</th><th class="n">Games</th><th class="n">Projected</th><th class="n">Real</th><th class="n">Average miss</th></tr></thead><tbody>' +
      order.map((k) => { const g = G[k]; return '<tr><td>' + lab[k] + '</td><td class="n">' + g.n + '</td><td class="n">' + (g.xs / g.n).toFixed(2) + '</td><td class="n"><b>' + (g.sog / g.n).toFixed(2) + '</b></td><td class="n">' + (g.ae / g.n).toFixed(2) + '</td></tr>'; }).join('') + '</tbody></table></div>' + (G.PP1 ? '' : '<p class="note">The power-play split starts with tonight\'s games.</p>');
    const N = (P.nights || []).slice().reverse().slice(0, 14);
    if (N.length) h += '<h4 class="sub">Night by night</h4><div class="tscroll"><table class="data"><thead><tr><th>Date</th><th class="n">Players</th><th class="n">Average miss</th><th class="n">Lean</th></tr></thead><tbody>' +
      N.map((x) => '<tr><td>' + esc(fmtShort.format(new Date(x.day + 'T12:00:00Z'))) + '</td><td class="n">' + x.n + '</td><td class="n">' + x.mae.toFixed(2) + '</td><td class="n">' + (Math.abs(x.bias) < 0.05 ? 'even' : x.bias > 0 ? 'ran ' + x.bias.toFixed(2) + ' low' : 'ran ' + (-x.bias).toFixed(2) + ' high') + '</td></tr>').join('') + '</tbody></table></div>';
    return h + '<p class="note">Our back-test on 108,000 player games since Nov 2024 (each month predicted only from earlier games) landed within 1 point at every mark: 2+ said 44%, happened 43%; 3+ said 22%, happened 22%; 4+ said 10.5%, happened 10.2%. Separate forward and defenseman models were tested too and did no better, so one model with a defenseman adjustment stays.</p>';
  }
  // Dec 28: projection accuracy for football and the NBA (every player's projection, every list, and every chance we gave)
  function projAccFb(P, sp) {
    const T = (P.th || {}).all; if (!T || !T.n) return '';
    const pc = (v) => Math.round(100 * v) + '%', G = P.grp || {}, LS = sp === 'nba' ? NBA_LISTS : FB_LISTS;
    let h = '<h3>How good are the projections?</h3><p class="note">Every player we projected, every game day, against what he really did. Not just our picks: ' + T.n.toLocaleString() + ' chances over ' + (P.nights || []).length + ' day' + ((P.nights || []).length === 1 ? '' : 's') + '.</p>' +
      '<section class="tiles"><div class="card tile"><span class="k">Every chance we gave</span><b>' + pc(T.p / T.n) + ' / ' + pc(T.hit / T.n) + '</b><span>we said / it happened</span></div>' +
      LS.filter(([L]) => G[L] && G[L].n).map(([L, title, unit]) => { const g = G[L]; return '<div class="card tile"><span class="k">' + title + '</span><b>' + (g.xs / g.n).toFixed(1) + ' / ' + (g.sog / g.n).toFixed(1) + '</b><span>projected / real ' + esc(unit) + ' a player; average miss ' + (g.ae / g.n).toFixed(1) + '</span></div>'; }).join('') + '</section>';
    h += '<h4 class="sub">Did our chances come true?</h4><div class="tscroll"><table class="data"><thead><tr><th>We said</th><th class="n">Chances</th><th class="n">Average chance</th><th class="n">Really happened</th><th class="trend">Said vs happened</th></tr></thead><tbody>' +
      T.bins.map((b, i) => (b[0] ? '<tr><td>' + (i * 10) + '–' + (i * 10 + 10) + '%</td><td class="n">' + b[0] + '</td><td class="n">' + pc(b[1] / b[0]) + '</td><td class="n"><b>' + pc(b[2] / b[0]) + '</b></td><td class="trend"><span class="cal"><i class="said" style="width:' + (100 * b[1] / b[0]).toFixed(0) + '%"></i><i class="got" style="width:' + (100 * b[2] / b[0]).toFixed(0) + '%"></i></span></td></tr>' : '')).join('') +
      '</tbody></table></div><p class="note">Every mark on the lists (for example ' + (sp === 'nba' ? '20+ points or 2+ threes' : '60+ receiving yards or an anytime TD') + ') is one chance. If our chances are honest, each row\'s "really happened" lands near its average chance. Small rows swing a lot.</p>';
    const N = (P.nights || []).slice().reverse().slice(0, 14);
    if (N.length) h += '<h4 class="sub">Day by day</h4><div class="tscroll"><table class="data"><thead><tr><th>Date</th><th class="n">Chances</th><th class="n">We said</th><th class="n">Happened</th>' + LS.map(([, t]) => '<th class="n">' + esc(t.split(' ')[0]) + ' miss</th>').join('') + '</tr></thead><tbody>' +
      N.map((x) => '<tr><td>' + esc(fmtShort.format(new Date(x.day + 'T12:00:00Z'))) + '</td><td class="n">' + x.n + '</td><td class="n">' + pc(x.cal) + '</td><td class="n"><b>' + pc(x.hit) + '</b></td>' + LS.map(([L]) => '<td class="n">' + (x.grp && x.grp[L] != null ? x.grp[L].toFixed(1) : '–') + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>';
    return h;
  }
  // Dec 28 (Keith): value scanner. Pinnacle's price with its margin taken out = fair; any book paying 3%+ more on the same bet is flagged.
  function valueBoard(sp) {
    const V = S.value; if (!V) return '';
    const sc = (V.scans || {})[sp], FA = (V.flags || []).concat(V.props || []).filter((f) => f.sport === sp), F = FA.filter((f) => f.kind !== 'prop'), FP = FA.filter((f) => f.kind === 'prop'), B = V.books || {}, r = V.record || {};
    const tm = (t) => esc(t.split(' ').slice(-1)[0]), when = (iso) => esc(new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' }));
    const am = (d) => (d >= 2 ? '+' + Math.round(100 * (d - 1)) : String(Math.round(-100 / (d - 1))));
    const bet = (f) => f.market === 'h2h' ? esc(f.pick) + ' to win' : f.market === 'spreads' ? esc(f.pick) : esc(f.pick) + ' ' + f.point + ' total';
    let h = '<section class="card valb"><h3>\ud83d\udd0e Value finder <span class="vtag">beta</span></h3>';
    if (!sc || !sc.open) return h + '<p class="note">Before each game day we compare every book\'s moneyline, spread and total with Pinnacle (the sharpest book) and flag any price that beats the fair price by 3% or more. ' + (V.today ? 'Not scanned yet today for this sport (it runs a few hours before the first game).' : '') + '</p></section>';
    h += '<p class="note">Scanned ' + when(sc.open) + ' ET: moneylines, spreads and totals at 9 books against Pinnacle\'s fair price (its margin taken out). A flag means a book pays 3%+ more than fair on the same bet.' + (sc.close && String(sc.close).startsWith('skipped') ? ' Closing check skipped to save credits.' : sc.close ? ' Closing prices checked ' + when(sc.close) + '.' : '') + '</p>';
    h += F.length ? '<div class="tscroll"><table class="data"><thead><tr><th>Bet</th><th>Game</th><th>Book</th><th class="n">Price</th><th class="n">Fair</th><th class="n">Edge</th><th class="n">Close</th><th>Other books</th></tr></thead><tbody>' + F.map((f) => '<tr><td><b>' + bet(f) + '</b></td><td>' + tm(f.away) + ' @ ' + tm(f.home) + ' <span class="pk-g">' + when(f.start) + '</span></td><td>' + esc(B[f.book] || f.book) + '</td><td class="n"><b>' + esc(f.odds) + '</b></td><td class="n">' + esc(f.fair_odds) + '</td><td class="n"><b class="pos">+' + (100 * f.edge).toFixed(1) + '%</b></td><td class="n">' + (f.clv != null ? '<b class="' + (f.clv > 0 ? 'pos' : 'neg') + '">' + (f.clv > 0 ? 'beat' : 'missed') + ' (' + esc(f.close_odds) + ')</b>' : '\u2013') + '</td><td class="pk-g">' + Object.entries(f.others || {}).filter(([b]) => b !== f.book).map(([b, d]) => esc(B[b] || b) + ' ' + am(d)).join(', ') + '</td></tr>').join('') + '</tbody></table></div>'
      : '<p class="empty">No value found today: every book was within 3% of the fair price. That\'s normal; real gaps are rare and close fast.</p>';
    // Dec 28: player props (Pinnacle's over/under with its margin out; 4%+ edge; a daily credit budget decides how many games get scanned)
    const MKN = { player_points: 'Points', player_threes: 'Threes', player_rebounds: 'Rebounds', player_assists: 'Assists', player_shots_on_goal: 'Shots on goal', player_reception_yds: 'Receiving yards', player_rush_yds: 'Rushing yards', player_receptions: 'Receptions' };
    if (sp === 'ncaaf') h += '<h4 class="sub">Player props</h4><p class="note">Pinnacle doesn\'t post college player props, so there is no fair price to check them against.</p>';
    else if (sc.props && String(sc.props).startsWith('skipped')) h += '<h4 class="sub">Player props</h4><p class="note">Not scanned today: saving the month\'s free odds credits for the game lines.</p>';
    else if (sc.props) {
      h += '<h4 class="sub">Player props</h4><p class="note">Scanned ' + when(sc.props) + ' ET: ' + (sc.props_n || 0) + ' Pinnacle over/unders (' + esc((sc.props_mk || []).map((m) => MKN[m] || m).join(', ')) + ') against 9 books. A flag means a book pays 4%+ more than fair. The free odds plan covers only some games and markets a day.</p>';
      h += FP.length ? '<div class="tscroll"><table class="data"><thead><tr><th>Bet</th><th>Game</th><th>Book</th><th class="n">Price</th><th class="n">Fair</th><th class="n">Edge</th><th class="n">Close</th><th class="n">Result</th><th>Other books</th></tr></thead><tbody>' + FP.map((f) => '<tr><td><b>' + esc(f.player) + '</b> ' + esc(f.side) + ' ' + f.point + ' ' + esc((MKN[f.market] || f.market).toLowerCase()) + '</td><td>' + tm(f.away) + ' @ ' + tm(f.home) + ' <span class="pk-g">' + when(f.start) + '</span></td><td>' + esc(B[f.book] || f.book) + '</td><td class="n"><b>' + esc(f.odds) + '</b></td><td class="n">' + esc(f.fair_odds) + '</td><td class="n"><b class="pos">+' + (100 * f.edge).toFixed(1) + '%</b></td><td class="n">' + (f.clv != null ? '<b class="' + (f.clv > 0 ? 'pos' : 'neg') + '">' + (f.clv > 0 ? 'beat' : 'missed') + ' (' + esc(f.close_odds) + ')</b>' : '\u2013') + '</td><td class="n">' + (f.result === 'win' ? '<b class="pos">\u2705 ' + f.got + '</b>' : f.result === 'loss' ? '<b class="neg">\u274c ' + f.got + '</b>' : f.result === 'push' ? 'push' : f.result === 'void' ? 'no bet' : '\u2013') + '</td><td class="pk-g">' + Object.entries(f.others || {}).filter(([bk]) => bk !== f.book).map(([bk, d]) => esc(B[bk] || bk) + ' ' + am(d)).join(', ') + '</td></tr>').join('') + '</tbody></table></div>'
        : '<p class="empty">No prop value found in what we scanned.</p>';
    }
    if (r.flags) h += '<p class="note">Record so far (all sports, 1 unit a flag): ' + (r.graded ? r.wins + '-' + r.losses + ', <b class="' + (r.units >= 0 ? 'pos' : 'neg') + '">' + (r.units >= 0 ? '+' : '') + r.units + 'u</b> (we expected +' + r.exp_units + 'u)' : 'nothing graded yet') + (r.clv_n ? '; beat the closing price ' + r.clv_pos + ' of ' + r.clv_n + ' times' : '') + '. Beating the closing price again and again is the real test of an edge; we\'ll judge it after 2\u20133 weeks. Paper bets only.</p>';
    return h + '</section>';
  }
  // Jan 1 2027 (Keith): "backtest everything": every model's walk-forward test, refreshed weekly (backtest_all.py -> data/backtest.json)
  const INP = { ts: 'target share', ts_tr: 'target share trend', cs: 'carry share', cs_tr: 'carry share trend', form: 'recent form', snap: 'snap share', snap_tr: 'snap trend', dvp: 'defense vs position', marg: 'expected score gap', imp: 'team expected points', qbchg: 'QB change' };
  function backtestCard(sp) {
    const B = S.btsum; if (!B) return '';
    const pc1 = (v) => (v == null ? '\u2013' : (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(1) + '%');
    const row = (l, x) => '<tr><td>' + l + '</td><td class="n">' + x.n + '</td><td class="n">' + x.w + '-' + x.l + (x.push ? '-' + x.push : '') + '</td><td class="n"><b class="' + ((x.roi || 0) >= 0 ? 'pos' : 'neg') + '">' + pc1(x.roi) + '</b></td>' + (x.half1 !== undefined ? '<td class="n">' + pc1(x.half1) + ' / ' + pc1(x.half2) + '</td><td class="n">' + (x.range ? pc1(x.range[0]) + ' to ' + pc1(x.range[1]) : '\u2013') + '</td><td class="c">' + (x.pass ? '<span class="ourpick">PASS</span>' : '<span class="count-pill">TRIAL</span>') + '</td>' : '') + '</tr>';
    let h = '<h3 id="backtests">Backtests</h3><p class="note">Each model replayed on games already played, fit only on the games before each one (walk-forward), at closing prices. Rebuilt every Monday. Updated ' + esc(fmtShort.format(new Date(B.made))) + '.</p>';
    if (FBS(sp)) {
      const G = (B.football_games || {})[sp], P = (B.football_props || {})[sp];
      if (G) h += '<h4 class="sub">Moneyline and totals (' + G.games.toLocaleString() + ' games)</h4><div class="tscroll"><table class="data"><thead><tr><th>Bet</th><th class="n">Bets</th><th class="n">Record</th><th class="n">Profit</th><th class="n">1st / 2nd half</th><th class="n">Likely range</th><th class="c">Status</th></tr></thead><tbody>' +
        row('Moneyline', G.gate.ml) + row('Totals', G.gate.total) + '</tbody></table></div><p class="note">Rule: our own model\'s chance beats the closing price by 5%+. ' + esc(B.rules.gate) + ' Win-chance accuracy (log loss, lower is better): market ' + G.logloss_win.market + ', our model alone ' + G.logloss_win.model + ', blended ' + G.logloss_win.blend + '. The betting market is hard to beat, so game picks stay a paper trial until one passes.' + (sp === 'nfl' ? ' NFL: seasons 2021 to now.' : ' College: this season.') + '</p>';
      if (P) h += '<h4 class="sub">Player props: old chances vs the new model</h4><div class="tscroll"><table class="data"><thead><tr><th>Market</th><th class="n">Test bets</th><th class="n">Old</th><th class="n">New</th><th class="n">Better by</th><th>Inputs kept</th></tr></thead><tbody>' +
        [['pass', 'Passing yards'], ['rec', 'Receiving yards'], ['rush', 'Rushing yards'], ['rr', 'Rush + receiving yards'], ['td', 'Anytime TD']].filter(([k]) => P[k]).map(([k, l]) => { const x = P[k], d = 100 * (x.old - x.new) / x.old;
          return '<tr><td>' + l + '</td><td class="n">' + x.n.toLocaleString() + '</td><td class="n">' + x.old.toFixed(4) + '</td><td class="n"><b>' + x.new.toFixed(4) + '</b></td><td class="n"><b class="' + (d >= 0 ? 'pos' : 'neg') + '">' + d.toFixed(1) + '%</b></td><td>' + esc(x.kept.map((f) => INP[f] || f).join(', ') || 'none') + '</td></tr>'; }).join('') +
        '</tbody></table></div><p class="note">' + esc(B.rules.props) + ' Prop prices have only been saved since Dec 27, so this shows the chances got more accurate; whether they beat the books builds in the record above.</p>';
    } else if (sp === 'nhl' && B.hockey) {
      const H = B.hockey;
      h += '<div class="tscroll"><table class="data"><thead><tr><th>Bet</th><th class="n">Bets</th><th class="n">Record</th><th class="n">Profit</th></tr></thead><tbody>' + row('Moneyline (our model)', H.ml) + row('Totals (our model)', H.total) + '</tbody></table></div><p class="note">' + esc(H.note) + ' ' + H.games + ' games. Win-chance accuracy (log loss): market ' + H.logloss_win.market + ', blended ' + H.logloss_win.blend + ', our model alone ' + H.logloss_win.model + '. Shots and goal picks have their own back-tests above.</p>';
    } else return '';
    return h;
  }
  function renderNhlAcc() {
    const nfl = S.sp !== 'nhl', T0 = topOf(S.sp), R = (T0 && T0.record) || {}, o = R.tot || {}, P = R.picks || [], pc = (v) => Math.round(100 * v) + '%';
    const units = (v) => (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(2) + 'u', cls = (v) => (v >= 0 ? 'pos' : 'neg');
    const dec = (a) => { a = parseInt(a, 10); return a > 0 ? 1 + a / 100 : 1 + 100 / -a; }, rec = (L) => { const w = L.filter((k) => k.hit).length; return { n: L.length, w, pr: L.reduce((s, k) => s + (k.hit ? dec(k.odds) - 1 : -1), 0), exp: L.reduce((s, k) => s + k.p, 0) }; };
    const CARDS = CARDS_OF(S.sp).map(([t, l]) => [t, l]), afv = String(S.xgv.af || '').split('.'), af = afv[0] === S.sp && CARDS.some(([t]) => t === afv[1]) ? afv[1] : '';
    let h = '<div class="hero"><h2>How did our picks do?<span>Every pick on the cards, graded from the box scores, 1 unit a bet</span></h2></div>';
    if (!P.length) return backtestCard(S.sp) + h + '<p class="empty">Nothing graded yet. The first ' + ({ nfl: 'NFL picks card is Dec 27', nhl: 'picks card is Dec 26', nba: 'NBA picks card is Dec 28', ncaaf: 'college football picks card is Dec 28' }[S.sp]) + '; it is graded the night of the games, after midnight.</p>' + (R.proj ? projAccFb(R.proj, S.sp) : '');
    const all = rec(P);
    h += '<p class="lede">All picks: <b>' + all.w + '-' + (all.n - all.w) + '</b> (' + pc(all.w / all.n) + '), <b class="' + cls(all.pr) + '">' + units(all.pr) + '</b> over ' + (R.nights || 0) + (nfl ? ' game day' : ' night') + (R.nights === 1 ? '' : 's') + '. Tap a card to see its picks.</p>';
    h += '<div class="pcards">' + CARDS.map(([t, l]) => { const L = P.filter((k) => k.tier === t), r = L.length ? rec(L) : null;
      return '<button type="button" class="pc1 pc-' + t + ' pcbtn' + (af === t ? ' on' : '') + '" data-xg="af:' + (af === t ? '' : S.sp + '.' + t) + '" aria-pressed="' + (af === t) + '"><h4>' + l + '</h4>' + (r ? '<p class="big-rec"><b>' + r.w + '-' + (r.n - r.w) + '</b> <b class="' + cls(r.pr) + '">' + units(r.pr) + '</b></p><p class="note">Hit ' + pc(r.w / r.n) + ' of ' + r.n + ' bets; we expected ' + pc(r.exp / r.n) + '.</p><span class="pc-go">' + (af === t ? 'Showing its picks \u25be' : 'See the picks \u203a') + '</span>' : '<p class="note">No bets graded yet.</p>') + '</button>'; }).join('') + '</div>';
    // night by night, with the running total
    const days = Array.from(new Set(P.map((k) => k.day))).sort();
    let run = 0;
    const nights = days.map((d) => { const r = rec(P.filter((k) => k.day === d && (!af || k.tier === af))); run += r.pr; return { d, r, run }; }).filter((x) => x.r.n);
    const top = Math.max(1, ...nights.map((x) => Math.abs(x.run)));
    h += '<h3>' + (nfl ? 'Game day' : 'Night') + ' by ' + (nfl ? 'game day' : 'night') + (af ? ': ' + CARDS.find(([t]) => t === af)[1] : '') + '</h3><div class="tscroll"><table class="data"><thead><tr><th>Date</th><th class="n">Bets</th><th class="n">Won</th><th class="n">That ' + (nfl ? 'day' : 'night') + '</th><th class="n">Running total</th><th class="trend">Trend</th></tr></thead><tbody>' +
      nights.slice().reverse().map((x) => '<tr><td>' + esc(fmtShort.format(new Date(x.d + 'T12:00:00Z'))) + '</td><td class="n">' + x.r.n + '</td><td class="n">' + x.r.w + '-' + (x.r.n - x.r.w) + '</td><td class="n"><b class="' + cls(x.r.pr) + '">' + units(x.r.pr) + '</b></td><td class="n"><b class="' + cls(x.run) + '">' + units(x.run) + '</b></td><td class="trend"><span class="tbar ' + cls(x.run) + '" style="width:' + Math.round(100 * Math.abs(x.run) / top) + '%"></span></td></tr>').join('') + '</tbody></table></div>';
    // every pick, newest night first, split by card
    const line = (k) => pickLine(Object.assign({ r5: [0, 0], r10: [0, 0], xs: 0 }, k, { why: '' }), S.sp).replace(/<div class="pk-w">[^]*?<\/div>/g, '');
    const shown = days.slice().reverse().filter((d) => P.some((k) => k.day === d && (!af || k.tier === af)));
    h += '<h3 id="every">' + (af ? CARDS.find(([t]) => t === af)[1] + ': every pick <button type="button" class="linkbtn" data-xg="af:">Show all cards</button>' : 'Every pick') + '</h3>' + shown.map((d, i) => {
      const L = P.filter((k) => k.day === d && (!af || k.tier === af)), r = rec(L);
      const body = '<div class="pcards">' + CARDS.filter(([t]) => !af || t === af).map(([t, l]) => { const G = L.filter((k) => k.tier === t); if (!G.length) return ''; const g = rec(G); return '<div class="pc1 pc-' + t + '"><h4>' + l + ' <span class="pc-s">' + g.w + '-' + (g.n - g.w) + ' ' + units(g.pr) + '</span></h4><ul class="pks">' + G.map(line).join('') + '</ul></div>'; }).join('') + '</div>' +
        (!nfl && !af && !L.some((k) => k.tier === 'goal') ? '<p class="note">No anytime goal card this night: the goal prices didn\'t reach the page.</p>' : '');
      return '<details class="pday"' + (i < (af ? 5 : 1) ? ' open' : '') + '><summary><b>' + esc(fmtShort.format(new Date(d + 'T12:00:00Z'))) + '</b> ' + r.w + '-' + (r.n - r.w) + ' <span class="' + cls(r.pr) + '">' + units(r.pr) + '</span></summary>' + body + '</details>'; }).join('');
    // by bet size
    const by = S.sp === 'nba' ? NBA_LISTS.map(([L, title]) => [title, P.filter((k) => k.kind === L)]) : nfl ? [['Anytime TD', P.filter((k) => k.kind === 'td')], ['Receiving yards', P.filter((k) => k.kind === 'rec')], ['Rushing yards', P.filter((k) => k.kind === 'rush')], ['Rush + receiving yards', P.filter((k) => k.kind === 'rr')], ['Passing yards', P.filter((k) => k.kind === 'pass')], ['Moneyline', P.filter((k) => k.kind === 'ml')], ['Game totals', P.filter((k) => k.kind === 'total')]] : [2, 3, 4, 5].map((n) => [n + '+ shots', P.filter((k) => k.kind === 'shots' && k.need === n)]).concat([['Anytime goal', P.filter((k) => k.kind === 'goal')]]);
    // Dec 28 (Keith): tap a bet to see who hit their mark
    const bbOpen = S.xgv.bb || '', gotU = (k) => (k.kind === 'goal' ? ' G' : k.kind === 'shots' ? ' shots' : k.kind === 'td' ? ' TD' : UNIT[k.kind] && S.sp === 'nba' ? ' ' + UNIT[k.kind] : ' yds');
    h += '<h3>By bet</h3><p class="note">Tap a bet to see who hit their mark.</p><div class="tscroll"><table class="data"><thead><tr><th>Bet</th><th class="n">Bets</th><th class="n">Won</th><th class="n">Hit rate</th><th class="n">We expected</th><th class="n">Profit</th></tr></thead><tbody>' +
      by.filter(([, L]) => L.length).map(([l, L]) => { const r = rec(L), key = S.sp + '.' + l.replace(/[^a-z0-9]/gi, ''), open = bbOpen === key;
        const list = open ? '<tr class="xrow"><td colspan="6"><ul class="hitlist">' + L.slice().sort((a, b) => (a.day < b.day ? 1 : a.day > b.day ? -1 : (b.hit ? 1 : 0) - (a.hit ? 1 : 0))).map((k) => '<li class="' + (k.hit ? 'pos' : 'neg') + '">' + (k.hit ? '\u2705' : '\u274c') + ' <b>' + esc(k.name) + '</b> <small>' + esc(k.team || '') + '</small> ' + esc((BETN[k.kind] || BETN.shots)(k)) + ' ' + esc(k.odds || '') + ' <span class="hl-got">got ' + (k.got == null ? '\u2013' : k.got) + gotU(k) + '</span> <small>' + esc(fmtShort.format(new Date(k.day + 'T12:00:00Z'))) + '</small></li>').join('') + '</ul></td></tr>' : '';
        return '<tr class="bbrow' + (open ? ' xopen' : '') + '"><td><button type="button" class="xbtn" data-xg="bb:' + (open ? '' : key) + '" aria-expanded="' + open + '">' + l + ' <span aria-hidden="true">' + (open ? '\u25b4' : '\u25be') + '</span></button></td><td class="n">' + r.n + '</td><td class="n">' + r.w + '-' + (r.n - r.w) + '</td><td class="n"><b>' + pc(r.w / r.n) + '</b></td><td class="n">' + pc(r.exp / r.n) + '</td><td class="n"><b class="' + cls(r.pr) + '">' + units(r.pr) + '</b></td></tr>' + list; }).join('') + '</tbody></table></div>';
    if ((S.sp === 'nhl' || FBS(S.sp)) && (R.game_picks || []).length) {   // Dec 31 (Keith): the game picks trial, its own record (Jan 1: football too)
      h += '<h3>Game picks (trial)</h3><p class="note">Moneylines and totals, not part of the cards above or the email. 1 unit a bet at the price shown.</p><div class="pcards">' + GPC(S.sp).map(([t, l]) => {
        const L = R.game_picks.filter((k) => k.tier === t), r = gpRec(L);
        return '<div class="pc1 pc-' + t + '"><h4>' + l + (r.n ? ' <span class="pc-s">' + r.w + '-' + (r.n - r.w) + ' ' + gpUnits(r.u) + '</span>' : '') + '</h4>' + (L.length ? '<ul class="pks">' + L.slice(0, 15).map((k) => gameLine(k, GPU(S.sp))).join('') + '</ul>' : '<p class="note">None graded yet.</p>') + '</div>';
      }).join('') + '</div>';
    }
    if (!nfl && R.proj) h += projAcc(R.proj);
    if (nfl && R.proj) h += projAccFb(R.proj, S.sp);
    if (R.nights && FBS(S.sp)) h += '<h3>Top 10 lists</h3><ul class="plain"><li>TD list: ' + (o.td_hits || 0) + ' scored of ' + (o.td_n || 0) + ' (we expected ' + (o.td_expected || 0).toFixed(1) + ')</li><li>Receiving: ' + (o.rec_n ? (o.rec_yds / o.rec_n).toFixed(1) : '0') + ' yards a player (we projected ' + (o.rec_n ? (o.rec_expected / o.rec_n).toFixed(1) : '0') + '); rushing: ' + (o.rush_n ? (o.rush_yds / o.rush_n).toFixed(1) : '0') + ' (we projected ' + (o.rush_n ? (o.rush_expected / o.rush_n).toFixed(1) : '0') + ')</li></ul>';
    else if (R.nights && !nfl) h += '<h3>Top 10 lists</h3><ul class="plain"><li>Top 10 shooters: <b>' + (o.top_n ? (o.top_shots / o.top_n).toFixed(2) : '0') + '</b> shots each (we expected ' + (o.top_n ? (o.top_expected / o.top_n).toFixed(2) : '0') + '), ' + (o.top_n ? pc(o.top_3plus / o.top_n) : '0%') + ' got 3+</li>' +
      '<li>Goal list: ' + (o.goal_hits || 0) + ' scored of ' + (o.goal_n || 0) + ' (we expected ' + (o.goal_expected || 0).toFixed(1) + ')</li></ul>';
    return h + backtestCard(S.sp) + '<p class="note">Bets are 1 unit at the price on the card (the best price we had). A player who didn\'t play is no bet. "We expected" is the average of our chances: if the hit rate keeps landing near it, our chances are honest.</p>';
  }

  /* ---------- Games ---------- */
  function renderGames() {
    const M = S.M[S.sp]; const t = S.games.team; const nfl = FB(S.sp);
    let gs = M.games.slice().reverse(); if (t) gs = gs.filter((g) => g.home === t || g.away === t);
    let h = '<div class="toolbar"><label class="f grow">Team<select id="g-team">' + opt('', 'All teams', !t) + M.teams.map((x) => x.name).sort().map((n) => opt(n, n, n === t)).join('') + '</select></label><span class="count">' + gs.length + ' games</span></div><div class="glist">';
    for (const g of gs.slice(0, 150)) {
      h += '<details class="gitem" data-gid="' + esc(g.id) + '"><summary><span class="gd">' + esc(fmtShort.format(new Date(g.date))) + '</span><span class="gt ' + (g.as > g.hs ? 'w' : '') + '"><span>' + esc(g.away) + '</span><b>' + g.as + '</b></span><span class="gt ' + (g.hs > g.as ? 'w' : '') + '"><span>' + esc(g.home) + '</span><b>' + g.hs + '</b></span><span class="gx">' + esc(g.extra) + '</span></summary><div class="gbody"></div></details>';
    }
    return h + '</div>';
  }
  function gameDetail(M, gid) {
    const g = M.games.find((x) => x.id === gid); const tr = M.teamRows.filter((r) => r.game_id === gid); if (!g || tr.length < 2) return '<p class="empty">No details.</p>';
    const a = tr.find((r) => r.team === g.away), b = tr.find((r) => r.team === g.home);
    const nfl = FB(M.sp), nba = M.sp === 'nba';
    if (nba) [a, b].forEach((t) => { const pct = (m, n) => (n ? (100 * m / n).toFixed(1) + '%' : '-'); t.fg = t.fgm + '-' + t.fga + ' (' + pct(t.fgm, t.fga) + ')'; t.tp = t.tpm + '-' + t.tpa + ' (' + pct(t.tpm, t.tpa) + ')'; t.ft = t.ftm + '-' + t.fta + ' (' + pct(t.ftm, t.fta) + ')'; });
    const stats = nba ? [['Field goals', 'fg'], ['Threes', 'tp'], ['Free throws', 'ft'], ['Rebounds', 'reb'], ['Offensive rebounds', 'oreb'], ['Assists', 'ast'], ['Steals', 'stl'], ['Blocks', 'blk'], ['Turnovers', 'tov']] : nfl ? [['Total yards', 'total_yards'], ['Pass yards', 'pass_yds'], ['Rush yards', 'rush_yds'], ['First downs', 'first_downs'], ['Turnovers', 'turnovers'], ['Sacks taken', 'sacks_taken'], ['Penalties', 'penalties'], ['Time of possession', 'poss_min']] : [['Shots', 'shots'], ['Hits', 'hits'], ['Blocked shots', 'blocks'], ['Takeaways', 'takeaways'], ['Giveaways', 'giveaways'], ['Power-play goals', 'pp_goals'], ['Power-play chances', 'pp_opps'], ['Faceoff %', 'faceoff_pct'], ['Penalty minutes', 'pim']];
    let h = '<div class="tscroll"><table class="data cmp"><thead><tr><th>' + esc(g.away) + '</th><th></th><th>' + esc(g.home) + '</th></tr></thead><tbody>' + stats.map(([l, k]) => '<tr><td class="n">' + esc(a[k]) + '</td><td class="mid">' + l + '</td><td class="n">' + esc(b[k]) + '</td></tr>').join('') + '</tbody></table></div>';
    const pr = M.playerRows.filter((r) => r.game_id === gid);
    const top = (team) => {
      const rows = pr.filter((r) => r.team === team);
      const score = (r) => nba ? (r.pts || 0) + (r.reb || 0) + 1.5 * (r.ast || 0) : nfl ? (r.pass_yds || 0) * 0.5 + (r.rush_yds || 0) + (r.rec_yds || 0) + 25 * (r.tot_td || 0) : (r.goals || 0) * 4 + (r.assists || 0) * 2 + (r.shots || 0) * 0.3 + (r.saves || 0) * 0.15;
      return rows.sort((x, y) => score(y) - score(x)).slice(0, 4).map((r) => {
        const parts = nba ? [r.pts + ' pts, ' + r.reb + ' reb, ' + r.ast + ' ast', r.threes ? r.threes + (r.threes === 1 ? ' three' : ' threes') : ''] : nfl ? [r.pass_yds ? r.pass_cmp + '/' + r.pass_att + ', ' + r.pass_yds + ' pass yds' + (r.pass_td ? ', ' + r.pass_td + ' TD' : '') : '', r.rush_att ? r.rush_att + ' car, ' + r.rush_yds + ' yds' : '', r.rec ? r.rec + ' rec, ' + r.rec_yds + ' yds' : '', r.tot_td ? r.tot_td + ' TD' : ''] : [r.pos === 'G' ? r.saves + ' saves on ' + r.shots_against : r.goals + ' G, ' + r.assists + ' A, ' + r.shots + ' shots'];
        return '<li><b>' + esc(r.name) + '</b> ' + esc(parts.filter(Boolean).join(' | ')) + '</li>';
      }).join('');
    };
    h += '<div class="perf"><div><h3>' + esc(g.away) + '</h3><ul>' + top(g.away) + '</ul></div><div><h3>' + esc(g.home) + '</h3><ul>' + top(g.home) + '</ul></div></div>';
    if (g.spread || g.ou !== '') h += '<p class="note">Closing market: ' + esc(g.spread || '') + (g.ou !== '' ? ' &middot; total ' + esc(g.ou) : '') + '. ' + (nfl || nba ? 'Result vs total: ' + (g.hs + g.as) : '') + '</p>';
    return h;
  }

  /* ---------- shell ---------- */
  function render() {
    const view = $('#view'); const sp = S.sp;
    document.documentElement.setAttribute('data-sport', sp);
    document.querySelectorAll('.sp [data-sp]').forEach((b) => { b.classList.toggle('on', b.dataset.sp === sp); b.setAttribute('aria-pressed', b.dataset.sp === sp); });
    fixTab(); renderTabs();
    const nhl = TONIGHT(sp), fn = { slate: renderSlate, props: renderProps, lab: renderLab, parlay: renderParlay, teams: nhl ? renderNhlTeams : renderTeams, players: renderPlayers, xg: () => (sp !== 'nhl' ? renderTopFb(sp) : renderXg()), games: renderGames, track: renderTrack, acc: nhl ? renderNhlAcc : renderAcc }[S.tab];
    try { view.innerHTML = fn(); } catch (err) { view.innerHTML = '<p class="empty err">Something went wrong drawing this section (' + esc(err.message) + '). Try another tab or reload.</p>'; if (window.console) console.error(err); }
    if (S.tab === 'lab') updateLabResults();
    if (S.tab === 'parlay') updateParlaySummary();
    renderSlip();
    const m = S.meta[sp];
    $('#fresh').textContent = m ? m.games + ' games through ' + fmtShort.format(new Date(m.last + 'T12:00:00Z')) + ' (' + sp.toUpperCase() + ')' : '';
  }
  // Dec 28 (Keith): try colour schemes so the new boards don't look like the site he showed us; gold = Rox Locks default
  // Dec 28 (Keith): Arctic is the default; one Colors button opens the other glow schemes or the original Rox Locks look
  const PALETTES = { arctic: 'Arctic', live: 'Live', ember: 'Ember', aurora: 'Aurora', goldrush: 'Gold Rush', gold: 'Original' };
  const GLOW = { live: 1, arctic: 1, ember: 1, aurora: 1, goldrush: 1 };
  const PAL_SW = { gold: ['#FFC21A', '#172127'], live: ['#FF4F64', '#2A1F55'], arctic: ['#7FD3FF', '#1C4C7A'], ember: ['#FFB15C', '#7A2E12'], aurora: ['#6EF2C2', '#3B2A7A'], goldrush: ['#FFC93C', '#6B4E0E'] };
  const DEF_PAL = 'arctic';
  function palPicker() {
    const box = document.querySelector('header.bar'); if (!box || document.querySelector('.pal')) return;   // top right of the page
    const d = document.createElement('div'); d.className = 'pal';
    d.innerHTML = '<button type="button" class="paltog" aria-expanded="false" aria-haspopup="true"><i class="sw"></i><span>Colors</span><b></b></button><div class="palmenu" role="menu" hidden>' +
      Object.keys(PALETTES).map((k) => '<button type="button" role="menuitemradio" data-pal="' + k + '"><i class="sw" style="--sw:' + PAL_SW[k][0] + ';--sw2:' + PAL_SW[k][1] + '"></i>' + PALETTES[k] + (k === DEF_PAL ? ' <small>default</small>' : k === 'gold' ? ' <small>no glow</small>' : '') + '</button>').join('') + '</div>';
    box.appendChild(d);
    const tog = d.querySelector('.paltog'), menu = d.querySelector('.palmenu');
    const shut = () => { menu.hidden = true; tog.setAttribute('aria-expanded', 'false'); };
    tog.addEventListener('click', (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; tog.setAttribute('aria-expanded', String(!menu.hidden)); });
    menu.addEventListener('click', shut);
    document.addEventListener('click', (e) => { if (!d.contains(e.target)) shut(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') shut(); });
  }
  function setPalette(name, announce) {
    if (!PALETTES[name]) name = DEF_PAL;
    if (name === 'gold') document.documentElement.removeAttribute('data-palette'); else document.documentElement.setAttribute('data-palette', name);
    if (GLOW[name]) document.documentElement.setAttribute('data-glow', ''); else document.documentElement.removeAttribute('data-glow');
    document.querySelectorAll('[data-pal]').forEach((b) => { const on = b.dataset.pal === name; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
    try { localStorage.setItem('rl-pal', name === 'gold' ? 'original' : name); } catch (e) {}   // shared with the Rox Locks page
    const tg = document.querySelector('.paltog'); if (tg) { tg.querySelector('b').textContent = PALETTES[name]; tg.querySelector('.sw').style.cssText = '--sw:' + PAL_SW[name][0] + ';--sw2:' + PAL_SW[name][1]; }
    if (announce) flash(PALETTES[name] + ' color scheme');
  }
  // Dec 26 (Keith): hockey is cleaned up to four tabs; the other sports keep theirs until they get the same treatment
  // Dec 27: NFL too (Keith: "the same format for the nfl")
  // Dec 29 (Keith): every sport shows 3 day buttons: the last game day before today (how the picks did), then today / the next 2 game days
  function three(all, tdy) { const past = all.filter((n) => n.day < tdy), up = all.filter((n) => n.day >= tdy), L = past.slice(-1).concat(up.slice(0, 2)); return L.length >= 3 || !past.length ? L : past.slice(-(3 - up.slice(0, 2).length)).concat(up.slice(0, 2)); }
  const NHL_TABS = [['xg', 'Tonight'], ['players', 'Players'], ['teams', 'Teams'], ['acc', 'Accuracy']], TONIGHT = (sp) => sp === 'nhl' || sp === 'nfl' || sp === 'nba' || sp === 'ncaaf';   // Dec 28: every sport
  function fixTab() { if (TONIGHT(S.sp)) { if (!NHL_TABS.some(([k]) => k === S.tab)) S.tab = 'xg'; } else if (S.tab === 'xg') S.tab = 'slate'; }
  function renderTabs() {
    $('#tabs').innerHTML = (TONIGHT(S.sp) ? NHL_TABS : TABS.filter(([k]) => k !== 'xg')).map(([k, l]) => '<button type="button" data-tab="' + k + '" class="' + (S.tab === k ? 'on' : '') + '" role="tab" aria-selected="' + (S.tab === k) + '">' + l + (k === 'parlay' && S.parlay.length ? ' <span class="count-pill">' + S.parlay.length + '</span>' : '') + '</button>').join('');
  }
  function handleAdd(ad) {
    const d = ad.dataset; const kind = d.add; let ok = false;
    if (kind === 'win') ok = addLeg({ kind, sp: d.sp, gameId: d.game, team: d.team });
    else if (kind === 'spread') ok = addLeg({ kind, sp: d.sp, gameId: d.game, team: d.team, line: parseFloat(d.line) });
    else if (kind === 'total') ok = addLeg({ kind, sp: d.sp, gameId: d.game, side: d.side, line: parseFloat(d.line) });
    else if (kind === 'prop') ok = addLeg({ kind, sp: d.sp, gameId: d.game, pid: d.pid, key: d.key, side: 'over', line: d.line != null ? parseFloat(d.line) : undefined, ms: d.ms != null ? +d.ms : null });
    else if (kind === 'lab' || kind === 'labprop') {
      const L = S.lab[S.sp]; if (!L) return; const g = labGame(); const gameId = g.game_id || ('custom:' + g.away + '@' + g.home);
      if (kind === 'lab') {
        const line = parseFloat(L.line); if (L.btype !== 'win' && isNaN(line)) { flash('Enter a line first.'); return; }
        ok = addLeg({ kind: L.btype, sp: S.sp, gameId, home: g.home, away: g.away, team: L.team, side: L.side, line, odds: L.odds });
      } else {
        const def = K.PROPS[S.sp][L.ptype]; const line = def.anytime ? 0.5 : parseFloat(L.pline); if (isNaN(line)) { flash('Enter a line first.'); return; }
        ok = addLeg({ kind: 'prop', sp: S.sp, gameId, home: g.home, away: g.away, pid: L.pid, key: L.ptype, side: L.pside, line, odds: L.podds });
      }
    }
    if (ok) { renderTabs(); renderSlip(); if (S.tab === 'parlay') render(); }
  }
  function setHash() { try { history.replaceState(null, '', '#' + S.sp + '-' + S.tab); } catch (e) { /* ignore */ } }
  function readHash() { const m = (location.hash || '').replace('#', '').match(/^(nfl|ncaaf|nhl|nba)-(slate|props|lab|parlay|teams|players|xg|games|track|acc)$/); if (m) { S.sp = m[1]; S.tab = m[2] === 'xg' && !TONIGHT(m[1]) ? 'slate' : m[2]; return true; } return false; }
  function go(sp, tab) { S.sp = sp || S.sp; S.tab = tab || S.tab; fixTab(); store.set('kc-sp', S.sp); setHash(); render(); window.scrollTo(0, 0); }

  // Rox Locks (the page around this one) opens a sport on its board, with the Bets filters back to everything
  window.ssOpen = (sp) => { if (S.M && S.M[sp]) { S.props = {}; S.xgv.fv = 'top'; S.xgv.v = 'top'; go(sp, TONIGHT(sp) ? 'xg' : 'slate'); } };

  function bind() {
    document.addEventListener('click', (e) => {
      const t = e.target;
      const b1 = t.closest('.sp [data-sp]'); if (b1) return go(b1.dataset.sp, null);
      const pb = t.closest('[data-pal]'); if (pb) return setPalette(pb.dataset.pal, true);
      const b2 = t.closest('[data-tab]'); if (b2) return go(null, b2.dataset.tab);
      const ad = t.closest('[data-add]'); if (ad) { e.preventDefault(); return handleAdd(ad); }
      const rm = t.closest('[data-rm]'); if (rm) { S.parlay.splice(+rm.dataset.rm, 1); saveParlay(); return render(); }
      if (t.closest('#pl-clear')) { S.parlay = []; saveParlay(); return render(); }
      const card = t.closest('[data-game]'); if (card) { const L = S.lab[S.sp] || (S.lab[S.sp] = labDefaults()); L.gameId = card.dataset.game; L.btype = 'win'; L.line = ''; L.team = ''; L.pteam = ''; return go(null, 'lab'); }
      const th = t.closest('th[data-k]'); if (th) { const id = th.closest('table').dataset.tid; const cur = S.players.sort[id] || {}; const numeric = th.classList.contains('n'); S.players.sort[id] = { key: th.dataset.k, dir: cur.key === th.dataset.k ? (cur.dir === 'desc' ? 'asc' : 'desc') : (numeric ? 'desc' : 'asc') }; return render(); }
      const xb = t.closest('[data-xg]'); if (xb) { const [k, v] = xb.dataset.xg.split(':'); S.xgv[k] = v; render(); if (k === 'af' && v) { const e = document.getElementById('every'); if (e) e.scrollIntoView({ behavior: 'smooth', block: 'start' }); } return; }
      const cb = t.closest('[data-cat]'); if (cb) { S.players.cat[S.sp] = cb.dataset.cat; S.players.sel = null; return render(); }
      const pr = t.closest('tr[data-pid]'); if (pr) { S.players.sel = pr.dataset.pid; render(); window.scrollTo(0, 0); return; }
      if (t.closest('#p-close')) { S.players.sel = null; return render(); }
    });
    document.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.dataset && e.target.dataset.game) { e.preventDefault(); e.target.click(); } });
    document.addEventListener('toggle', (e) => { const d = e.target; if (d.classList && d.classList.contains('gitem') && d.open) { const body = d.querySelector('.gbody'); if (!body.dataset.done) { body.innerHTML = gameDetail(S.M[S.sp], d.dataset.gid); body.dataset.done = '1'; } } }, true);
    document.addEventListener('input', (e) => {
      const id = e.target.id; const L = S.lab[S.sp];
      if (id === 'pr-q') { const F = S.props && S.props[S.sp]; if (F) F.q = e.target.value; const pos = e.target.selectionStart; render(); const el = $('#pr-q'); if (el) { el.focus(); el.setSelectionRange(pos, pos); } return; }
      if (id === 'p-q') { S.players.q = e.target.value; const pos = e.target.selectionStart; render(); const el = $('#p-q'); if (el) { el.focus(); el.setSelectionRange(pos, pos); } return; }
      if (e.target.dataset && e.target.dataset.legOdds != null) { const i = +e.target.dataset.legOdds; if (S.parlay[i]) { S.parlay[i].odds = e.target.value; saveParlay(); updateParlaySummary(); } return; }
      if (!L) return;
      const num = { 'lab-line': 'line', 'lab-odds': 'odds', 'lab-pline': 'pline', 'lab-podds': 'podds' }[id];
      if (num) { L[num] = e.target.value; updateLabResults(); }
    });
    document.addEventListener('change', (e) => {
      const id = e.target.id; const v = e.target.value; const sp = S.sp; const L = S.lab[sp];
      if (id === 'g-team') { S.games.team = v; return render(); }
      if (id === 'pr-key' || id === 'pr-game' || id === 'pr-min' || id === 'pr-team') { const F = S.props[sp]; if (F) { if (id === 'pr-key') F.key = v; else if (id === 'pr-game') { F.game = v; F.team = ''; } else if (id === 'pr-team') F.team = v; else F.min = +v; } return render(); }
      if (!L) return;
      const map = { 'lab-game': 'gameId', 'lab-away': 'away', 'lab-home': 'home', 'lab-btype': 'btype', 'lab-team': 'team', 'lab-side': 'side', 'lab-pteam': 'pteam', 'lab-ptype': 'ptype', 'lab-pid': 'pid', 'lab-pside': 'pside' };
      if (!map[id]) return; L[map[id]] = v;
      if (id === 'lab-game') { L.team = ''; L.pteam = ''; L.line = ''; L.pid = ''; }
      if (id === 'lab-btype' && v !== 'win') { const gm = K.gameModel(S.M[sp], labGame()); L.line = ''; const mk = gm.mktMargin; if (v === 'spread' && PT(sp) && mk != null) L.line = String(L.team === gm.home ? -mk : mk); if (v === 'total' && gm.mktTotal != null) L.line = String(gm.mktTotal); if (v === 'spread' && sp === 'nhl') L.line = L.team === gm.home ? '-1.5' : '1.5'; }
      if (id === 'lab-team' && L.btype === 'spread') { const gm = K.gameModel(S.M[sp], labGame()); if (PT(sp) && gm.mktMargin != null) L.line = String(L.team === gm.home ? -gm.mktMargin : gm.mktMargin); if (sp === 'nhl') L.line = L.team === gm.home ? '-1.5' : '1.5'; }
      if (id === 'lab-ptype') { L.pid = ''; L.pline = ({ rec_yds: 55.5, rec: 4.5, rush_yds: 49.5, pass_yds: 249.5, pass_td: 1.5, rushrec_yds: 65.5, shots: 2.5, points: 0.5, saves: 25.5, pts: 19.5, reb: 6.5, ast: 4.5, threes: 1.5, pra: 29.5 })[v] || 0.5; }
      if (id === 'lab-pteam') L.pid = '';
      render();
    });
    window.addEventListener('hashchange', () => { if (readHash()) render(); });
  }

  async function start() {
    // Dec 28 (Keith): inside the Rox Locks Stats & Matchups tab: no Sharp Sheet title or colour button (the page has its own), just the sport picker
    try { if (/[?&]embed=1/.test(location.search) || window.self !== window.top) document.documentElement.classList.add('embed'); } catch (e) { document.documentElement.classList.add('embed'); }
    window.addEventListener('storage', (e) => { if (e.key === 'rl-pal') setPalette(e.newValue === 'original' ? 'gold' : e.newValue || DEF_PAL); });
    palPicker(); setPalette(new URLSearchParams(location.search).get('colors') || (() => { try { const v = localStorage.getItem('rl-pal'); return v === 'original' ? 'gold' : v; } catch (e) { return null; } })() || DEF_PAL);
    try { await loadAll(); } catch (err) { $('#view').innerHTML = '<p class="empty err">The data files did not load (' + esc(err.message) + '). Reload the page to try again.</p>'; return; }
    loadParlay();
    if (!readHash()) { const sv = store.get('kc-sp'); if (SPS.includes(sv)) S.sp = sv; }
    bind(); setHash(); render();
  }
  start();
})();
