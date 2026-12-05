"""
    Tests for :mod:`ccai.testbase.environment`: the environment masking helper (MYT-014) and
    the accessors that read the values the CLI stores (MYT-501, MYT-502, MYT-505).
"""

import os
import unittest

from unittest import mock

from ccai.testbase import environment


class EnvironmentMaskingTests(unittest.TestCase):
    """
        MYT-014: secret-looking variables are masked as '(hidden)' before the environment is
        written to a results file.
    """

    def test_secret_names_are_masked_case_insensitively(self):
        environ = {
            "FAKE_API_TOKEN": "v1",
            "fake_db_password": "v2",
            "AWS_SECRET_ACCESS_KEY": "v3",
            "MY_PASSWD": "v4",
            "GH_PAT": "v5",
            "SESSION_ID": "v6",
            "Http_Cookie": "v7",
            "BASIC_AUTH": "v8",
            "SERVICE_CREDENTIALS": "v9",
            "PATH": "/usr/bin:/bin",
            "HOME": "/home/someone",
        }
        masked = environment.create_masked_environment(environ)

        for name in ("FAKE_API_TOKEN", "fake_db_password", "AWS_SECRET_ACCESS_KEY", "MY_PASSWD", "GH_PAT",
                     "SESSION_ID", "Http_Cookie", "BASIC_AUTH", "SERVICE_CREDENTIALS"):
            self.assertEqual(masked[name], environment.MASKED_VALUE, name)

        self.assertEqual(masked["PATH"], "/usr/bin:/bin")
        self.assertEqual(masked["HOME"], "/home/someone")
        self.assertEqual(list(masked.keys()), sorted(environ.keys()))

    def test_url_passwords_are_masked_in_other_values(self):
        masked = environment.create_masked_environment({"FAKE_URL": "https://user:pw-123@example.invalid/x"})
        self.assertEqual(masked["FAKE_URL"], "https://user:(hidden)@example.invalid/x")

    def test_command_line_secret_options_are_masked(self):
        argv = ["testbase", "testing", "run", "--api-token", "t1", "--password=p1", "DB_SECRET=s1",
                "--root", "/r", "--url=https://u:p2@example.invalid"]
        masked = environment.mask_command_line(argv)
        joined = " ".join(masked)

        for value in ("t1", "p1", "s1", "p2"):
            self.assertNotIn(value, joined)
        self.assertIn("/r", masked)


class EnvironmentAccessorTests(unittest.TestCase):
    """
        MYT-501 / MYT-502 / MYT-505: the values the CLI stores through the runtime option
        overrides are understood by the accessors.
    """

    def test_breakpoints_list_forms(self):
        for stored in ("test-discovery,testrun-start", "['test-discovery', 'testrun-start']"):
            with mock.patch.dict(os.environ, {"AM_DEBUG_BREAKPOINTS": stored}):
                self.assertEqual(environment.get_debug_breakpoints(), ["test-discovery", "testrun-start"], stored)

    def test_diagnostics_details_value_enables_capture(self):
        with mock.patch.dict(os.environ, {"AM_DIAGNOSTICS_PRERUN": "{}", "AM_DIAGNOSTICS_POSTRUN": "{}"}):
            self.assertTrue(environment.diagnostics_prerun_enabled())
            self.assertTrue(environment.diagnostics_postrun_enabled())

        with mock.patch.dict(os.environ, {"AM_DIAGNOSTICS_PRERUN": "false", "AM_DIAGNOSTICS_POSTRUN": "0"}):
            self.assertFalse(environment.diagnostics_prerun_enabled())
            self.assertFalse(environment.diagnostics_postrun_enabled())

    def test_diagnostics_override_round_trip(self):
        from ccai.runtime.optionoverrides import AM_RUNTIME_OPTION_OVERRIDES
        from ccai.thisapp.persona import APP_PERSONA_ESTABLISHED, establish_app_persona

        if not APP_PERSONA_ESTABLISHED:
            establish_app_persona(name="codecraftai-testbase", logger_name="codecraftai-testbase",
                                  log_basename="codecraftai-testbase")

        saved = {name: os.environ.get(name) for name in ("AM_DIAGNOSTICS_PRERUN", "AM_DIAGNOSTICS_POSTRUN")}
        try:
            AM_RUNTIME_OPTION_OVERRIDES.override_diagnostics_prerun({})
            AM_RUNTIME_OPTION_OVERRIDES.override_diagnostics_postrun({})
            self.assertTrue(environment.diagnostics_prerun_enabled())
            self.assertTrue(environment.diagnostics_postrun_enabled())
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_job_seed(self):
        with mock.patch.dict(os.environ, {"AM_JOB_SEED": "fixed-seed-123"}):
            self.assertEqual(environment.get_job_seed(), "fixed-seed-123")

        with mock.patch.dict(os.environ, {"AM_JOB_SEED": "None"}):
            self.assertIsNone(environment.get_job_seed())


if __name__ == "__main__":
    unittest.main()
