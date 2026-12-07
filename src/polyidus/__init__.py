"""Polyidus: the viewer library of Daedalus.

Draws Mneme items as print figures (planned, PLAN.md milestone 2) and as flip-card web views.
Today the package holds the card: `polyidus.card.card()` for one card's HTML and
`polyidus.card.assets()` for the CSS, icon and script a page includes once.
"""

from .card import assets, card

__version__ = "0.1.0.dev0"

__all__ = ["assets", "card", "__version__"]
