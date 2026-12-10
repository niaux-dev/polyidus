// Polyidus overlay fader: left the source alone, middle both, right the redraw alone.
// One delegated listener, so overlays added to the page later work too.
(function () {
  if (window.__polyidusOverlay) return;
  window.__polyidusOverlay = true;
  function fade(input) {
    var t = Math.min(Math.max(Number(input.value) / 100, 0), 1);
    var box = input.closest(".pover");
    if (!box) return;
    var src = box.querySelector(".pover-src"), red = box.querySelector(".pover-redraw");
    if (src) src.style.opacity = String(Math.min(1, 2 - 2 * t));
    if (red) red.style.opacity = String(Math.min(1, 2 * t));
  }
  document.addEventListener("input", function (ev) {
    if (ev.target.classList && ev.target.classList.contains("pover-fader")) fade(ev.target);
  });
})();
