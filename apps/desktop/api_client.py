import os

import httpx


def api_origin() -> str:
    url = httpx.URL(os.getenv("CYKORD_API_ORIGIN", "http://127.0.0.1:5187"))
    local = url.scheme == "http" and url.host in {"127.0.0.1", "::1"}
    if (
        not url.host
        or url.userinfo
        or url.path != "/"
        or url.query
        or url.fragment
        or (url.scheme != "https" and not local)
    ):
        raise ValueError("Use an HTTPS origin or loopback HTTP")
    return str(url).rstrip("/")


def check_health(origin: str) -> str:
    try:
        response = httpx.get(f"{origin}/api/v1/health", timeout=4.0, trust_env=False)
        response.raise_for_status()
        if response.json() == {"status": "ok"}:
            return "Connected"
        return "Unexpected response"
    except httpx.TimeoutException:
        return "Timed out"
    except httpx.HTTPStatusError:
        return "Service unavailable"
    except httpx.RequestError:
        return "Offline"
    except ValueError:
        return "Unexpected response"
