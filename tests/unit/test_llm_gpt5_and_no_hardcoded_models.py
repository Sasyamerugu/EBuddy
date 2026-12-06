"""
Offline unit tests for:
1. GPT-5.4-mini LiteLLM parameters (reasoning_effort, TASK_BUDGETS)
2. Failure handling (empty reply, finish_reason='length', invalid JSON, timeout, 429 rate limit)
   and admin status exposure (_meta.fallback_used / last_call)
3. FakeLLM fallback hygiene (no canned EE citation or generic filler)
4. Zero hard-coded provider model defaults in app/ or scripts/
"""
import ast
import os
import re
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import litellm.exceptions
import pytest
from fastapi.testclient import TestClient

from app.llm.client import LLMClient, TASK_BUDGETS, llm_client
from app.llm.fake import FakeLLM
from app.main import app


def _mock_response(content: str, finish_reason: str = "stop", prompt_tokens: int = 20, completion_tokens: int = 10):
    msg = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=msg, finish_reason=finish_reason)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


def test_task_budgets_raised_for_gpt5():
    assert TASK_BUDGETS["intent_router"]["max_output_tokens"] >= 200
    for key in ("explainer", "answerer", "grader", "clarifier", "question_gen", "general"):
        assert TASK_BUDGETS[key]["max_output_tokens"] >= 800, f"{key} budget too small"
    assert TASK_BUDGETS["intent_router"]["context_tokens"] == 400
    assert TASK_BUDGETS["answerer"]["context_tokens"] == 1500


def test_gpt5_parameters_sent_in_generate_and_completion(monkeypatch):
    from app.config import settings

    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)
    monkeypatch.setattr(settings, "LLM_REASONING_EFFORT", "none")

    client = LLMClient()
    captured = []

    def fake_completion(**kwargs):
        captured.append(kwargs)
        if kwargs.get("response_format"):
            return _mock_response('{"intent": "plan_query"}', finish_reason="stop")
        return _mock_response("Here is your grounded summary.", finish_reason="stop")

    with patch.object(client, "is_live", return_value=True), patch("litellm.completion", side_effect=fake_completion):
        res = client.generate("Classify Intent Task.", schema={"type": "object"}, purpose="intent_router")
        assert res["intent"] == "plan_query"
        assert res["_meta"]["fallback_used"] is False

        txt = client.completion([{"role": "user", "content": "Explain electives."}], purpose="recommender_explanation")
        assert txt == "Here is your grounded summary."

    assert len(captured) == 2
    assert captured[0]["model"] == "openai/gpt-5.4-mini"
    assert captured[0]["reasoning_effort"] == "none"
    assert captured[0]["max_tokens"] == TASK_BUDGETS["intent_router"]["max_output_tokens"]
    assert captured[1]["model"] == "openai/gpt-5.4-mini"
    assert captured[1]["reasoning_effort"] == "none"

    # Non-empty custom effort is forwarded; empty effort omits reasoning_effort entirely
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")
    captured.clear()
    with patch.object(client, "is_live", return_value=True), patch("litellm.completion", side_effect=fake_completion):
        client.generate("Answer Task.", purpose="answerer")
    assert captured[0]["reasoning_effort"] == "low"

    monkeypatch.setenv("LLM_REASONING_EFFORT", "")
    captured.clear()
    with patch.object(client, "is_live", return_value=True), patch("litellm.completion", side_effect=fake_completion):
        client.generate("Answer Task.", purpose="answerer")
        client.completion([{"role": "user", "content": "Hi"}])
    assert "reasoning_effort" not in captured[0]
    assert "reasoning_effort" not in captured[1]


@pytest.mark.parametrize("raw_content,finish_reason,expect_reason_sub", [
    ("", "stop", "empty_content"),
    ("   \n ", "length", "length_truncated_empty_content"),
    ("You should focus on EE3L", "length", "length_truncated_output"),
])
def test_generate_and_completion_fallback_on_empty_or_truncated_text(monkeypatch, raw_content, finish_reason, expect_reason_sub):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    client = LLMClient()

    with patch.object(client, "is_live", return_value=True), patch(
        "litellm.completion", return_value=_mock_response(raw_content, finish_reason=finish_reason)
    ):
        res = client.generate("Answer Task.", purpose="answerer")
        assert res["_meta"]["fallback_used"] is True
        assert expect_reason_sub in res["_meta"]["reason"]
        assert client.last_call["fallback_used"] is True

        txt = client.completion([{"role": "user", "content": "Explain"}])
        assert txt is None
        assert client.last_call["fallback_used"] is True
        assert expect_reason_sub in client.last_call["reason"]


@pytest.mark.parametrize("raw_json,finish_reason,expect_reason", [
    ("", "length", "length_truncated_empty_content"),
    ('{"intent": "plan_', "length", "length_truncated_invalid_json"),
    ("not valid json at all", "stop", "invalid_json_from_model"),
])
def test_generate_json_fallback_on_invalid_or_truncated_json(monkeypatch, raw_json, finish_reason, expect_reason):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    client = LLMClient()

    with patch.object(client, "is_live", return_value=True), patch(
        "litellm.completion", return_value=_mock_response(raw_json, finish_reason=finish_reason)
    ):
        res = client.generate("Classify Intent Task.", schema={"type": "object"}, purpose="intent_router")
        assert res["_meta"]["fallback_used"] is True
        assert res["_meta"]["reason"] == expect_reason


def test_generate_and_completion_fallback_on_timeout_and_rate_limit(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    client = LLMClient()

    timeout_err = litellm.exceptions.Timeout(
        message="Request timed out",
        model="openai/gpt-5.4-mini",
        llm_provider="openai",
    )
    with patch.object(client, "is_live", return_value=True), patch("litellm.completion", side_effect=timeout_err), patch("time.sleep"):
        res = client.generate("Answer Task.", purpose="answerer")
        assert res["_meta"]["fallback_used"] is True
        assert "Timeout" in res["_meta"]["reason"]

        txt = client.completion([{"role": "user", "content": "Explain"}])
        assert txt is None
        assert client.last_call["fallback_used"] is True
        assert "Timeout" in client.last_call["reason"]

    rate_err = litellm.exceptions.RateLimitError(
        message="Rate limit exceeded 429",
        response=MagicMock(status_code=429),
        llm_provider="openai",
        model="openai/gpt-5.4-mini",
    )
    client2 = LLMClient()
    with patch.object(client2, "is_live", return_value=True), patch("litellm.completion", side_effect=rate_err), patch("time.sleep"):
        res = client2.generate("Answer Task.", purpose="answerer")
        assert res["_meta"]["fallback_used"] is True
        assert "429" in res["_meta"]["reason"] or "RateLimit" in res["_meta"]["reason"]

        txt = client2.completion([{"role": "user", "content": "Explain"}])
        assert txt is None
        assert client2.last_call["fallback_used"] is True
        assert "429" in client2.last_call["reason"]


def test_admin_status_exposes_fallback_meta(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    with patch.object(llm_client, "is_live", return_value=True), patch(
        "litellm.completion", return_value=_mock_response("", finish_reason="length")
    ):
        res = llm_client.generate("Answer Task.", purpose="answerer")
        assert res["_meta"]["fallback_used"] is True

    tc = TestClient(app)
    r_status = tc.get("/api/admin/status")
    assert r_status.status_code == 200
    body = r_status.json()
    assert body["last_call"]["fallback_used"] is True
    assert "length_truncated" in body["last_call"]["reason"]
    assert body["llm"]["last_call"]["fallback_used"] is True

    r_overview = tc.get("/api/admin/overview")
    assert r_overview.status_code == 200
    assert r_overview.json()["llm"]["last_call"]["fallback_used"] is True


def test_fakellm_does_not_emit_canned_ee_citation_or_filler():
    fake = FakeLLM()
    prompt_with_reasons = (
        "Explainer Task.\n"
        "Programme: BTECH_MM | Semester: 3 | Goal: Core Higher Studies\n"
        "Plan Reasons:\n"
        "- ML2L002 Thermodynamics of Materials: Mandatory MME core requirement for Semester 3.\n"
        "Return JSON with 'short_summary', 'detailed_rationale', and 'citations'."
    )
    out = fake.complete(prompt_with_reasons, schema={"type": "object"})
    joined = f"{out['short_summary']} {out['detailed_rationale']} {' '.join(out['citations'])}"
    assert "EE_BTech" not in joined
    assert "ML2L002" in joined
    assert "Mandatory MME core requirement" in joined


def test_no_hardcoded_provider_model_defaults_in_app_or_scripts():
    """Fail if any provider model name appears as a default in app/ or scripts/."""
    provider_model_re = re.compile(
        r"(openai/|anthropic/|gemini/|claude-|gpt-[345]|llama-|mistral-|qwen|deepseek)",
        re.IGNORECASE,
    )
    violators = []
    for root_dir in ("app", "scripts"):
        for dirpath, _, filenames in os.walk(root_dir):
            for fn in filenames:
                if not fn.endswith(".py"):
                    continue
                path = os.path.join(dirpath, fn)
                with open(path, encoding="utf-8-sig") as fh:
                    src = fh.read()
                tree = ast.parse(src, filename=path)

                # Ignore legacy cache lookup tuple in mcq_llm_pipeline (_LEGACY_CACHE_MODELS)
                for node in ast.walk(tree):
                    # Check default values on Settings / module constants / function args / getenv fallbacks
                    if isinstance(node, ast.AnnAssign) and node.value is not None:
                        target_name = getattr(node.target, "id", "")
                        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                            if provider_model_re.search(node.value.value):
                                violators.append(f"{path}:{node.lineno} ({target_name}={node.value.value!r})")
                    elif isinstance(node, ast.Assign):
                        names = [getattr(t, "id", "") for t in node.targets]
                        if any(n == "_LEGACY_CACHE_MODELS" for n in names):
                            continue
                        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                            if provider_model_re.search(node.value.value):
                                violators.append(f"{path}:{node.lineno} ({names}={node.value.value!r})")
                    elif isinstance(node, ast.Call):
                        fn_name = getattr(node.func, "attr", "") or getattr(node.func, "id", "")
                        if fn_name in ("getenv", "_env", "get") and len(node.args) >= 2:
                            arg1 = node.args[1]
                            if isinstance(arg1, ast.Constant) and isinstance(arg1.value, str):
                                if provider_model_re.search(arg1.value):
                                    violators.append(f"{path}:{node.lineno} ({fn_name} default={arg1.value!r})")
                    elif isinstance(node, ast.FunctionDef):
                        for d in node.args.defaults + node.args.kw_defaults:
                            if isinstance(d, ast.Constant) and isinstance(d.value, str):
                                if provider_model_re.search(d.value):
                                    violators.append(f"{path}:{node.lineno} (arg default={d.value!r})")

    assert not violators, f"Hard-coded provider model defaults found: {violators}"

    # Verify personal paths removed and dotenv loaded in build_embeddings.py
    with open(os.path.join("scripts", "ingest_library_and_higher_studies.py"), encoding="utf-8") as fh:
        ingest_src = fh.read()
    assert "C:/Users/" not in ingest_src and "C:\\Users\\" not in ingest_src

    with open(os.path.join("scripts", "build_embeddings.py"), encoding="utf-8") as fh:
        emb_src = fh.read()
    assert "load_dotenv()" in emb_src
