"""Maps `yards.source_type` to an adapter class.

Adding a real source later is one new module plus one line here, after the owner has
confirmed that source's terms of service allow automated access.
"""

from typing import Any

from app.sources.base import InventorySource
from app.sources.fake.adapter import FakeYardAdapter

ADAPTERS: dict[str, type[InventorySource]] = {
    FakeYardAdapter.source_type: FakeYardAdapter,
}


class UnknownSourceTypeError(Exception):
    pass


def build_adapter(source_type: str, config: dict[str, Any]) -> InventorySource:
    try:
        cls = ADAPTERS[source_type]
    except KeyError:
        raise UnknownSourceTypeError(source_type) from None
    return cls(config)
