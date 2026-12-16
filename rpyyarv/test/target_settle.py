"""settle.make_settle_returning without libruby.

python3 test/target_settle.py runs the toy interpreter directly. Under
python2 with the patched RPython on the path, --jit runs it through the
meta-interpreter. The caller reads the frame after each compiled call,
as gcroots.pop does for a captured frame. With the hint no virtualizable
is forced and the exit stores the field itself; without it, every return
leaves the token set and the caller's read forces it.
"""
from __future__ import print_function

from rpyyarv.rlib import JitDriver
from rpyyarv.settle import make_settle_returning

ROUNDS = 30


class Frame(object):
    _virtualizable_ = ['x']

    def __init__(self, captured):
        self.x = 0
        self.captured = captured


def _captured(frame):
    return frame.captured


def _never(frame):
    return False


def make_main(outlives):
    settle = make_settle_returning(outlives)
    driver = JitDriver(greens=[], reds=['i', 'frame'],
                       virtualizables=['frame'])

    def f(frame, i):
        while i > 0:
            driver.jit_merge_point(i=i, frame=frame)
            i -= 1
            frame.x += 1
        settle(frame)

    def main(captured):
        frame = Frame(captured != 0)
        s = 0
        for _ in range(ROUNDS):
            f(frame, 6)
            s += frame.x        # the caller's access after the return
        return s
    return main


main_settled = make_main(_captured)
main_plain = make_main(_never)


def expected():
    s = 0
    x = 0
    for _ in range(ROUNDS):
        x += 6
        s += x
    return s


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp import pyjitpl
    from rpython.jit.metainterp.jitprof import Profiler, Counters
    from rpython.jit.metainterp.resoperation import rop
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def run(main, captured):
        r = Test().meta_interp(main, [captured], ProfilerClass=Profiler)
        assert r == expected(), r
        sd = pyjitpl._warmrunnerdesc.metainterp_sd
        forced = sd.profiler.counters[Counters.FORCE_VIRTUALIZABLES]
        guards = 0
        for loop in get_stats().get_all_loops():
            for op in loop.operations:
                if op.getopnum() == rop.GUARD_NOT_FORCED_2:
                    guards += 1
        return forced, guards

    plain = run(main_plain, 1)
    uncaptured = run(main_settled, 0)
    settled = run(main_settled, 1)
    print('no hint:          forced %d, guard_not_forced_2 %d' % plain)
    print('hint, uncaptured: forced %d, guard_not_forced_2 %d' % uncaptured)
    print('hint, captured:   forced %d, guard_not_forced_2 %d' % settled)
    assert plain[0] > 0, plain
    assert uncaptured[0] == plain[0], (uncaptured, plain)
    assert settled[0] == 0, settled


def entry_point(argv):
    want = expected()
    if main_settled(1) != want or main_settled(0) != want \
            or main_plain(1) != want:
        print('settle check failed')
        return 1
    print('settle ok', want)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
