import asyncio
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from .server_match import AmbiguousTargetError, match_server

_INSTANCE_ID = re.compile(r"[A-Za-z0-9_-]+")


def normalize_instance_id(value: str) -> str:
    value = value.strip()
    if not _INSTANCE_ID.fullmatch(value):
        raise ValueError("托管实例 ID 只能包含字母、数字、下划线和连字符")
    return value


@dataclass(frozen=True)
class ServerTarget:
    source_kind: Literal["external", "managed"]
    name: str
    scope_id: str | None = None
    server_id: int | None = None
    host: str = ""
    managed_instance: str | None = None
    is_test: bool = False

    @classmethod
    def from_record(cls, scope_id: str, row: Mapping[str, Any]) -> "ServerTarget":
        return cls(
            row["source_kind"],
            row["name"],
            scope_id,
            row["id"],
            row["host"],
            row["managed_instance"],
        )

    @property
    def source(self) -> tuple[str, str, str | None]:
        return self.source_kind, self.host, self.managed_instance


class TargetResolver:
    """Resolve group targets before allowing an administrator to look beyond the group."""

    def __init__(
        self, list_instances: Callable[[], Awaitable[Sequence[Mapping[str, Any]]]]
    ):
        self._list_instances = list_instances

    async def resolve(
        self,
        scope_id: str,
        identifier: str,
        servers: Mapping[str, Mapping[str, Any]],
        *,
        is_admin: bool = False,
        allow_direct: bool = False,
    ) -> ServerTarget | None:
        query = identifier.strip()
        explicit = query.startswith("b:")
        if explicit:
            if not (is_admin and allow_direct):
                raise ValueError("只有管理员能直接指定 B 端实例")
            query = normalize_instance_id(query[2:])
        else:
            if row := match_server(servers, query):
                return ServerTarget.from_record(scope_id, row)
            if not (query and is_admin and allow_direct):
                return None
        async with asyncio.timeout(12):
            instances = await self._list_instances()
        exact = [item for item in instances if item["instance"] == query]
        matches = exact or (
            []
            if explicit
            else [
                item
                for item in instances
                if item["instance"].casefold() == query.casefold()
            ]
        )
        if len(matches) > 1:
            raise AmbiguousTargetError(
                query, [f"b:{item['instance']}" for item in matches]
            )
        if not matches:
            return None
        instance = matches[0]
        return ServerTarget(
            "managed",
            instance["instance"],
            managed_instance=instance["instance"],
            is_test=bool(instance.get("is_test")),
        )
