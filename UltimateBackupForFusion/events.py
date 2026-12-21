# ABOUTME: Keeps Fusion callbacks alive for the add-in or a single backup dialog.
# ABOUTME: Records unexpected callback failures in the Fusion application log.
# SPDX-License-Identifier: GPL-3.0-or-later

from contextlib import ExitStack
import traceback

from . import config


_addin_handlers = ExitStack()


def add_handler(event, callback, local_handlers=None):
    if event is None:
        raise RuntimeError(f'Fusion did not provide the event for {callback.__name__}.')

    from adsk import core
    handler_types = {
        core.CommandCreatedEvent: core.CommandCreatedEventHandler,
        core.CustomEvent: core.CustomEventHandler,
        core.CommandEvent: core.CommandEventHandler,
        core.InputChangedEvent: core.InputChangedEventHandler,
        core.ValidateInputsEvent: core.ValidateInputsEventHandler,
    }

    handler_type = handler_types.get(type(event))
    if handler_type is None:
        supported = ', '.join(kind.__name__ for kind in handler_types)
        raise TypeError(f'Unsupported Fusion event {type(event).__name__}. Expected one of {supported}.')

    class Handler(handler_type):
        def notify(self, args):
            try:
                callback(args)
            except Exception:
                handle_error(callback.__name__)

    handler = Handler()
    if not event.add(handler):
        raise RuntimeError(f'Fusion could not register {callback.__name__}.')
    if local_handlers is None:
        _addin_handlers.callback(event.remove, handler)
    else:
        local_handlers.append(handler)


def clear_handlers():
    _addin_handlers.close()


def log(message):
    print(message)
    if config.DEBUG:
        from adsk import core
        core.Application.log(message)


def handle_error(operation):
    from adsk import core
    message = f'Ultimate Backup for Fusion failed in {operation}.\n{traceback.format_exc()}'
    log(message)
    core.Application.log(message, core.LogLevels.ErrorLogLevel, core.LogTypes.FileLogType)
