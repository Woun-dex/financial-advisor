"""Claude client returning validated structured output."""

import json
from typing import Protocol, Type, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class AgentOutputError(Exception):
    """Truncated or schema-invalid output. Worth retrying."""


class AgentRefusal(Exception):
    """The model declined. Retrying the same request will not help."""


class LLM(Protocol):
    model: str

    def complete(self, system: str, payload: dict, schema: Type[T]) -> T: ...


class ClaudeLLM:
    def __init__(self, model: str, effort: str = "high"):
        self.model = model
        self.effort = effort

    def complete(self, system: str, payload: dict, schema: Type[T]) -> T:
        # Retries are handled by the graph, so the SDK does not multiply them.
        client = anthropic.Anthropic(max_retries=0)
        with client.beta.messages.stream(
            model=self.model,
            max_tokens=32000,
            system=system,
            messages=[{"role": "user", "content": json.dumps(payload, sort_keys=True)}],
            thinking={"type": "adaptive"},
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
            },
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
        if message.stop_reason == "refusal":
            raise AgentRefusal("The model declined this request.")
        if message.stop_reason == "max_tokens":
            raise AgentOutputError("The model returned incomplete output.")
        # Only text after a fallback switch belongs to the model that answered.
        blocks = list(message.content)
        switches = [i for i, block in enumerate(blocks) if block.type == "fallback"]
        if switches:
            blocks = blocks[switches[-1] + 1:]
        text = "".join(block.text for block in blocks if block.type == "text")
        try:
            return schema.model_validate_json(text)
        except ValidationError as error:
            raise AgentOutputError(f"Output did not match {schema.__name__}.") from error


def is_transient(error: Exception) -> bool:
    if isinstance(error, (AgentOutputError, anthropic.APIConnectionError, anthropic.RateLimitError)):
        return True
    return isinstance(error, anthropic.APIStatusError) and error.status_code >= 500
