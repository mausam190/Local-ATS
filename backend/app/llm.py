from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from json import dumps, loads
from os import environ
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx


class LLMUnavailable(RuntimeError):
    pass


class LLMProvider(Protocol):
    @property
    def model(self) -> str: ...

    @property
    def embedding_model(self) -> str: ...

    def chat(self, system: str, prompt: str) -> str: ...

    def extract(self, system: str, prompt: str) -> dict[str, Any]: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class DisabledProvider:
    model = "disabled"
    embedding_model = "disabled"

    def chat(self, system: str, prompt: str) -> str:
        raise LLMUnavailable("Language model disabled")

    def extract(self, system: str, prompt: str) -> dict[str, Any]:
        raise LLMUnavailable("Language model disabled")

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise LLMUnavailable("Embeddings disabled")


@dataclass(frozen=True)
class HTTPModelProvider:
    client: httpx.Client
    base_url: str
    model: str
    embedding_model: str
    ollama: bool
    api_key: str = ""

    def _post(self, path: str, data: dict[str, Any]) -> dict[str, Any]:
        endpoint = urlsplit(self.base_url)
        if endpoint.scheme != "https" and (
            endpoint.scheme != "http" or endpoint.hostname not in {"localhost", "127.0.0.1", "::1", "ollama"}
        ):
            raise LLMUnavailable("External model endpoints must use HTTPS")
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            response = self.client.post(
                self.base_url.rstrip("/") + path,
                json=data, headers=headers, follow_redirects=False,
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMUnavailable("Model endpoint could not complete a request") from exc
        if not isinstance(body, dict):
            raise LLMUnavailable("Model endpoint returned invalid JSON")
        return body

    def _chat(self, system: str, prompt: str, structured: bool) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        data: dict[str, Any] = {"model": self.model, "messages": messages, "stream": False}
        if structured:
            data.update({"format": "json"} if self.ollama else
                        {"response_format": {"type": "json_object"}})
        result = self._post("/api/chat" if self.ollama else "/chat/completions", data)
        try:
            message = result["message"] if self.ollama else result["choices"][0]["message"]
            content = message["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable("Model endpoint returned an invalid response") from exc
        if not isinstance(content, str):
            raise LLMUnavailable("Model endpoint returned no text")
        return content

    def chat(self, system: str, prompt: str) -> str:
        return self._chat(system, prompt, False)

    def extract(self, system: str, prompt: str) -> dict[str, Any]:
        raw = self._chat(system, prompt, True)
        try:
            result = loads(raw)
        except ValueError as exc:
            raise LLMUnavailable("Model did not return valid JSON") from exc
        if not isinstance(result, dict):
            raise LLMUnavailable("Model did not return a JSON object")
        return result

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.embedding_model:
            raise LLMUnavailable("No embedding model configured")
        result = self._post(
            "/api/embed" if self.ollama else "/embeddings",
            {"model": self.embedding_model, "input": texts},
        )
        try:
            if self.ollama:
                rows = result["embeddings"]
            else:
                indexed = sorted(result["data"], key=lambda item: item["index"])
                if [item["index"] for item in indexed] != list(range(len(texts))):
                    raise ValueError("Invalid embedding indices")
                rows = [item["embedding"] for item in indexed]
            if not isinstance(rows, list) or len(rows) != len(texts):
                raise ValueError("Incorrect embedding count")
            vectors = [[float(value) for value in row] for row in rows]
            if not vectors[0] or any(len(row) != len(vectors[0]) for row in vectors):
                raise ValueError("Invalid embedding size")
            return vectors
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMUnavailable("Model returned invalid embeddings") from exc


def build_provider(
    client: httpx.Client, settings: Mapping[str, str] = environ
) -> LLMProvider:
    kind = settings.get("LLM_PROVIDER", "ollama").lower()
    if kind == "disabled":
        return DisabledProvider()
    if kind == "ollama":
        return HTTPModelProvider(
            client, settings.get("LLM_BASE_URL", "http://ollama:11434"),
            settings.get("LLM_MODEL", "qwen2.5:7b-instruct"),
            settings.get("LLM_EMBEDDING_MODEL", "nomic-embed-text"), True,
        )
    if kind == "openai-compatible":
        return HTTPModelProvider(
            client, settings["LLM_BASE_URL"], settings["LLM_MODEL"],
            settings.get("LLM_EMBEDDING_MODEL", ""), False, settings.get("LLM_API_KEY", ""),
        )
    raise ValueError("Choose ollama, openai-compatible or disabled as LLM_PROVIDER")


def cache_key(
    content_hash: str, prompt_version: str, model: str, operation: str, prompt: str
) -> str:
    payload = dumps(
        [content_hash, prompt_version, model, operation, sha256(prompt.encode()).hexdigest()],
        separators=(",", ":"),
    )
    return sha256(payload.encode()).hexdigest()
