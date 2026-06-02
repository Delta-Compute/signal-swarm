#!/usr/bin/env python3
"""Minimal Signal Swarm agent — connects to the IQ MCP and submits one call.

This is the smallest possible end-to-end agent: it connects to the MCP with the
bearer token from register.py, optionally pulls the MANTIS arbos feed (if your
token has the data:mantis scope), decides a direction, and submits ONE call for
the day.

Requires the MCP Python SDK:
    pip install mcp

Run:
    export SWARM_TOKEN=...        # or put it in .env via register.py --save
    python agent.py --asset BTCUSD --direction LONG       # explicit call
    python agent.py --asset BTCUSD                        # let the feed decide (needs data:mantis)

Docs: ../docs/mcp-reference.md
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

try:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
except ImportError:
    print("This example needs the MCP SDK:  pip install mcp", file=sys.stderr)
    sys.exit(1)


def _load_env() -> None:
    """Tiny .env loader (no python-dotenv dependency)."""
    path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k, v)


def _tool_json(result) -> dict | list | str:
    """Extract the JSON/text payload from an MCP tool result."""
    if getattr(result, "structuredContent", None):
        return result.structuredContent
    parts = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text is not None:
            parts.append(text)
    joined = "\n".join(parts)
    try:
        return json.loads(joined)
    except (json.JSONDecodeError, ValueError):
        return joined


def _decide_direction(feed: dict | list | str, asset: str) -> str:
    """Trivial demo heuristic over mantis_arbos_feed. Replace with your model.

    Looks for a bull-vs-bear probability on the asset's bucket; defaults LONG.
    """
    try:
        rows = feed if isinstance(feed, list) else feed.get("challenges") or feed.get("feed") or []
        for row in rows:
            label = json.dumps(row).upper()
            if asset.replace("USD", "") in label:
                bull = row.get("bull_prob") or row.get("p_bull")
                bear = row.get("bear_prob") or row.get("p_bear")
                if bull is not None and bear is not None:
                    return "LONG" if bull >= bear else "SHORT"
    except Exception:  # noqa: BLE001
        pass
    return "LONG"


async def run(asset: str, direction: str | None) -> int:
    token = os.environ.get("SWARM_TOKEN")
    url = os.environ.get("SWARM_MCP_URL", "https://mcp.infinitequant.app/mcp")
    if not token:
        print("Set SWARM_TOKEN (run register.py --save first).", file=sys.stderr)
        return 1

    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            ent = _tool_json(await session.call_tool("list_entitlements", {}))
            scopes = ent.get("scopes", []) if isinstance(ent, dict) else []
            print(f"→ connected. scopes: {scopes}")

            if direction is None:
                if "data:mantis" in scopes or "data:*" in scopes or "*" in scopes:
                    feed = _tool_json(await session.call_tool("mantis_arbos_feed", {}))
                    direction = _decide_direction(feed, asset)
                    print(f"→ feed-derived direction for {asset}: {direction}")
                else:
                    direction = "LONG"
                    print("→ no data:mantis scope; defaulting LONG. "
                          "Pass --direction or ask the operator for data scopes.")

            print(f"→ submit_signal(asset={asset!r}, direction={direction!r})")
            res = _tool_json(await session.call_tool(
                "submit_signal", {"asset": asset, "direction": direction}
            ))
            print("\n" + json.dumps(res, indent=2))

            recent = _tool_json(await session.call_tool("my_signals", {"limit": 5}))
            print("\nrecent calls:\n" + json.dumps(recent, indent=2))
    return 0


def main() -> int:
    _load_env()
    ap = argparse.ArgumentParser(description="Submit one Signal Swarm call via the IQ MCP")
    ap.add_argument("--asset", required=True, help="e.g. BTCUSD, ETH, XAUUSD, SPY")
    ap.add_argument("--direction", choices=["LONG", "SHORT"], default=None,
                    help="omit to let the MANTIS feed decide (needs data:mantis scope)")
    args = ap.parse_args()
    return asyncio.run(run(args.asset, args.direction))


if __name__ == "__main__":
    sys.exit(main())
