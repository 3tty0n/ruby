"""Lexically scoped method resolution, independent of the guest language.

A send resolves by (receiver class, name, scope). The scope token is a
constant of the code unit that holds the send, so the trace sees it as
green or promoted. The host owns the tables that say what a scope changes;
this adapter only caches its answers and folds the cache into the trace.

The factory runs at translation time:

    resolver = make_scoped_resolver(query, stamp)

query(klass, name, token) asks the host, outside the trace, what a send of
name on klass reaches under the scope token: a guest answer object, or None
when the scope leaves that send as it would be without it. It must not
re-enter guest code. stamp(klass, name) returns three opaque version
tokens whose identity changes whenever an unscoped lookup of (klass, name)
may change; an answer is reused only while all three and the resolver's own
epoch are the same objects.

The guest signals the rest: note_name(name) before a scope can resolve
name differently, and invalidate() whenever the content of any scope may
have changed. Neither call needs the trace: both replace a quasi-immutable
field, which invalidates every trace that folded the old one.
"""
from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside, elidable, promote


class Epoch(object):
    """Compared by identity only."""


class Scope(object):
    """One lexical scope's resolution table. token is the host's own handle
    for the scope (opaque here); the guest keeps one Scope per token."""
    _immutable_fields_ = ['token']

    def __init__(self, token):
        self.token = token
        # (klass, name) -> _Entry
        self.tab = {}


def make_scoped_resolver(query, stamp):
    class _Entry(object):
        _immutable_fields_ = ['answer', 'v1', 'v2', 'v3', 'epoch']

        def __init__(self, answer, v1, v2, v3, epoch):
            self.answer = answer
            self.v1 = v1
            self.v2 = v2
            self.v3 = v3
            self.epoch = epoch

    PENDING = _Entry(None, None, None, None, None)

    class ScopedResolver(object):
        # Quasi-immutable: a send folds both tests and its answer in.
        _immutable_fields_ = ['active?', 'names_version?', 'epoch?']

        def __init__(self):
            # False until some scope may change some send: every send
            # site reads only this, and it folds to a constant.
            self.active = False
            self.names_version = Epoch()
            self.epoch = Epoch()
            self.names = {}

        def note_name(self, name):
            """Some scope may now resolve name differently."""
            if name in self.names:
                return
            self.names[name] = None
            self.names_version = Epoch()
            if not self.active:
                self.active = True

        def invalidate(self):
            """Some scope's content may have changed: every cached answer
            is stale. The host signals this; the guest relays it."""
            self.epoch = Epoch()

        @always_inline
        def scoped_name(self, name):
            """A constant for a green name: False for every name until a
            scope can change one."""
            if not self.active:
                return False
            return _scoped_name(self, name, self.names_version)

        @always_inline
        def lookup(self, scope, klass, name):
            """The answer under scope, or None when scope changes nothing.
            A miss calls the host once; the same versions then hit."""
            # Guarded once per trace: the class and scope become constants
            # and the cached answer folds in.
            klass = promote(klass)
            scope = promote(scope)
            v1, v2, v3 = stamp(klass, name)
            e = _cached(scope, klass, name, v1, v2, v3, self.epoch)
            if e is PENDING:
                e = _fill(self, scope, klass, name)
            return e.answer

    @elidable
    def _scoped_name(resolver, name, version):
        return name in resolver.names

    @elidable
    def _cached(scope, klass, name, v1, v2, v3, epoch):
        e = scope.tab.get((klass, name), None)
        if e is None or e.v1 is not v1 or e.v2 is not v2 or \
                e.v3 is not v3 or e.epoch is not epoch:
            return PENDING
        return e

    @dont_look_inside
    def _fill(resolver, scope, klass, name):
        # Versions first: an invalidation during query leaves a stale entry
        # that the next lookup refills, never a fresh-looking wrong one.
        v1, v2, v3 = stamp(klass, name)
        epoch = resolver.epoch
        answer = query(klass, name, scope.token)
        e = _Entry(answer, v1, v2, v3, epoch)
        scope.tab[(klass, name)] = e
        return e

    return ScopedResolver()
