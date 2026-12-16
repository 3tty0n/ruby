from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.host_crossing import make_crossing

SENTINEL = 36
NIL = 4
ABSORBED = 1
NESTED = 99


class Host(object):
    def __init__(self):
        self.cause = 0
        self.depth = 0
        self.inner = -1
        self.calls = 0


host = Host()


class Fault(Exception):
    def __init__(self, cause, name):
        self.cause = cause
        self.name = name


def open_depth():
    d = host.depth
    host.depth = d + 1
    return d


def close_depth(d):
    host.depth = d


def fault(name):
    cause = host.cause
    host.cause = 0
    if cause == ABSORBED:
        return NIL
    raise Fault(cause, name)


@dont_look_inside
def cross(recv, key, handle, mode, a, b, c):
    host.calls += 1
    host.inner = host.depth
    if handle == NESTED:
        try:
            return call(5, recv, key, 7, mode, a, b, c) + 1
        except Fault as e:
            host.cause = e.cause
            return SENTINEL
    if recv < 0:
        host.cause = -recv
        return SENTINEL
    return recv * 3 + key + handle + mode + a + b + c


call = make_crossing(cross, fault, SENTINEL, open_depth, close_depth)


@dont_look_inside
def _fault_direct(name):
    return fault(name)


def direct(name, recv, key, handle, mode, a, b, c):
    d = host.depth
    host.depth = d + 1
    v = cross(recv, key, handle, mode, a, b, c)
    host.depth = d
    if v == SENTINEL:
        return _fault_direct(name)
    return v


def checks(seed):
    if call(9, seed, 1, 2, 3, 4, 5, 6) != seed * 3 + 21:
        return 1
    if host.inner != 1 or host.depth != 0:
        return 2
    if call(9, -ABSORBED, 1, 2, 3, 4, 5, 6) != NIL or host.cause != 0:
        return 3
    if host.depth != 0:
        return 4
    try:
        call(9, -7, 1, 2, 3, 4, 5, 6)
        return 5
    except Fault as e:
        if e.cause != 7 or e.name != 9 or host.depth != 0 or host.cause != 0:
            return 6
    if call(9, seed, 1, NESTED, 0, 0, 0, 0) != seed * 3 + 1 + 7 + 1:
        return 7
    if host.inner != 2 or host.depth != 0:
        return 8
    try:
        call(9, -7, 1, NESTED, 0, 0, 0, 0)
        return 9
    except Fault as e:
        if e.cause != 7 or e.name != 9 or host.depth != 0:
            return 10
    return 0


def make_loop(fn):
    driver = JitDriver(greens=[], reds=['i', 's', 'n'])

    def loop(n):
        i = 0
        s = 0
        while i < n:
            driver.jit_merge_point(i=i, s=s, n=n)
            s += fn(3, i, 100, 12, 1, i, 0, 0)
            i += 1
        return s
    return loop


loop_factored = make_loop(call)
loop_direct = make_loop(direct)


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def ops(loop):
        r = Test().meta_interp(loop, [200])
        names = []
        for compiled in get_stats().get_all_loops():
            names.append([op.getopname() for op in compiled.operations])
        return r, names

    rf, factored = ops(loop_factored)
    rd, direct_ops = ops(loop_direct)
    assert rf == rd, (rf, rd)
    print('factored loop ops: %d' % sum(len(x) for x in factored))
    print('direct loop ops:   %d' % sum(len(x) for x in direct_ops))
    assert factored == direct_ops, (factored, direct_ops)


def entry_point(argv):
    failed = checks(len(argv))
    if failed:
        print('host_crossing check failed:', failed)
        return failed
    print('host_crossing ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
