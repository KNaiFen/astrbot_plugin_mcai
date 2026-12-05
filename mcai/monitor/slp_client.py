"""Read player counts and the optional name sample over Java SLP only."""

import asyncio

from dns.exception import DNSException
from mcstatus import JavaServer

from .server_address import ensure_public_endpoint, parse_server_address
from .status_provider import ServerStatusSnapshot


async def query_slp(
    address: str, *, include_players: bool = False
) -> ServerStatusSnapshot | None:
    try:
        async with asyncio.timeout(10):
            target = parse_server_address(address)
            # Explicit port on IPv6 literals makes the address unambiguous to mcstatus.
            lookup = target.value
            if target.ip is not None and target.ip.version == 6 and target.port is None:
                lookup = f"[{target.hostname}]:25565"
            server = await JavaServer.async_lookup(lookup)
            endpoint = await ensure_public_endpoint(
                server.address.host, server.address.port
            )
            if server.address.host != endpoint:
                server = JavaServer(endpoint, server.address.port)
            status = await server.async_status(tries=1)
    except (OSError, ValueError, EOFError, DNSException):
        return None
    count = status.players.online
    if count < 0:
        return None
    names = (
        tuple(
            dict.fromkeys(
                player.name
                for player in status.players.sample or ()
                if player.name.strip()
            )
        )
        if include_players
        else ()
    )
    return ServerStatusSnapshot(
        count,
        names,
        include_players and len(names) == count,
        max_players=status.players.max,
        latency_ms=status.latency,
    )
