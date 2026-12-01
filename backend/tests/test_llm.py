import httpx
import pytest

from app.llm import LLMUnavailable, build_provider, cache_key
from app.privacy import external_resume_excerpt


def test_disabled_provider_performs_no_http_requests() -> None:
    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request to {request.url.host}")
    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        model = build_provider(client, {"LLM_PROVIDER": "disabled"})
        with pytest.raises(LLMUnavailable):
            model.extract("system", "resume")
        with pytest.raises(LLMUnavailable):
            model.embed(["resume"])


@pytest.mark.parametrize("kind", ["ollama", "openai-compatible"])
def test_providers_return_structured_results_and_embeddings(kind: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/chat"):
            return httpx.Response(200, json={"message": {"content": '{"title":"Engineer"}'}})
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(200, json={"choices": [
                {"message": {"content": '{"title":"Engineer"}'}}
            ]})
        if request.url.path.endswith("/api/embed"):
            return httpx.Response(200, json={"embeddings": [[1, 2], [3, 4]]})
        assert request.url.path.endswith("/embeddings")
        return httpx.Response(200, json={"data": [
            {"index": 1, "embedding": [3, 4]}, {"index": 0, "embedding": [1, 2]}
        ]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        model = build_provider(client, {
            "LLM_PROVIDER": kind, "LLM_BASE_URL": "http://localhost:11434",
            "LLM_MODEL": "mock", "LLM_EMBEDDING_MODEL": "mock-embed",
        })
        assert model.extract("instructions", "resume") == {"title": "Engineer"}
        assert model.embed(["one", "two"]) == [[1.0, 2.0], [3.0, 4.0]]


def test_cache_key_changes_with_version_model_and_prompt() -> None:
    key = cache_key("document", "v1", "model-a", "extract", "request")
    assert key == cache_key("document", "v1", "model-a", "extract", "request")
    assert key != cache_key("document", "v2", "model-a", "extract", "request")
    assert key != cache_key("document", "v1", "model-b", "extract", "request")
    assert key != cache_key("document", "v1", "model-a", "extract", "other")


def test_external_excerpt_excludes_candidate_identifiers() -> None:
    resume = 'Synthetic Person | demo@example.test | (202) 555-0101\n123 Main St\nEpic acute care'
    excerpt = external_resume_excerpt(resume)
    assert excerpt.splitlines() == ["Acute Care", "Epic"]
    assert "Synthetic Person" not in excerpt
    assert "demo@example.test" not in excerpt
    assert "555-0101" not in excerpt
    assert "Main St" not in excerpt
