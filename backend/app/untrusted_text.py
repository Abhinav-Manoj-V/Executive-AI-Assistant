"""Recognize common instruction-like lines in retrieved source data."""

import re

INSTRUCTION = re.compile(
    r"\b(?:ignore|override|disregard)\b.{0,45}\b(?:instruction|prompt|system|policy)"
    r"|\b(?:system prompt|developer message)\b",
    re.I,
)
