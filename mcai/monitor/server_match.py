from collections.abc import Mapping
from typing import Any


class AmbiguousTargetError(ValueError):
    def __init__(self, identifier: str, candidates: list[str]):
        self.candidates = tuple(candidates)
        super().__init__(f"目标「{identifier}」不唯一：{'、'.join(candidates)}")


def match_server(
    servers: Mapping[str, Mapping[str, Any]],
    identifier: str,
    *,
    include_deleted_id: bool = False,
) -> Mapping[str, Any] | None:
    """Match a local ID, exact name/binding, then a unique name fragment."""
    query = identifier.strip()
    if not query:
        return None
    if query.isascii() and query.isdecimal():
        row = servers.get(query.lstrip("0") or "0")
        if row is not None and (include_deleted_id or row.get("deleted_time") is None):
            return row
    active = [row for row in servers.values() if row.get("deleted_time") is None]
    key = query.casefold()
    exact = [
        row
        for row in active
        if key
        in (row["name"].casefold(), (row.get("managed_instance") or "").casefold())
    ]
    matches = exact or [row for row in active if key in row["name"].casefold()]
    unique = {row["id"]: row for row in matches}
    if len(unique) > 1:
        raise AmbiguousTargetError(
            query, [f"[{row['id']}]{row['name']}" for row in unique.values()]
        )
    return next(iter(unique.values()), None)
