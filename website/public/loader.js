// Shows the loader until the photos and the typeface are here. Only on the first
// page view of a visit, at least one round of falling photos, never over 3 seconds.
(function () {
  var page = document.documentElement;
  try {
    if (sessionStorage.getItem("seen")) return;
    sessionStorage.setItem("seen", "1");
  } catch (e) {
    return;
  }
  var wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  page.classList.add("loading");
  var ready = new Promise(function (r) { document.addEventListener("DOMContentLoaded", r); }).then(function () {
    var photos = [].slice.call(document.querySelectorAll(".table img")).map(function (i) { return i.decode().catch(function () {}); });
    return Promise.all(photos.concat(document.fonts.ready));
  });
  Promise.race([Promise.all([ready, wait(1350)]), wait(3000)]).then(function () {
    page.classList.replace("loading", "loaded");
  });
})();
