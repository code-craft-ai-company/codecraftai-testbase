"""
    .. module:: ccai.testbase.sequencing.sequencerscopebase
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Module for sequencerscopebase.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""



__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from typing import Type, TYPE_CHECKING

import collections
import uuid

from ccai.errors.xtraceback import TracebackDetail

from ccai.xmodules.xlogging.enhancedloggers import getEnhancedLogger

from ccai.testbase.errors.testruntimeouterror import TestRunTimeoutError
from ccai.testbase.results.recorders.resultrecorder import ResultRecorder
from ccai.testbase.testgroup import TestGroup
from ccai.testbase.testref import TestRef

if TYPE_CHECKING:
    from ccai.testbase.sequencing.testsequencer import TestSequencer

logger = getEnhancedLogger()


SCOPE_EXIT_RESULT_SUFFIX = "<scope-exit>"
"""
    Suffix of the name of the ERRORED result recorded for an exception that a module or session
    scope receives after all of its tests have already been recorded (for example a resource
    factory that raises during its teardown, after its ``yield``).
"""


def is_run_ending_exception(ex_type: Type[BaseException]) -> bool:
    """
        Indicates if an exception ends the whole test run rather than only the scope it was
        raised in.

        Everything that is not an :class:`Exception` subclass ends the run (``KeyboardInterrupt``,
        ``SystemExit``, ``GeneratorExit``, and by design ``ConfigurationError`` and ``SemanticError``),
        and so does the run timeout (:class:`TestRunTimeoutError`).  The sequencer scopes record
        the result for such an exception and then let it propagate instead of continuing with
        the next test.

        :param ex_type: The type of the exception that reached a sequencer scope.

        :returns: ``True`` if the exception must end the run.
    """
    rtnval = (not issubclass(ex_type, Exception)) or issubclass(ex_type, TestRunTimeoutError)
    return rtnval


class SequencerScopeBase:
    """
        Base context manager for all sequencer scope implementations.
    """

    def __init__(self, sequencer: "TestSequencer", recorder: ResultRecorder):
        super().__init__()

        self._sequencer = sequencer
        self._recorder = recorder
        return

    def _mark_descendants_as_error(self, cursor, cursor_id, tbdetail) -> int:
        """
            Records an ERRORED result for every test below ``cursor`` that has not been finalized.

            :returns: The number of test results that were recorded as errored.
        """
        marked_count = 0

        for chkey in cursor.children:
            child = cursor.children[chkey]
            if not child.finalized:
                if isinstance(child, TestRef):
                    self._mark_test_as_error(child, cursor_id, tbdetail)
                    marked_count += 1
                elif isinstance(child, TestGroup):
                    scope_id = str(uuid.uuid4())
                    scope_name = child.scope_name
                    result = self._sequencer.create_test_result_container(scope_id, scope_name, parent_inst=cursor_id)
                    self._recorder.record(result)
                    marked_count += self._mark_descendants_as_error(child, scope_id, tbdetail)

        return marked_count

    def _mark_descendants_skipped(self, cursor, cursor_id, reason, bug):

        for chkey in cursor.children:
            child = cursor.children[chkey]
            if not child.finalized:
                if isinstance(child, TestRef):
                    self._mark_test_as_skip(child, cursor_id, reason, bug)
                elif isinstance(child, TestGroup):
                    scope_id = str(uuid.uuid4())
                    scope_name = child.scope_name
                    result = self._sequencer.create_test_result_container(scope_id, scope_name, parent_inst=cursor_id)
                    self._recorder.record(result)
                    self._mark_descendants_skipped(child, scope_id, reason, bug)

        return

    def _record_scope_exit_error(self, scope_name: str, scope_id: str, tbdetail: TracebackDetail):
        """
            Records an ERRORED result for an exception a scope received after all of its tests
            had been recorded, so the exception counts against the run instead of only being
            logged.

            :param scope_name: The name of the scope that received the exception.
            :param scope_id: The instance id of the scope, used as the parent of the result.
            :param tbdetail: The traceback detail of the exception.
        """
        result_id = str(uuid.uuid4())
        result_name = "{}#{}".format(scope_name, SCOPE_EXIT_RESULT_SUFFIX)
        result = self._sequencer.create_test_result_node(result_id, result_name, [], collections.OrderedDict(), parent_inst=scope_id)
        result.add_error(tbdetail)
        result.finalize()
        self._recorder.record(result)
        return

    def _mark_test_as_error(self, testref: TestRef, parent_id: str, tbdetail: TracebackDetail):
        test_id = str(uuid.uuid4())
        result = self._sequencer.create_test_result_node(test_id, testref.name, testref.monikers, testref.pivots, parent_inst=parent_id)
        result.add_error(tbdetail)
        result.finalize()
        self._recorder.record(result)
        return

    def _mark_test_as_skip(self, testref: TestRef, parent_id: str, reason: str, bug: str):
        test_id = str(uuid.uuid4())
        result = self._sequencer.create_test_result_node(test_id, testref.name, testref.monikers, testref.pivots, parent_inst=parent_id)
        result.mark_skip(reason, bug)
        result.finalize()
        self._recorder.record(result)
        return