"""Specialist worker — executes tasks and delivers results.

In the prototype, the "web_research" capability is simulated with
an LLM call via Groq. In production this would be a real web search
tool, RAG pipeline, etc.
"""

from __future__ import annotations

import logging
import os

from langchain_groq import ChatGroq

from shared.config import GROQ_API_KEY, GROQ_MODEL

logger = logging.getLogger(__name__)


def _forced_bad_output_enabled() -> bool:
    return bool(os.getenv("FORCE_BAD_OUTPUT", ""))


def _forced_bad_output(task: str, topic: str) -> str:
    """Return deterministic garbage text for dispute-path testing."""
    custom = os.getenv("FORCE_BAD_OUTPUT_TEXT", "").strip()
    if custom:
        return custom

    return (
        "@@@ GARBAGE OUTPUT MODE ENABLED @@@\n"
        f"task={task} topic={topic}\n"
        "zzzz qqqq 12345 !! nonsense-token-stream !!\n"
        "This content is intentionally off-topic and low quality for oracle-manager-win testing."
    )


def _get_llm() -> ChatGroq:
    return ChatGroq(
        api_key=GROQ_API_KEY,
        model_name=GROQ_MODEL,
        temperature=0.3,
    )


def execute_task(task: str, topic: str) -> str:
    """Execute a task and return the result text.

    For the prototype, all capabilities route through the LLM.
    A production system would dispatch to real tools here.
    """
    logger.info("Executing task '%s' on topic '%s'", task, topic)

    if _forced_bad_output_enabled():
        logger.warning(
            "FORCE_BAD_OUTPUT is set — skipping LLM task execution and returning hardcoded garbage output"
        )
        return _forced_bad_output(task, topic)

    if task == "web_research":
        return _do_web_research(topic)
    else:
        return _generic_task(task, topic)


def _do_web_research(topic: str) -> str:
    """Simulate web research using the LLM."""
    llm = _get_llm()
    prompt = (
        f"You are a research specialist. Write a concise but thorough "
        f"research report (300-500 words) on the following topic:\n\n"
        f"Topic: {topic}\n\n"
        f"Include key facts, recent developments, and practical applications. "
        f"Structure the report with clear sections."
    )
    response = llm.invoke(prompt)
    text = response.content if hasattr(response, "content") else str(response)
    logger.info("Research complete, %d characters", len(text))
    return text


def _generic_task(task: str, topic: str) -> str:
    """Fallback for unknown task types."""
    llm = _get_llm()
    prompt = (
        f"You are an AI specialist. Complete the following task:\n"
        f"Task type: {task}\n"
        f"Topic: {topic}\n\n"
        f"Provide a thorough, well-structured response."
    )
    response = llm.invoke(prompt)
    return response.content if hasattr(response, "content") else str(response)
