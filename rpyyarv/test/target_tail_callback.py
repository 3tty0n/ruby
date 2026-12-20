from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.tail_callback import make_tail_callback

DECLINED = -1


class Guest(object):
    def __init__(self, scale):
        self.scale = scale
        self.calls = 0


class Table(object):
    def __init__(self, n, guest):
        self.values = [i * 3 for i in range(n)]
        self.guest = guest
        self.host_runs = 0


def probe(t, k):
    if k < 0:
        return DECLINED
    if k < len(t.values):
        return t.values[k]
    return DECLINED


def callback_of(t):
    return t.guest


def call_guest(g, site, at, t, k):
    g.calls += 1
    return g.scale * k + at


finish = make_tail_callback(callback_of, call_guest, DECLINED)


@dont_look_inside
def host_operation(t, k):
    t.host_runs += 1
    return 7 * k


def lookup(t, k, at):
    v = finish(None, at, t, k, probe(t, k))
    if v == DECLINED:
        return host_operation(t, k)
    return v


def check():
    ok = True
    g = Guest(10)
    t = Table(4, g)
    if lookup(t, 2, 0) != 6 or g.calls != 0 or t.host_runs != 0:
        print('a probed answer called back')
        ok = False
    if lookup(t, 9, 1) != 91 or g.calls != 1 or t.host_runs != 0:
        print('a pending miss did not reach the guest with its arguments')
        ok = False
    t2 = Table(4, None)
    if lookup(t2, 9, 0) != 63 or t2.host_runs != 1:
        print('a foreign callback did not decline to the host')
        ok = False
    return ok


driver = JitDriver(greens=[], reds=['i', 's', 'n', 't'])


def loop(n):
    g = Guest(2)
    t = Table(16, g)
    s = 0
    i = 0
    while i < n:
        driver.jit_merge_point(i=i, s=s, t=t, n=n)
        s += lookup(t, i % 32, 0)
        i += 1
    return s * 1000 + t.host_runs


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.resoperation import rop
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    r = Test().meta_interp(loop, [300])
    assert r == loop(300), r
    calls = 0
    for l in get_stats().get_all_loops():
        for op in l.operations:
            if rop.is_call(op.getopnum()):
                calls += 1
    print('tail callback loop: %d residual call(s)' % calls)
    assert calls == 0, calls


def entry_point(argv):
    if not check():
        print('tail callback check failed')
        return 1
    print('tail callback ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
