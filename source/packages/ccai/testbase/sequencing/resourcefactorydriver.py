"""
    .. module:: ccai.testbase.sequencing.resourcefactorydriver
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Context manager the generated sequence document uses to consume resource factories.

    .. moduleauthor:: CodeCraftX
"""

__author__ = "CodeCraftX"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from typing import Any, Iterable, Iterator, Optional, Type

import inspect

from types import TracebackType


_FACTORY_EXHAUSTED = object()
"""
    Sentinel returned by ``next()`` when a resumed factory finished instead of yielding again.
"""


class ResourceFactoryDriver:
    """
        Wraps the iterable returned by a resource factory call so that the teardown of the
        resource it handed out last runs even when the code consuming that resource raises.

        A resource factory is a generator function: the code before its ``yield`` creates the
        resource and the code after the ``yield`` tears it down.  The teardown only runs when
        the generator is resumed.  A plain ``for`` loop resumes it when the loop body completes,
        but when the loop body raises (for example a factory nested inside it fails during its
        setup) the loop is abandoned and the generator is later closed by the garbage collector,
        which skips any teardown that is not inside a ``try/finally``.

        The generated sequence document therefore consumes every factory as::

            with ResourceFactoryDriver(create_resource()) as resource__factory:
                for resource in resource__factory:
                    ...

        When the ``with`` block exits because of an exception and the factory is suspended at a
        ``yield``, the driver resumes it once so the teardown of the resource in use runs.  The
        driver never asks the factory for further resources: if the factory yields another
        value instead of finishing, it is closed (``GeneratorExit`` at that ``yield``, so only
        ``try/finally`` teardown runs for that value).  An exception raised by the teardown
        propagates with the original exception as its context, so the scope records it.

        Iterables that are not generators have no teardown and are iterated unchanged.
    """

    def __init__(self, factory_iterable: Iterable[Any]):
        """
            :param factory_iterable: The object returned by calling the resource factory.
        """
        self._factory_iterable = factory_iterable
        return

    def __enter__(self) -> Iterator[Any]:
        rtnval = iter(self._factory_iterable)
        return rtnval

    def __exit__(self, ex_type: Optional[Type[BaseException]], ex_inst: Optional[BaseException],
                 ex_tb: Optional[TracebackType]) -> bool:

        factory_gen = self._factory_iterable

        if ex_type is not None and inspect.isgenerator(factory_gen):
            gen_state = inspect.getgeneratorstate(factory_gen)

            if gen_state == inspect.GEN_SUSPENDED:
                # The factory handed out a resource and is waiting at its 'yield'; resume it
                # once so the code after the 'yield' (the teardown) runs.
                next_value = next(factory_gen, _FACTORY_EXHAUSTED)

                if next_value is not _FACTORY_EXHAUSTED:
                    # The factory produced another value; do not create any more resources.
                    factory_gen.close()

            elif gen_state == inspect.GEN_CREATED:
                # The factory never started, so it created nothing.
                factory_gen.close()

        # Never suppress the exception; the enclosing sequencer scope records it.
        return False
