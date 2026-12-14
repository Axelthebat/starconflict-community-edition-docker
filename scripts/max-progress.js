// Max synergy on every ship and full free-synergy / free-XP pools.
// Run with the server stopped:
//   mongo cosmosim_root --eval "var syn={...}; var pool=1000000000; $(cat max-progress.js)"
// syn comes from: store-tool.py synergy   (ship -> [max level, exp])
// (optional) var only="<login>" limits it to one account.
var q = (typeof only !== "undefined" && only) ? {username: only} : {};
var P = (typeof pool !== "undefined") ? pool : 1000000000;
var ships = 0, accounts = 0;
db.accounts.find(q).forEach(function (a) {
  (a.vessels || []).forEach(function (v) {
    var s = syn[v.defName];
    if (!s) return;
    if (Number(v.level) < s[0]) { v.level = NumberInt(s[0]); ships++; }
    if (Number(v.exp) < s[1]) v.exp = NumberInt(s[1]);
  });
  db.accounts.update({_id: a._id}, {$set: {vessels: a.vessels,
    vesselExpPool: NumberInt(P), accountExpPool: NumberInt(P)}});
  accounts++;
});
print("synergy maxed on " + ships + " ship(s) in " + accounts + " account(s); XP pools = " + P);
