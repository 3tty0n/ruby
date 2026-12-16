"""Resolved host callee reuse, independent of the guest language.

A send site whose receiver class and name are trace constants asks for
the callee the host resolves them to. A hit enters that callee through
the host's own entry and skips the host's generic lookup. A miss returns
None having done no guest-visible work: the site then performs its
ordinary send. The factory runs at translation time; a hit folds to a
constant in the trace.

The table is site_resolution's (one request kind here); this module adds
the host entry a resolved Target is called through.
"""
from __future__ import absolute_import

from rpyyarv.rlib import always_inline
from rpyyarv.site_resolution import make_site_resolver


def make_host_entry(call_words, call_vector):
    """Bind a host's entry for a resolved send at translation time.

    call_words(recv, key, name, handle, a, b, c, count, mode), for count
      <= 3 with unused words zero, and call_vector(recv, key, name, handle,
      args, mode): observe exactly what the generic send of name to recv
      in mode would, or, when the host's own check finds key no longer
      recv's class or the handle stale, perform that generic send.

    Bound by virtual.make_stack_call as its host entries: the method token
    that adapter passes through unchanged is the Target.
    """
    class HostEntry(object):
        @staticmethod
        @always_inline
        def call_words(recv, target, a, b, c, count, mode):
            return call_words(recv, target.key, target.name, target.handle,
                              a, b, c, count, mode)

        @staticmethod
        @always_inline
        def call_vector(recv, target, args, mode):
            return call_vector(recv, target.key, target.name, target.handle,
                               args, mode)

    return HostEntry


def make_callee_cache(resolve, call_words, call_vector, retain=None):
    """A single-kind site resolver plus its host entry.

    resolve(key, name): the callee handle, a nonzero word, or 0 when the
      host offers none. Must not run guest code; may allocate host memory.
    retain(handle): once per handle the table takes. The handle must stay
      valid and unmoved for as long as a table entry or a trace holds it.

    Each answer is constant for as long as the epochs passed to find are
    the same objects. The caller replaces an epoch to kill the traces that
    folded an answer, and calls forget, clear or forget_keys so the
    interpreter refills: this adapter never decides validity itself.
    """
    def _resolve(kind, key, name, qual):
        return resolve(key, name)

    def _retain(kind, handle):
        if retain is not None:
            retain(handle)

    sites = make_site_resolver(_resolve, _retain)
    entry = make_host_entry(call_words, call_vector)

    class CalleeCache(object):
        @staticmethod
        @always_inline
        def find(key, name, e1, e2, e3):
            """The Target for key and name, or None for the ordinary send."""
            return sites.find(0, key, name, 0, e1, e2, e3)

        call_words = staticmethod(entry.call_words)
        call_vector = staticmethod(entry.call_vector)

        @staticmethod
        def forget(name, only=0):
            sites.forget(name, only)

        @staticmethod
        def clear():
            sites.clear()

        @staticmethod
        def forget_keys(dead):
            sites.forget_keys(dead)

        @staticmethod
        def size():
            return sites.size()

    return CalleeCache
