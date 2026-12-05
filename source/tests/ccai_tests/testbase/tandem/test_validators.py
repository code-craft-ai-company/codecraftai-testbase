import threading
import time
import unittest

from ccai.errors.exceptions import SemanticError
from ccai.testbase.tandem.validators import (
    Validator,
    LoopingValidator,
    LoopingValidatorState,
)
from ccai.waiting.waitmodel import TimeoutContext


class DummyRecorder:
    def __init__(self):
        self.previewed = None
        self.recorded = None

    def preview(self, result):
        self.previewed = result

    def record(self, result):
        self.recorded = result


class DummyScope:
    def __init__(self, name="test"):
        self.test_name = name
        self._parent_scope_id = "parent"
        self._monikers = []
        self._pivots = {}
        self.recorder = DummyRecorder()


class PassingValidator(Validator):
    def validate(self):
        pass


class FailingValidator(Validator):
    def validate(self):
        raise AssertionError("boom")


class ErrorValidator(Validator):
    def validate(self):
        raise RuntimeError("err")


class SimpleLoopingValidator(LoopingValidator):
    def __init__(self):
        super().__init__(loop_delay=0)
        self.calls = 0

    def do_work(self) -> bool:
        self.calls += 1
        return self.calls < 2

    def validate(self):
        pass


class ValidatorFinalizeTests(unittest.TestCase):
    def test_finalize_pass(self):
        val = PassingValidator()
        scope = DummyScope()
        val.attach_to_test(scope, "v")
        val.finalize()
        self.assertEqual(val._result._result_code.name, "PASSED")
        self.assertIs(scope.recorder.recorded, val._result)

    def test_finalize_failure(self):
        val = FailingValidator()
        scope = DummyScope()
        val.attach_to_test(scope, "f")
        val.finalize()
        self.assertEqual(val._result._result_code.name, "FAILED")

    def test_finalize_error(self):
        val = ErrorValidator()
        scope = DummyScope()
        val.attach_to_test(scope, "e")
        val.finalize()
        self.assertEqual(val._result._result_code.name, "ERRORED")


class LoopingValidatorTests(unittest.TestCase):
    def test_initialize_and_finalize(self):
        lv = SimpleLoopingValidator()
        lv.attach_to_test(DummyScope(), "lp")
        lv.initialize()
        lv.finalize()
        self.assertEqual(lv._state, LoopingValidatorState.Shutdown)
        self.assertGreaterEqual(lv.calls, 1)

    def test_double_initialize_error(self):
        lv = SimpleLoopingValidator()
        lv.attach_to_test(DummyScope(), "lp")
        lv.initialize()
        with self.assertRaises(SemanticError):
            lv.initialize()
        lv.finalize()

    def test_wait_for_shutdown_helper(self):
        lv = SimpleLoopingValidator()
        wctx = TimeoutContext(1)
        self.assertTrue(lv._wait_for_shutdown(wctx))

        lv._state = LoopingValidatorState.Finished
        wctx = TimeoutContext(1)
        self.assertFalse(lv._wait_for_shutdown(wctx))

        wctx.mark_begin()
        wctx.mark_final_attempt()
        with self.assertRaises(TimeoutError):
            lv._wait_for_shutdown(wctx)


class LoopingValidatorShutdownWaitTests(unittest.TestCase):
    """
        MYT-128: finalize() validates only after the worker thread has exited, and wait()
        returns at once when the worker already finished.
    """

    def test_finalize_waits_for_worker_thread(self):
        observed = {}

        class SlowLoopingValidator(LoopingValidator):
            def do_work(self):
                time.sleep(1.0)
                return True

            def validate(self):
                observed["alive_during_validate"] = self._thread.is_alive()

        lv = SlowLoopingValidator(shutdown_timeout=10, shutdown_interval=1)
        lv.attach_to_test(DummyScope(), "slow")
        lv.initialize()
        time.sleep(0.2)
        lv.finalize()

        self.assertFalse(observed["alive_during_validate"], "validate() ran while the worker thread was still running")
        self.assertEqual(lv._state, LoopingValidatorState.Shutdown)

    def test_wait_returns_when_worker_already_finished(self):

        class DoneLoopingValidator(LoopingValidator):
            def do_work(self):
                return False

            def validate(self):
                return

        lv = DoneLoopingValidator(shutdown_timeout=2, shutdown_interval=1)
        lv.attach_to_test(DummyScope(), "done")
        lv.initialize()
        time.sleep(0.2)

        started = time.time()
        lv.wait()
        self.assertLess(time.time() - started, 1.0)
        self.assertEqual(lv._state, LoopingValidatorState.Finished)

    def test_wait_times_out_for_a_worker_that_does_not_stop(self):
        release = threading.Event()

        class StuckLoopingValidator(LoopingValidator):
            def do_work(self):
                release.wait(5)
                return False

            def validate(self):
                return

        lv = StuckLoopingValidator(shutdown_timeout=0.2, shutdown_interval=0.1)
        lv.attach_to_test(DummyScope(), "stuck")
        lv.initialize()
        try:
            with self.assertRaises(TimeoutError):
                lv.wait()
        finally:
            release.set()
            lv._thread.join(5)


if __name__ == "__main__":
    unittest.main()
