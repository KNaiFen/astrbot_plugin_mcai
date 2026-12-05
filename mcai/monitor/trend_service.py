from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .trend_chart import calculate_query_interval, generate_trend_chart_image


@dataclass(frozen=True)
class ServerTrendSeries:
    server_id: int
    server_name: str
    server_label: str
    start_time: int
    end_time: int
    range_label: str
    interval_seconds: int
    history: tuple[Any, ...]
    gap_ranges: tuple[tuple[int, int | None], ...]
    is_deleted: bool

    @property
    def has_data(self) -> bool:
        return bool(self.history or self.gap_ranges)


@dataclass(frozen=True)
class RenderedTrendChart:
    server_id: int
    server_name: str
    server_label: str
    range_label: str
    image_base64: str


@dataclass(frozen=True)
class TrendBatchResult:
    charts: tuple[RenderedTrendChart, ...]
    has_renderable_data: bool
    limit_reached: bool
    failed_server_ids: tuple[int, ...]


class TrendService:
    """从存储读取趋势窗口，并在工作线程绘图。"""

    def __init__(
        self,
        database: Any,
        interval_calculator: Callable[[int], int] | None = None,
        chart_renderer: Callable[..., str] | None = None,
        font_path: Path | str | None = None,
        logger: logging.Logger | None = None,
    ):
        self._database = database
        self._interval_calculator = interval_calculator or calculate_query_interval
        self._chart_renderer = chart_renderer or generate_trend_chart_image
        self._font_path = font_path
        self._logger = logger or logging.getLogger(__name__)

    async def fetch_server_series(
        self,
        scope_id: str,
        server: Mapping[str, Any],
        *,
        duration_seconds: int,
        duration_label: str,
        now: int,
        interval_seconds: int | None = None,
    ) -> ServerTrendSeries:
        if interval_seconds is None:
            interval_seconds = self._interval_calculator(duration_seconds)
        server_id = server["id"]
        server_name = server["name"]
        deleted_time = server.get("deleted_time")
        is_deleted = deleted_time is not None
        end_time = int(deleted_time) if is_deleted else now
        start_time = end_time - duration_seconds
        points = await self._database.get_trend_points(
            scope_id, server_id, start_time, end_time, interval_seconds=interval_seconds
        )
        history: list[Any] = []
        for point in points:
            resolution = max(0, int(getattr(point, "resolution_minutes", 0) or 0))
            half_bucket = resolution * 30
            if (
                point.timestamp + half_bucket < start_time
                or point.timestamp - half_bucket > end_time
            ):
                continue
            if (
                getattr(point, "avg_count", None) is not None
                or getattr(point, "stats_complete", None) is not None
            ):
                history.append(point)
            else:
                history.append((point.timestamp, point.count, resolution))
        gaps = await self._database.get_trend_gaps(
            scope_id, server_id, start_time, end_time
        )
        return ServerTrendSeries(
            server_id=int(server_id),
            server_name=server_name,
            server_label=f"[{server_id}]{server_name}",
            start_time=start_time,
            end_time=end_time,
            range_label=f"{duration_label}（截至删除）"
            if is_deleted
            else duration_label,
            interval_seconds=interval_seconds,
            history=tuple(history),
            gap_ranges=tuple((gap.start_time, gap.end_time) for gap in gaps),
            is_deleted=is_deleted,
        )

    async def render_series(self, series: ServerTrendSeries) -> str:
        font = {"font_path": self._font_path} if self._font_path is not None else {}
        return await asyncio.to_thread(
            self._chart_renderer,
            list(series.history),
            series.server_label,
            start_time=series.start_time,
            end_time=series.end_time,
            range_label=series.range_label,
            interval_seconds=series.interval_seconds,
            gap_ranges=list(series.gap_ranges),
            **font,
        )

    async def render_servers(
        self,
        scope_id: str,
        servers: Sequence[Mapping[str, Any]],
        *,
        duration_seconds: int,
        duration_label: str,
        now: int,
        max_images: int = 10,
        enforce_limit: bool = True,
        interval_seconds: int | None = None,
    ) -> TrendBatchResult:
        if interval_seconds is None:
            interval_seconds = self._interval_calculator(duration_seconds)
        charts: list[RenderedTrendChart] = []
        failures: list[int] = []
        limit_reached = False
        for server in servers:
            if enforce_limit and len(charts) >= max_images:
                limit_reached = True
                break
            series = await self.fetch_server_series(
                scope_id,
                server,
                duration_seconds=duration_seconds,
                duration_label=duration_label,
                now=now,
                interval_seconds=interval_seconds,
            )
            if not series.has_data:
                continue
            try:
                image_base64 = await self.render_series(series)
            except Exception as exc:
                self._logger.exception(
                    "生成单服趋势图失败: scope=%s, server_id=%s, error=%s",
                    scope_id,
                    series.server_id,
                    exc,
                )
                failures.append(series.server_id)
                continue
            charts.append(
                RenderedTrendChart(
                    series.server_id,
                    series.server_name,
                    series.server_label,
                    series.range_label,
                    image_base64,
                )
            )
        return TrendBatchResult(
            tuple(charts), bool(charts or failures), limit_reached, tuple(failures)
        )
