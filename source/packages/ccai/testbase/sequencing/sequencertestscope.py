"""
    .. module:: ccai.testbase.sequencing.sequencertestscope
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Module for sequencertestscope.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""



__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from typing import Any, List, Optional, Tuple, Type, TYPE_CHECKING

import os

from types import TracebackType

from collections import OrderedDict

from ccai.errors.exceptions import SkipError
from ccai.errors.xtraceback import create_traceback_detail, format_traceback_detail

from ccai.xmodules.xlogging.enhancedloggers import getEnhancedLogger

# Test-case by-products dir is resolved via the sequencer's injected IOutputContext.

from ccai.testbase.results.model.testresult import TestResult
from ccai.testbase.results.recorders.resultrecorder import ResultRecorder
from ccai.testbase.sequencing.sequencerscopebase import is_run_ending_exception
from ccai.testbase.sequencing.testactivity import TestActivity

logger = getEnhancedLogger()


if TYPE_CHECKING:
    from ccai.testbase.sequencing.testsequencer import TestSequencer


class SequencerTestScope:
    """
        Context manager for executing a single test function.
    """

    def __init__(self, sequencer: "TestSequencer", recorder: ResultRecorder, test_name: str,
                 notables: OrderedDict[str, Any]={}, expected_failure: dict = None):
        super().__init__()

        self._sequencer = sequencer
        self._recorder = recorder
        self._test_name = test_name
        self._scope_id = None
        self._parent_scope_id = None
        self._result = None
        self._scope_node = self._sequencer.find_treenode_for_scope(test_name)
        self._notables = notables
        self._expected_failure = expected_failure
        self._monikers, self._pivots = self._get_monikers_and_pivots()
        self._context_identifier = "{}:{}".format(self._test_name, ",".join(self._monikers))

        self._tc_byproducts_folder = None
        self._activity_stream_filename = None
        self._previous_active_test_scope = None
        return

    @property
    def recorder(self):
        return self._recorder

    @property
    def result(self) -> Optional[TestResult]:
        """
            The :class:`TestResult` of this test scope.  It is created when the scope is
            entered and is ``None`` before that.  The generated sequence document passes it
            to :meth:`TestSequencer.run_property_test` so property metadata can be attached.
        """
        return self._result

    @property
    def scope_id(self):
        return self._scope_id

    @property
    def test_name(self):
        return self._test_name

    def begin_activity(self, activity_name: str, target: str="NA", detail: Optional[dict] = None) -> TestActivity:
        """
            Mark the beginning of a test activity.
        """
        if not os.path.exists(self._tc_byproducts_folder):
            os.makedirs(self._tc_byproducts_folder)

        activity = TestActivity(self._activity_stream_filename, activity_name, target, detail=detail)

        return activity
    
    def mark_activity(self, activity_name: str, target: str="NA", detail: Optional[dict] = None):
        """
            Mark the beginning of a test activity.
        """
        if not os.path.exists(self._tc_byproducts_folder):
            os.makedirs(self._tc_byproducts_folder)

        activity = TestActivity(self._activity_stream_filename, activity_name, target, detail=detail)
        activity.finalize()

        return

    def _get_monikers_and_pivots(self) -> Tuple[List[str], OrderedDict[str, Any]]:
        """
            Creates a full context identifier based on the full testname and the identifiers of any
            parameterized parameters that are being passed to the test.
        """
        
        monikers = []
        pivots = OrderedDict()

        if len(self._notables) > 0:

            for pname, pobj in self._notables.items():

                # The attribute is used only when it is of the type this
                # expects. A `hasattr` check alone is not enough: a mock that
                # proxies every attribute answers it, and the proxy then fails
                # the join below with 'sequence item 0: expected str instance'
                # from inside the sequencer, naming nothing the test author
                # would recognise. Test doubles that proxy attribute access are
                # a common idiom, and attaching one is legitimate.
                moniker = getattr(pobj, "moniker", None)
                if isinstance(moniker, str):
                    monikers.append(moniker)
                else:
                    monikers.append(str(pobj))

                resource_pivots = getattr(pobj, "pivots", None)
                if isinstance(resource_pivots, (dict, OrderedDict)):
                    pivots[pname] = resource_pivots
                else:
                    pivots[pname] = str(pobj)

        return monikers, pivots

    def __enter__(self):
        self._parent_scope_id, self._scope_id = self._sequencer.scope_id_create(self._context_identifier)
        logger.info("TEST SCOPE ENTER: {}, {}".format(self._context_identifier, self._scope_id))

        try:
            self._tc_byproducts_folder = self._sequencer.output_context.get_testcase_byproducts_dir(self._scope_id)
            self._activity_stream_filename = os.path.join(self._tc_byproducts_folder, "activity.jsos")

            self._result = self._sequencer.create_test_result_node(self._scope_id, self._test_name, self._monikers, self._pivots, parent_inst=self._parent_scope_id)
            self._recorder.preview(self._result)
            self._test_scope_enter()

            # Make this scope reachable through 'sequencer.find_test_scope()' so components
            # that only hold the sequencer can mark activities for the running test.
            self._previous_active_test_scope = getattr(self._sequencer, "active_test_scope", None)
            self._sequencer.active_test_scope = self
        except BaseException:
            # If __enter__ raises, Python never calls __exit__, so the scope
            # id pushed above would be left on the stack.  Every OUTER scope's
            # pop would then fail its name check, burying the real error under
            # a cascade of scope-stack RuntimeErrors.  Pop what we pushed and
            # let the true failure surface.
            self._sequencer.scope_id_pop(self._context_identifier)
            raise
        return self

    def __exit__(self, ex_type: Type, ex_inst: BaseException, ex_tb: TracebackType) -> bool:
        handled = True
        expected_exception_raised = False

        if self._expected_failure is not None:
            # Expected failure handling: the @expect_exception decorator set
            # metadata indicating this test should raise a specific exception.
            expected_type = self._expected_failure.get("exception_type", AssertionError)
            reason = self._expected_failure.get("reason", "")

            if ex_type is not None and issubclass(ex_type, expected_type):
                expected_exception_raised = True
                # The expected exception was raised — test passes.
                # Individual check results (e.g., from PropertyRunner) are
                # already recorded and may show as FAILED at the check level.
                self._result.mark_passed()
                if reason:
                    logger.info("EXPECTED EXCEPTION ({}): {}".format(expected_type.__name__, reason))
            elif ex_type is None:
                # No exception raised but one was expected — test fails.
                msg = "Expected {} to be raised".format(expected_type.__name__)
                if reason:
                    msg += " ({})".format(reason)
                try:
                    raise AssertionError(msg)
                except AssertionError as synth_err:
                    fail_detail = create_traceback_detail(synth_err)
                self._result.add_failure(fail_detail)
                logger.error(msg)
            else:
                # A different exception type was raised — test fails.
                msg = "Expected {} but got {}: {}".format(
                    expected_type.__name__, ex_type.__name__, str(ex_inst))
                try:
                    raise AssertionError(msg) from ex_inst
                except AssertionError as synth_err:
                    fail_detail = create_traceback_detail(synth_err)
                self._result.add_failure(fail_detail)
                logger.error(msg)

            handled = True
        elif ex_type is not None:

            if issubclass(ex_type, SkipError):
                self._result.mark_skip(ex_inst.reason, ex_inst.bug)
            else:
                # If an exceptions was thrown in this context, it means
                # that a test threw an exception.
                tb_detail = create_traceback_detail(ex_inst)
                
                if issubclass(ex_type, AssertionError):
                    # The convention for test failures that all tests should throw
                    # an AssertionError derived exception for failure conditions.
                    # This is important because a failure condition implies an expectation
                    # was checked and not met which implies a product code related failure
                    
                    self._result.add_failure(tb_detail)
                else:
                    self._result.add_error(tb_detail)

                traceback_lines = format_traceback_detail(tb_detail)
                errmsg = os.linesep.join(traceback_lines)
                logger.error(errmsg)

            handled = True
        else:
            self._result.mark_passed()

        if ex_type is not None and not expected_exception_raised and is_run_ending_exception(ex_type):
            # KeyboardInterrupt, SystemExit, ConfigurationError, SemanticError and the run
            # timeout end the run: the result of this test is recorded below and then the
            # exception propagates so no further test is started.
            handled = False

        # Call test scope exit before we finalize our results
        self._test_scope_exit()

        self._result.finalize()
        self._recorder.record(self._result)

        self._scope_node.finalize()
        self._sequencer.active_test_scope = self._previous_active_test_scope
        self._sequencer.scope_id_pop(self._context_identifier)

        logger.info("TEST SCOPE EXIT: {}, {}".format(self._context_identifier, self._scope_id))

        return handled

    def _test_scope_enter(self):
        return
    
    def _test_scope_exit(self):
        return
