"""Hermes native runtime acceptance using a MOCK provider behind guarded loopback.

This checks the full SessionDB import -> AIAgent -> local HTTP gateway ->
Hermes persist -> OWL export pipeline. Zero external network model calls.
"""
import json
import sys

from interop.hermes_live_real_provider_e2e import (
    MODEL, run, verify_native_result,
)
from workledger.openrouter_probe import KEY_ENDPOINT, INFERENCE_ENDPOINT


def transport(method, url, key, body=None):
    if key != "sk-or-synthetic-only-never-production":
        raise ValueError("unexpected acceptance key")
    if method == "GET" and url == KEY_ENDPOINT:
        return {"data": {
            "limit": 50.0,
            "limit_remaining": 49.0,
            "limit_reset": "monthly",
            "is_management_key": False,
            "is_provisioning_key": False,
            "include_byok_in_limit": True,
        }}
    if method != "POST" or url != INFERENCE_ENDPOINT or (
        not isinstance(body, dict) or body.get("model") != MODEL
    ):
        raise ValueError("unapproved mock provider request")
    return {
        "id": "owl-native-guarded-test-only",
        "model": MODEL,
        "choices": [{
            "index": 0, "finish_reason": "stop",
            "message": {
                "role": "assistant",
                "content": (
                    "Synthetic security regression: reject a task title "
                    "containing control characters and verify it remains "
                    "escaped after local database round-trip."
                ),
            },
        }],
        "usage": {
            "cost": 0.0001,
            "prompt_tokens": 120,
            "completion_tokens": 26,
        },
    }


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: mock_acceptance.py VERIFIED_CHAIN NEW_RESULT_DIR")
    result = run(sys.argv[1], key="sk-or-synthetic-only-never-production",
                 transport=transport, result_directory=sys.argv[2],
                 mock_transport=True)
    proof = verify_native_result(sys.argv[2], sys.argv[1], allow_mock=True)
    if result["result_messages"] != 8 or proof["messages"] != 8:
        raise ValueError("native mock did not continue complete OWL history")
    print(json.dumps({
        "status": "MOCK_ONLY_NATIVE_HERMES_THIRD_TURN_PASS",
        "hermes_engine_executed": True,
        "model_response_source": "in-process mock transport",
        "external_paid_calls": 0,
        "messages": 8,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
