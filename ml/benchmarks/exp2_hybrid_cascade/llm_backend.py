"""Pluggable LLM backends for Exp2 (input -> raw answer text + token usage).

Backends
--------
- ``mock``: deterministic local mock (CPU smoke tests, no network / torch).
- ``hf_local``: local HuggingFace causal LM, e.g. ``Qwen/Qwen2.5-7B-Instruct``
  (lazy imports of torch / transformers).
- ``openai_compat``: any OpenAI-compatible ``/chat/completions`` endpoint;
  base URL and API key are read from environment variables, never hardcoded.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List

from ml.benchmarks.common import configure_torch_threads
from ml.benchmarks.exp1_skill_ner.heuristics import llm_mock_response
from ml.benchmarks.exp2_hybrid_cascade.llm_utils import (
    build_messages,
    build_prompt,
    estimate_tokens,
)


class BaseLLMBackend:
    name = "base"

    def extract(self, text: str, shot: int = 0) -> Dict[str, Any]:  # pragma: no cover - interface
        raise NotImplementedError

    def extract_batch(self, texts: List[str], shot: int = 0) -> List[Dict[str, Any]]:
        """Default fallback: process texts one by one."""
        return [self.extract(t, shot=shot) for t in texts]


class MockLLMBackend(BaseLLMBackend):
    name = "mock"

    def __init__(self, model: str = "mock-llm", **_: Any) -> None:
        self.model = model

    def extract(self, text: str, shot: int = 0) -> Dict[str, Any]:
        answer = llm_mock_response(text)
        raw = json.dumps(answer, ensure_ascii=False)
        prompt = build_prompt(text, shot=shot)
        return {
            "raw": raw,
            "prompt_tokens": estimate_tokens(prompt),
            "completion_tokens": estimate_tokens(raw),
            "model": self.model,
        }


class HFLLMBackend(BaseLLMBackend):
    name = "hf_local"

    def __init__(self, model: str = "Qwen/Qwen2.5-7B-Instruct", max_new_tokens: int = 384, **_: Any) -> None:
        try:
            import torch  # type: ignore
            import transformers  # type: ignore
        except Exception as exc:  # pragma: no cover - optional heavy deps
            raise SystemExit(
                "Exp2 hf_local backend requires torch and transformers. "
                "Install them or use --llm-backend mock / --smoke. "
                f"Import error: {exc}"
            ) from exc
        configure_torch_threads()
        self.torch = torch
        self.model_name = model
        self.max_new_tokens = max_new_tokens
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(model, trust_remote_code=False)
        # decoder-only batched generation requires left padding so new tokens align on the right
        self.tokenizer.padding_side = "left"
        if getattr(self.tokenizer, "pad_token_id", None) is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        kwargs: Dict[str, Any] = {
            "trust_remote_code": False,
            "use_kernels": False,
            "dtype": torch.bfloat16 if torch.cuda.is_available() else torch.float32,
        }
        if torch.cuda.is_available():
            kwargs["device_map"] = "auto"
        try:
            self.model = transformers.AutoModelForCausalLM.from_pretrained(model, **kwargs)
        except TypeError:  # older transformers: dtype/use_kernels unsupported
            kwargs.pop("use_kernels", None)
            kwargs.pop("dtype", None)
            kwargs["torch_dtype"] = "auto"
            self.model = transformers.AutoModelForCausalLM.from_pretrained(model, **kwargs)
        self.device = next(self.model.parameters()).device

    def _build_prompt(self, text: str, shot: int) -> str:
        messages = build_messages(text, shot=shot)
        if getattr(self.tokenizer, "chat_template", None):
            return self.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        return build_prompt(text, shot=shot)

    def extract(self, text: str, shot: int = 0) -> Dict[str, Any]:
        return self.extract_batch([text], shot=shot)[0]

    def extract_batch(self, texts: List[str], shot: int = 0) -> List[Dict[str, Any]]:
        torch = self.torch
        if not texts:
            return []
        prompts = [self._build_prompt(t, shot) for t in texts]
        inputs = self.tokenizer(
            prompts,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=8192,
        ).to(self.device)
        attention_mask = inputs["attention_mask"]
        input_width = int(inputs["input_ids"].shape[1])
        prompt_tokens = attention_mask.sum(dim=1).tolist()
        with torch.inference_mode():
            gen = self.model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        results: List[Dict[str, Any]] = []
        for i in range(len(texts)):
            new_tokens = gen[i][input_width:]
            raw = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
            results.append(
                {
                    "raw": raw,
                    "prompt_tokens": int(prompt_tokens[i]),
                    "completion_tokens": int(new_tokens.shape[0]),
                    "model": self.model_name,
                }
            )
        return results


class OpenAICompatBackend(BaseLLMBackend):
    name = "openai_compat"

    def __init__(
        self,
        model: str = "Qwen/Qwen2.5-7B-Instruct",
        api_base: str | None = None,
        api_key_env: str = "OPENAI_API_KEY",
        max_new_tokens: int = 512,
        timeout_s: float = 120.0,
        **_: Any,
    ) -> None:
        self.model = model
        self.api_base = (api_base or os.environ.get("OPENAI_BASE_URL") or "").rstrip("/")
        if not self.api_base:
            raise SystemExit(
                "openai_compat backend requires --api-base or OPENAI_BASE_URL (OpenAI-compatible endpoint)."
            )
        self.api_key_env = api_key_env
        self.max_new_tokens = max_new_tokens
        self.timeout_s = timeout_s

    def extract(self, text: str, shot: int = 0) -> Dict[str, Any]:
        messages = build_messages(text, shot=shot)
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": self.max_new_tokens,
        }
        headers = {"Content-Type": "application/json"}
        api_key = os.environ.get(self.api_key_env, "")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(
            f"{self.api_base}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:  # pragma: no cover - network path
            raise RuntimeError(f"openai_compat HTTP error: {exc.code}") from exc
        except Exception as exc:  # pragma: no cover - network path
            raise RuntimeError(f"openai_compat request failed: {exc}") from exc
        raw = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        prompt = build_prompt(text, shot=shot)
        return {
            "raw": raw,
            "prompt_tokens": int(usage.get("prompt_tokens", estimate_tokens(prompt))),
            "completion_tokens": int(usage.get("completion_tokens", estimate_tokens(raw or ""))),
            "model": self.model,
        }


def make_llm_backend(name: str, args: Any) -> BaseLLMBackend:
    if name == "mock":
        return MockLLMBackend(model=getattr(args, "model", "mock-llm"))
    if name == "hf_local":
        return HFLLMBackend(model=args.model, max_new_tokens=args.max_new_tokens)
    if name == "openai_compat":
        return OpenAICompatBackend(
            model=args.model,
            api_base=args.api_base,
            api_key_env=args.api_key_env,
            max_new_tokens=args.max_new_tokens,
        )
    raise ValueError(f"unknown llm backend: {name}")
