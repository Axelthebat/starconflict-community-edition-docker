// Account rules, applied by the "rules" service every RULES_INTERVAL seconds.
// The starter pack (cloud/data/starter_pack.xml) cannot set the account rank,
// so new accounts get it here shortly after their first login (players see it
// after logging in again). Values come from .env through --eval.
//   minRank: MIN_ACCOUNT_RANK (0 = disabled)
if (typeof minRank !== "undefined" && minRank > 0) {
  // accountRank is int32 in the database: keep that type.
  var r = db.accounts.update(
    { accountRank: { $lt: minRank } },
    { $set: { accountRank: NumberInt(minRank) } },
    { multi: true });
  if (r.nModified > 0) {
    print(new Date().toISOString() + " accountRank -> " + minRank + " for " + r.nModified + " account(s)");
  }
}

// Materials always full, new accounts included: ./sc.sh maxout writes
// rules.d/maxout.js (var autoRes = {material: limit}); ./sc.sh maxout off
// removes it. Only accounts missing something are written.
var autoFiles = (typeof listFiles === "function") ? listFiles("/rules.d") : [];
autoFiles.forEach(function (f) { if (/\.js$/.test(f.name)) load(f.name); });
if (typeof autoRes !== "undefined") {
  var filled = 0;
  db.accounts.find({}, {items: 1}).forEach(function (a) {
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
    if (changed) { db.accounts.update({_id: a._id}, {$set: {items: items}}); filled++; }
  });
  if (filled > 0) print(new Date().toISOString() + " materials filled for " + filled + " account(s)");
}
