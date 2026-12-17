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


authority = Authority()
Memo = make_memo(6)
memo = Memo()
SmallMemo = make_memo(1)


@dont_look_inside
def probe(klass, name):
    s = memo.find(klass, name, HAVE_ANSWER)
    if s is not None:
        return s.i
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
    assert m.find(5, 9, HAVE_ANSWER) is None
    m.keep_int(5, 9, HAVE_ANSWER, 42)
    s = m.find(5, 9, HAVE_ANSWER)
    assert s is not None and s.i == 42
    assert m.find(5, 9, HAVE_OTHER) is None
    m.keep_ref(5, 9, HAVE_OTHER, s)
    s2 = m.find(5, 9, HAVE_OTHER)
    assert s2 is s and s2.r is s and s2.i == 42
    assert m.find(9, 5, HAVE_ANSWER) is None
    m.forget_all()
    assert m.find(5, 9, HAVE_ANSWER) is None
    assert m.find(5, 9, HAVE_OTHER) is None
    m.keep_int(5, 9, HAVE_ANSWER, 43)
    assert m.find(5, 9, HAVE_ANSWER).i == 43
    assert m.find(5, 9, HAVE_OTHER) is None
    small = SmallMemo()
    for k in range(64):
        small.keep_int(k * 40, 3, HAVE_ANSWER, k)
        assert small.find(k * 40, 3, HAVE_ANSWER).i == k
    held = 0
    for k in range(64):
        s = small.find(k * 40, 3, HAVE_ANSWER)
        if s is not None:
            assert s.i == k
            held += 1
    assert 1 <= held <= SmallMemo.SIZE
    probes, fills, flushes = m.stats()
    assert flushes == 1 and fills == 3


def _colliding(m, first, count):
    keys = [first]
    k = first + 8
    while len(keys) < count:
        if m._slot(k, 3) is m._slot(first, 3):
            keys.append(k)
        k += 8
    return keys


def _cycle(m, keys, rounds):
    for _ in range(rounds):
        for k in keys:
            if m.find(k, 3, HAVE_ANSWER) is None:
                m.keep_int(k, 3, HAVE_ANSWER, k)
            else:
                assert m.find(k, 3, HAVE_ANSWER).i == k


def check_census():
    m = SmallMemo()
    assert m.census_counts() == []
    m.keep_census()
    _cycle(m, _colliding(m, 8, 2), 3)
    cold, conflict, capacity, evictions, live, peak, keys = m.census_counts()
    assert (cold, conflict, capacity, evictions) == (2, 4, 0, 5)
    assert live == 1 and peak == 1 and keys == 2
    m.forget_all()
    m.keep_census()
    _cycle(m, _colliding(m, 8, 3), 3)
    cold, conflict, capacity, evictions, live, peak, keys = m.census_counts()
    assert (cold, conflict, capacity, evictions) == (3, 0, 6, 8)
    assert keys == 3
    m.forget_all()
    assert m.census_counts()[4] == 0
    m.keep_int(8, 3, HAVE_ANSWER, 1)
    assert m.find(8, 3, HAVE_OTHER) is None
    assert m.census_counts()[0] == 4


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
