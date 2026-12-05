"""
    .. module:: ccai.testbase.cli.cmdtree.agents.formatting
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Compact output formatting utilities for agent commands.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []

import sys

from typing import Optional


# Placeholder values that indicate "not set" in TestBase result artifacts
UNSET_PLACEHOLDERS = {"(not-set)", "(unknown)", "null", "", None}


def omit_unset(value) -> Optional[str]:
    """
        Returns the value as a string if it is a meaningful value, or None
        if it matches a known placeholder.

        :param value: The value to check.
        :returns: The string value, or None if it should be omitted.
    """
    if value is None:
        return None

    sval = str(value)
    if sval in UNSET_PLACEHOLDERS:
        return None

    return sval


def format_detail_item(item) -> str:
    """
        Formats one item of the 'failures' or 'errors' list of a result record's 'detail' as a
        single line.  Items written by the recorders are traceback details (``extype``,
        ``exargs`` and ``traces`` with the innermost call first); the innermost origin is
        appended so the reader knows where the exception was raised.  An item that carries a
        ``message`` is shown as that message.

        :param item: The detail item, a dict or a string.

        :returns: The formatted line.
    """
    rtnval = str(item)

    if isinstance(item, dict):
        if "message" in item:
            rtnval = str(item["message"])
        elif "extype" in item:
            exargs = item.get("exargs") or []
            rtnval = "{}: {}".format(item["extype"], ", ".join(str(arg) for arg in exargs))

            traces = item.get("traces") or []
            if len(traces) > 0 and isinstance(traces[0], dict):
                origin = traces[0].get("origin") or {}
                if "file" in origin:
                    rtnval += " ({}:{} in {})".format(origin.get("file"), origin.get("lineno"), origin.get("scope"))

    return rtnval


def format_kv(key: str, value: str, indent: int = 0) -> str:
    """
        Formats a key-value pair as a compact output line.

        :param key: The key name.
        :param value: The value.
        :param indent: Number of spaces to indent.
        :returns: A formatted string in the form 'key: value'.
    """
    prefix = " " * indent
    return f"{prefix}{key}: {value}"


def format_section(name: str, indent: int = 0) -> str:
    """
        Formats a section header line.

        :param name: The section name.
        :param indent: Number of spaces to indent.
        :returns: A formatted section header string.
    """
    prefix = " " * indent
    return f"{prefix}{name}:"


def format_error(message: str) -> None:
    """
        Prints an error message to stderr in the standard agent error format.

        :param message: The error description.
    """
    print(f"ERROR: {message}", file=sys.stderr)
