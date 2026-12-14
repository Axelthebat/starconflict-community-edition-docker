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
