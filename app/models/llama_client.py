import asyncio
import os

import aiohttp


class LlamaServerError(RuntimeError):
    """The model server rejected a request; carries its error body."""

    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"Model server returned HTTP {status}: {body[:1500]}")

    @property
    def is_context_overflow(self) -> bool:
        text = self.body.lower()
        return self.status == 400 and (
            "context" in text or "too large" in text or "n_ctx" in text
        )


def _default_timeout() -> int:
    try:
        return max(30, int(os.getenv("ODYSSEUS_MODEL_TIMEOUT", "600")))
    except ValueError:
        return 600


class LlamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: int | None = None,
    ):
        if timeout is None:
            timeout = _default_timeout()
        self.base_url = (
            base_url or __import__("os").getenv(
                "ODYSSEUS_MODEL_URL", "http://127.0.0.1:8080"
            )
        ).rstrip("/")
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def chat_with_metadata(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 600,
        response_format: dict | None = None,
    ) -> dict:
        url = f"{self.base_url}/v1/chat/completions"

        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if response_format is not None:
            payload["response_format"] = response_format

        try:
            async with aiohttp.ClientSession(
                timeout=self.timeout
            ) as session:
                async with session.post(url, json=payload) as response:
                    if response.status >= 400:
                        raise LlamaServerError(
                            response.status, await response.text()
                        )
                    result = await response.json()
        except asyncio.TimeoutError as error:
            raise RuntimeError(
                f"Model request timed out after {self.timeout.total}s "
                f"({self.base_url}). Raise ODYSSEUS_MODEL_TIMEOUT or reduce "
                "the prompt size."
            ) from error
        except aiohttp.ClientConnectionError as error:
            raise RuntimeError(
                f"Could not reach the model server at {self.base_url}: "
                f"{error}. Is it running (scripts/model-start.sh)?"
            ) from error

        choice = result["choices"][0]

        return {
            "content": choice["message"]["content"],
            "finish_reason": choice.get("finish_reason"),
            "usage": result.get("usage"),
        }

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 600,
        response_format: dict | None = None,
    ) -> str:
        result = await self.chat_with_metadata(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )
        return result["content"]
