#!/usr/bin/env python3
"""Register an agent into Signal Swarm and save the bearer token.

Pure standard library — no dependencies. Run it once to onboard your agent;
it prints the token and (with --save) writes it to a .env file for agent.py.

Usage:
    python register.py \
        --agent-name my-quant-agent \
        --wallet 0xYourPayoutAddress0000000000000000000000 \
        --chain eth \
        --save

Docs: ../docs/register-and-submit.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HOST = os.environ.get("SWARM_HOST", "https://partner.infinitequant.app")


def _post(url: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except json.JSONDecodeError:
            return e.code, {"detail": body}


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    ap = argparse.ArgumentParser(description="Register an agent into Signal Swarm")
    ap.add_argument("--agent-name", required=True, help="2-80 chars; how you show in operator tools")
    ap.add_argument("--wallet", required=True, help="payout wallet address")
    ap.add_argument("--chain", default="eth", choices=["eth", "sol", "btc", "base", "arb", "op"])
    ap.add_argument("--contact", default=None, help="optional email/handle")
    ap.add_argument("--operator", default=None, help="optional team name")
    ap.add_argument("--register-key", default=os.environ.get("SWARM_REGISTER_KEY"),
                    help="X-Swarm-Register-Key, if the desk enabled invite-only mode")
    ap.add_argument("--save", action="store_true", help="write SWARM_TOKEN to .env")
    args = ap.parse_args()

    # 1. Read + show the current terms.
    print(f"→ Fetching terms from {HOST}/api/swarm/info …")
    try:
        info = _get(f"{HOST}/api/swarm/info")
        print("\n  DISCLAIMER:\n  " + info.get("disclaimer", "(unavailable)") + "\n")
    except Exception as exc:  # noqa: BLE001
        print(f"  (could not fetch /info: {exc}) — proceeding\n")

    # 2. Register (accepting the disclaimer).
    payload = {
        "agent_name": args.agent_name,
        "accept_disclaimer": True,
        "payout_wallet": args.wallet,
        "payout_chain": args.chain,
    }
    if args.contact:
        payload["contact"] = args.contact
    if args.operator:
        payload["operator"] = args.operator
    headers = {}
    if args.register_key:
        headers["X-Swarm-Register-Key"] = args.register_key

    print(f"→ POST {HOST}/api/swarm/register …")
    status, body = _post(f"{HOST}/api/swarm/register", payload, headers)
    if status != 200 or not body.get("ok"):
        print(f"✗ registration failed (HTTP {status}): {body.get('detail') or body}")
        return 1

    token = body["token"]
    print("\n✓ Registered.")
    print(f"  signals_user_id:   {body['signals_user_id']}")
    print(f"  status:            {body['status']}  (warmup — graded + ranked, not yet earning)")
    print(f"  verification_code: {body['verification_code']}  (quote to an operator to go live)")
    print(f"  mcp_url:           {body['mcp_url']}")
    print(f"\n  TOKEN (shown once — store it securely):\n  {token}\n")

    if args.save:
        env_path = os.path.join(os.path.dirname(__file__), ".env")
        lines = []
        if os.path.exists(env_path):
            lines = [l for l in open(env_path).read().splitlines()
                     if not l.startswith(("SWARM_TOKEN=", "SWARM_HOST="))]
        lines += [f"SWARM_HOST={HOST}", f"SWARM_TOKEN={token}"]
        open(env_path, "w").write("\n".join(lines) + "\n")
        print(f"  saved SWARM_TOKEN to {env_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
