"""OpenAI-compatible wire request, response, SSE chunk, and error schemas."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _strip_non_empty(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must be a non-empty string.")
    return stripped


class WireFunctionCall(BaseModel):
    """Function name and serialized JSON arguments inside an assistant tool call."""

    name: str
    arguments: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_non_empty(value, "function.name")


class WireToolCall(BaseModel):
    """OpenAI wire tool call object."""

    id: str
    type: Literal["function"] = "function"
    function: WireFunctionCall

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return _strip_non_empty(value, "tool_call.id")


class WireMessage(BaseModel):
    """OpenAI chat message turn."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    name: str | None = None
    tool_calls: list[WireToolCall] | None = None
    tool_call_id: str | None = None

    @model_validator(mode="after")
    def _validate_role_constraints(self) -> WireMessage:
        if self.role == "tool":
            if self.tool_call_id is None or not self.tool_call_id.strip():
                raise ValueError("tool messages must include a non-empty tool_call_id.")
            self.tool_call_id = self.tool_call_id.strip()
        elif self.role in ("system", "user") and self.content is None:
            raise ValueError(f"{self.role} messages must include string content.")
        return self


class WireFunctionDefinition(BaseModel):
    """Function tool schema definition."""

    name: str
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    strict: bool = False

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_non_empty(value, "tool.function.name")


class WireToolDefinition(BaseModel):
    """OpenAI tool definition wrapper."""

    type: Literal["function"]
    function: WireFunctionDefinition


class WireToolChoiceFunction(BaseModel):
    """Named function target inside explicit tool_choice."""

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_non_empty(value, "tool_choice.function.name")


class WireToolChoiceObject(BaseModel):
    """Explicit function tool_choice selector."""

    type: Literal["function"]
    function: WireToolChoiceFunction


WireToolChoice = Literal["none", "auto", "required"] | WireToolChoiceObject


class WireJsonSchemaSpec(BaseModel):
    """Structured output json_schema payload."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str | None = None
    schema_: dict[str, Any] = Field(alias="schema")
    strict: bool | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_non_empty(value, "response_format.json_schema.name")


class WireTextResponseFormat(BaseModel):
    """Plain text response_format."""

    type: Literal["text"]


class WireJsonObjectResponseFormat(BaseModel):
    """Legacy JSON object response_format."""

    type: Literal["json_object"]


class WireJsonSchemaResponseFormat(BaseModel):
    """Structured JSON schema response_format."""

    type: Literal["json_schema"]
    json_schema: WireJsonSchemaSpec


WireResponseFormat = Annotated[
    WireTextResponseFormat | WireJsonObjectResponseFormat | WireJsonSchemaResponseFormat,
    Field(discriminator="type"),
]


class ChatCompletionWireRequest(BaseModel):
    """Inbound OpenAI POST /v1/chat/completions payload."""

    model: str
    messages: list[WireMessage] = Field(min_length=1)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=65536)
    max_completion_tokens: int | None = Field(default=None, ge=1, le=65536)
    tools: list[WireToolDefinition] | None = None
    tool_choice: WireToolChoice | None = None
    response_format: WireResponseFormat | None = None
    stream: bool = False

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        return _strip_non_empty(value, "model")


class WireErrorDetail(BaseModel):
    """OpenAI-compatible error detail body."""

    message: str
    type: str
    code: str
    param: str | None = None


class WireErrorEnvelope(BaseModel):
    """OpenAI-compatible top-level error envelope."""

    error: WireErrorDetail


class WirePromptTokensDetails(BaseModel):
    """Prompt token breakdown including cached input tokens."""

    cached_tokens: int = 0


class WireUsage(BaseModel):
    """OpenAI-compatible usage payload."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    prompt_tokens_details: WirePromptTokensDetails = Field(
        default_factory=WirePromptTokensDetails
    )


class WireAssistantMessage(BaseModel):
    """Assistant message inside a non-streaming completion choice."""

    role: Literal["assistant"] = "assistant"
    content: str | None = None
    tool_calls: list[WireToolCall] | None = None


class WireChoice(BaseModel):
    """Single choice in a non-streaming chat completion response."""

    index: int = 0
    message: WireAssistantMessage
    finish_reason: str


class ChatCompletionWireResponse(BaseModel):
    """Outbound OpenAI chat.completion payload."""

    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[WireChoice]
    usage: WireUsage


class WireToolCallDeltaFunction(BaseModel):
    """Incremental function call delta fields."""

    name: str | None = None
    arguments: str | None = None


class WireToolCallDelta(BaseModel):
    """Incremental tool call delta inside an SSE chunk."""

    index: int
    id: str | None = None
    type: Literal["function"] | None = None
    function: WireToolCallDeltaFunction | None = None


class WireDeltaMessage(BaseModel):
    """Delta object inside a streaming chat.completion.chunk choice."""

    role: Literal["assistant"] | None = None
    content: str | None = None
    tool_calls: list[WireToolCallDelta] | None = None


class WireChunkChoice(BaseModel):
    """Single choice inside a streaming chat.completion.chunk payload."""

    index: int = 0
    delta: WireDeltaMessage
    finish_reason: str | None = None


class ChatCompletionChunkWireResponse(BaseModel):
    """Outbound OpenAI chat.completion.chunk SSE frame payload."""

    id: str
    object: Literal["chat.completion.chunk"] = "chat.completion.chunk"
    created: int
    model: str
    choices: list[WireChunkChoice]
    usage: WireUsage | None = None
