"""host_effects without libruby: fake host entries against their classes.

Run from rpyyarv/: PYTHONPATH=..:pypy python2 test/target_host_effects.py
"""
from __future__ import absolute_import, print_function

import os
import sys

from rpyyarv import host_effects as he


class FakeHost(object):
    """A host with a collector guard and a lock flag, as boot binds them."""

    def __init__(self):
        self.nocollect = 0
        self.may_allocate = True
        self.log = []

    def marked_enter(self):
        self.nocollect += 1
        return 0

    def marked_leave(self, token):
        self.nocollect -= 1

    def unmarked_enter(self):
        prev = self.may_allocate
        self.may_allocate = False
        self.nocollect += 1
        return 1 if prev else 0

    def unmarked_leave(self, token):
        self.nocollect -= 1
        self.may_allocate = token != 0


def check(cond, what):
    if not cond:
        print('FAIL', what)
        sys.exit(1)
    print('ok  ', what)


def main():
    host = FakeHost()
    bind = he.make_entry_binder(host.marked_enter, host.marked_leave,
                                host.unmarked_enter, host.unmarked_leave)

    # The historical flags map onto the chain, safest by default.
    check(he.classify(True, True, None) == he.REENTRANT, 'default reenters')
    check(he.classify(False, False, None) == he.LEAF, 'gc=False is a leaf')
    check(he.classify(False, True, None) == he.MARKED, 'gc defaults marked')
    check(he.classify(False, True, False) == he.UNMARKED, 'marks=False')
    check(he.extern_flags(he.REENTRANT) == (True, False), 'reentrant flags')
    check(he.extern_flags(he.MARKED) == (False, True), 'marked flags')
    check(he.extern_flags(he.LEAF) == (False, False), 'leaf flags')

    # Guards run around the call and are restored on return.
    seen = []

    def body_marked(x):
        seen.append((host.nocollect, host.may_allocate))
        return x + 1
    f = bind(body_marked, 'marked_fn', he.MARKED)
    check(f(1) == 2 and seen[-1] == (1, True) and host.nocollect == 0,
          'marked: collector guard held during the call only')
    f = bind(body_marked, 'unmarked_fn', he.UNMARKED)
    check(f(1) == 2 and seen[-1] == (1, False) and host.may_allocate,
          'unmarked: hooks may not allocate during the call only')
    check(bind(body_marked, 'r', he.REENTRANT) is body_marked,
          'reentrant: the extern itself, no wrapper')
    check(bind(body_marked, 'g', he.LEAF, raw=True) is body_marked,
          'lock-releasing: the extern itself')

    # The witness is off by default: a lying leaf goes unnoticed.
    def lying_leaf():
        he.witness.reentered()
        return 0
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 0 and he.witness.reentries == 0,
          'witness off: nothing counted')

    he.witness.enable()
    # Honest entries.
    bind(lambda: 7, 'pure_leaf', he.LEAF)()

    def collects():
        he.witness.collected()
    bind(collects, 'collects_marked', he.MARKED)()
    bind(collects, 'collects_unmarked', he.UNMARKED)()

    def calls_back():
        he.witness.reentered()
        he.witness.collected()
        he.witness.invalidated()
    bind(calls_back, 'reentrant_fn', he.REENTRANT)()
    check(he.witness.violations == 0, 'honest declarations pass')

    # Wrong declarations are caught, once reported per entry.
    bind(collects, 'collecting_leaf', he.LEAF)()
    check(he.witness.violations == 1, 'leaf that collects')
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 2, 'leaf that re-enters')

    def invalidates():
        he.witness.invalidated()
    bind(invalidates, 'invalidating_marked', he.MARKED)()
    check(he.witness.violations == 3, 'marked entry that invalidates')
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 4 and len(he.witness.reported) == 3,
          'each wrong entry reported once')
    check(he.witness.order == ['collecting_leaf', 'lying_leaf',
                               'invalidating_marked'], 'report order')

    # Nested: a reentrant entry may run guest code that calls a leaf.
    def outer():
        he.witness.reentered()
        bind(lambda: 0, 'inner_leaf', he.LEAF)()
        he.witness.collected()
    bind(outer, 'outer', he.REENTRANT)()
    check(he.witness.violations == 4, 'nested leaf inside a callback passes')
    he.witness.report()
    print('host_effects: all checks passed')


if __name__ == '__main__':
    main()
