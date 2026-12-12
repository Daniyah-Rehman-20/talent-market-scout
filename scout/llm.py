"""Every LLM call goes through here: structured output, one retry, then a fallback model."""
import logging
from functools import lru_cache
from typing import Type, TypeVar

from langchain.chat_models import init_chat_model
from pydantic import BaseModel

from . import config

log = logging.getLogger("scout.llm")
T = TypeVar("T", bound=BaseModel)


class LLMFailure(Exception):
    """Raised when both models fail to return valid structured output."""


@lru_cache(maxsize=4)
def _model(name: str):
    return init_chat_model(name)


def tool_model(tools: list):
    return _model(config.MODEL).bind_tools(tools)


def structured(schema: Type[T], messages: list, attempts: int = 2) -> T:
    """Return a validated `schema` instance. Tries the main model `attempts` times,
    then the fallback model once. Raises LLMFailure if all of that fails."""
    plan = [(config.MODEL, attempts)]
    if config.FALLBACK_MODEL and config.FALLBACK_MODEL != config.MODEL:
        plan.append((config.FALLBACK_MODEL, 1))
    last = None
    for name, n in plan:
        for i in range(n):
            try:
                out = _model(name).with_structured_output(schema).invoke(messages)
                if isinstance(out, schema):
                    return out
                last = f"{name} returned {type(out).__name__}, not {schema.__name__}"
            except Exception as exc:                      # validation, API and parsing errors alike
                last = f"{name}: {type(exc).__name__}"
            log.warning("structured call failed (%s attempt %d): %s", schema.__name__, i + 1, last)
    raise LLMFailure(f"{schema.__name__} failed: {last}")
