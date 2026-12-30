"""Chat client for any OpenAI-compatible server, with a ledger of every token."""

from dataclasses import asdict, dataclass

import httpx


@dataclass
class Call:
    role: str
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    seconds: float


class LLM:
    def __init__(self, url: str, model: str, temperature: float = 0.0, seed: int = 7) -> None:
        self.model, self.temperature, self.seed = model, temperature, seed
        self._http = httpx.Client(base_url=url, timeout=900, trust_env=False)
        self.calls: list[Call] = []
        self.malformed = 0

    def chat(self, role: str, messages: list[dict], tools: list[dict] | None = None,
             force_tool: bool = False, max_tokens: int = 500) -> dict:
        body = {
            "model": self.model, "messages": messages, "temperature": self.temperature,
            "seed": self.seed, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if tools:
            body |= {"tools": tools, "tool_choice": "required" if force_tool else "auto"}
        response = self._http.post("/v1/chat/completions", json=body)
        if response.status_code == 500:
            # llama.cpp answers 500 when the model writes a tool call it cannot parse. That is the
            # model's mistake, so it counts as an empty turn. The server does not report its tokens.
            self.malformed += 1
            return {"role": "assistant", "content": "(respuesta ilegible)"}
        response.raise_for_status()
        data = response.json()
        usage = data["usage"]
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        self.calls.append(Call(role, usage["prompt_tokens"], cached, usage["completion_tokens"],
                               response.elapsed.total_seconds()))
        message = data["choices"][0]["message"]
        clean = {"role": "assistant", "content": message.get("content") or ""}
        if message.get("tool_calls"):
            clean["tool_calls"] = message["tool_calls"]
        return clean

    def ledger(self) -> list[dict]:
        return [asdict(c) for c in self.calls]
