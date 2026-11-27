"""Pure parsing helpers for ODYSSEUS Discord commands."""


def parse_ask_command(
    content: str,
    specialist_agents: dict[str, str],
) -> tuple[str, str]:
    """Return (canonical specialist name, question) from a !ask command."""
    if not isinstance(content, str):
        raise ValueError("Command must be text.")

    parts = content.strip().split(maxsplit=1)
    if len(parts) != 2 or parts[0].casefold() != "!ask":
        raise ValueError(
            "Usage: `!ask QA Engineer your question`"
        )

    remainder = parts[1].strip()
    if not remainder:
        raise ValueError(
            "Usage: `!ask QA Engineer your question`"
        )

    # Match the longest specialist key first so names containing spaces,
    # such as "QA Engineer", are parsed as one name.
    for key, canonical_name in sorted(
        specialist_agents.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    ):
        specialist_key = key.strip()
        prefix = specialist_key.casefold()
        candidate = remainder.casefold()

        if candidate == prefix:
            raise ValueError(
                "Please include a question after the specialist name."
            )

        if candidate.startswith(prefix) and remainder[len(specialist_key):len(specialist_key) + 1].isspace():
            question = remainder[len(specialist_key):].strip()
            if not question:
                raise ValueError(
                    "Please include a question after the specialist name."
                )
            return canonical_name, question

    available = ", ".join(specialist_agents.values())
    raise ValueError(
        f"Unknown specialist. Available specialists: {available}."
    )
