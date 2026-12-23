from __future__ import absolute_import, print_function

import os
import sys

from rpyyarv import host_effects as he
from rpyyarv.rlib import JitDriver


def check(cond, what):
    if not cond:
        print('FAIL', what)
        sys.exit(1)
    print('ok  ', what)


def main():
    bind = he.bind_entry

    check(he.classify(True, True) == he.REENTRANT, 'default reenters')
    check(he.classify(False, False) == he.LEAF, 'gc=False is a leaf')
    check(he.classify(False, True) == he.MARKED, 'gc defaults marked')

    def body(x):
        return x + 1
    check(bind(body, 'marked_fn', he.MARKED)(1) == 2, 'marked: called through')
    check(bind(body, 'r', he.REENTRANT) is body,
          'reentrant: the extern itself, no wrapper')
    check(bind(body, 'g', he.LEAF, raw=True) is body,
          'lock-releasing: the extern itself')

    def lying_leaf():
        he.witness.note(he.REENTRIES)
        return 0
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 0 and he.seen(he.REENTRIES) == 0,
          'witness off: nothing counted')

    he.witness.enable()
    bind(lambda: 7, 'pure_leaf', he.LEAF)()

    def collects():
        he.witness.note(he.COLLECTIONS)
    bind(collects, 'collects_marked', he.MARKED)()

    def calls_back():
        he.witness.note(he.REENTRIES)
        he.witness.note(he.COLLECTIONS)
        he.witness.note(he.INVALIDATIONS)
    bind(calls_back, 'reentrant_fn', he.REENTRANT)()
    check(he.witness.violations == 0, 'honest declarations pass')

    bind(collects, 'collecting_leaf', he.LEAF)()
    check(he.witness.violations == 1, 'leaf that collects')
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 2, 'leaf that re-enters')

    def invalidates():
        he.witness.note(he.INVALIDATIONS)
    bind(invalidates, 'invalidating_marked', he.MARKED)()
    check(he.witness.violations == 3, 'marked entry that invalidates')
    bind(lying_leaf, 'lying_leaf', he.LEAF)()
    check(he.witness.violations == 4 and len(he.witness.reported) == 3,
          'each wrong entry reported once')
    check(he.witness.order == ['collecting_leaf', 'lying_leaf',
                               'invalidating_marked'], 'report order')

    def outer():
        he.witness.note(he.REENTRIES)
        bind(lambda: 0, 'inner_leaf', he.LEAF)()
        he.witness.note(he.COLLECTIONS)
    bind(outer, 'outer', he.REENTRANT)()
    check(he.witness.violations == 4, 'nested leaf inside a callback passes')

    he.witness.verify_unrooted(5, he.seen(he.COLLECTIONS))
    check(he.witness.violations == 4, 'unrooted primitive that never collects')
    before = he.seen(he.COLLECTIONS)
    collects()
    he.witness.verify_unrooted(5, before)
    check(he.witness.violations == 5 and he.witness.order[-1] == 'operator 5',
          'unrooted primitive that collects')
    he.witness.report()
    print('host_effects: all checks passed')


LIE_EVERY = 40


def host_entry(i):
    if i % LIE_EVERY == 0:
        he._seen[he.REENTRIES] += 1
    return i + 1


def make_loop():
    from rpython.rtyper.lltypesystem import lltype, rffi
    driver = JitDriver(greens=[], reds=['i', 'n'])
    entry = he.bind_entry(rffi.llexternal('host_entry', [lltype.Signed], lltype.Signed,
                                 _callable=host_entry, _nowrapper=True,
                                 host_collects=False),
                 'lying', he.LEAF)

    def loop(n):
        he.witness.enable()
        i = 1
        while i < n:
            driver.jit_merge_point(i=i, n=n)
            i = entry(i)
        return he.witness.violations
    return loop


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin

    class Test(LLJitMixin):
        pass

    loop = make_loop()
    n = 400
    want = he.witness.violations + (n - 1) // LIE_EVERY
    got = Test().meta_interp(loop, [n])
    check(got == want, 'compiled loop: %d violations expected, %d seen' % (want, got))


if __name__ == '__main__':
    main()
    if '--jit' in sys.argv:
        check_jit()
