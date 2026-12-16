from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside, elidable, promote


class Epoch(object):
    pass


class Scope(object):
    _immutable_fields_ = ['token']

    def __init__(self, token):
        self.token = token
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
        _immutable_fields_ = ['active?', 'names_version?', 'epoch?']

        def __init__(self):
            self.active = False
            self.names_version = Epoch()
            self.epoch = Epoch()
            self.names = {}

        def note_name(self, name):
            if name in self.names:
                return
            self.names[name] = None
            self.names_version = Epoch()
            if not self.active:
                self.active = True

        def invalidate(self):
            self.epoch = Epoch()

        @always_inline
        def scoped_name(self, name):
            if not self.active:
                return False
            return _scoped_name(self, name, self.names_version)

        @always_inline
        def lookup(self, scope, klass, name):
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
        v1, v2, v3 = stamp(klass, name)
        epoch = resolver.epoch
        answer = query(klass, name, scope.token)
        e = _Entry(answer, v1, v2, v3, epoch)
        scope.tab[(klass, name)] = e
        return e

    return ScopedResolver()
