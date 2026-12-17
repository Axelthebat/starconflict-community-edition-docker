// Account rules, applied by the "rules" service every RULES_INTERVAL seconds.
// The starter pack (cloud/data/starter_pack.xml) cannot set the account rank,
// so new accounts get it here shortly after their first login (players see it
// after logging in again). Values come from .env through --eval.
//   minRank: MIN_ACCOUNT_RANK (0 = disabled)
if (typeof minRank !== "undefined" && minRank > 0) {
  // accountRank is int32 in the database: keep that type.
  var r = db.accounts.update(
    { accountRank: { $lt: minRank } },
    // bump "ver" so a Shard holding the account reloads it (see below)
    { $set: { accountRank: NumberInt(minRank) }, $inc: { ver: NumberLong(1) } },
    { multi: true });
  if (r.nModified > 0) {
    print(new Date().toISOString() + " accountRank -> " + minRank + " for " + r.nModified + " account(s)");
  }
}

// "Everything unlocked" for every account, new ones included. Files in
// rules.d/ (written by ./sc.sh maxout / ./sc.sh unlock) define:
//   autoRes   {material: limit}          materials kept full
//   autoResEvery seconds                 ... refilled at most this often per
//                                        account (default: every pass)
//   autoResDaily true                    same as autoResEvery = 86400
//   autoBlueprints [BP_..., ...]         recipes owned (blueprint items), so
//                                        the client knows them without patches
//   autoShips [ship, ...]                ships given (best first, max 250)
//   autoSyn   {ship: [level, exp]}       synergy kept at max
//   autoPool  number                     free synergy / free XP pools
//   autoCredits, autoGold  numbers       credits / GS kept above half of these
// Only accounts missing something are written. The update is guarded by
// the account's "ver" field and bumps it, so a Shard holding the account
// in memory sees the change instead of overwriting it.
var autoFiles = (typeof listFiles === "function") ? listFiles("/rules.d") : [];
autoFiles.forEach(function (f) { if (/\.js$/.test(f.name)) load(f.name); });
var AUTO_MAX_SHIPS = 250; // the Shard crashes on login above ~320 ships

var today = new Date().toISOString().substr(0, 10);
function autoItems(a) {
  if (typeof autoRes === "undefined") return false;
  var every = (typeof autoResEvery !== "undefined") ? autoResEvery :
              (typeof autoResDaily !== "undefined" && autoResDaily) ? 86400 : 0;
  if (every > 0) {
    // state lives in its own collection: the Shard never sees or drops it
    var st = db.sc_rules_state.findOne({_id: "res:" + a._id.str});
    if (st && st.t && (Date.now() - st.t) < every * 1000) return false;
  }
  var items = a.items || [], maxIid = 0, byName = {}, changed = false;
  items.forEach(function (i) { byName[i.defName] = i; if (Number(i.iid) > maxIid) maxIid = Number(i.iid); });
  for (var name in autoRes) {
    var i = byName[name];
    if (!i) {
      items.push({iid: NumberLong(++maxIid), defName: name, amount: NumberInt(autoRes[name]), ench: 0, timeEnd: NumberLong(0)});
      changed = true;
    } else if (Number(i.amount) < autoRes[name]) {
      i.amount = NumberInt(autoRes[name]);
      changed = true;
    }
  }
  a.items = items;
  return changed;
}

function autoBp(a) {
  if (typeof autoBlueprints === "undefined") return false;
  var items = a.items || [], maxIid = 0, have = {}, changed = false;
  items.forEach(function (i) { have[i.defName] = 1; if (Number(i.iid) > maxIid) maxIid = Number(i.iid); });
  autoBlueprints.forEach(function (name) {
    if (have[name]) return;
    items.push({iid: NumberLong(++maxIid), defName: name, amount: NumberInt(1), ench: 0, timeEnd: NumberLong(0)});
    changed = true;
  });
  a.items = items;
  return changed;
}

function autoVessels(a) {
  var vs = a.vessels || [], changed = false;
  if (typeof autoShips !== "undefined") {
    var have = {}, maxVid = 0;
    vs.forEach(function (v) { have[v.defName] = 1; if (Number(v.vid) > maxVid) maxVid = Number(v.vid); });
    var ceLen = vs.length && vs[0].customElements ? vs[0].customElements.length : 14;
    var eqLen = vs.length && vs[0].equipped ? vs[0].equipped.length : 35;
    autoShips.forEach(function (name) {
      if (have[name] || vs.length >= AUTO_MAX_SHIPS) return;
      var eq = [], ce = [];
      for (var i = 0; i < eqLen; i++) eq.push(NumberLong(0));
      for (var j = 0; j < ceLen; j++) ce.push({defName: "", till: NumberLong(0)});
      vs.push({vid: NumberLong(++maxVid), defName: name, equipped: eq, munition: [],
               skillRating: 0, exp: 0, level: 1, hullCondition: 1, conserved: 0, customElements: ce});
      changed = true;
    });
  }
  if (typeof autoSyn !== "undefined") {
    vs.forEach(function (v) {
      var s = autoSyn[v.defName];
      if (!s) return;
      if (Number(v.level) < s[0]) { v.level = NumberInt(s[0]); changed = true; }
      if (Number(v.exp) < s[1]) { v.exp = NumberInt(s[1]); changed = true; }
    });
  }
  a.vessels = vs;
  return changed;
}

if (typeof autoRes !== "undefined" || typeof autoShips !== "undefined" ||
    typeof autoSyn !== "undefined" || typeof autoPool !== "undefined" ||
    typeof autoCredits !== "undefined" || typeof autoGold !== "undefined" ||
    typeof autoBlueprints !== "undefined") {
  var touched = 0;
  db.accounts.find({}, {items: 1, vessels: 1, ver: 1, vesselExpPool: 1, accountExpPool: 1, credits: 1, goldCredits: 1}).forEach(function (a) {
    var set = {};
    var resDone = autoItems(a);
    if (resDone | autoBp(a)) set.items = a.items;
    if (autoVessels(a)) set.vessels = a.vessels;
    if (typeof autoPool !== "undefined") {
      // Refill below half only: the Shard spends accountExpPool on rank-ups.
      if (Number(a.vesselExpPool || 0) < autoPool / 2) set.vesselExpPool = NumberInt(autoPool);
      if (Number(a.accountExpPool || 0) < autoPool / 2) set.accountExpPool = NumberInt(autoPool);
    }
    if (typeof autoCredits !== "undefined" && Number(a.credits || 0) < autoCredits / 2) set.credits = NumberLong(autoCredits);
    if (typeof autoGold !== "undefined" && Number(a.goldCredits || 0) < autoGold / 2) set.goldCredits = NumberLong(autoGold);
    if (!Object.keys(set).length) return;
    var q = {_id: a._id};
    if (a.ver !== undefined) q.ver = a.ver;
    var r = db.accounts.update(q, {$set: set, $inc: {ver: NumberLong(1)}});
    if (r.nModified !== 1) return;  // the Shard changed it meanwhile: next pass
    if (resDone)
      db.sc_rules_state.update({_id: "res:" + a._id.str}, {$set: {t: Date.now(), day: today}}, {upsert: true});
    touched++;
  });
  if (touched > 0) print(new Date().toISOString() + " unlocks applied to " + touched + " account(s)");
}
