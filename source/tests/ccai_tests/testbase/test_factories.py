"""
    Tests for the resource factories testbase provides itself.
"""

import os
import pathlib
import shutil
import unittest

from ccai.testbase.factories import create_temporary_directory


class CreateTemporaryDirectoryTests(unittest.TestCase):
    """
        Verifies the temporary-directory factory.
    """

    def test_yields_a_pathlib_path(self):
        """
            The value is a Path so callers can use `directory / "name"`.
            A str would break that operator with a TypeError naming str
            rather than the factory.
        """
        generator = create_temporary_directory()
        directory = next(generator)
        try:
            self.assertIsInstance(directory, pathlib.Path)
            child = directory / "child.txt"
            child.write_text("content")
            self.assertTrue(child.is_file())
        finally:
            self._exhaust(generator)

    def test_yields_an_empty_existing_directory(self):
        generator = create_temporary_directory()
        directory = next(generator)
        try:
            self.assertTrue(os.path.isdir(directory))
            self.assertEqual(os.listdir(directory), [])
        finally:
            self._exhaust(generator)

    def test_removes_the_directory_and_its_contents_after_the_yield(self):
        generator = create_temporary_directory()
        directory = next(generator)
        with open(os.path.join(directory, "written.txt"), "w") as handle:
            handle.write("content")

        self._exhaust(generator)

        # Cleanup follows the yield, so it runs whether the test passed or
        # failed — and it takes the contents with it.
        self.assertFalse(os.path.exists(directory))

    def test_tolerates_a_directory_the_test_already_removed(self):
        """
            A test that tears down its own workspace must not then fail in
            cleanup for having been tidy.
        """
        generator = create_temporary_directory()
        directory = next(generator)
        shutil.rmtree(directory)

        self._exhaust(generator)

        self.assertFalse(os.path.exists(directory))

    def test_keep_constraint_leaves_the_directory(self):
        generator = create_temporary_directory({"keep": True})
        directory = next(generator)
        self._exhaust(generator)

        try:
            self.assertTrue(os.path.isdir(directory))
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def test_prefix_constraint_names_the_directory(self):
        """
            The prefix makes a stray directory attributable when one survives.
        """
        generator = create_temporary_directory({"prefix": "named-case-"})
        directory = next(generator)
        try:
            self.assertTrue(os.path.basename(directory).startswith(
                "named-case-"))
        finally:
            self._exhaust(generator)

    def test_each_call_yields_a_distinct_directory(self):
        first_gen = create_temporary_directory()
        second_gen = create_temporary_directory()
        first = next(first_gen)
        second = next(second_gen)
        try:
            self.assertNotEqual(first, second)
        finally:
            self._exhaust(first_gen)
            self._exhaust(second_gen)

    @staticmethod
    def _exhaust(generator):
        try:
            next(generator)
        except StopIteration:
            pass


class TemporaryDirectoryCleanupCompatibilityTests(unittest.TestCase):
    """
        MYT-651: the cleanup works on interpreters without rmtree(onexc=) (Python 3.10/3.11),
        through the onerror adapter.
    """

    def test_onerror_adapter_ignores_missing_path(self):
        from ccai.testbase.factories import _ignore_missing_exc_info

        missing = FileNotFoundError("gone")
        _ignore_missing_exc_info(os.remove, "/nonexistent", (FileNotFoundError, missing, None))

    def test_onerror_adapter_reraises_other_errors(self):
        from ccai.testbase.factories import _ignore_missing_exc_info

        denied = PermissionError("denied")
        with self.assertRaises(PermissionError):
            _ignore_missing_exc_info(os.remove, "/locked", (PermissionError, denied, None))

    def test_cleanup_uses_onerror_before_python_312(self):
        from unittest import mock

        import ccai.testbase.factories as factories_module

        calls = []

        def fake_rmtree(path, ignore_errors=False, **kwargs):
            calls.append(kwargs)
            return

        with mock.patch.object(factories_module.sys, "version_info", (3, 11, 0)), \
             mock.patch.object(factories_module.shutil, "rmtree", fake_rmtree):
            gen = create_temporary_directory()
            directory = next(gen)
            gen.close()

        shutil.rmtree(directory, ignore_errors=True)
        self.assertEqual(len(calls), 1)
        self.assertIn("onerror", calls[0])
        self.assertNotIn("onexc", calls[0])


if __name__ == "__main__":
    unittest.main()
