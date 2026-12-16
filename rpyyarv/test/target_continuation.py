"""continuation.make_key_selector without libruby.

python3 test/target_continuation.py checks the table contract directly.
Under python2 with the patched RPython on the path, --jit also runs a
toy iterator through the meta-interpreter: one shared loop per caller
value without the key, one loop per admitted value with it.
"""
from __future__ import print_function

from rpyyarv.continuation import GENERIC, KeyTable, make_key_selector
from rpyyarv.rlib import JitDriver, promote, set_user_param, we_are_jitted

BOUND = 4
lookup, admit = make_key_selector(BOUND)


class Block(object):
    """A caller value with a stable identity, like a Ruby block ISeq."""
    _immutable_fields_ = ['mul', 'add']

    def __init__(self, mul, add):
        self.mul = mul
        self.add = add
        self.seen = 0


class Owner(object):
    """A loop owner: one shared ISeq such as the prelude's Array#each."""
    def __init__(self):
        self.table = KeyTable()


def check_table():
    owner = Owner()
    blocks = [Block(i, i) for i in range(BOUND + 3)]
    # lookup never admits.
    for b in blocks:
        assert lookup(owner.table, b, None) == GENERIC
    assert len(owner.table.primary) == 0
    # admit hands out tokens in arrival order up to the bound.
    keys = [admit(owner.table, b, None) for b in blocks]
    assert keys == [1, 2, 3, 4] + [GENERIC] * 3, keys
    # A token is stable, and a full table answers GENERIC for good.
    for i in range(len(blocks)):
        assert admit(owner.table, blocks[i], None) == keys[i]
        assert lookup(owner.table, blocks[i], None) == keys[i]
    # The secondary identity is part of the pair.
    other = Owner()
    a = blocks[0]
    assert admit(other.table, a, blocks[1]) == 1
    assert admit(other.table, a, blocks[2]) == 2
    assert lookup(other.table, a, blocks[1]) == 1
    assert lookup(other.table, a, None) == GENERIC


driver = JitDriver(greens=['key', 'owner'], reds=['i', 'n', 'acc', 'blk'])


def key_of(owner, blk):
    """The toy's policy: a value seen twice is admitted (RPyYARV admits
    while tracing instead, see interp/iteration.py)."""
    if we_are_jitted():
        return lookup(owner.table, promote(blk), None)
    blk.seen += 1
    if blk.seen >= 2:
        return admit(owner.table, blk, None)
    return lookup(owner.table, blk, None)


def each(owner, blk, n, use_key):
    key = key_of(owner, blk) if use_key else GENERIC
    acc = 0
    i = 0
    while i < n:
        driver.jit_merge_point(key=key, owner=owner, i=i, n=n, acc=acc,
                               blk=blk)
        b = promote(blk)
        acc = acc + i * b.mul + b.add
        i += 1
    return acc


def run(nblocks, rounds, use_key, n=200):
    # Loop exits fail once per call and stay below this; block guards do not.
    set_user_param(driver, 'trace_eagerness=50')
    owner = Owner()
    blocks = [Block(k + 1, k) for k in range(nblocks)]
    total = 0
    # First sight runs one iteration each, like a block seen once at boot.
    for b in blocks:
        total += each(owner, b, 1, use_key)
    r = 0
    while r < rounds:
        for b in blocks:
            total += each(owner, b, n, use_key)
        r += 1
    return total


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    counts = {}
    for use_key in [False, True]:
        t = Test()
        t.meta_interp(run, [BOUND, 6, use_key, 200])
        stats = get_stats()
        loops = len(stats.get_all_loops())
        counts[use_key] = (loops, stats.compiled_count - loops)
    shared, keyed = counts[False], counts[True]
    print('without key: loops %d bridges %d' % shared)
    print('with key:    loops %d bridges %d' % keyed)
    # The shared loop compiles a bridge per extra caller value; keyed
    # loops compile none: each admitted value has a loop of its own.
    assert shared[1] == BOUND - 1, shared
    assert keyed == (shared[0] + BOUND - 1, 0), keyed


def entry_point(argv):
    check_table()
    expect = run(3, 2, False)
    if run(3, 2, True) != expect:
        return 1
    print('continuation table ok', expect)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
