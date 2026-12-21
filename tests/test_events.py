# ABOUTME: Checks backup diagnostics when the Fusion console is disabled.
# ABOUTME: Verifies that an unavailable event prevents command startup.
# SPDX-License-Identifier: GPL-3.0-or-later

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from UltimateBackupForFusion import config, events


class BackupEvents(unittest.TestCase):
    def test_logging_without_debug_still_reaches_standard_output(self):
        self.addCleanup(setattr, config, 'DEBUG', config.DEBUG)
        config.DEBUG = False
        output = StringIO()

        with redirect_stdout(output):
            events.log('Backup complete')

        self.assertEqual(output.getvalue(), 'Backup complete\n')

    def test_missing_event_stops_registration(self):
        with self.assertRaisesRegex(RuntimeError, 'event'):
            events.add_handler(None, print)

    def test_shutdown_finishes_cleanup_after_a_removal_fails(self):
        with TemporaryDirectory() as directory:
            resource = Path(directory) / 'registered'
            resource.touch()
            events._addin_handlers.callback(resource.unlink)
            events._addin_handlers.callback((Path(directory) / 'missing').unlink)

            with self.assertRaises(FileNotFoundError):
                events.clear_handlers()

            self.assertFalse(resource.exists())
            events.clear_handlers()
