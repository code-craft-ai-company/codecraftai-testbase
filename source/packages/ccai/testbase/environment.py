"""
    .. module:: ccai.testbase.environment
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Dependency-free access to the small set of environment-sourced knobs that the
               standalone ``testbase`` core needs.

    ``testbase`` is a near-standalone single-host test framework and must not depend on
    ``codecraftai-runtime``, ``codecraftai-this-app``, or ``codecraftai-configuration``. The richer
    ``RuntimeVariables`` descriptor set (now owned by ``ccai.thisapp``) is used only by the
    integration layer (``codecraftai-integration-runtime`` / ``IntegratedTestJob``).

    This module reads the handful of CORE test-execution knobs directly from ``os.environ`` so
    the framework has no dependency on the runtime/this-app variable machinery. The integration
    layer may still set these same environment variables (its richer machinery resolves them
    from files + the environment), so behaviour is consistent whether ``testbase`` runs standalone
    or under the integration runtime.

    Because the integration machinery stores variable values into ``os.environ`` as strings, an
    *unset* value is represented by the literal string ``"None"`` (or ``"null"`` / empty). The
    accessors here treat those sentinels as absent.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import List, Mapping, Optional, OrderedDict, Sequence

import collections
import os
import re


TRUE_TOKENS = ("1", "true", "yes", "on")

FALSE_TOKENS = ("0", "false", "no", "off")

NONE_TOKENS = ("", "none", "null")

MASKED_VALUE = "(hidden)"

SECRET_NAME_MARKERS = (
    "PASSWORD", "PASSWD", "SECRET", "TOKEN", "KEY", "CREDENTIAL", "AUTH", "COOKIE", "SESSION"
)
"""
    Case-insensitive markers: a variable (or command line option) whose NAME contains one of
    these is treated as holding a secret and its value is masked when it is written to a file.
"""

SECRET_NAME_WORD_MARKERS = ("PAT",)
"""
    Case-insensitive markers that only match a whole word of the name (words are separated by
    anything that is not a letter or digit), so ``GH_PAT`` is masked but ``PATH`` and
    ``PYTHONPATH`` are not.
"""

URL_USERINFO_PASSWORD_PATTERN = re.compile(r"(?P<prefix>[A-Za-z][A-Za-z0-9+.-]*://[^\s/@:]*:)(?P<password>[^\s/@]*)(?P<suffix>@)")


def _lookup(name: str) -> Optional[str]:
    """
        Reads an environment variable, treating the unset sentinels (``""``, ``"None"``,
        ``"null"``, case-insensitive) as absent.

        :param name: The environment variable name to read.

        :returns: The trimmed value, or ``None`` when unset or set to a sentinel.
    """
    raw_value = os.environ.get(name, None)
    if raw_value is None:
        return None

    trimmed = raw_value.strip()
    if trimmed.lower() in NONE_TOKENS:
        return None

    return trimmed


def get_testroot() -> Optional[str]:
    """
        Returns the configured test root directory, if any.

        :returns: The value of ``AM_TESTROOT`` or ``None`` when it is not set.
    """
    rtnval = _lookup("AM_TESTROOT")
    return rtnval


def get_output_directory() -> Optional[str]:
    """
        Returns the configured output directory, if any.

        :returns: The value of ``AM_OUTPUT_DIRECTORY`` or ``None`` when it is not set.
    """
    rtnval = _lookup("AM_OUTPUT_DIRECTORY")
    return rtnval


def get_run_id() -> Optional[str]:
    """
        Returns the run identifier from the environment, if any.

        :returns: The value of ``AM_RUN_ID`` or ``None`` when it is not set.
    """
    rtnval = _lookup("AM_RUN_ID")
    return rtnval


def get_debugger_name() -> Optional[str]:
    """
        Returns the configured debugger name, if any.

        :returns: The value of ``AM_DEBUG_DEBUGGER`` or ``None`` when it is not set.
    """
    rtnval = _lookup("AM_DEBUG_DEBUGGER")
    return rtnval


def get_debug_breakpoints() -> Optional[List[str]]:
    """
        Returns the list of configured well-known breakpoints, if any.

        The environment value is a comma-separated list of breakpoint names.  The CLI stores
        the ``--breakpoint`` list through the runtime option overrides, which write the Python
        representation of the list (``"['test-discovery', 'testrun-start']"``); the brackets
        and quotes of that form are removed so both forms give the same names.

        :returns: A list of breakpoint name strings, or ``None`` when not configured.
    """
    raw_value = _lookup("AM_DEBUG_BREAKPOINTS")
    if raw_value is None:
        return None

    if raw_value.startswith("[") and raw_value.endswith("]"):
        raw_value = raw_value[1:-1]

    parts = raw_value.split(",")
    breakpoints = []
    for part in parts:
        trimmed = part.strip().strip("\"'").strip()
        if len(trimmed) > 0:
            breakpoints.append(trimmed)

    return breakpoints


def diagnostics_prerun_enabled() -> bool:
    """
        Indicates whether pre-run diagnostic capture is enabled.

        The CLI ``--prerun-diagnostic`` flag stores a diagnostics details value (``{}``) rather
        than a boolean token, so any set value other than a false token (``0``, ``false``, ``no``,
        ``off``) enables the capture.

        :returns: ``True`` when ``AM_DIAGNOSTICS_PRERUN`` is set to anything but a false token.
    """
    raw_value = _lookup("AM_DIAGNOSTICS_PRERUN")
    if raw_value is None:
        return False

    rtnval = raw_value.lower() not in FALSE_TOKENS
    return rtnval


def diagnostics_postrun_enabled() -> bool:
    """
        Indicates whether post-run diagnostic capture is enabled.

        The CLI ``--postrun-diagnostic`` flag stores a diagnostics details value (``{}``) rather
        than a boolean token, so any set value other than a false token (``0``, ``false``, ``no``,
        ``off``) enables the capture.

        :returns: ``True`` when ``AM_DIAGNOSTICS_POSTRUN`` is set to anything but a false token.
    """
    raw_value = _lookup("AM_DIAGNOSTICS_POSTRUN")
    if raw_value is None:
        return False

    rtnval = raw_value.lower() not in FALSE_TOKENS
    return rtnval


def get_testrun_timeout() -> Optional[int]:
    """
        Returns the configured test-run timeout in seconds, if any.

        :returns: An integer number of seconds, or ``None`` when not configured.
        :raises ValueError: When ``AM_TESTRUN_TIMEOUT`` is set to a non-sentinel, non-integer value.
    """
    raw_value = _lookup("AM_TESTRUN_TIMEOUT")
    if raw_value is None:
        return None

    timeout_seconds = int(raw_value)
    return timeout_seconds


def get_job_seed() -> Optional[str]:
    """
        Returns the job seed set for the run (``--job-seed``), if any.

        :returns: The value of ``AM_JOB_SEED`` or ``None`` when it is not set.
    """
    rtnval = _lookup("AM_JOB_SEED")
    return rtnval


def is_secret_variable_name(name: str) -> bool:
    """
        Indicates if a variable or option name looks like it holds a secret.

        The check is case-insensitive.  A name matches when it contains one of
        :data:`SECRET_NAME_MARKERS` or has one of :data:`SECRET_NAME_WORD_MARKERS` as a whole word.

        :param name: The environment variable or command line option name.

        :returns: ``True`` when the value of the name must be masked.
    """
    upper_name = name.upper()

    rtnval = False
    for marker in SECRET_NAME_MARKERS:
        if marker in upper_name:
            rtnval = True
            break

    if not rtnval:
        name_words = re.split(r"[^A-Z0-9]+", upper_name)
        for marker in SECRET_NAME_WORD_MARKERS:
            if marker in name_words:
                rtnval = True
                break

    return rtnval


def mask_url_passwords(text: str) -> str:
    """
        Masks the password of every URL with user information (``scheme://user:password@host``)
        found in a string.

        :param text: The text to mask.

        :returns: The text with each URL password replaced by :data:`MASKED_VALUE`.
    """
    rtnval = URL_USERINFO_PASSWORD_PATTERN.sub(lambda mobj: mobj.group("prefix") + MASKED_VALUE + mobj.group("suffix"), text)
    return rtnval


def create_masked_environment(environ: Optional[Mapping[str, str]] = None) -> OrderedDict[str, str]:
    """
        Creates a copy of an environment that is safe to write to a results file: the value of
        every variable whose name looks like it holds a secret (see :func:`is_secret_variable_name`)
        is replaced by :data:`MASKED_VALUE`, and passwords embedded in URLs are masked in all
        other values.  The variables are sorted by name.

        This is the one masking helper of the suite; ``codecraftai-testplus`` reuses it.

        :param environ: The environment to copy, ``os.environ`` when not given.

        :returns: An ordered dictionary of the masked environment.
    """
    if environ is None:
        environ = os.environ

    masked_env = collections.OrderedDict()

    env_keys = [k for k in environ.keys()]
    env_keys.sort()
    for ek in env_keys:
        if is_secret_variable_name(ek):
            masked_env[ek] = MASKED_VALUE
        else:
            masked_env[ek] = mask_url_passwords(environ[ek])

    return masked_env


def mask_command_line(argv: Sequence[str]) -> List[str]:
    """
        Creates a copy of a command line that is safe to write to a results file.  The value of
        an option whose name looks like it holds a secret is masked, both in the ``--name=value``
        and the ``--name value`` form, as is a ``NAME=value`` argument with a secret-looking name,
        and passwords embedded in URLs are masked in every argument.

        :param argv: The command line arguments, for example ``sys.argv``.

        :returns: The list of masked arguments.
    """
    masked_args = []

    mask_next = False
    for arg in argv:
        if mask_next:
            mask_next = False
            if not arg.startswith("-"):
                masked_args.append(MASKED_VALUE)
                continue

        if "=" in arg:
            arg_name, _ = arg.split("=", 1)
            if is_secret_variable_name(arg_name.lstrip("-")):
                masked_args.append(arg_name + "=" + MASKED_VALUE)
                continue
        elif arg.startswith("-") and is_secret_variable_name(arg.lstrip("-")):
            mask_next = True

        masked_args.append(mask_url_passwords(arg))

    return masked_args
