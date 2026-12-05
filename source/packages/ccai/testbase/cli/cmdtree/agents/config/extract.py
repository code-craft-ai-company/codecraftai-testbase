"""
    .. module:: ccai.testbase.cli.cmdtree.agents.config.extract
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Agent command for extracting test run configuration.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []

import json
import sys

from ccai.arcli import decorators as arcli

from ccai.testbase.cli.cmdtree.agents.formatting import (
    format_kv,
    format_section,
    format_error,
    omit_unset
)
from ccai.testbase.cli.cmdtree.agents.pathresolver import resolve_file_path


HELP_CONFIG_FILE = "Path to a startup-configuration.json file."

ENVIRONMENT_VARIABLE_FOR_FIELD = {
    "testroot": "AM_TESTROOT",
    "output_directory": "AM_OUTPUT_DIRECTORY",
    "runid": "AM_RUN_ID",
    "starttime": "AM_STARTTIME",
    "console_log_level": "AM_LOG_LEVEL_CONSOLE",
    "file_log_level": "AM_LOG_LEVEL_FILE",
    "debugger": "AM_DEBUG_DEBUGGER",
    "breakpoints": "AM_DEBUG_BREAKPOINTS",
}
"""
    The environment variable a field is read from when the configuration file does not carry
    the field at its top level.  The ``startup-configuration.json`` written by a test run holds
    ``command``, ``environment`` and ``packages``; the settings are in ``environment``.
"""


@arcli.option("--config-file", required=True, help=HELP_CONFIG_FILE)
@arcli.command("extract")
def command_agents_config_extract(config_file: str):
    """
    Extracts key configuration information from a test run startup-configuration.json file.
    """

    try:
        resolved = resolve_file_path(config_file)
    except FileNotFoundError as err:
        format_error(str(err))
        sys.exit(1)

    try:
        with open(resolved, "r") as fh:
            data = json.load(fh)
    except json.JSONDecodeError:
        format_error(f"Invalid JSON in file: {resolved}")
        sys.exit(1)

    lines = []

    # Extract key configuration fields
    # The configuration structure varies, so we extract known fields safely
    _extract_field(lines, data, "testroot", "testroot")
    _extract_field(lines, data, "output_directory", "output_directory")
    _extract_field(lines, data, "runid", "runid")
    _extract_field(lines, data, "starttime", "starttime")

    # Logging levels
    log_lines = []
    _extract_field(log_lines, data, "console_log_level", "console", indent=2)
    _extract_field(log_lines, data, "file_log_level", "file", indent=2)
    if log_lines:
        lines.append(format_section("logging"))
        lines.extend(log_lines)

    # Debug settings
    debug_lines = []
    _extract_field(debug_lines, data, "debugger", "debugger", indent=2)
    _extract_field(debug_lines, data, "breakpoints", "breakpoints", indent=2)
    if debug_lines:
        lines.append(format_section("debug"))
        lines.extend(debug_lines)

    if lines:
        print("\n".join(lines))
    else:
        print("No configuration data extracted")


def _extract_field(lines: list, data: dict, source_key: str, output_key: str, indent: int = 0):
    """
        Extracts a field from the data dict and appends a formatted line if the value is set.

        :param lines: The list of output lines to append to.
        :param data: The JSON data dictionary.
        :param source_key: The key to look up in the data.
        :param output_key: The key name to use in the output.
        :param indent: Number of spaces to indent.
    """
    val = data.get(source_key)
    if val is None:
        environment = data.get("environment")
        envvar_name = ENVIRONMENT_VARIABLE_FOR_FIELD.get(source_key)
        if isinstance(environment, dict) and envvar_name is not None:
            val = environment.get(envvar_name)
    clean = omit_unset(val)
    if clean is not None:
        lines.append(format_kv(output_key, clean, indent=indent))
