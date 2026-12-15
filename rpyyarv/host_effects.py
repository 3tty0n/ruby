"""Effect declarations for borrowed host entries, independent of the host.

Each foreign function the interpreter calls is declared with one effect
class. The class decides what the meta-tracer must keep around the call,
and which wrapper runs it. The classes form a chain: declaring a stronger
class than the C code needs is always safe, a weaker one never is.

  LEAF       neither allocates in the host heap nor calls back into the
             interpreter. A plain call; the optimizer keeps heap facts.
  UNMARKED   may allocate and so collect, but every live word of the
             interpreter frame is rooted elsewhere. Collector hooks run
             while it is active and must not allocate.
  MARKED     may collect, and the collector reads the frame's live words:
             the frame is committed before the call.
  REENTRANT  may run guest code: anything at all, including raising
             through a protect wrapper and invalidating assumptions.

The factory is bound once at translation time to the host's own guards
for a collecting call. A witness, off unless enable() runs at startup,
counts re-entries, collections and invalidations the host reports, and
checks each non-reentrant entry against its class.
"""
from __future__ import absolute_import

from rpyyarv.rlib import dont_look_inside, oswrite

LEAF = 1
UNMARKED = 2
MARKED = 3
REENTRANT = 4

NAMES = {LEAF: 'leaf', UNMARKED: 'unmarked', MARKED: 'marked',
         REENTRANT: 'reentrant'}


def classify(reenters, gc, marks):
    """The class the historical flags (reenters, gc, marks) declare."""
    if reenters:
        return REENTRANT
    if not gc:
        return LEAF
    if marks is None or marks:
        return MARKED
    return UNMARKED


def extern_flags(effect):
    """(random_effects_on_gcobjs, forces_virtualizable) for the extern."""
    if effect == REENTRANT:
        return True, False
    if effect == MARKED:
        return False, True
    return False, False


def may_collect(effect):
    return effect >= UNMARKED


class Witness(object):
    """What the host reported while an entry ran; checked only if enabled."""
    # Quasi-immutable: off, the check folds out of every trace.
    _immutable_fields_ = ['checking?']

    def __init__(self):
        self.checking = False
        self.reentries = 0
        self.collections = 0
        self.invalidations = 0
        self.violations = 0
        self.reported = {}      # entry name -> what it did, first time
        self.order = []

    def enable(self):
        self.checking = True

    def reentered(self):
        """The host called guest code."""
        if self.checking:
            self.reentries += 1

    def collected(self):
        """The host collector ran (its root-marking hook was entered)."""
        if self.checking:
            self.collections += 1

    def invalidated(self):
        """The host changed state that compiled code may assume."""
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
        if not what:
            return
        # No I/O here: an elidable caller must not gain random effects.
        self.violations += 1
        if name not in self.reported:
            self.reported[name] = '%s but %s' % (NAMES[effect], what)
            self.order.append(name)

    def report(self):
        """At exit: each wrongly declared entry once, then the count."""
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
    """Bind the host's guards for collecting calls; returns bind(fn, name,
    effect, raw). enter() returns a token that leave(token) consumes.
    raw: the entry manages its own locking (releases the runtime lock),
    so no guard and no check wraps it."""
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
            token = enter()
            if witness.checking:
                r = witness.reentries
                c = witness.collections
                i = witness.invalidations
                res = fn(*args)
                witness.verify(name, effect, r, c, i)
            else:
                res = fn(*args)
            leave(token)
            return res
        return call
    return bind
