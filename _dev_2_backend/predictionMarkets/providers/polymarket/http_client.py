from main_app.log_text import log_message
import socket
import sys
import time
from typing import Any, Optional
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection as Urllib3HTTPConnection
from urllib3.connection import HTTPSConnection as Urllib3HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import (
    ConnectTimeoutError,
    LocationParseError,
    NameResolutionError,
    NewConnectionError,
)
from urllib3.poolmanager import PoolManager
from urllib3.util.connection import _set_socket_options
from urllib3.util.timeout import _DEFAULT_TIMEOUT

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n


def _create_ipv4_connection(
    address,
    timeout=_DEFAULT_TIMEOUT,
    source_address=None,
    socket_options=None,
) -> socket.socket:
    host, port = address
    if host.startswith("["):
        host = host.strip("[]")
    err = None

    try:
        host.encode("idna")
    except UnicodeError as exc:
        raise LocationParseError(f"'{host}', label empty or too long") from exc

    for result in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        address_family, socket_type, protocol, _, socket_address = result
        sock = None
        try:
            sock = socket.socket(address_family, socket_type, protocol)
            _set_socket_options(sock, socket_options)
            if timeout is not _DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(socket_address)
            err = None
            return sock
        except OSError as exc:
            err = exc
            if sock is not None:
                sock.close()

    if err is not None:
        raise err
    raise OSError("getaddrinfo returns an empty list")


class _IPv4HTTPConnection(Urllib3HTTPConnection):
    def _new_conn(self) -> socket.socket:
        try:
            sock = _create_ipv4_connection(
                (self._dns_host, self.port),
                self.timeout,
                source_address=self.source_address,
                socket_options=self.socket_options,
            )
        except socket.gaierror as exc:
            raise NameResolutionError(self.host, self, exc) from exc
        except socket.timeout as exc:
            raise ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out. (connect timeout={self.timeout})",
            ) from exc
        except OSError as exc:
            raise NewConnectionError(
                self,
                f"Failed to establish a new connection: {exc}",
            ) from exc

        sys.audit("http.client.connect", self, self.host, self.port)
        return sock


class _IPv4HTTPSConnection(Urllib3HTTPSConnection):
    _new_conn = _IPv4HTTPConnection._new_conn


class _IPv4HTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _IPv4HTTPConnection


class _IPv4HTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _IPv4HTTPSConnection


class _IPv4PoolManager(PoolManager):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pool_classes_by_scheme = {
            "http": _IPv4HTTPConnectionPool,
            "https": _IPv4HTTPSConnectionPool,
        }


class _IPv4HTTPAdapter(HTTPAdapter):
    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        self._pool_connections = connections
        self._pool_maxsize = maxsize
        self._pool_block = block
        self.poolmanager = _IPv4PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            **pool_kwargs,
        )


class PolymarketPublicHttpClient:
    def __init__(
        self,
        host: str,
        timeout_seconds: float = 10.0,
        connection_retries: int = 1,
        log_tag: str = "",
    ):
        self.host = str(host or "").rstrip("/")
        self.gamma_host = "https://gamma-api.polymarket.com"
        self.timeout_seconds = timeout_seconds
        self.connection_retries = max(0, int(connection_retries))
        self.log_tag = str(log_tag or "").strip()
        self.session = requests.Session()
        self.session.mount("http://", _IPv4HTTPAdapter())
        self.session.mount("https://", _IPv4HTTPAdapter())

    def _log(self, message: str) -> None:
        if not self.log_tag:
            return
        dlog(self.log_tag, message)

    def _format_url_label(self, url: str) -> str:
        parsed = urlparse(url)
        return f"{parsed.netloc}{parsed.path}"

    def _request_get(self, url: str, params: Optional[dict] = None) -> requests.Response:
        last_error = None
        for attempt_index in range(self.connection_retries + 1):
            attempt_number = attempt_index + 1
            started_at = time.perf_counter()
            try:
                response = self.session.get(
                    url,
                    params=params or {},
                    timeout=self.timeout_seconds,
                )
                self._log(
                    log_message(
                        'predictionmarkets_providers_polymarket_http_client.request_get_03',
                        f"{attempt_number}",
                        f"{self.connection_retries + 1}",
                        f"{self._format_url_label(url)}",
                        f"{response.status_code}",
                        f"{int((time.perf_counter() - started_at) * 1000)}",
                    )
                )
                return response
            except requests.ConnectionError as exc:
                last_error = exc
                self._log(
                    log_message(
                        'predictionmarkets_providers_polymarket_http_client.request_get_02',
                        f"{attempt_number}",
                        f"{self.connection_retries + 1}",
                        f"{self._format_url_label(url)}",
                        f"{int((time.perf_counter() - started_at) * 1000)}",
                        f"{type(exc).__name__}",
                    )
                )
                if attempt_index >= self.connection_retries:
                    raise
                time.sleep(0.25 * (attempt_index + 1))
            except requests.Timeout as exc:
                self._log(
                    log_message(
                        'predictionmarkets_providers_polymarket_http_client.request_get_01',
                        f"{attempt_number}",
                        f"{self.connection_retries + 1}",
                        f"{self._format_url_label(url)}",
                        f"{int((time.perf_counter() - started_at) * 1000)}",
                        f"{type(exc).__name__}",
                    )
                )
                raise
        raise last_error or RuntimeError(fi18n('ui.backend.text.http_client_request_get_004'))

    def _get_json(self, path: str, params: Optional[dict] = None) -> dict:
        response = self._request_get(
            f"{self.host}{path}",
            params=params or {},
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError(fi18n('ui.backend.text.http_client_get_json_001'))
        return payload

    def _get_gamma_json(self, path: str, params: Optional[dict] = None) -> dict:
        payload = self._get_gamma_payload(path, params)
        if not isinstance(payload, dict):
            raise ValueError(fi18n('ui.backend.text.http_client_get_gamma_json_001'))
        return payload

    def _get_gamma_list(self, path: str, params: Optional[dict] = None) -> list:
        payload = self._get_gamma_payload(path, params)
        if not isinstance(payload, list):
            raise ValueError(fi18n('ui.backend.text.http_client_get_gamma_list_001'))
        return payload

    def _get_gamma_payload(self, path: str, params: Optional[dict] = None) -> Any:
        response = self._request_get(
            f"{self.gamma_host}{path}",
            params=params or {},
        )
        response.raise_for_status()
        return response.json()

    def _get_data_json(self, path: str, params: Optional[dict] = None):
        query = dict(params or {})
        rows = []
        seen_cursors = set()
        while True:
            response = self._request_get(
                f"https://data-api.polymarket.com/v2{path}",
                params=query,
            )
            response.raise_for_status()
            payload = response.json()
            data = payload["data"]
            if "pagination" not in payload:
                return data
            rows.extend(data or [])
            cursor = payload["pagination"]["next_cursor"]
            if cursor is None:
                return rows
            if cursor in seen_cursors:
                raise ValueError(fi18n("ui.backend.text.pm_data_cursor_repeated"))
            seen_cursors.add(cursor)
            query["cursor"] = cursor

    def get_order_book(self, token_id: str) -> dict:
        return self._get_json("/book", {"token_id": token_id})

    def get_midpoint(self, token_id: str) -> dict:
        return self._get_json("/midpoint", {"token_id": token_id})

    def get_last_trade_price(self, token_id: str) -> dict:
        return self._get_json("/last-trade-price", {"token_id": token_id})

    def get_market_by_slug(self, market_slug: str) -> dict:
        return self._get_gamma_json(f"/markets/slug/{market_slug}")

    def get_event_by_slug(self, event_slug: str) -> dict:
        return self._get_gamma_json(f"/events/slug/{event_slug}")

    def get_market_by_token_id(self, token_id: str) -> list:
        return self._get_gamma_list("/markets", {"clob_token_ids": token_id})

    def get_user_positions(self, user_address: str, market: Optional[str] = None):
        params = {"user": user_address}
        market_text = str(market or "").strip()
        if market_text:
            params["condition"] = market_text
        return self._get_data_json("/positions", params)

    def get_user_closed_positions(self, user_address: str):
        return self._get_data_json("/positions", {"user": user_address, "status": "CLOSED"})

    def get_user_value(self, user_address: str):
        return self._get_data_json("/value", {"user": user_address})
