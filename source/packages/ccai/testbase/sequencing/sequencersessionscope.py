"""
    .. module:: ccai.testbase.sequencing.sequencersessionscope
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Module for sequencersessionscope.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""



__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from typing import Type, TYPE_CHECKING

import os

from types import TracebackType

from ccai.errors.exceptions import SkipError
from ccai.errors.xtraceback import create_traceback_detail, format_traceback_detail

from ccai.xmodules.xlogging.enhancedloggers import getEnhancedLogger

from ccai.testbase.results.recorders.resultrecorder import ResultRecorder
from ccai.testbase.results.model.jobcontainer import JobContainer
from ccai.testbase.sequencing.sequencerscopebase import SequencerScopeBase, is_run_ending_exception


logger = getEnhancedLogger()


if TYPE_CHECKING:
    from ccai.testbase.sequencing.testsequencer import TestSequencer


class SequencerSessionScope(SequencerScopeBase):
    """
        Context manager for the root session scope of a test run.
    """
    def __init__(self, sequencer: "TestSequencer", recorder: ResultRecorder, root_result: JobContainer):
        super().__init__(sequencer, recorder)
        
        self._scope_name = root_result.name
        self._scope_id = root_result.inst_id
        self._root_result = root_result
        self._scope_node = self._sequencer.testtree
        return

    def __enter__(self):
        self._sequencer.scope_id_push(self._scope_name, self._scope_id)
        logger.info("SESSION ENTER: {}".format(self._scope_id))
        return self

    def __exit__(self, ex_type: Type, ex_inst: BaseException, ex_tb: TracebackType) -> bool:
        handled = False

        if ex_type is not None:

            if issubclass(ex_type, SkipError):
                self._mark_descendants_skipped(self._scope_node, self._scope_id, ex_inst.reason, ex_inst.bug)
            else:
                tb_detail = create_traceback_detail(ex_inst)
                marked_count = self._mark_descendants_as_error(self._scope_node,  self._scope_id, tb_detail)

                if is_run_ending_exception(ex_type):
                    # The exception ends the run: the tests that have not run yet are
                    # recorded as errored with it as the reason, then it propagates.
                    errmsg_lines = [
                        "Run ended by {} in scope='{}'".format(ex_type.__name__, self._scope_name)
                    ]
                elif marked_count > 0:
                    # If an exceptions was thrown in this context while tests were still
                    # pending, it means that the exception occured during the setup for the
                    # session, this means we need to mark all descendant tests as error'd
                    # due to a setup failure.
                    errmsg_lines = [
                        "Exception raises setting up scope='{}'".format(self._scope_name)
                    ]
                else:
                    # Every test was already recorded, so the exception came from a session
                    # resource teardown.  Record it so it fails the run.
                    self._record_scope_exit_error(self._scope_name, self._scope_id, tb_detail)
                    errmsg_lines = [
                        "Exception raised in scope='{}' after its tests had run (resource teardown)".format(self._scope_name)
                    ]
                errmsg_lines.extend(format_traceback_detail(tb_detail))
                errmsg = os.linesep.join(errmsg_lines)
                logger.error(errmsg)

            handled = not is_run_ending_exception(ex_type)

        self._scope_node.finalize()
        self._sequencer.scope_id_pop(self._scope_name)
        logger.info("SESSION EXIT: {}".format(self._scope_id))
        return handled
