"""
    End-to-end runner outcome tests (Mythos MYT-014, 122, 123, 124, 125, 126, 127, 129, 130, 499,
    500, 505, 509, 510, 511, 814, 820).

    Each test writes a throw-away test root into a temporary directory and runs the real
    ``testbase testing run`` command in a subprocess with a minimal environment, a temporary
    HOME and ``--output`` in the temporary directory, then checks the exit code, the console
    output and the result files.
"""

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

from ccai_tests.testbase.integration.subprocessenv import minimal_subprocess_environment


CLI_BOOTSTRAP = "import sys; from ccai.testbase.cli.testbase_command import testbase_root_command; sys.exit(testbase_root_command())"

OK_MODULE = """
def test_one():
    print("TEST ONE RAN")

def test_two():
    print("TEST TWO RAN")
"""


class RunnerOutcomeHarness(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.root = os.path.join(self.tmp, "vtb")
        self.home = os.path.join(self.tmp, "home")
        self.output = os.path.join(self.tmp, "out")
        os.makedirs(self.home)
        self._write("__testroot__.py", 'ROOT_TYPE = "testbase"\n')
        self._write("tests/__init__.py", "")
        return

    def tearDown(self):
        self._tmp.cleanup()
        return

    def _write(self, relpath: str, content: str):
        full = os.path.join(self.root, *relpath.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        testsdir = os.path.join(self.root, "tests")
        pkgdir = os.path.dirname(full)
        while pkgdir.startswith(testsdir) and pkgdir != testsdir:
            init = os.path.join(pkgdir, "__init__.py")
            if not os.path.exists(init):
                open(init, "w").close()
            pkgdir = os.path.dirname(pkgdir)
        with open(full, "w") as f:
            f.write(textwrap.dedent(content))
        return

    def _env(self, extra=None):
        env = minimal_subprocess_environment()
        env["HOME"] = self.home
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p and p != os.getcwd())
        if extra:
            env.update(extra)
        return env

    def run_cli(self, *args, extra_env=None, timeout=180):
        cmd = [sys.executable, "-B", "-c", CLI_BOOTSTRAP] + list(args)
        proc = subprocess.run(cmd, cwd=self.tmp, env=self._env(extra_env), capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout + proc.stderr

    def run_tests(self, include, *extra, extra_env=None, timeout=180):
        return self.run_cli("testing", "run", "--root", self.root, "--includes=" + include,
                            "--output=" + self.output, *extra, extra_env=extra_env, timeout=timeout)

    def results_file(self, name):
        for dirpath, _, filenames in os.walk(self.output):
            if name in filenames:
                return os.path.join(dirpath, name)
        self.fail("%s not found under %s" % (name, self.output))


class ImportErrorOutcomeTests(RunnerOutcomeHarness):

    def test_import_error_fails_the_run(self):
        """MYT-129: a test module that fails to import is ERRORED and the run exits non-zero."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        self._write("tests/pkg/test_broken.py", "import module_that_does_not_exist_xyz\n\ndef test_never():\n    pass\n")
        code, out = self.run_tests("vtb.tests.pkg")
        with open(self.results_file("testrun_summary.json")) as f:
            summary = json.load(f)
        self.assertNotEqual(summary.get("result"), "PASSED", "summary reports PASSED although a module failed to import")
        self.assertNotEqual(code, 0, "exit code 0 although a module failed to import")
        self.assertIn("TEST ONE RAN", out)

    def test_import_errors_recorded_when_no_test_collected(self):
        """MYT-509: import_errors.jsos names the module even when discovery yields zero tests."""
        self._write("tests/only/test_broken.py", "import module_that_does_not_exist_xyz\n\ndef test_never():\n    pass\n")
        code, out = self.run_tests("vtb.tests.only")
        self.assertNotEqual(code, 0)
        with open(self.results_file("import_errors.jsos")) as f:
            content = f.read()
        self.assertIn("test_broken", content, "import_errors.jsos is empty when every included module failed to import")


class ScopeExceptionOutcomeTests(RunnerOutcomeHarness):

    def test_module_resource_teardown_exception_fails_the_run(self):
        """MYT-123: an exception raised after 'yield' in a package-scoped factory fails the run."""
        self._write("tests/td/test_td.py", """
            from typing import Generator
            from ccai import testbase
            from ccai.testbase.resourcelifespan import ResourceLifespan

            @testbase.register.resource_factory()
            def create_gamma(constraints={}) -> Generator[str, None, None]:
                yield "gamma"
                raise RuntimeError("cleanup failed")

            testbase.originate.parameter(create_gamma, identifier="gamma", life_span=ResourceLifespan.Package)

            def test_uses_gamma(gamma):
                assert gamma == "gamma"
        """)
        code, out = self.run_tests("vtb.tests.td")
        self.assertIn("cleanup failed", out)
        self.assertNotEqual(code, 0, "teardown exception was swallowed and the run exited 0")

    def test_run_timeout_stops_remaining_tests(self):
        """MYT-124: --timeout stops the run, not only the test that happens to be running."""
        self._write("tests/slow/test_slow.py", """
            import time

            def _busy(secs):
                end = time.time() + secs
                while time.time() < end:
                    pass

            def test_a_busy():
                _busy(4)

            def test_b_after():
                print("TEST B RAN AFTER TIMEOUT")

            def test_c_after():
                print("TEST C RAN AFTER TIMEOUT")
        """)
        code, out = self.run_tests("vtb.tests.slow", "--timeout=1")
        self.assertNotIn("RAN AFTER TIMEOUT", out, "tests kept running after the run timeout fired")
        self.assertIn("exceeded the configured timeout", out)
        self.assertNotEqual(code, 0)

    def test_keyboard_interrupt_aborts_the_run(self):
        """MYT-125: KeyboardInterrupt raised in a test ends the run with a non-zero exit code."""
        self._write("tests/kbd/test_kbd.py", """
            def test_a():
                pass

            def test_b():
                raise KeyboardInterrupt()

            def test_c():
                print("TEST C RAN AFTER KeyboardInterrupt")
        """)
        code, out = self.run_tests("vtb.tests.kbd")
        self.assertNotIn("TEST C RAN AFTER KeyboardInterrupt", out)
        self.assertNotEqual(code, 0)

    def test_configuration_error_ends_the_run(self):
        """MYT-125: ConfigurationError (BaseException by design) ends the run, it is not downgraded to one errored test."""
        self._write("tests/cfg/test_cfg.py", """
            from ccai.errors.exceptions import ConfigurationError

            def test_a():
                raise ConfigurationError("bad configuration")

            def test_b():
                print("TEST B RAN AFTER ConfigurationError")
        """)
        code, out = self.run_tests("vtb.tests.cfg")
        self.assertNotIn("TEST B RAN AFTER ConfigurationError", out)
        self.assertNotEqual(code, 0)


class ResourceInjectionOutcomeTests(RunnerOutcomeHarness):

    def test_same_named_factories_in_different_modules_are_not_shadowed(self):
        """MYT-127: each module's test receives the resource built by its own factory."""
        for mod in ("a", "b"):
            self._write("tests/shadow/test_mod_%s.py" % mod, """
                from typing import Generator
                from ccai import testbase

                @testbase.register.resource_factory()
                def create_thing(constraints={}) -> Generator[str, None, None]:
                    yield "thing-from-%s"

                @testbase.attach.parameter(create_thing, identifier="thing")
                def test_thing_%s(thing):
                    assert thing == "thing-from-%s", thing
            """ % (mod, mod, mod))
        code, out = self.run_tests("vtb.tests.shadow")
        self.assertEqual(code, 0, "a test received another module's same-named factory output:\n" + out[-3000:])

    def test_attach_parameter_delivers_constraints(self):
        """MYT-122 (a): attach.parameter(constraints=...) reaches the factory."""
        self._write("tests/cons/test_cons.py", """
            from typing import Generator
            from ccai import testbase

            @testbase.register.resource_factory()
            def create_widget(constraints=None) -> Generator[dict, None, None]:
                yield constraints

            @testbase.attach.parameter(create_widget, identifier="widget", constraints={"size": 3})
            def test_widget(widget):
                assert widget == {"size": 3}, widget
        """)
        code, out = self.run_tests("vtb.tests.cons")
        self.assertEqual(code, 0, "factory did not receive the declared constraints:\n" + out[-3000:])

    def test_originate_parameter_with_constraints_session_scope(self):
        """MYT-122 (b): originate.parameter(..., constraints=...) works for a session-scoped resource."""
        self._write("tests/cons2/test_cons2.py", """
            from typing import Generator
            from ccai import testbase
            from ccai.testbase.resourcelifespan import ResourceLifespan

            @testbase.register.resource_factory()
            def create_gadget(constraints=None) -> Generator[dict, None, None]:
                yield constraints

            testbase.originate.parameter(create_gadget, identifier="gadget", life_span=ResourceLifespan.Session, constraints={"size": 3})

            def test_with_gadget(gadget):
                assert gadget == {"size": 3}, gadget
        """)
        code, out = self.run_tests("vtb.tests.cons2")
        self.assertNotIn("NameError", out)
        self.assertEqual(code, 0, out[-3000:])

    def _write_alpha_beta_module(self, relpath: str, originations: str):
        self._write(relpath, textwrap.dedent("""
            from typing import Generator
            from ccai import testbase
            from ccai.testbase.resourcelifespan import ResourceLifespan

            @testbase.register.resource_factory()
            def create_alpha(constraints={}) -> Generator[int, None, None]:
                print("ALPHA SETUP")
                yield 1
                print("ALPHA TEARDOWN")

            @testbase.register.resource_factory()
            def create_beta(constraints={}) -> Generator[int, None, None]:
                raise RuntimeError("beta setup failed")
                yield 2
        """) + textwrap.dedent(originations))
        return

    def test_outer_resource_teardown_runs_when_inner_factory_fails(self):
        """MYT-126: teardown of an already-created package resource runs when a later factory raises during setup."""
        self._write_alpha_beta_module("tests/leak/test_leak.py", """
            testbase.originate.parameter(create_alpha, identifier="alpha", life_span=ResourceLifespan.Package)
            testbase.originate.parameter(create_beta, identifier="beta", life_span=ResourceLifespan.Package)

            def test_uses_both(alpha, beta):
                pass
        """)
        code, out = self.run_tests("vtb.tests.leak")
        self.assertIn("ALPHA SETUP", out)
        self.assertIn("ALPHA TEARDOWN", out, "alpha was created but its teardown never ran")
        self.assertNotEqual(code, 0)

    def test_outer_session_resource_teardown_runs_when_inner_factory_fails(self):
        """MYT-126: teardown of an already-created session resource runs when a later session factory raises."""
        self._write_alpha_beta_module("tests/leaks/test_leaks.py", """
            testbase.originate.parameter(create_alpha, identifier="alpha", life_span=ResourceLifespan.Session)
            testbase.originate.parameter(create_beta, identifier="beta", life_span=ResourceLifespan.Session)

            def test_uses_both(alpha, beta):
                pass
        """)
        code, out = self.run_tests("vtb.tests.leaks")
        self.assertIn("ALPHA SETUP", out)
        self.assertIn("ALPHA TEARDOWN", out, "alpha was created but its teardown never ran")
        self.assertNotEqual(code, 0)

    def test_outer_test_local_resource_teardown_runs_when_inner_factory_fails(self):
        """MYT-126: teardown of an already-created test-local resource runs when a later test-local factory raises."""
        self._write_alpha_beta_module("tests/leakt/test_leakt.py", """
            @testbase.attach.parameter(create_alpha, identifier="alpha")
            @testbase.attach.parameter(create_beta, identifier="beta")
            def test_uses_both(alpha, beta):
                pass
        """)
        code, out = self.run_tests("vtb.tests.leakt")
        self.assertIn("ALPHA SETUP", out)
        self.assertIn("ALPHA TEARDOWN", out, "alpha was created but its teardown never ran")
        self.assertNotEqual(code, 0)


class SelectionOutcomeTests(RunnerOutcomeHarness):

    def _tree(self):
        for rel in ("unit/test_a", "unit/test_abc", "unit/sub/test_a", "unit2/test_a", "slow/test_s"):
            name = rel.replace("/", "_")
            self._write("tests/sel/%s.py" % rel, 'def test_%s():\n    print("RAN %s")\n' % (name, rel))
        return

    def test_exclude_module_is_not_run(self):
        """MYT-130: --excludes excludes a package."""
        self._tree()
        code, out = self.run_tests("vtb.tests.sel", "--excludes=vtb.tests.sel.slow")
        self.assertIn("RAN unit/test_a", out)
        self.assertNotIn("RAN slow/test_s", out, "excluded package was run")

    def test_exclude_single_test_is_not_run(self):
        """MYT-130: a test-level exclude ('module@#test') excludes only that test."""
        self._write("tests/one/test_pair.py", 'def test_keep():\n    print("RAN KEEP")\n\ndef test_drop():\n    print("RAN DROP")\n')
        code, out = self.run_tests("vtb.tests.one", "--excludes=vtb.tests.one.test_pair@#test_drop")
        self.assertIn("RAN KEEP", out)
        self.assertNotIn("RAN DROP", out, "excluded test was run")

    def test_include_module_does_not_match_name_prefixes(self):
        """MYT-511: include 'pkg.unit.test_a' does not pull in test_abc, unit/sub/test_a or unit2/test_a."""
        self._tree()
        code, out = self.run_tests("vtb.tests.sel.unit.test_a")
        self.assertIn("RAN unit/test_a", out)
        self.assertNotIn("RAN unit/test_abc", out)
        self.assertNotIn("RAN unit/sub/test_a", out)
        self.assertNotIn("RAN unit2/test_a", out)


class OutputOutcomeTests(RunnerOutcomeHarness):

    def test_startup_configuration_masks_secret_like_variables(self):
        """MYT-014: secret-looking environment variables are not written in clear text."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        fake = {
            "FAKE_API_TOKEN": "fake-token-value-1",
            "FAKE_SECRET_ACCESS_KEY": "fake-secret-value-2",
            "fake_db_password": "fake-password-value-3",
            "FAKE_URL": "https://user:fake-url-password-4@example.invalid/x",
        }
        code, out = self.run_tests("vtb.tests.pkg", extra_env=fake)
        with open(self.results_file("startup-configuration.json")) as f:
            content = f.read()
        for value in ("fake-token-value-1", "fake-secret-value-2", "fake-password-value-3", "fake-url-password-4"):
            self.assertNotIn(value, content)
        self.assertIn("(hidden)", content)
        if os.name == "posix":
            mode = os.stat(self.results_file("startup-configuration.json")).st_mode & 0o777
            self.assertEqual(mode & 0o077, 0, "startup-configuration.json is readable by group/other (mode %o)" % mode)

    def test_job_seed_option_is_honoured(self):
        """MYT-505: --job-seed is the seed recorded for a standalone run."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        code, out = self.run_tests("vtb.tests.pkg", "--job-seed=fixed-seed-123")
        with open(self.results_file("testrun_summary.json")) as f:
            summary = json.load(f)
        self.assertEqual(summary["job"]["seed"], "fixed-seed-123")

    def test_summary_start_and_stop_use_one_format(self):
        """MYT-820: start and stop are written in the same timezone-aware ISO format."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        code, out = self.run_tests("vtb.tests.pkg")
        with open(self.results_file("testrun_summary.json")) as f:
            summary = json.load(f)
        self.assertIn("T", summary["stop"], "stop is not ISO formatted: %r" % summary["stop"])
        self.assertTrue(summary["start"].endswith("+00:00") or summary["start"].endswith("Z"), "start has no UTC offset: %r" % summary["start"])
        self.assertTrue(summary["stop"].endswith("+00:00") or summary["stop"].endswith("Z"), "stop has no UTC offset: %r" % summary["stop"])

    def test_agents_config_extract_reports_fields(self):
        """MYT-499: 'agents config extract' extracts fields from a real startup-configuration.json."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        self.run_tests("vtb.tests.pkg")
        code, out = self.run_cli("agents", "config", "extract", "--config-file", self.results_file("startup-configuration.json"))
        self.assertNotIn("No configuration data extracted", out)

    def test_agents_testresult_failures_shows_assertion_detail(self):
        """MYT-814: 'agents testresult failures' shows the reason for a FAILED test."""
        self._write("tests/fail/test_fail.py", 'def test_fails():\n    assert 1 == 2, "MARKER-ASSERTION-TEXT"\n')
        self.run_tests("vtb.tests.fail")
        code, out = self.run_cli("agents", "testresult", "failures", "--results-file", self.results_file("testrun_results_stream.jsos"))
        self.assertIn("MARKER-ASSERTION-TEXT", out)

    def test_sequencer_mark_activity_records_activity(self):
        """MYT-510: TestSequencer.mark_activity() reaches the active test scope's activity stream."""
        self._write("tests/act/test_act.py", """
            from ccai.testbase.sequencing.sequencertestscope import SequencerTestScope as TestScope

            def test_marks(tscope: TestScope):
                tscope._sequencer.mark_activity("MARKER-ACTIVITY", target="dut")
        """)
        self.run_tests("vtb.tests.act")
        found = False
        for dirpath, _, filenames in os.walk(self.output):
            if "activity.jsos" in filenames:
                with open(os.path.join(dirpath, "activity.jsos")) as f:
                    found = found or "MARKER-ACTIVITY" in f.read()
        self.assertTrue(found, "sequencer.mark_activity() recorded nothing")


class JobsCommandOutcomeTests(RunnerOutcomeHarness):

    def test_jobs_run_executes_a_job_class(self):
        """MYT-500: 'testbase testing jobs run --job pkg.mod@JobClass' runs the job."""
        self._write("tests/pkg/test_ok.py", OK_MODULE)
        self._write("jobs/__init__.py", "")
        self._write("jobs/myjobs.py", """
            from ccai.testbase.testjob import DefaultTestJob

            class MyJob(DefaultTestJob):
                def __init__(self, logger, testroot, **kwargs):
                    super().__init__(logger, testroot, includes=["vtb.tests.pkg"])
        """)
        code, out = self.run_cli("testing", "jobs", "run", "--root", self.root, "--job", "vtb.jobs.myjobs@MyJob", "--output", self.output)
        self.assertNotIn("TestBaseExtensionProtocol", out)
        self.assertIn("TEST ONE RAN", out)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
