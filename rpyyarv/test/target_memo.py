from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside, we_are_jitted, isconstant
from rpyyarv.memo import make_memo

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
    sys.exit(entry_point(sys.argv))
