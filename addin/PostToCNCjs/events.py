"""Connects functions to events of Fusion."""

import traceback

import adsk.core


def connect(event, handler_class, callback, handlers):
    """
    @brief Calls a function when an event occurs. An exception is shown, because Fusion hides it.
    @param event - the event
    @param handler_class - the handler class of this event, e.g. adsk.core.CommandEventHandler
    @param callback - the function, which gets the arguments of the event
    @param handlers - a list that keeps the handler alive, because Fusion does not
    """
    class Handler(handler_class):
        def notify(self, args):
            try:
                callback(args)
            except Exception:  # must not reach Fusion
                adsk.core.Application.get().userInterface.messageBox(traceback.format_exc(), 'Post to CNCjs')

    handler = Handler()
    event.add(handler)
    handlers.append(handler)
