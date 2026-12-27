// The skin (the UI plan's pull requests 16 and 17): a stylesheet chosen per
// browser, loaded after style.css. index.html links the default, Rack
// (skins/rack.css), and runs this at once, before the body is drawn, so a
// browser's choice is the page's from its first paint, never Rack first.
// The choice is `sushi-rig.skin` in this browser's storage; one this page
// does not know (a skin since removed, a typo) is Rack, and so is storage
// refused (a private window). It is said on <html> as `data-skin`.
//
// Glass (skins/glass.css) is laid over Rack, not instead of it: Rack stays
// linked, and what Glass does not paint is Rack's. Its link says it is for
// a laptop's width only (LAPTOP, the complement of rig.js's
// `deskPhoneQuery`), so a phone, or a window as narrow as one, shows Rack
// stacked whatever was chosen, and widened again shows Glass. Linked here
// with document.write, a link the parser makes, because only that holds
// the first paint until the sheet is in (a link added as a node or a media
// changed does not, in Chromium); a link whose media does not match holds
// nothing, so a phone never waits for it.
//
// A plain script, not a module: a module runs only once the page is parsed.
// It leaves `window.sushiSkin` for Help's choice (app.js): the skins, the
// one chosen, and `choose`, which keeps a choice and links or unlinks Glass.
(function () {
  "use strict";
  var SKINS = ["rack", "glass"];
  var LAPTOP = "not all and (max-width: 932px)";
  var GLASS = "/ui/skins/glass.css";
  var KEY = "sushi-rig.skin";
  var stored = null;
  try { stored = window.localStorage.getItem(KEY); } catch (e) { stored = null; }
  var chosen = SKINS.indexOf(stored) >= 0 ? stored : "rack";
  document.documentElement.setAttribute("data-skin", chosen);
  if (chosen === "glass") {
    document.write('<link rel="stylesheet" id="skin-glass" href="' + GLASS + '" media="' + LAPTOP + '">');
  }
  window.sushiSkin = {
    skins: SKINS.slice(),
    laptop: LAPTOP,
    chosen: function () { return chosen; },
    // Kept for this browser where its storage lets it; drawn either way.
    choose: function (name) {
      if (SKINS.indexOf(name) < 0) return chosen;
      chosen = name;
      try { window.localStorage.setItem(KEY, name); } catch (e) { /* drawn, not kept */ }
      document.documentElement.setAttribute("data-skin", name);
      var link = document.getElementById("skin-glass");
      if (name === "glass" && !link) {
        link = document.createElement("link");
        link.rel = "stylesheet";
        link.id = "skin-glass";
        link.href = GLASS;
        link.media = LAPTOP;
        document.getElementById("skin").after(link);
      } else if (name !== "glass" && link) {
        link.remove();
      }
      return chosen;
    },
  };
})();
