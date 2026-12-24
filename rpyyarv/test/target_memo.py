from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.memo import make_key_memo, make_partitioned_memo


class Box(object):
    def __init__(self, n):
        self.n = n


KeyRefMemo = make_key_memo(2, 6, True)
KeyIntMemo = make_key_memo(2, 6, False)
PartRefMemo = make_partitioned_memo(3, 7, True)
PartIntMemo = make_partitioned_memo(3, 7, False)


def check_key_memo():
    m = KeyRefMemo()
    assert m.probe(0) == -1
    assert m.probe(40) == -1
    # Store None as a valid cached value (negative lookup)
    m.keep_ref(40, None)
    e = m.probe(40)
    assert e >= 0 and m.ref_at(e) is None
    b = Box(7)
    m.keep_ref(80, b)
    e = m.probe(80)
    assert e >= 0 and m.ref_at(e) is b
    # Update existing key
    b2 = Box(9)
    m.keep_ref(80, b2)
    e = m.probe(80)
    assert e >= 0 and m.ref_at(e) is b2
    # Forget single key
    assert m.forget(80)
    assert not m.forget(80)
    assert m.probe(80) == -1
    assert m.probe(40) >= 0
    # Forget all clears keys and vals
    m.forget_all()
    assert m.probe(40) == -1
    assert m.live == 0
    # Growth & collision correctness across 100 distinct keys (stride 40)
    boxes = {}
    for k in range(1, 101):
        key = 0x555556000000 + k * 40 + 8
        bx = Box(k)
        boxes[key] = bx
        m.keep_ref(key, bx)
    assert m.capacity() >= 128 and m.grows > 0
    for key in boxes:
        e = m.probe(key)
        assert e >= 0 and m.ref_at(e) is boxes[key]
    # Bounded growth under heavy collisions (max_bits=6 -> 256 slots)
    for k in range(1, 400):
        m.keep_ref(k * 64 + 8, Box(k))
    assert m.capacity() <= 256
    # KeyIntMemo stores 0 and negative values cleanly
    mi = KeyIntMemo()
    mi.keep_int(16, 0)
    mi.keep_int(32, -5)
    e0 = mi.probe(16)
    e1 = mi.probe(32)
    assert e0 >= 0 and mi.int_at(e0) == 0
    assert e1 >= 0 and mi.int_at(e1) == -5
    assert mi.forget(16)
    assert mi.probe(16) == -1
    assert mi.int_at(mi.probe(32)) == -5
    # PartitionedMemo isolates partitions and supports forget_part(part, only)
    pm = PartRefMemo()
    p1 = pm.for_key(10)
    p2 = pm.for_key(20)
    assert p1 is pm.for_key(10)
    assert p1 is not p2
    x1 = Box(1)
    x2 = Box(2)
    x3 = Box(3)
    p1.keep_ref(48, x1)
    p1.keep_ref(88, x2)
    p2.keep_ref(48, x3)
    pm.forget_part(10, 48)
    assert p1.probe(48) == -1
    assert p1.ref_at(p1.probe(88)) is x2
    assert p2.ref_at(p2.probe(48)) is x3
    pm.forget_part(10)
    assert p1.probe(88) == -1
    assert p2.ref_at(p2.probe(48)) is x3
    pm.forget_all()
    assert p2.probe(48) == -1
    # Partitioned int memo
    pi = PartIntMemo()
    q = pi.for_key(7)
    q.keep_int(48, 99)
    assert q.int_at(q.probe(48)) == 99
    pi.forget_part(7)
    assert q.probe(48) == -1


POLY_N = 64
poly_memo = make_partitioned_memo(3, 7, False)()
poly_driver = JitDriver(greens=[], reds=['n', 'total'])
poly_auth = {}


@dont_look_inside
def _poly_miss(memo, key, part):
    got = poly_auth.get(key * 1000 + part, 0)
    memo.keep_int(key, got)
    return got


def poly_lookup(key, part):
    memo = poly_memo.for_key(part)
    slot = memo.probe(key)
    if slot >= 0:
        return memo.int_at(slot)
    return _poly_miss(memo, key, part)


def poly_loop(n):
    total = 0
    while n > 0:
        poly_driver.jit_merge_point(n=n, total=total)
        key = 0x555556000000 + ((n & (POLY_N - 1)) + 1) * 40 + 8
        total += poly_lookup(key, 3)
        n -= 1
    return total


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    poly_auth.clear()
    poly_memo.forget_all()
    for i in range(1, POLY_N + 1):
        key = 0x555556000000 + i * 40 + 8
        poly_auth[key * 1000 + 3] = i * 7 + 3
        poly_memo.for_key(3).keep_int(key, i * 7 + 3)

    want = 0
    n = 300
    while n > 0:
        key = 0x555556000000 + ((n & (POLY_N - 1)) + 1) * 40 + 8
        want += poly_auth[key * 1000 + 3]
        n -= 1

    class Test(LLJitMixin):
        pass

    got = Test().meta_interp(poly_loop, [300])
    assert got == want, (got, want)
    loops = get_stats().get_all_loops()
    assert len(loops) >= 1
    opnames = []
    for compiled in loops:
        for op in compiled.operations:
            opnames.append(op.getopname())
    calls = [name for name in opnames if name.startswith('call_')]
    print('poly_loop ops (%d total, %d calls): %s' % (
        len(opnames), len(calls), ' '.join(opnames)))
    assert len(calls) == 0, 'unexpected residual call ops on hit path: %r' % (calls,)
    # Also verify miss path works correctly under meta_interp when cold
    poly_memo.forget_all()
    got_cold = Test().meta_interp(poly_loop, [300])
    assert got_cold == want, (got_cold, want)
    print('poly_loop jit ok')


def entry_point(argv):
    check_key_memo()
    print('memo ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
