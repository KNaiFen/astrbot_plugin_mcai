"""Validate and publish the monitor fields under the shared AstrBot config lock."""

import asyncio
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .group_sharing import GroupSharingConfigError, GroupSharingResolver
from .routing import parse_group_route

MONITOR_FIELDS = frozenset({"monitor_group_extras", "monitor_group_shares"})
_EXTRA_FIELDS = (
    "notify_player_changes_enabled",
    "notification_group_ids",
    "notification_server_ids",
)


@dataclass(frozen=True)
class MonitorConfigSnapshot:
    group_sharing: GroupSharingResolver

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "MonitorConfigSnapshot":
        entries = {}
        for field in ("monitor_group_shares", "monitor_group_extras"):
            rows = config.get(field, [])
            if not isinstance(rows, list):
                raise GroupSharingConfigError(f"{field} 必须是列表")
            seen = set()
            for row in rows:
                if (
                    not isinstance(row, Mapping)
                    or type(row.get("enabled", True)) is not bool
                ):
                    raise GroupSharingConfigError(
                        f"{field} 条目必须是对象，enabled 必须是布尔值"
                    )
                if not row.get("enabled", True):
                    continue
                main = parse_group_route(
                    row.get("main_group_id"), error_cls=GroupSharingConfigError
                )
                key = (main.platform_id, main.group_id)
                if key in seen:
                    raise GroupSharingConfigError(
                        f"{field} 中的主群 {main.canonical} 重复"
                    )
                seen.add(key)
                merged = entries.setdefault(key, {"main_group_id": main.canonical})
                if field == "monitor_group_shares":
                    merged["child_group_ids"] = row.get("child_group_ids", [])
                else:
                    merged.update(
                        {name: row[name] for name in _EXTRA_FIELDS if name in row}
                    )
        return cls(GroupSharingResolver.from_entries(list(entries.values())))


class MonitorConfigManager:
    def __init__(
        self,
        config,
        config_write_lock: asyncio.Lock,
        *,
        publish: Callable[[MonitorConfigSnapshot], None] | None = None,
    ):
        self.config = config
        self.config_write_lock = config_write_lock
        self.snapshot = MonitorConfigSnapshot.from_config(config)
        self._publish = publish

    async def save(self, updates: Mapping[str, Any]) -> MonitorConfigSnapshot:
        if unknown := updates.keys() - MONITOR_FIELDS:
            raise GroupSharingConfigError(
                f"未知的监控设置：{'、'.join(sorted(unknown))}"
            )
        patch = deepcopy(dict(updates))
        async with self.config_write_lock:
            snapshot = MonitorConfigSnapshot.from_config({**self.config, **patch})
            previous = {key: self.config[key] for key in patch if key in self.config}
            save = asyncio.create_task(self.config.save_config_async(patch))
            committed = False
            try:
                try:
                    committed = await asyncio.shield(save)
                except asyncio.CancelledError:
                    # AstrBot saves on a worker thread; keep the write lock until it settles.
                    committed = await save
                    raise
                if not committed:
                    raise RuntimeError("监控配置未能保存")
            finally:
                if committed:
                    self.snapshot = snapshot
                    if self._publish is not None:
                        self._publish(snapshot)
                else:
                    for key in patch.keys() - previous.keys():
                        self.config.pop(key, None)
                    self.config.update(previous)
            return snapshot
