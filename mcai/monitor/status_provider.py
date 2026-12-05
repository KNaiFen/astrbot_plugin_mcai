import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from aiohttp import ClientError

from ..client import RemoteError
from .server_address import ServerAddressError, parse_server_address
from .server_target import ServerTarget

LOG = logging.getLogger(__name__)
MANAGED_BATCH_LIMIT = 64


@dataclass(frozen=True)
class ServerStatusSnapshot:
    online_count: int
    players: tuple[str, ...] = ()
    players_complete: bool = False
    max_players: int | None = None
    latency_ms: float | None = None


class StatusProvider(Protocol):
    async def query(
        self, target: ServerTarget, *, include_players: bool = False
    ) -> ServerStatusSnapshot | None: ...


class McstatusProvider:
    async def query(
        self, target: ServerTarget, *, include_players: bool = False
    ) -> ServerStatusSnapshot | None:
        from .slp_client import query_slp

        return await query_slp(target.host, include_players=include_players)


class ManagedProbeProvider:
    def __init__(self, request):
        self._request = request
        self._fallback = McstatusProvider()

    async def sample_instances(self, instances: Sequence[str]) -> dict[str, dict]:
        names = list(dict.fromkeys(instances))
        if not names:
            return {}
        if len(names) > MANAGED_BATCH_LIMIT:
            raise ValueError("单次最多查询 64 台托管实例")
        try:
            async with asyncio.timeout(12):
                response = await self._request(
                    "GET",
                    "/management/monitor_players",
                    once=True,
                    params={"instances": ",".join(names)},
                )
        except (ClientError, RemoteError, OSError, TimeoutError) as exc:
            LOG.warning("读取 B 端托管服在线状态失败：%s", exc)
            return {}
        return response["items"]

    @staticmethod
    def snapshot(
        item: dict | None, *, include_players: bool
    ) -> ServerStatusSnapshot | None:
        if item is None or "online_count" not in item:
            return None
        return ServerStatusSnapshot(
            item["online_count"],
            tuple(item["players"]) if include_players else (),
            include_players and item["players_complete"],
        )

    @staticmethod
    def slp_fallback_host(target: ServerTarget, item: dict | None) -> str | None:
        if (
            item
            and item.get("running")
            and not item.get("request_watch")
            and item.get("reason") == "probe_unavailable_or_legacy"
            and target.host
        ):
            try:
                return parse_server_address(target.host).value
            except ServerAddressError:
                LOG.warning("托管实例 %s 的备用观察地址无效", target.managed_instance)
        return None

    async def query(
        self,
        target: ServerTarget,
        *,
        include_players: bool = False,
        fallback: StatusProvider | None = None,
    ) -> ServerStatusSnapshot | None:
        items = await self.sample_instances([target.managed_instance])
        item = items.get(target.managed_instance)
        if self.slp_fallback_host(target, item) is not None:
            return await (fallback or self._fallback).query(
                target, include_players=include_players
            )
        return self.snapshot(item, include_players=include_players)


class CompositeStatusProvider:
    def __init__(self, external: StatusProvider, managed: ManagedProbeProvider):
        self.external = external
        self.managed = managed

    async def query(
        self, target: ServerTarget, *, include_players: bool = False
    ) -> ServerStatusSnapshot | None:
        if target.source_kind == "external":
            return await self.external.query(target, include_players=include_players)
        return await self.managed.query(
            target, include_players=include_players, fallback=self.external
        )
