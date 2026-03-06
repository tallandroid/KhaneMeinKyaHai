"""
LLM Client with HuggingFace → Claude fallback.

Primary:  Qwen/Qwen2.5-72B-Instruct via HuggingFace Inference API
Fallback: claude-opus-4-6 via Anthropic API (activated when HF fails or is unavailable)

Usage:
    from agents.llm_client import chat

    response_text = chat(
        messages=[SystemMessage(...), HumanMessage(...)],
        max_new_tokens=2048,
        temperature=0.6,
    )
"""

import logging
import os
from typing import Optional

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

logger = logging.getLogger(__name__)

# Claude model used as fallback
_CLAUDE_FALLBACK_MODEL = "claude-opus-4-6"


def _invoke_huggingface(
    messages: list[BaseMessage],
    max_new_tokens: int,
    temperature: float,
) -> str:
    """Call Qwen via HuggingFace Inference API. Raises on failure."""
    from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

    hf_token = os.getenv("HUGGINGFACE_API_KEY")
    if not hf_token:
        raise ValueError("HUGGINGFACE_API_KEY not set")

    endpoint = HuggingFaceEndpoint(
        repo_id=os.getenv("LLM_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
        huggingfacehub_api_token=hf_token,
        task="text-generation",
        max_new_tokens=max_new_tokens,
        temperature=temperature,
        do_sample=True,
    )
    llm = ChatHuggingFace(llm=endpoint, verbose=False)
    response = llm.invoke(messages)
    return response.content


def _invoke_claude(
    messages: list[BaseMessage],
    max_new_tokens: int,
    temperature: float,
) -> str:
    """Call Claude as fallback via Anthropic SDK. Raises on failure."""
    import anthropic

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set — cannot use Claude fallback")

    client = anthropic.Anthropic(api_key=api_key)

    # Convert LangChain messages to Anthropic format
    system_text: Optional[str] = None
    anthropic_messages: list[dict] = []

    for msg in messages:
        if isinstance(msg, SystemMessage):
            system_text = msg.content
        elif isinstance(msg, HumanMessage):
            anthropic_messages.append({"role": "user", "content": msg.content})
        else:
            # AI / assistant messages (e.g. revision loops)
            anthropic_messages.append({"role": "assistant", "content": msg.content})

    create_kwargs: dict = {
        "model": _CLAUDE_FALLBACK_MODEL,
        "max_tokens": max_new_tokens,
        "messages": anthropic_messages,
        "thinking": {"type": "adaptive"},
    }
    if system_text:
        create_kwargs["system"] = system_text

    # Use streaming for large outputs (avoids HTTP timeouts)
    with client.messages.stream(**create_kwargs) as stream:
        response = stream.get_final_message()

    # Extract text block (skip thinking blocks)
    for block in response.content:
        if block.type == "text":
            return block.text

    raise ValueError("Claude returned no text block in response")


def chat(
    messages: list[BaseMessage],
    max_new_tokens: int = 2048,
    temperature: float = 0.6,
    agent_name: str = "",
) -> str:
    """
    Invoke the LLM with automatic fallback.

    1. Tries HuggingFace (Qwen).
    2. On any exception, falls back to Claude (claude-opus-4-6).
    3. Raises if both fail.
    """
    label = f"[{agent_name}] " if agent_name else ""

    try:
        logger.info(f"{label}Calling HuggingFace LLM...")
        text = _invoke_huggingface(messages, max_new_tokens, temperature)
        logger.info(f"{label}HuggingFace response received.")
        return text
    except Exception as hf_exc:
        logger.warning(f"{label}HuggingFace failed ({hf_exc!r}) — falling back to Claude.")

    try:
        logger.info(f"{label}Calling Claude fallback ({_CLAUDE_FALLBACK_MODEL})...")
        text = _invoke_claude(messages, max_new_tokens, temperature)
        logger.info(f"{label}Claude fallback response received.")
        return text
    except Exception as claude_exc:
        raise RuntimeError(
            f"{label}Both LLM backends failed.\n"
            f"  HuggingFace: {hf_exc}\n"  # noqa: F821  (hf_exc is in scope)
            f"  Claude:      {claude_exc}"
        ) from claude_exc
