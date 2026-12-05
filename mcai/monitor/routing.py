from __future__ import annotations

from dataclasses import dataclass
from typing import Any

GROUP_MESSAGE_TYPES = frozenset({"GroupMessage", "group"})
MAX_GROUP_ID_LENGTH = 256
MAX_PLATFORM_ID_LENGTH = 128


@dataclass(frozen=True)
class GroupRouteKey:
    group_id: str
    platform_id: str | None = None
    message_type: str = "GroupMessage"

    @property
    def is_qualified(self) -> bool:
        return self.platform_id is not None

    @property
    def canonical(self) -> str:
        return self.to_unified_msg_origin() or self.group_id

    def to_unified_msg_origin(
        self,
        fallback_platform_id: str | None = None,
        *,
        default_message_type: str = "GroupMessage",
    ) -> str | None:
        if self.is_qualified:
            return f"{self.platform_id}:{self.message_type}:{self.group_id}"
        if fallback_platform_id and fallback_platform_id != "unknown-platform":
            return f"{fallback_platform_id}:{default_message_type}:{self.group_id}"
        return None

    def to_scope_id(
        self,
        fallback_platform_id: str | None = None,
        *,
        default_message_type: str = "GroupMessage",
    ) -> str | None:
        origin = self.to_unified_msg_origin(
            fallback_platform_id, default_message_type=default_message_type
        )
        return origin


def parse_group_route(
    value: Any,
    *,
    field: str = "group_id",
    error_cls: type[ValueError] = ValueError,
) -> GroupRouteKey:
    if not isinstance(value, str):
        raise error_cls(f"{field} 必须是字符串")
    normalized = value.strip()
    if not normalized:
        raise error_cls(f"{field} 不能为空")
    if ":" not in normalized:
        if len(normalized) > MAX_GROUP_ID_LENGTH:
            raise error_cls(f"{field} 不能超过 {MAX_GROUP_ID_LENGTH} 个字符")
        if any(ord(char) < 32 for char in normalized):
            raise error_cls(f"{field} 不能包含控制字符")
        return GroupRouteKey(normalized)

    parts = normalized.split(":")
    if len(parts) == 3:
        platform_id, message_type, group_id = parts
        if (
            0 < len(platform_id) <= MAX_PLATFORM_ID_LENGTH
            and platform_id != "unknown-platform"
            and message_type in GROUP_MESSAGE_TYPES
            and 0 < len(group_id) <= MAX_GROUP_ID_LENGTH
            and not any(char.isspace() or ord(char) < 32 for char in normalized)
        ):
            return GroupRouteKey(group_id, platform_id, message_type)
    raise error_cls(f"{field} 必须为纯群号或 平台ID:GroupMessage:群号 格式")


def parse_scope_group_route(scope_id: str) -> GroupRouteKey | None:
    parts = scope_id.removeprefix("session:").split(":", 2)
    if len(parts) != 3:
        return None
    platform_id, message_type, group_id = parts
    if not platform_id or not group_id or message_type not in GROUP_MESSAGE_TYPES:
        return None
    return GroupRouteKey(
        group_id,
        None if platform_id == "unknown-platform" else platform_id,
        message_type,
    )


def group_route_for_lookup(group_id: str, platform_id: str | None) -> GroupRouteKey:
    normalized = str(group_id).strip()
    if ":" in normalized:
        try:
            return parse_group_route(normalized)
        except ValueError:
            pass
    return GroupRouteKey(normalized, platform_id)


def platform_routes_overlap(
    platform_id: str | None, platforms: set[str | None]
) -> bool:
    if platform_id is None:
        return bool(platforms)
    return platform_id in platforms or None in platforms
