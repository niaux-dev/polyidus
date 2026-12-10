"""Polyidus: the viewer library of Daedalus.

Draws Mneme items as print figures (planned, PLAN.md milestone 2) and as flip-card web views.
Today the package holds the card: `polyidus.card.card()` for one card's HTML and
`polyidus.card.assets()` for the CSS, icon and script a page includes once; and the overlay
(`polyidus.overlay`, extra "overlay"): an extracted item redrawn over its source figure, with a
fader.

Items come in through the mneme package (`polyidus.items.view`), which verifies them; Polyidus
keeps no copy of the Mneme format.
"""

from .card import assets, card
from .items import view

__version__ = "0.1.0.dev0"

__all__ = ["assets", "card", "view", "__version__"]
