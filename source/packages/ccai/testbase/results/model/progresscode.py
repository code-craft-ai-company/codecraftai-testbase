"""
    .. module:: ccai.testbase.results.model.progresscode
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: Module for progresscode.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""



__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from enum import Enum


class ProgressCode(str, Enum):
    """
        Enumeration of task progress states.

        ``Cancelled`` is a terminal state for a task that was stopped before it finished.  It is
        listed last so the positions of the earlier members do not move.
    """

    Completed = "Completed"
    Errored = "Errored"
    Failed = "Failed"
    NotStarted = "NotStarted"
    Paused = "Paused"
    Running = "Running"
    Cancelled = "Cancelled"
