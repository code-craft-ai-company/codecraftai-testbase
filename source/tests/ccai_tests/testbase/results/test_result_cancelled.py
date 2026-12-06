"""
    .. module:: ccai_tests.testbase.results.test_result_cancelled
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Unit tests for cancelled results: ProgressCode.Cancelled, ResultNode.mark_cancelled,
               TaskingResult.from_dict and the progress aggregation of cancelled tasks.

    .. moduleauthor:: CodeCraftX
"""

__author__ = "CodeCraftX"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import json
import unittest

from datetime import datetime

from ccai.errors.exceptions import TaskingGroupRuntimeError
from ccai.errors.xtraceback import OriginDetail, TraceDetail, TracebackDetail

from ccai.testbase.results.model.nestedprogressinfo import NestedProgressInfo
from ccai.testbase.results.model.progressaggregator import ProgressAggregator
from ccai.testbase.results.model.progresscode import ProgressCode
from ccai.testbase.results.model.progressinfo import ProgressInfo
from ccai.testbase.results.model.progresstype import ProgressType
from ccai.testbase.results.model.resultcode import ResultCode
from ccai.testbase.results.model.resultnode import ResultNode
from ccai.testbase.results.model.resulttype import ResultType
from ccai.testbase.results.model.taskingresult import TaskingResult, verify_tasking_results
from ccai.testbase.results.model.testresult import TestResult


def _make_traceback_detail(extype: str = "RuntimeError", message: str = "boom") -> TracebackDetail:
    """
        Build a traceback detail with one frame.

        :param extype: The exception type name.
        :param message: The exception argument.

        :returns: The traceback detail.
    """
    origin = OriginDetail(file="tasking_file.py", lineno=12, scope="perform")
    trace = TraceDetail(origin=origin, call="perform()", code=["raise RuntimeError('boom')"],
                        context={"iteration": "3"})
    rtnval = TracebackDetail(extype=extype, exargs=[message], traces=[trace])
    return rtnval


def _make_cancelled_tasking_result() -> TaskingResult:
    """
        Build a finalized, cancelled tasking result.

        :returns: The tasking result.
    """
    rtnval = TaskingResult("task-1", "pkg.module@HelloWorldTasking", "parent-1", "worker-a", prefix="hello")
    rtnval.mark_cancelled()
    rtnval.finalize()
    return rtnval


def _make_progress_info(status: ProgressCode) -> ProgressInfo:
    """
        Build a progress info with the given status.

        :param status: The progress status.

        :returns: The progress info.
    """
    rtnval = ProgressInfo(
        id="task-1",
        category="tasking",
        moniker="HelloWorldTasking",
        ptype=ProgressType.NumericRange,
        range_min="0",
        range_max="60",
        position="8",
        status=status,
        when=datetime(2026, 12, 5, 12, 0, 0, 123456),
        data=None
    )
    return rtnval


class ProgressCodeCancelledTests(unittest.TestCase):
    """
        Verifies the Cancelled progress code and its serialization.
    """

    def test_cancelled_value_is_its_name(self):

        self.assertEqual(ProgressCode.Cancelled.value, "Cancelled")
        return

    def test_cancelled_is_looked_up_by_value(self):

        self.assertIs(ProgressCode("Cancelled"), ProgressCode.Cancelled)
        return

    def test_cancelled_is_the_last_member(self):

        # The existing members keep their positions.
        self.assertEqual(list(ProgressCode)[-1], ProgressCode.Cancelled)
        return

    def test_progress_info_serializes_cancelled(self):

        as_dict = _make_progress_info(ProgressCode.Cancelled).as_dict()

        self.assertEqual(as_dict["status"], "Cancelled")
        return

    def test_progress_info_json_round_trip_keeps_cancelled(self):

        original = _make_progress_info(ProgressCode.Cancelled)

        rebuilt = ProgressInfo.from_dict(json.loads(json.dumps(original.as_dict())))

        self.assertEqual(rebuilt.status, ProgressCode.Cancelled)
        return

    def test_nested_progress_info_json_round_trip_keeps_cancelled(self):

        original = NestedProgressInfo.from_progress_info(_make_progress_info(ProgressCode.Cancelled))

        rebuilt = NestedProgressInfo.from_dict(json.loads(json.dumps(original.as_dict())))

        self.assertEqual(rebuilt.status, ProgressCode.Cancelled)
        return


class MarkCancelledFinalizeTests(unittest.TestCase):
    """
        Verifies that a cancellation recorded with mark_cancelled survives finalize.
    """

    def test_mark_cancelled_sets_cancelled(self):

        node = ResultNode("id", "name", "parent", ResultType.TASKING)

        node.mark_cancelled()

        self.assertEqual(node.result_code, ResultCode.CANCELLED)
        return

    def test_a_cancellation_is_still_cancelled_after_finalize(self):

        node = ResultNode("id", "name", "parent", ResultType.TASKING)
        node.mark_cancelled()

        node.finalize()

        self.assertEqual(node.result_code, ResultCode.CANCELLED)
        return

    def test_a_cancelled_tasking_result_is_still_cancelled_after_finalize(self):

        result = _make_cancelled_tasking_result()

        self.assertEqual(result.result_code, ResultCode.CANCELLED)
        return

    def test_a_cancelled_test_result_is_still_cancelled_after_finalize(self):

        result = TestResult("inst-1", "some.module#test_thing", "parent-1", [], {})
        result.mark_cancelled()

        result.finalize()

        self.assertEqual(result.result_code, ResultCode.CANCELLED)
        return

    def test_finalize_sets_the_stop_time_of_a_cancellation(self):

        result = _make_cancelled_tasking_result()

        self.assertIsNotNone(result.stop)
        return

    def test_an_error_still_beats_a_cancellation(self):

        node = ResultNode("id", "name", "parent", ResultType.TASKING)
        node.mark_cancelled()
        node.add_error(_make_traceback_detail())

        node.finalize()

        self.assertEqual(node.result_code, ResultCode.ERRORED)
        return

    def test_a_failure_still_beats_a_cancellation(self):

        node = ResultNode("id", "name", "parent", ResultType.TASKING)
        node.mark_cancelled()
        node.add_failure(_make_traceback_detail("AssertionError", "not equal"))

        node.finalize()

        self.assertEqual(node.result_code, ResultCode.FAILED)
        return

    def test_mark_passed_after_mark_cancelled_passes(self):

        node = ResultNode("id", "name", "parent", ResultType.TASKING)
        node.mark_cancelled()
        node.mark_passed()

        node.finalize()

        self.assertEqual(node.result_code, ResultCode.PASSED)
        return

    def test_a_cancellation_serializes_as_cancelled(self):

        as_dict = _make_cancelled_tasking_result().as_dict()

        self.assertEqual(as_dict["result"], "CANCELLED")
        return

    def test_a_cancellation_has_no_error_detail(self):

        # The interim tasker fix recorded the cancellation as an error with the reason 'cancelled'.
        as_dict = _make_cancelled_tasking_result().as_dict()

        self.assertEqual(as_dict["detail"]["errors"], [])
        return

    def test_a_cancellation_previews_as_cancelled(self):

        result = TaskingResult("task-1", "t", "parent-1", "worker-a")
        result.mark_cancelled()

        as_dict = result.as_dict(is_preview=True)

        self.assertEqual(as_dict["result"], "CANCELLED")
        return


class VerifyCancelledTaskingTests(unittest.TestCase):
    """
        Verifies that verify_tasking_results reports a cancelled tasking.
    """

    def test_a_cancelled_tasking_raises_runtime_error(self):

        result = _make_cancelled_tasking_result()

        with self.assertRaises(TaskingGroupRuntimeError):
            verify_tasking_results([result], "context", group_name="grp")
        return

    def test_the_runtime_error_names_the_cancellation(self):

        result = _make_cancelled_tasking_result()

        with self.assertRaises(TaskingGroupRuntimeError) as ctx:
            verify_tasking_results([result], "context", group_name="grp")

        self.assertIn("cancelled", str(ctx.exception).lower())
        return


class TaskingResultFromDictTests(unittest.TestCase):
    """
        Verifies that TaskingResult.from_dict rebuilds what as_dict wrote.
    """

    def setUp(self):

        self.original = TaskingResult("task-1", "pkg.module@HelloWorldTasking", "parent-1", "worker-a",
                                      prefix="hello")
        self.original.add_return_value({"count": 3})
        self.original.add_warning(["first warning line", "second warning line"])
        self.original.set_documentation("Says hello.")
        self.original.mark_cancelled()
        self.original.finalize()

        self.document = json.loads(json.dumps(self.original.as_dict(), default=str))
        return

    def test_round_trip_keeps_cancelled(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.result_code, ResultCode.CANCELLED)
        return

    def test_a_rebuilt_cancellation_is_still_cancelled_after_finalize(self):

        rebuilt = TaskingResult.from_dict(self.document)

        rebuilt.finalize()

        self.assertEqual(rebuilt.result_code, ResultCode.CANCELLED)
        return

    def test_round_trip_reproduces_the_document(self):

        rebuilt = TaskingResult.from_dict(self.document)

        rebuilt_document = json.loads(json.dumps(rebuilt.as_dict(), default=str))

        self.assertEqual(rebuilt_document, self.document)
        return

    def test_round_trip_keeps_the_start_time(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.start, self.original.start)
        return

    def test_round_trip_keeps_the_stop_time(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.stop, self.original.stop)
        return

    def test_round_trip_keeps_the_worker_and_prefix(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual((rebuilt.worker, rebuilt.prefix), ("worker-a", "hello"))
        return

    def test_round_trip_keeps_the_return_value(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.rvalue, {"count": 3})
        return

    def test_round_trip_keeps_the_warnings(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.warnings, [["first warning line", "second warning line"]])
        return

    def test_round_trip_keeps_the_documentation(self):

        rebuilt = TaskingResult.from_dict(self.document)

        self.assertEqual(rebuilt.docstr, "Says hello.")
        return

    def test_round_trip_keeps_errors(self):

        errored = TaskingResult("task-2", "t", "parent-1", "worker-a")
        errored.add_error(_make_traceback_detail())
        errored.finalize()

        rebuilt = TaskingResult.from_dict(json.loads(json.dumps(errored.as_dict(), default=str)))

        self.assertEqual(rebuilt.errors, errored.errors)
        return

    def test_round_trip_keeps_failures(self):

        failed = TaskingResult("task-3", "t", "parent-1", "worker-a")
        failed.add_failure(_make_traceback_detail("AssertionError", "not equal"))
        failed.finalize()

        rebuilt = TaskingResult.from_dict(json.loads(json.dumps(failed.as_dict(), default=str)))

        self.assertEqual(rebuilt.failures, failed.failures)
        return

    def test_round_trip_keeps_every_result_code(self):

        for result_code in ResultCode:
            with self.subTest(result_code=result_code.name):
                result = TaskingResult("task-4", "t", "parent-1", "worker-a", result_code=result_code)

                rebuilt = TaskingResult.from_dict(json.loads(json.dumps(result.as_dict(), default=str)))

                self.assertEqual(rebuilt.result_code, result_code)
        return

    def test_an_unfinished_result_has_no_stop_time(self):

        unfinished = TaskingResult("task-5", "t", "parent-1", "worker-a")

        rebuilt = TaskingResult.from_dict(unfinished.as_dict())

        self.assertIsNone(rebuilt.stop)
        return

    def test_an_unknown_result_code_raises_value_error(self):

        self.document["result"] = "ABANDONED"

        with self.assertRaises(ValueError):
            TaskingResult.from_dict(self.document)
        return


class ProgressAggregatorCancelledTests(unittest.TestCase):
    """
        Verifies the aggregation of cancelled child progress.
    """

    def setUp(self):

        self.aggregator = ProgressAggregator()
        self.aggregator.register_progress(NestedProgressInfo(
            id="suite-1", category="suite", moniker="Suite", ptype=ProgressType.NumericRange,
            range_min="0", range_max="100", position="0", status=ProgressCode.Running,
            when=datetime.now(), parent_id=None, depth=0
        ))
        return

    def _add_child(self, child_id: str, status: ProgressCode):

        self.aggregator.register_progress(NestedProgressInfo(
            id=child_id, category="task", moniker=child_id, ptype=ProgressType.Sequential,
            range_min="0", range_max="1", position="0", status=status,
            when=datetime.now(), parent_id="suite-1", depth=1
        ))
        return

    def test_cancelled_children_are_counted(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Completed)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["cancelled_count"], 1)
        return

    def test_all_cancelled_children_aggregate_to_cancelled(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Cancelled)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["aggregate_status"], "Cancelled")
        return

    def test_cancelled_takes_priority_over_running(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Running)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["aggregate_status"], "Cancelled")
        return

    def test_cancelled_does_not_make_a_mix_completed(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Completed)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["aggregate_status"], "Cancelled")
        return

    def test_failed_takes_priority_over_cancelled(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Failed)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["aggregate_status"], "Failed")
        return

    def test_errored_takes_priority_over_cancelled(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Errored)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertEqual(aggregated["aggregate_status"], "Errored")
        return

    def test_a_cancelled_child_is_not_completed(self):

        self._add_child("c1", ProgressCode.Cancelled)
        self._add_child("c2", ProgressCode.Completed)

        aggregated = self.aggregator.get_aggregated_progress("suite-1")

        self.assertAlmostEqual(aggregated["completion_percentage"], 50.0)
        return


if __name__ == "__main__":
    unittest.main()
