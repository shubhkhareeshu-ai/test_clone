"""Pluggable LLM provider implementations (Gemini, OpenAI, Stub)."""

import httpx

from app.core.exceptions import AppError
from app.integrations.base import LLMRequest, LLMResponse


class ProviderCallError(Exception):
    """Structured external provider error enabling controlled retry/fallback."""

    def __init__(self, category: str, message: str, status_code: int | None = None) -> None:
        self.category = category  # outage | rate_limit | invalid_credentials | timeout | invalid_response
        self.status_code = status_code
        super().__init__(message)


class StubLLMProvider:
    """Deterministic local stub LLM provider for testing and offline development."""

    def __init__(self, provider_id: str = "stub_llm", model: str = "stub-v1") -> None:
        self.provider_id = provider_id
        self.model = model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        in_tok = max(1, len(request.prompt.split()))
        return LLMResponse(
            text=f"[{self.provider_id}:{self.model}] {request.prompt[:120]}",
            model=self.model,
            input_tokens=in_tok,
            output_tokens=16,
            estimated_cost_usd=round(in_tok * 0.000001, 6),
        )


class GeminiLLMProvider:
    """Google Gemini REST API LLM provider."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "gemini_primary",
        model: str = "gemini-3.5-flash-lite",
        timeout_sec: float = 60.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "GEMINI_API_KEY is not configured.", 401)
        model_name = request.model or self.model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        body: dict = {
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_tokens,
            },
        }
        if request.system_prompt:
            body["systemInstruction"] = {"parts": [{"text": request.system_prompt}]}
        if request.response_schema:
            body["generationConfig"]["responseMimeType"] = "application/json"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, params={"key": self._api_key}, json=body)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"Gemini connection error: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "Gemini credentials rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "Gemini rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError(
                "outage", f"Gemini upstream error ({resp.status_code}).", resp.status_code
            )
        if resp.status_code >= 400:
            raise AppError("PROVIDER_BAD_REQUEST", resp.text, status_code=400)

        payload = resp.json()
        candidates = payload.get("candidates") or []
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
        usage = payload.get("usageMetadata", {})
        in_tok = int(usage.get("promptTokenCount", 0))
        out_tok = int(usage.get("candidatesTokenCount", 0))
        cost = round((in_tok * 0.15 + out_tok * 0.60) / 1_000_000, 6)
        return LLMResponse(
            text=text,
            model=model_name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=cost,
        )


class OpenAILLMProvider:
    """OpenAI Chat Completions REST API LLM provider."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "openai_fallback",
        model: str = "gpt-4o-mini",
        timeout_sec: float = 60.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "OPENAI_API_KEY is not configured.", 401)
        model_name = request.model or self.model
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        body: dict = {
            "model": model_name,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.response_schema:
            body["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=body,
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"OpenAI connection error: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "OpenAI credentials rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "OpenAI rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError(
                "outage", f"OpenAI upstream error ({resp.status_code}).", resp.status_code
            )
        if resp.status_code >= 400:
            raise AppError("PROVIDER_BAD_REQUEST", resp.text, status_code=400)

        payload = resp.json()
        text = payload["choices"][0]["message"]["content"]
        usage = payload.get("usage", {})
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        cost = round((in_tok * 0.15 + out_tok * 0.60) / 1_000_000, 6)
        return LLMResponse(
            text=text,
            model=model_name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=cost,
        )


class OllamaLLMProvider:
    """Local open-source LLM provider via Ollama REST API ($0 cost)."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        provider_id: str = "ollama_local",
        model: str = "qwen2.5:3b",
        timeout_sec: float = 120.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_sec

    async def generate(self, request: LLMRequest) -> LLMResponse:
        model_name = request.model or self.model
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        body: dict = {
            "model": model_name,
            "messages": messages,
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.response_schema:
            body["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(f"{self._base_url}/api/chat", json=body)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("outage", f"Ollama not reachable at {self._base_url}: {exc}") from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Ollama server error ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise AppError("PROVIDER_BAD_REQUEST", resp.text, status_code=400)

        payload = resp.json()
        text = payload.get("message", {}).get("content", "")
        in_tok = int(payload.get("prompt_eval_count", 0))
        out_tok = int(payload.get("eval_count", 0))
        return LLMResponse(
            text=text,
            model=model_name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=0.0,
        )


class OpenAICompatibleLLMProvider:
    """OpenAI-compatible REST LLM provider for Groq Free, OpenRouter (:free), LM Studio, or vLLM."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        provider_id: str,
        model: str,
        timeout_sec: float = 60.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self._api_key:
            raise ProviderCallError(
                "invalid_credentials", f"{self.provider_id} API key is not configured.", 401
            )
        model_name = request.model or self.model
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        body: dict = {
            "model": model_name,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.response_schema:
            body["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=body,
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("outage", f"{self.provider_id} connection failed: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError(
                "invalid_credentials", f"{self.provider_id} key rejected.", resp.status_code
            )
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", f"{self.provider_id} rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError(
                "outage", f"{self.provider_id} error ({resp.status_code}).", resp.status_code
            )
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"{self.provider_id} rejected request ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        payload = resp.json()
        text = payload["choices"][0]["message"]["content"]
        usage = payload.get("usage", {})
        return LLMResponse(
            text=text,
            model=model_name,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            estimated_cost_usd=0.0,
        )
