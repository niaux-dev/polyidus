// Polyidus overlay fader: left the source alone, middle both, right the redraw alone with its own
// axes (they come in as the source goes out). At the right end a click on the handle (or
// Enter/Space) switches the redraw to the original's style and back; leaving the end goes back
// to the overlay colours. Delegated listeners, so overlays added to the page later work too.
(function () {
  if (window.__polyidusOverlay) return;
  window.__polyidusOverlay = true;
  function show(box, t, styled) {
    var src = Math.min(1, 2 - 2 * t), red = Math.min(1, 2 * t);
    var set = function (sel, v) { var el = box.querySelector(sel); if (el) el.style.opacity = String(v); };
    set(".pover-src", src);
    set(".pover-axes", 1 - src);
    set(".pover-redraw", styled ? 0 : red);
    set(".pover-styled", styled ? red : 0);
    box.setAttribute("data-end", String(t >= 1));
    box.setAttribute("data-styled", String(styled));
    var mode = box.querySelector(".pover-mode");
    if (mode) mode.textContent = styled ? "original style" : "overlay";
    var input = box.querySelector(".pover-fader");
    if (input) input.setAttribute("aria-valuetext", t >= 1
      ? "redraw alone, " + (styled ? "original style" : "overlay colours")
      : t <= 0 ? "source alone" : Math.round(t * 100) + " percent redraw");
  }
  function update(input) {
    var box = input.closest(".pover");
    if (!box) return;
    var t = Math.min(Math.max(Number(input.value) / 100, 0), 1);
    var styled = t >= 1 && box.getAttribute("data-styled") === "true";
    show(box, t, styled);
  }
  function toggle(input) {
    var box = input.closest(".pover");
    if (!box || Number(input.value) < 100) return;
    show(box, 1, box.getAttribute("data-styled") !== "true");
  }
  function fader(ev) {
    return ev.target.classList && ev.target.classList.contains("pover-fader") ? ev.target : null;
  }
  document.addEventListener("input", function (ev) { var f = fader(ev); if (f) update(f); });
  // a click on the handle while it already sits at the end (not a drag that ends there)
  document.addEventListener("pointerdown", function (ev) {
    var f = fader(ev); if (f) f.__poverWasEnd = Number(f.value) >= 100;
  });
  document.addEventListener("click", function (ev) {
    var f = fader(ev);
    if (f && f.__poverWasEnd && Number(f.value) >= 100) toggle(f);
    if (f) f.__poverWasEnd = false;
  });
  document.addEventListener("keydown", function (ev) {
    var f = fader(ev);
    if (f && (ev.key === "Enter" || ev.key === " ") && Number(f.value) >= 100) {
      ev.preventDefault();
      toggle(f);
    }
  });
})();
