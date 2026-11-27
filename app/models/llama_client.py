import aiohttp


class LlamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: int = 180,
    ):
        self.base_url = (
            base_url or __import__("os").getenv(
                "ODYSSEUS_MODEL_URL", "http://127.0.0.1:8080"
            )
        ).rstrip("/")
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 600,
        response_format: dict | None = None,
    ) -> str:
        url = f"{self.base_url}/v1/chat/completions"

        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if response_format is not None:
            payload["response_format"] = response_format

        async with aiohttp.ClientSession(
            timeout=self.timeout
        ) as session:
            async with session.post(url, json=payload) as response:
                response.raise_for_status()
                result = await response.json()

        return result["choices"][0]["message"]["content"]
