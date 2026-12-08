"""Fail-closed, offline request/response adapters for three public AI API shapes.

No SDK, API key, HTTP client, network call or tool execution is used here.
This module maps only *plain text* OWL envelopes. Unsupported structured
content must be handled by a separate explicit adapter, never silently lost.
"""
from copy import deepcopy
import re

from .envelope import validate_envelope
from .portable import canonical, digest

PROVIDERS = frozenset({"openai", "openrouter", "anthropic", "gemini"})
MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/+\-]{0,127}$")
GOAL_PREFIX = "Continue this OWL task:\n"


def _validate_model(model, provider):
    if not isinstance(model, str) or not MODEL.fullmatch(model):
        raise ValueError("invalid model identifier")
    if provider == "gemini" and "/" in model:
        raise ValueError("Gemini model must be an unqualified identifier")


def _text_messages(envelope, provider):
    validate_envelope(envelope)
    if envelope["tool_events"] or envelope["attachments"]:
        raise ValueError("tool events and attachments require explicit non-text adapters")
    turns = []
    system = None
    seen_dialogue = False
    for item in envelope["messages"]:
        if "extensions" in item:
            raise ValueError("message extensions require explicit non-text adapters")
        role, content = item["role"], item["content"]
        if not content.strip():
            raise ValueError("empty message not supported by text-only adapter")
        if role == "tool":
            raise ValueError("tool messages require explicit tool-call mapping")
        if role in ("system", "developer"):
            if seen_dialogue:
                raise ValueError("late system/developer messages require explicit ordering policy")
            if role == "developer" and provider not in ("openai", "openrouter"):
                raise ValueError("developer role cannot be losslessly mapped to this provider")
            if provider in ("anthropic", "gemini"):
                if system is not None:
                    raise ValueError("multiple system instructions require explicit policy")
                system = content
            else:
                turns.append({"role": role, "content": content})
        else:
            seen_dialogue = True
            if provider in ("anthropic", "gemini") and turns and turns[-1]["role"] == role:
                raise ValueError("consecutive same-role turns require explicit grouping")
            turns.append({"role": role, "content": content})
    if provider in ("anthropic", "gemini") and turns and turns[0]["role"] != "user":
        raise ValueError("first dialogue turn must be user for this adapter")
    # Avoid consecutive user turns: append the goal to the last user text
    # in the *request only*. The original OWL envelope remains unchanged.
    if turns and turns[-1]["role"] == "user":
        turns[-1] = {"role": "user", "content": turns[-1]["content"] + "\n\n" +GOAL_PREFIX + envelope["goal"]}
    else:
        turns.append({"role": "user", "content": GOAL_PREFIX + envelope["goal"]})
    return turns, system


def build_request(envelope, provider, model, *, max_output_tokens=256):
    """Build an inert provider-native JSON request body; never transmit it."""
    if provider not in PROVIDERS:
        raise ValueError("unsupported provider")
    _validate_model(model, provider)
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 2048:
        raise ValueError("max_output_tokens must be an integer between 1 and 2048")
    turns, system = _text_messages(envelope, provider)
    if provider == "openai":
        endpoint = "/v1/chat/completions"
        body = {"model": model, "messages": turns, "max_completion_tokens": max_output_tokens}
    elif provider == "openrouter":
        endpoint = "/api/v1/chat/completions"
        body = {"model": model, "messages": turns, "max_tokens": max_output_tokens}
    elif provider == "anthropic":
        endpoint = "/v1/messages"
        body = {"model": model, "max_tokens": max_output_tokens, "messages": turns}
        if system is not None:
            body["system"] = system
    else:
        endpoint = "/v1beta/models/" + model + ":generateContent"
        body = {
            "contents": [
                {"role": "model" if turn["role"] == "assistant" else "user",
                 "parts": [{"text": turn["content"]}]}
                for turn in turns
            ],
            "generationConfig": {"maxOutputTokens": max_output_tokens},
        }
        if system is not None:
            body["systemInstruction"] = {"parts": [{"text": system}]}
    canonical(body)
    return {
        "provider": provider, "endpoint": endpoint, "body": body,
        "envelope_sha256": digest(canonical(envelope)),
        "network_permitted": False, "tool_replay_permitted": False,
    }


def parse_supplied_response(provider, response):
    """Read a caller-supplied response; never claim that inference occurred."""
    if provider not in PROVIDERS or not isinstance(response, dict):
        raise ValueError("unsupported provider or response")
    canonical(response)
    if provider in ("openai", "openrouter"):
        choices = response.get("choices")
        if not isinstance(choices, list) or len(choices) != 1:
            raise ValueError("expected exactly one response choice")
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            raise ValueError("incomplete or unsupported completion")
        message = choice.get("message")
        if (not isinstance(message, dict) or message.get("role") != "assistant" or
                set(message) - {"role", "content", "tool_calls", "function_call", "refusal", "annotations", "reasoning", "reasoning_details", "audio"} or
                message.get("reasoning") or message.get("reasoning_details") or message.get("audio") or
                message.get("tool_calls") or message.get("function_call") or
                message.get("refusal") or message.get("annotations") or
                not isinstance(message.get("content"), str)):
            raise ValueError("unsupported assistant content or tool call")
        text = message["content"]
        usage = response.get("usage")
    elif provider == "anthropic":
        blocks = response.get("content")
        if (response.get("stop_reason") != "end_turn" or not isinstance(blocks, list) or
                not blocks or any(not isinstance(b, dict) or set(b) != {"type", "text"} or
                                  b.get("type") != "text" or
                                  not isinstance(b.get("text"), str) for b in blocks)):
            raise ValueError("unsupported Anthropic response blocks or stop reason")
        text = "".join(b["text"] for b in blocks)
        usage = response.get("usage")
    else:
        candidates = response.get("candidates")
        if not isinstance(candidates, list) or len(candidates) != 1:
            raise ValueError("expected one Gemini candidate")
        candidate = candidates[0]
        if (not isinstance(candidate, dict) or candidate.get("finishReason") != "STOP" or
                set(candidate) - {"finishReason", "content", "index", "safetyRatings"}):
            raise ValueError("incomplete or blocked Gemini candidate")
        content = candidate.get("content")
        if (not isinstance(content, dict) or set(content) != {"role", "parts"} or
                content.get("role") != "model"):
            raise ValueError("unsupported Gemini content")
        parts = content.get("parts")
        if (not isinstance(parts, list) or not parts or
                any(not isinstance(p, dict) or set(p) != {"text"} or
                    not isinstance(p["text"], str) for p in parts)):
            raise ValueError("non-text Gemini response")
        text = "".join(p["text"] for p in parts)
        usage = response.get("usageMetadata")
    if not text.strip() or len(text) > 100000:
        raise ValueError("empty or oversized response text")
    if usage is not None and not isinstance(usage, dict):
        raise ValueError("invalid provider usage object")
    return {
        "provider": provider, "text": text,
        "provenance": "supplied-response-unverified",
        "response_sha256": digest(canonical(response)),
        "usage_reported_unverified": deepcopy(usage),
    }


def append_supplied_response(envelope, provider, response):
    """Continue an OWL transcript with a *supplied*, unverified text response.

    The explicit OWL goal becomes a user turn, so later provider requests can
    resume without guessing the missing prompt. The separate receipt must be
    retained by the caller; it is not proof of paid inference.
    """
    receipt = parse_supplied_response(provider, response)
    _text_messages(envelope, provider)
    updated = deepcopy(envelope)
    # When the source already ends in a user turn, the goal was attached to
    # that turn in the outbound request. Otherwise the outbound request used
    # a separate user turn; record that turn before the supplied answer.
    if updated["messages"] and updated["messages"][-1]["role"] == "user":
        # Persist exactly the prompt text that build_request transmitted.
        last = updated["messages"][-1]
        last["content"] = last["content"] + "\n\n" + GOAL_PREFIX + updated["goal"]
    else:
        updated["messages"].append({"role": "user", "content": GOAL_PREFIX + updated["goal"]})
    updated["messages"].append({"role": "assistant", "content": receipt["text"]})
    validate_envelope(updated)
    return {"envelope": updated, "receipt": receipt}
