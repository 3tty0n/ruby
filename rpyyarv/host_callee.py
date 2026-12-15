"""Resolved host callee reuse, independent of the guest language.

A send site whose receiver class and name are trace constants asks for
the callee the host resolves them to. A hit enters that callee through
the host's own entry and skips the host's generic lookup. A miss returns
None having done no guest-visible work: the site then performs its
ordinary send. The factory runs at translation time; a hit folds to a
constant in the trace.
"""
from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside, elidable


class Callee(object):
    """A (class, name) pair and the host handle it resolved to. Immutable,
    so a trace that folded the lookup reads every field as a constant."""
    _immutable_fields_ = ['key', 'name', 'handle']

    def __init__(self, key, name, handle):
        self.key = key
        self.name = name
        self.handle = handle


def make_callee_cache(resolve, call_words, call_vector, retain=None):
    """Bind a host's resolution and entry at translation time.

    resolve(key, name): the callee handle, a nonzero word, or 0 when the
      host offers none. Must not run guest code; may allocate host memory.
    retain(handle): once per handle the table takes. The handle must stay
      valid and unmoved for as long as a table entry or a trace holds it.
    call_words(recv, key, name, handle, a, b, c, count, mode), for count
      <= 3 with unused words zero, and call_vector(recv, key, name, handle,
      args, mode): observe exactly what the generic send of name to recv
      in mode would, or, when the host's own check finds key no longer
      recv's class or the handle stale, perform that generic send.

    Each answer is constant for as long as the epochs passed to find are
    the same objects. The caller replaces an epoch to kill the traces that
    folded an answer, and calls forget, clear or forget_keys so the
    interpreter refills: this adapter never decides validity itself.
    """
    class _Table(object):
        def __init__(self):
            self.tab = {}       # (key, name) -> Callee, NONE for no callee
            self.by_name = {}   # name -> [key, ...] holding an answer

    table = _Table()
    NONE = Callee(0, -1, 0)

    @elidable
    def _known(key, name, e1, e2, e3):
        return table.tab.get((key, name), None)

    @dont_look_inside
    def _fill(key, name):
        got = table.tab.get((key, name), None)
        if got is not None:
            return got
        handle = resolve(key, name)
        if handle == 0:
            got = NONE
        else:
            if retain is not None:
                retain(handle)
            got = Callee(key, name, handle)
        table.tab[(key, name)] = got
        if name in table.by_name:
            table.by_name[name].append(key)
        else:
            table.by_name[name] = [key]
        return got

    class CalleeCache(object):
        @staticmethod
        @always_inline
        def find(key, name, e1, e2, e3):
            """The Callee for key and name, or None for the ordinary send."""
            got = _known(key, name, e1, e2, e3)
            if got is None:
                got = _fill(key, name)
            if got is NONE:
                return None
            return got

        # Bound by make_stack_call as its host entries: the method token it
        # passes through unchanged is the Callee.
        @staticmethod
        @always_inline
        def call_words(recv, callee, a, b, c, count, mode):
            return call_words(recv, callee.key, callee.name, callee.handle,
                              a, b, c, count, mode)

        @staticmethod
        @always_inline
        def call_vector(recv, callee, args, mode):
            return call_vector(recv, callee.key, callee.name, callee.handle,
                               args, mode)

        @staticmethod
        def forget(name, only=0):
            """Drop answers naming name; only: just the one for that key."""
            keys = table.by_name.get(name, None)
            if keys is None:
                return
            for key in keys:
                if (only == 0 or key == only) and (key, name) in table.tab:
                    del table.tab[(key, name)]
            if only == 0:
                del table.by_name[name]

        @staticmethod
        def clear():
            table.tab = {}
            table.by_name = {}

        @staticmethod
        def forget_keys(dead):
            """Keys the host has freed, before it can reuse their words."""
            pairs = []
            for pair in table.tab:
                if pair[0] in dead:
                    pairs.append(pair)
            for pair in pairs:
                del table.tab[pair]
            for name in table.by_name.keys():
                table.by_name[name] = [k for k in table.by_name[name]
                                       if k not in dead]

        @staticmethod
        def size():
            return len(table.tab)

    return CalleeCache
