// Fill every crafting material up to its per-player limit, in every account.
// Run with the server stopped:
//   mongo cosmosim_root --eval "var res={...}; $(cat max-resources.js)"
// res comes from: store-tool.py resources   (name -> playerStockLimit)
// (optional) var only="<login>" limits it to one account.
var q = (typeof only !== "undefined" && only) ? {username: only} : {};
var accounts = 0;
db.accounts.find(q).forEach(function (a) {
  var items = a.items || [];
  var maxIid = 0, byName = {};
  items.forEach(function (i) { byName[i.defName] = i; if (Number(i.iid) > maxIid) maxIid = Number(i.iid); });
  for (var name in res) {
    var want = NumberInt(res[name]);
    if (byName[name]) {
      if (Number(byName[name].amount) < res[name]) byName[name].amount = want;
    } else {
      items.push({iid: NumberLong(++maxIid), defName: name, amount: want, ench: 0, timeEnd: NumberLong(0)});
    }
  }
  db.accounts.update({_id: a._id}, {$set: {items: items}});
  accounts++;
});
print("materials filled in " + accounts + " account(s): " + Object.keys(res).length + " kinds");
