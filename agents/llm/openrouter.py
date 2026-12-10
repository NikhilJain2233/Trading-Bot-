import json
import logging
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import config


logger = logging.getLogger(__name__)
OPENROUTER_CHAT_COMPLETIONS_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterError(RuntimeError):
    pass


class _OpenRouterHTTPError(OpenRouterError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _sanitize_message(message: str, secrets: tuple[str, ...]) -> str:
    sanitized = re.sub(r"(?i)bearer\s+\S+", "Bearer [redacted]", message)
    sanitized = re.sub(r"sk-or-v1-[A-Za-z0-9_-]+", "[redacted]", sanitized)
    for secret in secrets:
        if secret:
            sanitized = sanitized.replace(secret, "[redacted]")
    sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", sanitized)
    return " ".join(sanitized.split())[:300]


def _provider_error_message(body: bytes, secrets: tuple[str, ...]) -> str:
    try:
        result = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return ""

    error = result.get("error") if isinstance(result, dict) else None
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return _sanitize_message(message, secrets)
    return ""


def _http_error(
    status: int,
    body: bytes,
    secrets: tuple[str, ...],
) -> _OpenRouterHTTPError:
    provider_message = _provider_error_message(body, secrets)
    if status == 400:
        detail = provider_message or "Check the configured model and request."
        return _OpenRouterHTTPError(
            status,
            f"OpenRouter rejected the request (HTTP 400): {detail}",
        )
    if status == 401:
        return _OpenRouterHTTPError(
            status,
            "OpenRouter authentication failed (HTTP 401). "
            "Verify OPENROUTER_API_KEY belongs to an active OpenRouter account.",
        )
    if status == 429:
        return _OpenRouterHTTPError(
            status,
            "OpenRouter rate limit or usage limit reached (HTTP 429). "
            "Check your account limits and try again later.",
        )
    if status >= 500:
        return _OpenRouterHTTPError(
            status,
            f"OpenRouter is temporarily unavailable (HTTP {status}). Try again later.",
        )

    detail = f": {provider_message}" if provider_message else ""
    return _OpenRouterHTTPError(
        status,
        f"OpenRouter request failed (HTTP {status}){detail}",
    )


def _extract_text_content(content: object) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        text_parts = [
            part["text"]
            for part in content
            if isinstance(part, dict)
            and isinstance(part.get("text"), str)
        ]
        return "".join(text_parts).strip()
    return ""


def complete(system_prompt: str, user_prompt: str) -> str:
    api_key = config.OPENROUTER_API_KEY
    if not api_key or not api_key.strip():
        raise OpenRouterError(
            "OpenRouter is not configured. Set OPENROUTER_API_KEY in the project .env file."
        )

    model = config.OPENROUTER_MODEL
    if not model or not model.strip():
        raise OpenRouterError(
            "OpenRouter is not configured. Set OPENROUTER_MODEL to an available model."
        )
    model = model.strip()
    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "max_tokens": 400,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
    ).encode("utf-8")
    secret_key = api_key.strip()
    headers = {
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    if config.OPENROUTER_HTTP_REFERER:
        headers["HTTP-Referer"] = config.OPENROUTER_HTTP_REFERER
    if config.OPENROUTER_APP_TITLE:
        headers["X-Title"] = config.OPENROUTER_APP_TITLE

    request = Request(
        OPENROUTER_CHAT_COMPLETIONS_URL,
        data=payload,
        headers=headers,
        method="POST",
    )
    safe_values = (secret_key, system_prompt, user_prompt)
    started_at = time.monotonic()
    status = None
    finish_reason = "unknown"
    content_type = "unknown"
    refusal_present = False
    logger.info("OpenRouter request started model=%s", model)

    try:
        with urlopen(request, timeout=config.OPENROUTER_TIMEOUT_SECONDS) as response:
            status = response.getcode()
            body = response.read()
        if status != 200:
            raise _http_error(status, body, safe_values)

        try:
            result = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise OpenRouterError("OpenRouter returned invalid JSON.") from error

        try:
            choices = result["choices"]
            choice = choices[0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as error:
            raise OpenRouterError(
                "OpenRouter response did not contain an assistant message."
            ) from error
        if not isinstance(choice, dict) or not isinstance(message, dict):
            raise OpenRouterError(
                "OpenRouter response did not contain an assistant message."
            )

        finish_reason_value = choice.get("finish_reason")
        if isinstance(finish_reason_value, str) and finish_reason_value:
            finish_reason = _sanitize_message(finish_reason_value, safe_values)
        content = message.get("content")
        content_type = type(content).__name__
        refusal = message.get("refusal")
        refusal_present = isinstance(refusal, str) and bool(refusal.strip())
        text_content = _extract_text_content(content)
        if not text_content:
            if finish_reason == "length":
                raise OpenRouterError(
                    "The model reached its output limit before returning the strategy. "
                    "Try a non-reasoning model or increase its output-token limit."
                )
            if refusal_present:
                raise OpenRouterError(
                    "The model refused this request. Ask for a historical strategy "
                    "backtest, not personalized investment advice."
                )
            raise OpenRouterError(
                "OpenRouter returned no assistant text "
                f"(finish_reason={finish_reason}, content_type={content_type})."
            )
    except HTTPError as error:
        status = error.code
        try:
            body = error.read()
        except OSError:
            body = b""
        finally:
            error.close()
        failure = _http_error(status, body, safe_values)
        logger.warning(
            "OpenRouter request failed model=%s status=%s duration_ms=%.0f",
            model,
            status,
            (time.monotonic() - started_at) * 1000,
        )
        raise failure from None
    except _OpenRouterHTTPError as error:
        logger.warning(
            "OpenRouter request failed model=%s status=%s duration_ms=%.0f",
            model,
            error.status,
            (time.monotonic() - started_at) * 1000,
        )
        raise
    except (TimeoutError, socket.timeout):
        logger.warning(
            "OpenRouter request timed out model=%s duration_ms=%.0f",
            model,
            (time.monotonic() - started_at) * 1000,
        )
        raise OpenRouterError("OpenRouter request timed out. Try again.") from None
    except URLError as error:
        is_timeout = isinstance(error.reason, (TimeoutError, socket.timeout))
        logger.warning(
            "OpenRouter connection failed model=%s reason=%s duration_ms=%.0f",
            model,
            "timeout" if is_timeout else "network",
            (time.monotonic() - started_at) * 1000,
        )
        if is_timeout:
            raise OpenRouterError("OpenRouter request timed out. Try again.") from None
        raise OpenRouterError(
            "Could not connect to OpenRouter. Check the network and try again."
        ) from None
    except OpenRouterError:
        logger.warning(
            "OpenRouter response rejected model=%s status=%s finish_reason=%s "
            "content_type=%s refusal_present=%s duration_ms=%.0f",
            model,
            status,
            finish_reason,
            content_type,
            refusal_present,
            (time.monotonic() - started_at) * 1000,
        )
        raise
    except OSError:
        logger.warning(
            "OpenRouter network error model=%s duration_ms=%.0f",
            model,
            (time.monotonic() - started_at) * 1000,
        )
        raise OpenRouterError(
            "Could not connect to OpenRouter. Check the network and try again."
        ) from None

    logger.info(
        "OpenRouter request succeeded model=%s status=200 duration_ms=%.0f",
        model,
        (time.monotonic() - started_at) * 1000,
    )
    return text_content
