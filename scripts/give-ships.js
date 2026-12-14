// Add ships to every account that does not have them yet.
// Run with the server stopped:  mongo cosmosim_root --eval "var ships=[...]" give-ships.js
// (optional) var only="<login>" limits it to one account.
// The Shard crashes on login (FixedArray assertion) with too many ships in one
// account: 327 crashed, 250 works. Ships are added in list order up to maxShips.
var MAX = (typeof maxShips !== "undefined") ? maxShips : 250;
var q = (typeof only !== "undefined" && only) ? {username: only} : {};
var total = 0, accounts = 0;
db.accounts.find(q).forEach(function (a) {
  var vs = a.vessels || [];
  var have = {}, maxVid = 0;
  vs.forEach(function (v) { have[v.defName] = 1; if (Number(v.vid) > maxVid) maxVid = Number(v.vid); });
  var ceLen = vs.length && vs[0].customElements ? vs[0].customElements.length : 14;
  var eqLen = vs.length && vs[0].equipped ? vs[0].equipped.length : 35;
  var added = 0;
  ships.forEach(function (name) {
    if (have[name] || vs.length >= MAX) return;
    var eq = [], ce = [];
    for (var i = 0; i < eqLen; i++) eq.push(NumberLong(0));
    for (var j = 0; j < ceLen; j++) ce.push({defName: "", till: NumberLong(0)});
    vs.push({vid: NumberLong(++maxVid), defName: name, equipped: eq, munition: [],
             skillRating: 0, exp: 0, level: 1, hullCondition: 1, conserved: 0, customElements: ce});
    added++;
  });
  if (added) { db.accounts.update({_id: a._id}, {$set: {vessels: vs}}); total += added; accounts++; }
});
print("ships added: " + total + " to " + accounts + " account(s)");
