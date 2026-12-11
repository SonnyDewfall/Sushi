// The skin (the UI plan's pull request 16): a stylesheet chosen per
// browser, loaded after style.css. index.html links the default, Rack
// (skins/rack.css), and runs this at once, before the body is drawn, so a
// browser's choice is the page's from its first paint, never Rack first.
// The choice is `sushi-rig.skin` in this browser's storage; one this page
// does not know (a skin since removed, a typo) is Rack, and so is storage
// refused (a private window). It is said on <html> as `data-skin`. Rack is
// the only skin, and nothing offers a choice yet: a second skin comes with
// its own link swapped here, and its own test of the first paint.
// A plain script, not a module: a module runs only once the page is parsed.
(function () {
  "use strict";
  var SKINS = ["rack"];
  var stored = null;
  try { stored = window.localStorage.getItem("sushi-rig.skin"); } catch (e) { stored = null; }
  document.documentElement.setAttribute("data-skin", SKINS.indexOf(stored) >= 0 ? stored : "rack");
})();
