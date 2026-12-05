from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass

DEFAULT_MINECRAFT_PORT = 25565
MAX_ADDRESS_LENGTH = 320
_DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)


class ServerAddressError(ValueError):
    """服务器地址语法或访问策略不允许时抛出。"""


@dataclass(frozen=True)
class ServerAddress:
    value: str
    hostname: str
    port: int | None
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None


def is_public_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return (
        address.is_global
        and not address.is_multicast
        and not address.is_reserved
        and not (isinstance(address, ipaddress.IPv6Address) and address.is_site_local)
    )


def _parse_port(value: str | None) -> int | None:
    if value is None:
        return None
    if not value.isascii() or not value.isdecimal():
        raise ServerAddressError("端口必须是 1 至 65535 的整数")
    port = int(value)
    if not 1 <= port <= 65535:
        raise ServerAddressError("端口必须是 1 至 65535 的整数")
    return port


def parse_server_address(value: str) -> ServerAddress:
    raw = str(value).strip()
    if not raw:
        raise ServerAddressError("服务器地址不能为空")
    if len(raw) > MAX_ADDRESS_LENGTH:
        raise ServerAddressError("服务器地址过长")
    if any(character.isspace() for character in raw) or "://" in raw:
        raise ServerAddressError("服务器地址不能包含空白或 URL 协议")
    if any(character in raw for character in "/?#@"):
        raise ServerAddressError("服务器地址只能包含主机名和可选端口")

    hostname: str
    port: int | None
    if raw.startswith("["):
        match = re.fullmatch(r"\[([^\]]+)\](?::([^:]+))?", raw)
        if match is None:
            raise ServerAddressError("IPv6 地址格式不正确")
        hostname = match.group(1)
        port = _parse_port(match.group(2))
        try:
            parsed_ip = ipaddress.IPv6Address(hostname)
        except ValueError as exc:
            raise ServerAddressError("IPv6 地址格式不正确") from exc
    else:
        parsed_ip = None
        if raw.count(":") == 1:
            possible_host, possible_port = raw.rsplit(":", 1)
            if possible_port.isascii() and possible_port.isdecimal():
                hostname = possible_host
                port = _parse_port(possible_port)
            else:
                hostname = raw
                port = None
        elif raw.count(":") > 1:
            hostname = raw
            port = None
            try:
                parsed_ip = ipaddress.IPv6Address(hostname)
            except ValueError as exc:
                raise ServerAddressError(
                    "IPv6 地址带端口时必须使用 [地址]:端口"
                ) from exc
        else:
            hostname = raw
            port = None

        if parsed_ip is None:
            try:
                parsed_ip = ipaddress.ip_address(hostname)
            except ValueError:
                parsed_ip = None

    if parsed_ip is not None:
        hostname = parsed_ip.compressed
        if not is_public_ip(parsed_ip):
            raise ServerAddressError("不允许访问私网、环回、链路本地或保留 IP")
        normalized = (
            f"[{hostname}]:{port}"
            if parsed_ip.version == 6 and port is not None
            else f"{hostname}:{port}"
            if port is not None
            else hostname
        )
        return ServerAddress(normalized, hostname, port, parsed_ip)

    try:
        hostname = hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ServerAddressError("域名格式不正确") from exc
    if not hostname or len(hostname) > 253:
        raise ServerAddressError("域名格式不正确")
    labels = hostname.split(".")
    if any(_DOMAIN_LABEL.fullmatch(label) is None for label in labels):
        raise ServerAddressError("域名格式不正确")

    if hostname in ("localhost", "local") or hostname.endswith(
        (".localhost", ".local")
    ):
        raise ServerAddressError("不允许使用本机或局域网域名")
    normalized = f"{hostname}:{port}" if port is not None else hostname
    return ServerAddress(normalized, hostname, port, None)


async def ensure_public_endpoint(hostname: str, port: int | None = None) -> str:
    """解析最终连接端点，拒绝任何非公网 A/AAAA。"""
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None:
        if not is_public_ip(literal):
            raise ServerAddressError("服务器最终地址不是公网 IP")
        return str(literal)

    return (await resolve_public_host(hostname, port or DEFAULT_MINECRAFT_PORT))[0][2]


async def resolve_public_host(
    hostname: str, port: int = 0
) -> list[tuple[int, int, str, int]]:
    """返回已校验的 TCP 地址；只要有一个非公网地址就拒绝整个结果。"""
    try:
        addresses = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as exc:
        raise ServerAddressError("服务器域名无法解析") from exc
    if not addresses:
        raise ServerAddressError("服务器域名没有可用的 A/AAAA 记录")

    resolved = [
        (family, protocol, sockaddr[0], sockaddr[1])
        for family, _type, protocol, _canonname, sockaddr in addresses
    ]
    if any(not is_public_ip(ipaddress.ip_address(ip)) for _, _, ip, _ in resolved):
        raise ServerAddressError("服务器域名解析到了非公网 IP")
    return resolved
