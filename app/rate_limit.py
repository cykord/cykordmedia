"""Rolling request budgets for the single-worker Phase 01 API."""

import math
import time
from collections import OrderedDict, deque
from collections.abc import Mapping
from ipaddress import IPv6Address, ip_address
from threading import Lock

from flask import Flask, request
from werkzeug.exceptions import TooManyRequests

WINDOW = 60
DEFAULTS = {"health": 120, "identity.me": 60, "identity.logout": 10, "other": 60}


class Budget:
    """Only admitted requests occupy space. Never evict a live client's quota."""

    def __init__(self, limit: int, capacity: int = 4096) -> None:
        self.limit = limit
        self.capacity = capacity
        self.lock = Lock()
        self.clients: OrderedDict[str, deque[float]] = OrderedDict()

    def retry_after(self, client: str) -> int:
        with self.lock:
            now = time.monotonic()
            cutoff = now - WINDOW
            while self.clients and next(iter(self.clients.values()))[-1] <= cutoff:
                self.clients.popitem(last=False)
            if client not in self.clients and len(self.clients) >= self.capacity:
                oldest = next(iter(self.clients.values()))
                return max(1, math.ceil(oldest[-1] - cutoff))
            hits = self.clients.setdefault(client, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, math.ceil(hits[0] - cutoff))
            hits.append(now)
            self.clients.move_to_end(client)
            return 0


def client_ip(digitalocean: bool) -> str:
    # Enable only behind an exclusive App Platform ingress that replaces this header.
    candidates = [request.remote_addr]
    if digitalocean:
        candidates.insert(0, request.headers.get("DO-Connecting-IP"))
    for value in candidates:
        if not value or "%" in value or len(value) > 45:
            continue
        try:
            address = ip_address(value)
        except ValueError:
            continue
        if isinstance(address, IPv6Address) and address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(address)
    return "unknown"


def install(app: Flask, settings: Mapping[str, str]) -> None:
    source = settings.get("RATE_LIMIT_SOURCE", "peer")
    if source not in {"peer", "digitalocean"}:
        raise ValueError("Invalid RATE_LIMIT_SOURCE")
    budgets = {name: Budget(limit) for name, limit in DEFAULTS.items()}

    @app.before_request
    def enforce_budget() -> None:
        if request.path != "/api/v1" and not request.path.startswith("/api/v1/"):
            return
        budget = budgets.get(request.endpoint or "", budgets["other"])
        delay = budget.retry_after(client_ip(source == "digitalocean"))
        if delay:
            raise TooManyRequests(retry_after=delay)
