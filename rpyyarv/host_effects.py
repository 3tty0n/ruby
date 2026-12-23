from __future__ import absolute_import

from rpyyarv.rlib import dont_look_inside, oswrite

LEAF = 1
UNMARKED = 2
MARKED = 3
REENTRANT = 4

NAMES = {LEAF: 'leaf', UNMARKED: 'unmarked', MARKED: 'marked',
         REENTRANT: 'reentrant'}


def classify(reenters, gc, marks):
    if reenters:
        return REENTRANT
    if not gc:
        return LEAF
    if marks is None or marks:
        return MARKED
    return UNMARKED


def extern_flags(effect):
    if effect == REENTRANT:
        return True, False
    if effect == MARKED:
        return False, True
    return False, False


def may_collect(effect):
    return effect >= UNMARKED


class Witness(object):
    _immutable_fields_ = ['checking?']

    def __init__(self):
        self.checking = False
        self.reentries = 0
        self.collections = 0
        self.invalidations = 0
        self.violations = 0
        self.reported = {}
        self.order = []

    def enable(self):
        self.checking = True

    def reentered(self):
        if self.checking:
            self.reentries += 1

    def collected(self):
        if self.checking:
            self.collections += 1

    def invalidated(self):
        if self.checking:
            self.invalidations += 1

    @dont_look_inside
    def verify(self, name, effect, reentries, collections, invalidations):
        what = ''
        if self.reentries != reentries:
            what = 're-entered the guest'
        elif self.invalidations != invalidations:
            what = 'invalidated assumptions'
        elif self.collections != collections and not may_collect(effect):
            what = 'collected'
        if what:
            self._violated(name, '%s but %s' % (NAMES[effect], what))

    @dont_look_inside
    def verify_unrooted(self, operator, collections):
        if self.collections != collections:
            self._violated('operator %d' % operator,
                           'primitive but collected under an unrooted frame')

    def _violated(self, name, how):
        self.violations += 1
        if name not in self.reported:
            self.reported[name] = how
            self.order.append(name)

    def report(self):
        if not self.checking:
            return
        for name in self.order:
            oswrite(2, 'host_effects: %s declared %s\n' % (
                name, self.reported[name]))
        oswrite(2, 'host_effects: %d violation(s), %d re-entries, '
                '%d collections, %d invalidations\n' % (
                    self.violations, self.reentries, self.collections,
                    self.invalidations))


witness = Witness()


def _noop_enter():
    return 0


def _noop_leave(token):
    pass


def make_entry_binder(marked_enter, marked_leave, unmarked_enter,
                      unmarked_leave):
    def bind(fn, name, effect, raw=False):
        if raw or effect == REENTRANT:
            return fn
        if effect == MARKED:
            enter, leave = marked_enter, marked_leave
        elif effect == UNMARKED:
            enter, leave = unmarked_enter, unmarked_leave
        else:
            enter, leave = _noop_enter, _noop_leave

        def call(*args):
            if enter is not None:
                token = enter()
            else:
                token = 0
            if witness.checking:
                r = witness.reentries
                c = witness.collections
                i = witness.invalidations
                res = fn(*args)
                witness.verify(name, effect, r, c, i)
            else:
                res = fn(*args)
            if leave is not None:
                leave(token)
            return res
        return call
    return bind
