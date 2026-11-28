from unittest.mock import Mock

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, AuthenticationError, RateLimitError

from mcqgenerator.demo import load_demo
from mcqgenerator.MCQGenerator import GenerationError, generate_quiz
from mcqgenerator.models import GenerationRequest


def client_with(result=None, error=None):
    client = Mock()
    client.with_structured_output.return_value.invoke.return_value = result
    client.with_structured_output.return_value.invoke.side_effect = error
    return client


def test_generation_validates_and_separates_instructions():
    quiz, source = load_demo()
    client = client_with(quiz)
    assert generate_quiz(GenerationRequest(text=source), llm=client) == quiz
    args = client.with_structured_output.return_value.invoke.call_args.args[0]
    assert args[0].type == "system"
    assert source.strip() in args[1].content
    assert client.with_structured_output.call_args.kwargs["strict"] is True


def test_count_mismatch_rejected():
    quiz, source = load_demo()
    with pytest.raises(GenerationError, match="validation"):
        generate_quiz(GenerationRequest(text=source, number=3), llm=client_with(quiz))


def test_missing_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _, source = load_demo()
    with pytest.raises(GenerationError, match="OPENAI_API_KEY"):
        generate_quiz(GenerationRequest(text=source))


@pytest.mark.parametrize(
    "kind,message",
    [
        (AuthenticationError, "rejected"),
        (RateLimitError, "quota"),
        (APIStatusError, "could not complete"),
    ],
)
def test_provider_errors_are_safe(kind, message):
    response = httpx.Response(400, request=httpx.Request("POST", "https://example.com"))
    error = kind("secret source", response=response, body=None)
    _, source = load_demo()
    with pytest.raises(GenerationError, match=message) as exc:
        generate_quiz(GenerationRequest(text=source), llm=client_with(error=error))
    assert "secret source" not in str(exc.value)


@pytest.mark.parametrize(
    "error",
    [
        ValueError("bad output"),
        RuntimeError("private text"),
        APIConnectionError(request=httpx.Request("POST", "https://example.com")),
    ],
)
def test_invalid_and_failed_responses(error):
    _, source = load_demo()
    with pytest.raises(GenerationError):
        generate_quiz(GenerationRequest(text=source), llm=client_with(error=error))


def test_real_langchain_sdk_boundary_with_mock_transport():
    """Exercise schema serialization and SDK parsing without provider/network access."""
    import json

    from langchain_openai import ChatOpenAI

    quiz, source = load_demo()
    seen = []

    def handle(request):
        payload = json.loads(request.content)
        seen.append(payload)
        return httpx.Response(
            200,
            json={
                "id": "test-completion",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": quiz.model_dump_json(),
                            "refusal": None,
                        },
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as http_client:
        client = ChatOpenAI(api_key="test-only", model="gpt-4o-mini", http_client=http_client)
        result = generate_quiz(GenerationRequest(text=source), llm=client)
    assert result == quiz
    assert seen[0]["response_format"]["type"] == "json_schema"
    assert seen[0]["response_format"]["json_schema"]["strict"] is True
