from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .server_target import ServerTarget
from .status_provider import ServerStatusSnapshot

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
MAX_SERVER_NAME_LENGTH = 64
MAX_STATUS_SERVERS = 20
MAX_PLAYER_NAMES = 50
MAX_PLAYER_TEXT_LENGTH = 1500
MAX_SERVER_IDS_TEXT_LENGTH = 3000


def normalize_server_name(name: str) -> str:
    normalized = " ".join(str(name).split())
    if not normalized:
        raise ValueError("服务器名称不能为空")
    if len(normalized) > MAX_SERVER_NAME_LENGTH:
        raise ValueError(f"服务器名称不能超过 {MAX_SERVER_NAME_LENGTH} 个字符")
    return normalized


def format_player_names(players: list[str]) -> str:
    displayed = players[:MAX_PLAYER_NAMES]
    while displayed and len("、".join(displayed)) > MAX_PLAYER_TEXT_LENGTH:
        displayed.pop()
    omitted = len(players) - len(displayed)
    text = "、".join(displayed)
    if omitted:
        text += f"（另有 {omitted} 人未显示）"
    return text


def format_all_server_ids(servers: dict[str, dict[str, Any]]) -> str:
    items = list(servers.values())
    active_count = sum(1 for item in items if item.get("deleted_time") is None)
    deleted_count = len(items) - active_count
    lines = [
        f"全部服务器 ID（共 {len(items)} 台，在用 {active_count} 台，已删除 {deleted_count} 台）："
    ]
    for index, server in enumerate(items):
        deleted_time = server.get("deleted_time")
        if deleted_time is not None:
            deleted_text = datetime.fromtimestamp(
                int(deleted_time),
                SHANGHAI_TZ,
            ).strftime("%Y-%m-%d %H:%M")
            line = f"[{server['id']}]{server['name']} - 已删除（{deleted_text}）"
        else:
            line = f"[{server['id']}]{server['name']} - 在用"
        if len("\n".join([*lines, line])) > MAX_SERVER_IDS_TEXT_LENGTH:
            remaining = len(items) - index
            lines.append(f"另有 {remaining} 台服务器未显示")
            break
        lines.append(line)
    return "\n".join(lines)


def format_cleanup_message(servers: list[dict[str, Any]]) -> str:
    lines = [
        "自动清理完成，以下服务器因 10 天未查询成功已移出列表（历史数据已保留，可按 ID 查询或用 /mcpurge 彻底删除）:"
    ]
    for server in servers:
        timestamp = server.get("last_success_time")
        if timestamp:
            last_success = datetime.fromtimestamp(
                int(timestamp),
                SHANGHAI_TZ,
            ).strftime("%Y-%m-%d %H:%M:%S")
        else:
            last_success = "无记录"
        lines.append(
            f"- {server['name']} (ID: {server['id']}) - 地址: {server['host']} - 最后成功: {last_success}"
        )
    return "\n".join(lines)


def format_ambiguous_purge_message(
    identifier: str, matches: list[dict[str, Any]]
) -> str:
    lines = [
        f"找到多个名为 {identifier} 的已删除服务器，请改用 /mcpurge <ID> 彻底删除："
    ]
    for item in matches[:10]:
        deleted_at = item.get("deleted_time")
        time_text = (
            datetime.fromtimestamp(int(deleted_at), SHANGHAI_TZ).strftime(
                "%Y-%m-%d %H:%M"
            )
            if deleted_at
            else "未知时间"
        )
        lines.append(f"- [{item['id']}]{item['name']}（已删除 {time_text}）")
    if len(matches) > 10:
        lines.append(f"另有 {len(matches) - 10} 台未显示")
    return "\n".join(lines)


def format_target(target: ServerTarget) -> str:
    if target.server_id is None:
        test = " [测试服]" if target.is_test else ""
        return f"{target.managed_instance} [未绑定托管服]{test}"
    return f"[{target.server_id}] {target.name}"


def format_status(
    target: ServerTarget,
    status: ServerStatusSnapshot | None,
    *,
    include_players: bool = False,
    offline_reason: str | None = None,
) -> str:
    label = format_target(target)
    if status is None:
        if offline_reason == "stopped":
            return f"{label}：未运行"
        return f"{label}：无法取得在线状态"
    text = f"{label}：{status.online_count} 人在线"
    if include_players and status.players:
        suffix = "" if status.players_complete else "（部分玩家）"
        text += f"\n玩家{suffix}：{format_player_names(list(status.players))}"
    return text


def format_server_address(target: ServerTarget) -> str:
    return f"{format_target(target)}：{target.host or '未设置公网地址'}"


def format_binding(target: ServerTarget) -> str:
    return f"{format_target(target)} → b:{target.managed_instance}"


def format_trend_range(server_label: str, range_label: str) -> str:
    return f"{server_label} · {range_label}"
