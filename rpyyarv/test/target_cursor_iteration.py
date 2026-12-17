from __future__ import print_function

from rpyyarv.cursor_iteration import DONE, SLOW, VERIFY, make_cursor_iterator
from rpyyarv.rlib import JitDriver, dont_look_inside

LOCKED = 1
SECOND_KIND = 2
CHANGED = -4
MAX_LEVEL = 4


class Failed(Exception):
    def __init__(self, code):
        self.code = code


class Container(object):
    def __init__(self, n, kind=0):
        self.keys = [i * 3 for i in range(n)]
        self.values = [i * 7 for i in range(n)]
        self.alive = [True] * n
        self.kind = kind
        self.level = 0
        self.frozen = False
        self.verified = 0
        self.slow_locks = 0
        self.slow_unlocks = 0
        self.slow_removes = 0
        self.collides = -1

    def size(self):
        n = 0
        for a in self.alive:
            if a:
                n += 1
        return n


def lock(c):
    token = SECOND_KIND if c.kind else 0
    if c.frozen or c.size() == 0:
        return token
    if c.level >= MAX_LEVEL - 1:
        return SLOW
    c.level += 1
    return token | LOCKED


@dont_look_inside
def lock_slow(c):
    c.slow_locks += 1
    c.level += 1
    return (SECOND_KIND if c.kind else 0) | LOCKED


def _check(c, token):
    if (token & SECOND_KIND != 0) != (c.kind != 0):
        return CHANGED
    return 0


def advance(c, token, cursor):
    r = _check(c, token)
    if r:
        return r
    i = cursor + 1
    while i < len(c.alive):
        if c.alive[i]:
            return i
        i += 1
    return DONE


def step(c, token, cursor):
    r = _check(c, token)
    if r:
        return r
    if cursor >= 0 and cursor == c.collides:
        return VERIFY
    return advance(c, token, cursor)


@dont_look_inside
def verify(c, cursor):
    c.verified += 1


@dont_look_inside
def fail(c, code):
    raise Failed(code)


def unlock(c, token):
    if token & LOCKED == 0:
        return 0
    if c.level == 0 or c.level >= MAX_LEVEL:
        return SLOW
    c.level -= 1
    return 0


@dont_look_inside
def unlock_slow(c):
    c.slow_unlocks += 1
    c.level -= 1


def remove(c, token, cursor):
    r = _check(c, token)
    if r:
        return r
    if c.kind:
        return SLOW
    c.alive[cursor] = False
    return 0


@dont_look_inside
def remove_slow(c, cursor):
    c.slow_removes += 1
    c.alive[cursor] = False


begin, next_entry, delete, end = make_cursor_iterator(
    lock, lock_slow, step, verify, advance, fail, unlock, unlock_slow,
    remove, remove_slow)


def walk(c, visit):
    out = []
    t = begin(c)
    try:
        i = next_entry(c, t, -1)
        while i >= 0:
            out.append(c.keys[i])
            visit(c, t, i)
            i = next_entry(c, t, i)
    finally:
        end(c, t)
    return out


def nothing(c, t, i):
    pass


def check():
    ok = True
    c = Container(5)
    if walk(c, nothing) != [0, 3, 6, 9, 12] or c.level != 0:
        print('plain walk')
        ok = False

    def drop_next_and_self(c, t, i):
        if i + 1 < len(c.alive):
            c.alive[i + 1] = False
        delete(c, t, i)
    for kind in (0, 1):
        c = Container(6, kind)
        if walk(c, drop_next_and_self) != [0, 6, 12] or c.size() != 0:
            print('deletion between steps, kind %d' % kind)
            ok = False
        if c.slow_removes != (3 if kind else 0) or c.level != 0:
            print('removal path, kind %d' % kind)
            ok = False

    def convert(c, t, i):
        c.kind = 1
    c = Container(4)
    try:
        walk(c, convert)
        print('conversion not reported')
        ok = False
    except Failed as e:
        if e.code != CHANGED or c.level != 0:
            print('conversion code or lock')
            ok = False

    c = Container(4)
    c.collides = 1
    if walk(c, nothing) != [0, 3, 6, 9] or c.verified != 1:
        print('verify path')
        ok = False

    c = Container(3)
    c.level = MAX_LEVEL - 1
    walk(c, nothing)
    if c.slow_locks != 1 or c.slow_unlocks != 1 or c.level != MAX_LEVEL - 1:
        print('slow lock path')
        ok = False

    c = Container(3)
    c.frozen = True

    def peek(c, t, i):
        if c.level != 0:
            raise Failed(0)
    if walk(c, peek) != [0, 3, 6] or c.level != 0:
        print('frozen container locked')
        ok = False

    c = Container(0)
    if walk(c, nothing) != [] or c.level != 0:
        print('empty container')
        ok = False

    def boom(c, t, i):
        if c.level != 1:
            raise Failed(1)
        raise Failed(99)
    c = Container(3)
    try:
        walk(c, boom)
    except Failed as e:
        if e.code != 99 or c.level != 0:
            print('raise leaves the lock held')
            ok = False
    return ok


driver = JitDriver(greens=[], reds=['i', 's', 't', 'c'])


def loop(n):
    c = Container(n)
    s = 0
    t = begin(c)
    i = next_entry(c, t, -1)
    while i >= 0:
        driver.jit_merge_point(i=i, s=s, t=t, c=c)
        s += c.values[i]
        i = next_entry(c, t, i)
    end(c, t)
    return s * 100 + c.level


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.resoperation import rop
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    r = Test().meta_interp(loop, [200])
    assert r == loop(200), r
    allocs = 0
    calls = 0
    for l in get_stats().get_all_loops():
        for op in l.operations:
            name = op.getopname()
            if name.startswith('new'):
                allocs += 1
            if rop.is_call(op.getopnum()):
                calls += 1
    print('cursor loop: %d allocation(s), %d residual call(s)'
          % (allocs, calls))
    assert allocs == 0, allocs


def entry_point(argv):
    if not check():
        print('cursor iteration check failed')
        return 1
    print('cursor iteration ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
