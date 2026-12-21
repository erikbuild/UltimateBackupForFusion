# ABOUTME: Exposes the Run Backup command to Fusion's add-in manager.
# ABOUTME: Always removes the ribbon controls when Fusion stops the add-in.
# SPDX-License-Identifier: GPL-3.0-or-later

from . import commands, events


def run(context):
    try:
        commands.backup.start()
    except Exception:
        events.handle_error('Run Backup registration')


def stop(context):
    try:
        try:
            events.clear_handlers()
        finally:
            commands.backup.stop()
    except Exception:
        events.handle_error('Run Backup shutdown')
