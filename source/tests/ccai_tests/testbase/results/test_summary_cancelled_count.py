"""
    .. module:: ccai_tests.testbase.results.test_summary_cancelled_count
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Unit tests for the 'cancelled' count of the run summary (testrun_summary.json, the CSV
               summary, the human-readable summary and the 'testbase agents summary' readers).

    .. moduleauthor:: CodeCraftX
"""

__author__ = "CodeCraftX"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import csv
import json
import os
import shutil
import tempfile
import unittest

from datetime import datetime
from io import StringIO
from unittest.mock import patch

from ccai.errors.xtraceback import TracebackDetail

from ccai.testbase.cli.cmdtree.agents.summary.compare import command_agents_summary_compare
from ccai.testbase.cli.cmdtree.agents.summary.extract import command_agents_summary_extract

from ccai.testbase.results.model.renderinfo import RenderInfo
from ccai.testbase.results.model.testresult import TestResult
from ccai.testbase.results.recorders.csvresultrecorder import CsvResultRecorder, SUMMARY_CSV_HEADERS
from ccai.testbase.results.recorders.jsonresultrecorder import JsonResultRecorder


# A summary as written before 1.6.0: no 'cancelled' count.
OLD_SUMMARY = {
    "version": "2",
    "title": "Test Job",
    "runid": "(not-set)",
    "start": "2026-02-22T17:21:51.087387",
    "stop": "2026-02-22 17:21:59.824319",
    "result": "PASSED",
    "apod": "(not-set)",
    "totals": None,
    "running": {},
    "detail": {
        "errors": 0,
        "failed": 0,
        "skipped": 1,
        "passed": 4,
        "total": 5
    }
}


def _make_test_result(index: int) -> TestResult:
    """
        Build an unfinished test result.

        :param index: A number that makes the name and instance unique.

        :returns: The test result.
    """
    rtnval = TestResult(f"inst-{index}", f"pkg.module#test_{index}", "parent-1", [], {})
    return rtnval


class _RecorderSummaryTestBase(unittest.TestCase):
    """
        Shared fixtures: a recorder rooted in a temporary folder.
    """

    recorder_type = JsonResultRecorder
    summary_basename = "testrun_summary.json"

    def setUp(self):

        self.temp_dir = tempfile.mkdtemp()

        self.render_info = RenderInfo(
            title="Cancelled Count Run",
            summary_filename=os.path.join(self.temp_dir, self.summary_basename),
            summary_template=os.path.join(self.temp_dir, "template.html"),
            stream_results_filename=os.path.join(self.temp_dir, "results.jsos"),
            consolidated_results_filename=os.path.join(self.temp_dir, "consolidated.json"),
            static_resource_source=None,
            static_resource_destination=self.temp_dir
        )

        with open(self.render_info.summary_template, "w") as tout:
            tout.write("<html></html>")

        self.recorder = self.recorder_type(runid="cancelled-count-run", start=datetime.now(),
                                           render_info=self.render_info)
        self.recorder.__enter__()
        return

    def tearDown(self):

        self.recorder.finalize()
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        return

    def _record_passed(self, index: int):

        result = _make_test_result(index)
        result.finalize()
        self.recorder.record(result)
        return

    def _record_cancelled(self, index: int):

        result = _make_test_result(index)
        result.mark_cancelled()
        result.finalize()
        self.recorder.record(result)
        return

    def _record_failed(self, index: int):

        result = _make_test_result(index)
        result.add_failure(TracebackDetail(extype="AssertionError", exargs=["assert failed"], traces=[]))
        result.finalize()
        self.recorder.record(result)
        return


class JsonSummaryCancelledCountTests(_RecorderSummaryTestBase):
    """
        Verifies the 'cancelled' count of testrun_summary.json.
    """

    def _read_summary(self) -> dict:

        self.recorder.finalize()

        with open(self.render_info.summary_filename, "r") as sin:
            rtnval = json.load(sin)

        return rtnval

    def test_summary_counts_cancelled_results(self):

        self._record_passed(1)
        self._record_cancelled(2)

        summary = self._read_summary()

        self.assertEqual(summary["detail"]["cancelled"], 1)
        return

    def test_summary_without_cancelled_results_has_a_zero_count(self):

        self._record_passed(1)

        summary = self._read_summary()

        self.assertEqual(summary["detail"]["cancelled"], 0)
        return

    def test_summary_keeps_the_existing_counts(self):

        self._record_passed(1)
        self._record_cancelled(2)

        summary = self._read_summary()

        expected = {"errors": 0, "failed": 0, "skipped": 0, "passed": 1, "total": 2}
        actual = {key: summary["detail"][key] for key in expected}
        self.assertEqual(actual, expected)
        return

    def test_a_cancelled_result_does_not_change_a_passing_run(self):

        # The overall status rule is unchanged: only errors and failures fail a run.
        self._record_passed(1)
        self._record_cancelled(2)

        summary = self._read_summary()

        self.assertEqual(summary["result"], "PASSED")
        return

    def test_a_failure_still_fails_a_run_with_a_cancelled_result(self):

        self._record_cancelled(1)
        self._record_failed(2)

        summary = self._read_summary()

        self.assertEqual(summary["result"], "FAILED")
        return

    def test_a_cancelled_result_is_not_counted_as_unknown(self):

        self._record_cancelled(1)

        self.assertEqual(self.recorder._unknown_count, 0)
        return

    def test_the_text_summary_shows_the_cancelled_count(self):

        self._record_cancelled(1)
        self.recorder.finalize()

        lines = self.recorder.format_lines()

        self.assertIn("    Cancelled: 1", lines)
        return


class CsvSummaryCancelledCountTests(_RecorderSummaryTestBase):
    """
        Verifies the 'cancelled' column of the CSV summary.
    """

    recorder_type = CsvResultRecorder
    summary_basename = "summary.csv"

    def _read_summary_row(self) -> dict:

        self.recorder.finalize()

        with open(self.render_info.summary_filename, "r", newline="") as sin:
            rows = list(csv.reader(sin))

        rtnval = dict(zip(rows[0], rows[1]))
        return rtnval

    def test_cancelled_is_the_last_column(self):

        # Appended so the positions of the earlier columns do not move.
        self.assertEqual(SUMMARY_CSV_HEADERS[-1], "cancelled")
        return

    def test_csv_summary_counts_cancelled_results(self):

        self._record_passed(1)
        self._record_cancelled(2)

        row = self._read_summary_row()

        self.assertEqual(row["cancelled"], "1")
        return

    def test_csv_summary_without_cancelled_results_has_a_zero_count(self):

        self._record_passed(1)

        row = self._read_summary_row()

        self.assertEqual(row["cancelled"], "0")
        return


class SummaryReaderCancelledCountTests(unittest.TestCase):
    """
        Verifies that the 'testbase agents summary' readers handle summaries with and without the
        'cancelled' count.
    """

    def setUp(self):

        self.temp_dir = tempfile.mkdtemp()

        new_summary = json.loads(json.dumps(OLD_SUMMARY))
        new_summary["detail"]["cancelled"] = 2
        new_summary["detail"]["total"] = 7

        self.old_path = self._write_summary("old_summary.json", OLD_SUMMARY)
        self.new_path = self._write_summary("new_summary.json", new_summary)
        return

    def tearDown(self):

        shutil.rmtree(self.temp_dir, ignore_errors=True)
        return

    def _write_summary(self, basename: str, data: dict) -> str:

        rtnval = os.path.join(self.temp_dir, basename)
        with open(rtnval, "w") as sout:
            json.dump(data, sout)

        return rtnval

    def _run(self, command, **kwargs) -> str:

        captured = StringIO()
        with patch("sys.stdout", captured):
            command._callable(**kwargs)

        rtnval = captured.getvalue()
        return rtnval

    def test_extract_reads_an_old_summary_as_zero_cancelled(self):

        output = self._run(command_agents_summary_extract, summary_file=self.old_path)

        self.assertIn("cancelled: 0", output)
        return

    def test_extract_keeps_the_old_counts_of_an_old_summary(self):

        output = self._run(command_agents_summary_extract, summary_file=self.old_path)

        self.assertIn("skipped: 1", output)
        return

    def test_extract_shows_the_cancelled_count(self):

        output = self._run(command_agents_summary_extract, summary_file=self.new_path)

        self.assertIn("cancelled: 2", output)
        return

    def test_compare_an_old_baseline_with_a_new_summary(self):

        output = self._run(command_agents_summary_compare, baseline=self.old_path, current=self.new_path)

        self.assertIn("cancelled: +2", output)
        return

    def test_compare_cancelled_results_are_not_a_regression(self):

        output = self._run(command_agents_summary_compare, baseline=self.old_path, current=self.new_path)

        self.assertIn("PASSED (stable)", output)
        return


if __name__ == "__main__":
    unittest.main()
