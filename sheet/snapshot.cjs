#!/usr/bin/env node
/* Sharp Sheet daily suggestions log (Dec 19 2026, Keith).
   Saves the exact "Suggested legs" the Parlay tab shows this morning (6 likely winners and 6 likely TD / goal / 20-point scorers per
   sport) to data/suggest_log.json, so the page can grade the real list later. Same code as the page: model.js K.suggest.
   Usage: node snapshot.cjs <data folder>. Run by publish.py right after it copies the fresh data into sheet/data; a day and sport already saved is never rewritten. */
'use strict';
const fs = require('fs'), path = require('path');
const K = require('./model.js');
const OUT = process.argv[2] || path.join(__dirname, 'data');
const SPS = ['nfl', 'ncaaf', 'nhl', 'nba'];
const dayKey = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date(iso));
const csv = (name) => { const f = path.join(OUT, name); return fs.existsSync(f) ? K.parseCSV(fs.readFileSync(f, 'utf8')) : []; };

const today = dayKey(new Date().toISOString());
const logFile = path.join(OUT, 'suggest_log.json');
const log = fs.existsSync(logFile) ? JSON.parse(fs.readFileSync(logFile, 'utf8')) : [];
const inj = {}; csv('injuries.csv').forEach((r) => { (inj[r.sport] = inj[r.sport] || {})[K.normName(r.name) + '|' + r.team] = r; });
const isOut = (sp, p) => { const r = inj[sp] && inj[sp][K.normName(p.name) + '|' + p.team]; return !!r && !/^active$/i.test(r.status) && /^(out|injured reserve|suspension|physically unable|non-football)/i.test(r.status); };
const gk = csv('goalies.csv');
let added = 0;
for (const sp of SPS) {
  if (log.some((e) => e.day === today && e.sp === sp)) continue;
  const games = csv(sp + '_games.csv'); if (!games.length) continue;
  const M = K.buildSport(sp, games, csv(sp + '_team_games.csv'), csv(sp + '_player_games.csv'));
  const done = new Set(games.map((g) => String(g.game_id)));
  // the page's slate: today and later (Eastern), no game that already has a final score; only games starting today are saved for daily sports
  let up = csv(sp + '_upcoming.csv').filter((g) => dayKey(g.date) >= today && !done.has(String(g.game_id)));
  if (sp === 'nhl') up.forEach((g) => { const m = gk.find((r) => r.home === g.home && r.away === g.away && r.date === dayKey(g.date)); if (m) { g.home_goalie = m.home_goalie; g.home_goalie_status = m.home_status; g.away_goalie = m.away_goalie; g.away_goalie_status = m.away_status; } });
  if (!up.length) continue;
  const sg = K.suggest(M, up, { isOut });
  const ab = (t) => M.abbr[t] || t;
  log.push({ day: today, sp, at: new Date().toISOString(),
    wins: sg.wins.map((w) => ({ team: w.team, ab: ab(w.team), gid: String(w.g.game_id), date: w.g.date, game: ab(w.g.away) + ' @ ' + ab(w.g.home), p: +w.p.toFixed(4) })),
    scorers: sg.scorers.map((s) => ({ id: String(s.p.id), name: s.p.name, team: ab(s.p.team), gid: String(s.g.game_id), date: s.g.date, game: ab(s.g.away) + ' @ ' + ab(s.g.home), p: +s.pr.toFixed(4) })),
    yards: (sg.yards || []).map((Y) => ({ key: Y.key, ms: Y.ms, list: Y.list.map((s) => ({ id: String(s.p.id), name: s.p.name, team: ab(s.p.team), gid: String(s.g.game_id), date: s.g.date, game: ab(s.g.away) + ' @ ' + ab(s.g.home), p: +s.pr.toFixed(4) })) })) });
  added++;
}
fs.writeFileSync(logFile, JSON.stringify(log));
console.log('suggestions log: ' + added + ' sport(s) saved for ' + today + ', ' + log.length + ' entries in all');
