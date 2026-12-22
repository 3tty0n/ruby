from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside, we_are_jitted, isconstant
from rpyyarv.memo import make_memo, make_key_memo, make_partitioned_memo

HAVE_ANSWER = 1
HAVE_OTHER = 2
MISS = -1


class Authority(object):
    def __init__(self):
        self.answers = {}
        self.asked = 0

    def get(self, klass, name):
        self.asked += 1
        return self.answers.get(klass * 1000 + name, MISS)


class Box(object):
    def __init__(self, n):
        self.n = n


authority = Authority()
Memo = make_memo(5, 5)
memo = Memo()
SmallMemo = make_memo(1, 1)
GrowMemo = make_memo(1, 3, False)


@dont_look_inside
def probe(klass, name):
    e = memo.find(klass, name, HAVE_ANSWER)
    if e >= 0:
        return memo.int_at(e)
    got = authority.get(klass, name)
    if got != MISS:
        memo.keep_int(klass, name, HAVE_ANSWER, got)
    return got


@dont_look_inside
def fill(klass, name):
    got = klass * 7 + name
    authority.answers[klass * 1000 + name] = got
    return got


def answer(klass, name):
    if we_are_jitted() and not isconstant(klass):
        got = probe(klass, name)
        if got == MISS:
            got = fill(klass, name)
        return got
    got = authority.get(klass, name)
    if got == MISS:
        got = fill(klass, name)
    return got


def forget(klass, name):
    key = klass * 1000 + name
    if key in authority.answers:
        del authority.answers[key]
    memo.forget_all()


def check_contract():
    m = Memo()
    assert m.find(5, 9, HAVE_ANSWER) == -1
    m.keep_int(5, 9, HAVE_ANSWER, 42)
    e = m.find(5, 9, HAVE_ANSWER)
    assert e >= 0 and m.int_at(e) == 42
    assert m.find(5, 9, HAVE_OTHER) == -1
    box = Box(1)
    m.keep_ref(5, 9, HAVE_OTHER, box)
    e2 = m.find(5, 9, HAVE_OTHER)
    assert e2 == e and m.ref_at(e2) is box and m.int_at(e2) == 42
    assert m.find(9, 5, HAVE_ANSWER) == -1
    m.forget_all()
    assert m.find(5, 9, HAVE_ANSWER) == -1
    assert m.find(5, 9, HAVE_OTHER) == -1
    m.keep_int(5, 9, HAVE_ANSWER, 43)
    assert m.int_at(m.find(5, 9, HAVE_ANSWER)) == 43
    assert m.find(5, 9, HAVE_OTHER) == -1
    small = SmallMemo()
    for k in range(64):
        small.keep_int(k * 40, 3, HAVE_ANSWER, k)
        assert small.int_at(small.find(k * 40, 3, HAVE_ANSWER)) == k
    held = 0
    for k in range(64):
        e = small.find(k * 40, 3, HAVE_ANSWER)
        if e >= 0:
            assert small.int_at(e) == k
            held += 1
    assert 1 <= held <= small.capacity() == 8
    probes, fills, flushes = m.stats()
    assert flushes == 1 and fills == 3


def _colliding(m, first, count):
    keys = [first]
    k = first + 8
    while len(keys) < count:
        if m._first(k, 3) == m._first(first, 3):
            keys.append(k)
        k += 8
    return keys


def _cycle(m, keys, rounds):
    for _ in range(rounds):
        for k in keys:
            e = m.find(k, 3, HAVE_ANSWER)
            if e < 0:
                m.keep_int(k, 3, HAVE_ANSWER, k)
            else:
                assert m.int_at(e) == k


def check_census():
    m = SmallMemo()
    assert m.census_counts() == []
    m.keep_census()
    _cycle(m, _colliding(m, 8, 4), 3)
    cold, conflict, capacity, evictions, live, peak, keys = m.census_counts()
    assert (cold, conflict, capacity, evictions) == (4, 0, 0, 0)
    m.forget_all()
    m.keep_census()
    _cycle(m, _colliding(m, 8, 5), 3)
    cold, conflict, capacity, evictions, live, peak, keys = m.census_counts()
    assert (cold, conflict, capacity, evictions) == (5, 10, 0, 11)
    assert live == 4 and peak == 4 and keys == 5
    m.forget_all()
    m.keep_census()
    _cycle(m, _colliding(m, 8, 9), 3)
    cold, conflict, capacity, evictions, live, peak, keys = m.census_counts()
    assert (cold, conflict, capacity, evictions) == (9, 0, 18, 23)
    assert keys == 9
    m.forget_all()
    assert m.census_counts()[4] == 0
    m.keep_int(8, 3, HAVE_ANSWER, 1)
    assert m.find(8, 3, HAVE_OTHER) == -1
    assert m.census_counts()[0] == 10


def check_growth():
    m = GrowMemo()
    assert m.shape() == (8, 0)
    m.settle()
    assert m.shape() == (8, 0)
    k = 0
    while not m.due:
        m.keep_int(k * 8 + 8, 0, HAVE_ANSWER, k)
        k += 1
    held = []
    for j in range(k):
        e = m.find(j * 8 + 8, 0, HAVE_ANSWER)
        if e >= 0:
            assert m.int_at(e) == j
            held.append(j)
    assert 4 <= len(held) <= 8
    m.settle()
    assert m.shape() == (16, 1) and not m.due
    for j in held:
        assert m.int_at(m.find(j * 8 + 8, 0, HAVE_ANSWER)) == j
    while m.capacity() < 32:
        m.keep_int(k * 8 + 8, 0, HAVE_ANSWER, k)
        k += 1
        m.settle()
    assert m.shape() == (32, 2)
    for j in range(k, k + 500):
        m.keep_int(j * 8 + 8, 0, HAVE_ANSWER, j)
    assert not m.due
    m.settle()
    assert m.shape() == (32, 2)
    m.forget_all()
    assert m.find(8, 0, HAVE_ANSWER) == -1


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


driver = JitDriver(greens=[], reds=['n', 'total'])
NCLASSES = 50


def loop(n):
    total = 0
    while n > 0:
        driver.jit_merge_point(n=n, total=total)
        klass = 40 * (n % NCLASSES) + 8
        total += answer(klass, 3)
        if n == 70000:
            forget(40 * (70000 % NCLASSES) + 8, 3)
        n -= 1
    return total


def expected(n):
    total = 0
    while n > 0:
        klass = 40 * (n % NCLASSES) + 8
        total += klass * 7 + 3
        n -= 1
    return total


def entry_point(argv):
    check_contract()
    check_census()
    check_growth()
    check_key_memo()
    n = 200000
    want = expected(n)
    total = loop(n)
    if total != want:
        print('memo loop', total, want)
        return 1
    probes, fills, flushes = memo.stats()
    if flushes != 1 or fills > probes:
        print('memo stats', probes, fills, flushes)
        return 1
    print(total, probes, fills, flushes, authority.asked)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
