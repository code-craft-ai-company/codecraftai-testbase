"""
    Unit tests for :class:`ccai.testbase.sequencing.resourcefactorydriver.ResourceFactoryDriver`
    (Mythos MYT-126): the generated sequence document consumes resource factories through it so
    that the teardown of a resource already handed out runs when a later step raises.
"""

import unittest

from ccai.testbase.sequencing.resourcefactorydriver import ResourceFactoryDriver


class _LaterStepError(Exception):
    pass


class ResourceFactoryDriverTests(unittest.TestCase):

    def setUp(self):
        self.events = []
        return

    def _single_factory(self):
        self.events.append("setup")
        yield "resource"
        self.events.append("teardown")

    def _multi_factory(self):
        for idx in range(3):
            self.events.append("setup-%d" % idx)
            yield idx
            self.events.append("teardown-%d" % idx)

    def _failing_factory(self):
        raise _LaterStepError("setup failed")
        yield "never"

    def test_teardown_runs_when_body_raises(self):
        with self.assertRaises(_LaterStepError):
            with ResourceFactoryDriver(self._single_factory()) as resource_factory:
                for resource in resource_factory:
                    raise _LaterStepError("inner factory failed")
        self.assertEqual(self.events, ["setup", "teardown"])

    def test_exception_is_not_suppressed(self):
        driver = ResourceFactoryDriver(self._single_factory())
        iterator = driver.__enter__()
        next(iterator)
        suppressed = driver.__exit__(_LaterStepError, _LaterStepError("x"), None)
        self.assertFalse(suppressed)

    def test_teardown_runs_once_on_normal_completion(self):
        with ResourceFactoryDriver(self._single_factory()) as resource_factory:
            values = [resource for resource in resource_factory]
        self.assertEqual(values, ["resource"])
        self.assertEqual(self.events, ["setup", "teardown"])

    def test_abort_does_not_iterate_remaining_values(self):
        with self.assertRaises(_LaterStepError):
            with ResourceFactoryDriver(self._multi_factory()) as resource_factory:
                for resource in resource_factory:
                    raise _LaterStepError("inner factory failed")
        self.assertEqual(self.events, ["setup-0", "teardown-0", "setup-1"])

    def test_nested_drivers_tear_down_outer_when_inner_factory_fails(self):
        with self.assertRaises(_LaterStepError):
            with ResourceFactoryDriver(self._single_factory()) as outer_factory:
                for outer in outer_factory:
                    with ResourceFactoryDriver(self._failing_factory()) as inner_factory:
                        for inner in inner_factory:
                            pass
        self.assertEqual(self.events, ["setup", "teardown"])

    def test_unstarted_factory_is_closed_without_setup(self):
        factory = self._single_factory()
        with self.assertRaises(_LaterStepError):
            with ResourceFactoryDriver(factory):
                raise _LaterStepError("failed before iteration")
        self.assertEqual(self.events, [])
        self.assertIsNone(factory.gi_frame)

    def test_teardown_exception_propagates_with_original_as_context(self):

        def failing_teardown_factory():
            yield "resource"
            raise RuntimeError("teardown failed")

        with self.assertRaises(RuntimeError) as raised:
            with ResourceFactoryDriver(failing_teardown_factory()) as resource_factory:
                for resource in resource_factory:
                    raise _LaterStepError("inner factory failed")
        self.assertIsInstance(raised.exception.__context__, _LaterStepError)

    def test_non_generator_iterable_is_iterated_unchanged(self):
        with ResourceFactoryDriver([1, 2]) as resource_factory:
            values = [resource for resource in resource_factory]
        self.assertEqual(values, [1, 2])


if __name__ == "__main__":
    unittest.main()
