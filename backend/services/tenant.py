"""
Which household a request is for, and which 3 stores it shops at.

Every household (a family, or one person) has its own shopping list, favourites, past trips
and area. The family code in the X-Family-Code header picks the household; main.py's
middleware looks it up and sets it here for the rest of the request.
Household 1 is the owner's (the first one, from before households existed).

Stores: each household has its own 3 stores (nearest PAK'nSAVE, Woolworths, New World to
its suburb). SQL uses mine(id) (registered on every connection by database.get_db) to keep
only those. A new household starts in DEFAULT_AREA.
"""
from contextvars import ContextVar

OWNER = 1
DEFAULT_AREA = {"suburb": "Thorndon", "city": "Wellington", "lat": -41.2770, "lng": 174.7780}
# nearest store of each chain to DEFAULT_AREA (set at start-up, see main.py)
DEFAULT_STORES: tuple[int, ...] = ()

_current: ContextVar[int] = ContextVar("household_id", default=OWNER)
_stores: ContextVar[tuple[int, ...] | None] = ContextVar("store_ids", default=None)


def set_household(household_id: int) -> None:
    _current.set(household_id)


def hid() -> int:
    """The household of the current request."""
    return _current.get()


def set_stores(store_ids) -> None:
    _stores.set(tuple(store_ids) if store_ids else None)


def stores() -> tuple[int, ...]:
    """The current household's 3 store ids (the default area's outside a request)."""
    return _stores.get() or DEFAULT_STORES


def stores_key(ids=None) -> str:
    """'1,2,3': names a set of stores (recipe prices are kept per set)."""
    return ",".join(str(i) for i in sorted(ids if ids is not None else stores()))
