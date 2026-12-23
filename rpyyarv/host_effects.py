from __future__ import absolute_import
import os

from rpyyarv.rlib import dont_look_inside, raw_counters

LEAF = 1
MARKED = 2
REENTRANT = 3

NAMES = {LEAF: 'leaf', MARKED: 'marked', REENTRANT: 'reentrant'}


def classify(reenters, gc):
    if reenters:
        return REENTRANT
    return MARKED if gc else LEAF


def check_exits(name, effect, raises, has_status):
    if effect == REENTRANT and raises and not has_status:
        raise ValueError('%s runs guest code: protect it, or declare '
                         'raises=False' % name)


REENTRIES = 0
COLLECTIONS = 1
INVALIDATIONS = 2

_seen = raw_counters(3)


def seen(event):
    return _seen[event]


def may_collect(effect):
    return effect >= MARKED


class Witness(object):
    _immutable_fields_ = ['checking?']

    def __init__(self):
        self.checking = False
        self.violations = 0
        self.reported = {}
        self.order = []

    def enable(self):
        self.checking = True

    def note(self, event):
        if self.checking:
            _seen[event] += 1

    @dont_look_inside
    def verify(self, name, effect, reentries, collections, invalidations):
        what = ''
        if seen(REENTRIES) != reentries:
            what = 're-entered the guest'
        elif seen(INVALIDATIONS) != invalidations:
            what = 'invalidated assumptions'
        elif seen(COLLECTIONS) != collections and not may_collect(effect):
            what = 'collected'
        if what:
            self._violated(name, '%s but %s' % (NAMES[effect], what))

    @dont_look_inside
    def verify_unrooted(self, operator, collections):
        if seen(COLLECTIONS) != collections:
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
            os.write(2, 'host_effects: %s declared %s\n' % (
                name, self.reported[name]))
        os.write(2, 'host_effects: %d violation(s), %d re-entries, '
                '%d collections, %d invalidations\n' % (
                    self.violations, seen(REENTRIES), seen(COLLECTIONS),
                    seen(INVALIDATIONS)))


witness = Witness()


def bind_entry(fn, name, effect, raw=False):
    if raw or effect == REENTRANT:
        return fn

    def call(*args):
        if not witness.checking:
            return fn(*args)
        r = seen(REENTRIES)
        c = seen(COLLECTIONS)
        i = seen(INVALIDATIONS)
        res = fn(*args)
        witness.verify(name, effect, r, c, i)
        return res
    return call
