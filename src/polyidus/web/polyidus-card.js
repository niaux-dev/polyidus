// Polyidus flip card: the Polyidus icon (or Enter/Space on it) turns the card around.
// A record longer than the front makes the card grow while it is turned.
// One delegated listener, so cards added to the page later work too.
(function () {
  if (window.__polyidusCard) return;
  window.__polyidusCard = true;
  function flip(card) {
    var on = card.classList.toggle("is-flipped");
    card.querySelectorAll(".pcard-flip").forEach(function (b) { b.setAttribute("aria-pressed", String(on)); });
    var front = card.querySelector(".pcard-front"), back = card.querySelector(".pcard-back");
    front.toggleAttribute("inert", on); front.setAttribute("aria-hidden", String(on));
    back.toggleAttribute("inert", !on); back.setAttribute("aria-hidden", String(!on));
    // A record longer than the figure: the card grows while turned (data-grow="false" scrolls instead).
    var inner = card.querySelector(".pcard-inner");
    if (card.getAttribute("data-grow") !== "false") {
      inner.style.minHeight = on && back.scrollHeight > front.offsetHeight ? back.scrollHeight + 2 + "px" : "";
    }
    var target = (on ? back : front).querySelector(".pcard-flip");
    if (target) target.focus({ preventScroll: true });
  }
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest && ev.target.closest(".pcard-flip");
    if (btn) flip(btn.closest(".pcard"));
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      var card = ev.target.closest && ev.target.closest(".pcard.is-flipped");
      if (card) flip(card);
    }
  });
})();
