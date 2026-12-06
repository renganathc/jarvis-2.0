import asyncio
import ipaddress
import os
import socket
import zlib

import aiohttp
from yarl import URL


ACCEPT_ENCODING = "gzip, deflate, identity"


class FetchError(Exception):
    pass


class BlockedFetchError(FetchError):
    pass


def require_public(host: str) -> None:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as exc:
        raise BlockedFetchError("invalid_address") from exc
    original_ip = ip
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip not in ipaddress.ip_network("2000::/3") or ip.sixtofour or ip.teredo:
            raise BlockedFetchError("blocked_address")
    denied = os.getenv("WEB_SEARCH_DENY_CIDRS", "").split()
    if not ip.is_global or ip.is_multicast or ip.is_reserved or any(
        ip in network or original_ip in network
        for network in map(ipaddress.ip_network, denied)
    ):
        raise BlockedFetchError("blocked_address")


def public_url(value: str | URL) -> URL:
    try:
        url = URL(value).with_fragment(None)
        host = url.raw_host
        port = url.port
    except (ValueError, UnicodeError) as exc:
        raise FetchError("invalid_url") from exc
    if (url.scheme not in ("http", "https") or not host
            or url.raw_user is not None or url.raw_password is not None):
        raise BlockedFetchError("blocked_url")
    if port != (443 if url.scheme == "https" else 80):
        raise BlockedFetchError("blocked_port")
    name = host.lower().rstrip(".")
    if ("." not in name and ":" not in name) or name.endswith((".localhost", ".local", ".internal")):
        raise BlockedFetchError("blocked_host")
    if aiohttp.helpers.is_ip_address(host):
        require_public(host)
    return url


class PublicResolver(aiohttp.abc.AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        records = await asyncio.get_running_loop().getaddrinfo(
            host, port, family=family, type=socket.SOCK_STREAM
        )
        # The connector uses these checked addresses directly, with the original TLS hostname.
        addresses = []
        for af, _, proto, _, address in records:
            require_public(address[0])
            addresses.append(dict(hostname=host, host=address[0], port=port,
                                  family=af, proto=proto, flags=socket.AI_NUMERICHOST))
        return addresses

    async def close(self):
        pass


async def read_limited(response, maximum: int) -> bytes:
    encoding = response.headers.get("Content-Encoding", "identity").strip().lower()
    data = bytearray()
    if encoding == "identity":
        if response.content_length is not None and response.content_length > maximum:
            raise FetchError("body_too_large")
        async for chunk in response.content.iter_chunked(32 * 1024):
            if len(chunk) > maximum - len(data):
                raise FetchError("body_too_large")
            data.extend(chunk)
        return bytes(data)

    window_bits = {"gzip": zlib.MAX_WBITS + 16, "deflate": zlib.MAX_WBITS}.get(encoding)
    if window_bits is None:
        raise FetchError("unsupported_encoding")
    decoder = zlib.decompressobj(window_bits)
    try:
        async for chunk in response.content.iter_chunked(32 * 1024):
            while chunk:
                if decoder.eof:
                    if encoding != "gzip":
                        raise FetchError("invalid_encoding")
                    decoder = zlib.decompressobj(window_bits)
                remaining = maximum - len(data)
                # Read one extra byte to detect overflow while keeping zlib's limit positive.
                decoded = decoder.decompress(chunk, max_length=remaining + 1)
                if len(decoded) > remaining:
                    raise FetchError("body_too_large")
                data.extend(decoded)
                chunk = decoder.unused_data if decoder.eof else decoder.unconsumed_tail
    except zlib.error as exc:
        raise FetchError("invalid_encoding") from exc
    if not decoder.eof:
        raise FetchError("invalid_encoding")
    return bytes(data)


async def fetch_page(session, source: str):
    url = public_url(source)
    for _ in range(4):
        async with session.get(url, allow_redirects=False) as response:
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise FetchError("missing_redirect")
                url = public_url(url.join(URL(location)))
                continue
            if response.status != 200:
                raise FetchError(f"http_{response.status}")
            kind = response.content_type
            limits = {"text/html": 512 * 1024, "application/xhtml+xml": 512 * 1024,
                      "application/pdf": 5 * 1024 * 1024,
                      "application/octet-stream": 5 * 1024 * 1024}
            if kind not in limits:
                raise FetchError("unsupported_content")
            charset = response.charset if kind in ("text/html", "application/xhtml+xml") else None
            return str(url), kind, charset, await read_limited(response, limits[kind])
    raise FetchError("too_many_redirects")
