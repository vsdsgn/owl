"""Restricted OpenRouter HTTPS transport used only after an explicit opt-in.

Fixed TLS host/paths, no proxy, redirects, streaming or automatic retry.
Do not log keys or raw HTTP exception bodies.
"""
import ssl
import urllib.error
import urllib.request

from .portable import canonical, _decode

KEY_URL = "https://openrouter.ai/api/v1/key"
CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_HTTP_BYTES = 64 * 1024
MAX_REQUEST_BYTES = 16 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ValueError("provider redirects forbidden")


def openrouter_https(method, url, key, body=None):
    if (method, url) not in (("GET", KEY_URL), ("POST", CHAT_URL)):
        raise ValueError("unapproved network destination")
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("dedicated OpenRouter API key required")
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    data = None
    if method == "POST":
        if not isinstance(body, dict):
            raise ValueError("invalid OpenRouter payload")
        data = canonical(body)
        if len(data) > MAX_REQUEST_BYTES:
            raise ValueError("network request exceeds 16 KiB safety bound")
        headers["Content-Type"] = "application/json"
    elif body is not None:
        raise ValueError("unexpected body on key preflight")
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        _NoRedirect(),
    )
    try:
        with opener.open(request, timeout=20 if method == "POST" else 10) as reply:
            raw = reply.read(MAX_HTTP_BYTES + 1)
            if reply.status != 200 or len(raw) > MAX_HTTP_BYTES:
                raise ValueError("provider response failed size/status policy")
    except urllib.error.HTTPError as exc:
        raise RuntimeError("OpenRouter HTTP " + str(exc.code)) from None
    except urllib.error.URLError:
        raise RuntimeError("OpenRouter transport failed; outcome may be unknown") from None
    result = _decode(raw)
    if not isinstance(result, dict):
        raise ValueError("provider returned non-object JSON")
    return result
