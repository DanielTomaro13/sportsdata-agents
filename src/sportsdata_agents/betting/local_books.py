"""Local bookmaker calls used only when sportsdata-mcp does not yet expose the tool.

Credentials come from the environment, never from this repository and never from
MarketMover. Login, Kasada, Turnstile and captcha challenges are not implemented:
if a book wants its own login page, the owner supplies a session token obtained
there. Missing credentials fail closed.

Placement is never retried. A timeout is an unknown outcome, not a miss.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx

#: Env vars holding a session the owner already obtained. Names only — no values.
TOKEN_ENV = {
    "pointsbet": "POINTSBET_ACCESS_TOKEN",
    "betr": "BETR_SESSION_ID",
    "dabble": "DABBLE_ACCESS_TOKEN",
    "palmerbet": "PALMERBET_ACCESS_TOKEN",
    "picklebet": "PICKLEBET_ACCESS_TOKEN",
    "betfair": "BETFAIR_SESSION_TOKEN",
}

APP_KEY_ENV = {
    "betfair": "BETFAIR_APP_KEY",
}


class LocalBookError(RuntimeError):
    """The local adapter cannot run — missing credential, unknown action, or HTTP failure."""


def token_for(book: str) -> str | None:
    name = TOKEN_ENV.get(book)
    if not name:
        return None
    value = os.environ.get(name, "").strip()
    return value or None


def has_local_session(book: str) -> bool:
    if book == "betfair":
        return bool(token_for("betfair") and os.environ.get(APP_KEY_ENV["betfair"], "").strip())
    return token_for(book) is not None


def _headers(book: str) -> dict[str, str]:
    token = token_for(book)
    if not token:
        raise LocalBookError(
            f"{book} local adapter needs {TOKEN_ENV.get(book, 'a session token')} "
            "in the environment — login stays on the book's own page"
        )
    if book == "betr":
        return {"X-ss-id": token, "Content-Type": "application/json", "Accept": "application/json"}
    if book == "betfair":
        app_key = os.environ.get(APP_KEY_ENV["betfair"], "").strip()
        if not app_key:
            raise LocalBookError("betfair local adapter needs BETFAIR_APP_KEY")
        return {
            "X-Authentication": token,
            "X-Application": app_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if book == "palmerbet":
        headers["Api-Version"] = "2.0"
    if book == "picklebet":
        headers["x-deviceid"] = os.environ.get("PICKLEBET_DEVICE_ID", str(uuid.uuid4()))
    return headers


async def _request(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    json: Any = None,
    params: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
) -> Any:
    own = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        response = await http.request(method, url, headers=headers, json=json, params=params)
    finally:
        if own:
            await http.aclose()
    try:
        body = response.json()
    except Exception:
        body = {"raw": response.text, "status_code": response.status_code}
    if response.status_code >= 400:
        raise LocalBookError(f"{method} {url} -> {response.status_code}: {body}")
    if isinstance(body, dict):
        body.setdefault("status_code", response.status_code)
    return body


async def local_call(
    book: str,
    action: str,
    *,
    client: httpx.AsyncClient | None = None,
    **kwargs: Any,
) -> Any:
    """Run one account action against the book's public API using an env session."""
    headers = _headers(book)
    if book == "pointsbet":
        return await _pointsbet(action, headers, client, **kwargs)
    if book == "betr":
        return await _betr(action, headers, client, **kwargs)
    if book == "dabble":
        return await _dabble(action, headers, client, **kwargs)
    if book == "palmerbet":
        return await _palmerbet(action, headers, client, **kwargs)
    if book == "picklebet":
        return await _picklebet(action, headers, client, **kwargs)
    if book == "betfair":
        return await _betfair(action, headers, client, **kwargs)
    raise LocalBookError(f"no local adapter for {book!r}")


async def _pointsbet(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    base = "https://api.au.pointsbet.com"
    if action == "place":
        body = dict(kw.get("payload") or kw)
        body.setdefault("channelId", "web")
        body.setdefault("acceptPriceChangeStatus", "Manual")
        return await _request("POST", f"{base}/api/betting/v1/bets", headers=headers, json=body, client=client)
    if action == "cashout":
        from .approval import unverified_cashout_allowed
        if not unverified_cashout_allowed():
            raise LocalBookError(
                "pointsbet cash-out execution is unverified and off by default"
            )
        return await _request(
            "POST", f"{base}/api/betting/cash-out-bet", headers=headers,
            json=kw.get("payload") or kw, client=client,
        )
    if action == "balance":
        return await _request("GET", f"{base}/api/v2/accounts/user/summary", headers=headers, client=client)
    if action in {"history", "open_bets"}:
        return await _request("GET", f"{base}/api/bethistory/v2/pendingbets", headers=headers, client=client)
    if action == "sgm":
        return await _request(
            "POST", f"{base}/api/v2/sgm/price", headers=headers,
            json=kw.get("payload") or kw, client=client,
        )
    raise LocalBookError(f"pointsbet has no local action {action!r}")


async def _betr(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    base = "https://web20-api.bluebet.com.au"
    if action == "place":
        return await _request(
            "POST", f"{base}/SubmitBetslip", headers=headers,
            json=kw.get("payload") or kw, client=client,
        )
    if action == "cashout":
        from .approval import unverified_cashout_allowed
        if not unverified_cashout_allowed():
            raise LocalBookError(
                "betr cash-out execution is unverified and off by default"
            )
        return await _request(
            "POST", f"{base}/CashOutBet", headers=headers,
            json=kw.get("payload") or kw, client=client,
        )
    if action == "cashout_quote":
        return await _request(
            "POST", f"{base}/CashOutBetValue", headers=headers,
            json=kw.get("payload") or kw, client=client,
        )
    if action == "balance":
        return await _request("GET", f"{base}/UserHeaderV2", headers=headers, client=client)
    if action in {"history", "open_bets"}:
        payload = kw.get("payload") or {
            "Criteria": {"IncludesPending": True, "IncludesAll": True, "PageNumber": 1}
        }
        return await _request("POST", f"{base}/BettingHistory", headers=headers, json=payload, client=client)
    raise LocalBookError(f"betr has no local action {action!r}")


async def _dabble(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    base = "https://api.dabble.com.au"
    if action == "place":
        body = dict(kw.get("payload") or kw)
        body.setdefault("validateOnly", False)
        body.setdefault("bettingChannel", "ios")
        return await _request("POST", f"{base}/bets", headers=headers, json=body, client=client)
    if action == "validate":
        body = dict(kw.get("payload") or kw)
        body["validateOnly"] = True
        return await _request("POST", f"{base}/bets", headers=headers, json=body, client=client)
    if action in {"history", "open_bets", "balance"}:
        path = "/user/balance" if action == "balance" else "/bets"
        return await _request("GET", f"{base}{path}", headers=headers, client=client)
    raise LocalBookError(f"dabble has no local action {action!r}")


async def _palmerbet(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    base = "https://accounting-03.palmerbet.online"
    params = {"channel": "website"}
    if action == "place":
        return await _request(
            "POST", f"{base}/bets", headers=headers, params=params,
            json=kw.get("payload") or kw, client=client,
        )
    if action == "cashout":
        from .approval import unverified_cashout_allowed
        if not unverified_cashout_allowed():
            raise LocalBookError(
                "palmerbet cash-out execution is unverified and off by default"
            )
        bet_id = kw.get("bet_id") or (kw.get("payload") or {}).get("bet_id")
        if not bet_id:
            raise LocalBookError("palmerbet cash-out needs bet_id")
        return await _request(
            "POST", f"{base}/bets/{bet_id}/cashout", headers=headers, params=params,
            json=kw.get("payload") or {}, client=client,
        )
    if action == "balance":
        return await _request("GET", f"{base}/accounts/user", headers=headers, params=params, client=client)
    if action in {"history", "open_bets"}:
        return await _request("GET", f"{base}/bets", headers=headers, params=params, client=client)
    raise LocalBookError(f"palmerbet has no local action {action!r}")


async def _picklebet(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    base = "https://api.skrilla.com/application"
    if action == "place":
        body = dict(kw.get("payload") or kw)
        body.setdefault("currency", "AUD")
        body.setdefault("acceptOddsChanges", "NONE")
        body.setdefault("channel", "web")
        return await _request(
            "POST", f"{base}/messages/betting-submit-slip", headers=headers, json=body, client=client,
        )
    if action in {"history", "open_bets"}:
        return await _request(
            "GET", f"{base}/entries/historical/", headers=headers,
            params={"limit": kw.get("limit", 20)}, client=client,
        )
    if action == "balance":
        uid = os.environ.get("PICKLEBET_USER_ID", "").strip()
        if not uid:
            raise LocalBookError("picklebet balance needs PICKLEBET_USER_ID")
        url = (
            "https://firestore.googleapis.com/v1/projects/skrilla-c517f/"
            f"databases/skrilla-sydney/documents/users/{uid}/accountBalances/AUD"
        )
        return await _request("GET", url, headers=headers, client=client)
    raise LocalBookError(f"picklebet has no local action {action!r}")


async def _betfair(action: str, headers: dict[str, str], client: httpx.AsyncClient | None, **kw: Any) -> Any:
    url = "https://api.betfair.com.au/exchange/betting/json-rpc/v1"
    method_map = {
        "place": "SportsAPING/v1.0/placeOrders",
        "lay": "SportsAPING/v1.0/placeOrders",
        "cancel": "SportsAPING/v1.0/cancelOrders",
        "open_bets": "SportsAPING/v1.0/listCurrentOrders",
        "history": "SportsAPING/v1.0/listClearedOrders",
    }
    if action == "balance":
        funds = "https://api.betfair.com.au/exchange/account/json-rpc/v1"
        payload = {
            "jsonrpc": "2.0",
            "method": "AccountAPING/v1.0/getAccountFunds",
            "params": {},
            "id": 1,
        }
        return await _request("POST", funds, headers=headers, json=payload, client=client)
    rpc = method_map.get(action)
    if not rpc:
        raise LocalBookError(f"betfair has no local action {action!r}")
    params = dict(kw.get("payload") or kw)
    if action in {"place", "lay"}:
        params.setdefault("customerRef", uuid.uuid4().hex[:32])
        instructions = params.get("instructions") or params.get("placeInstructions")
        if action == "lay" and instructions:
            for row in instructions:
                row["side"] = "LAY"
        params.setdefault("instructions", instructions or [])
    payload = {"jsonrpc": "2.0", "method": rpc, "params": params, "id": 1}
    return await _request("POST", url, headers=headers, json=payload, client=client)
