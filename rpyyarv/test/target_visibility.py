from __future__ import absolute_import

import sys

from rpyyarv import visibility
from rpyyarv.rlib import JitDriver, elidable, promote
from rpyyarv.visibility import (ANONYMOUS, EXPLICIT, ON_SELF, PRIVATE,
                                PROTECTED, PUBLIC)

HOWS = [ON_SELF, EXPLICIT, ANONYMOUS]
OWNER, KIN, STRANGER = 64, 72, 80


class Epoch(object):
    pass


class World(object):
    _immutable_fields_ = ['epoch?']

    def __init__(self):
        self.epoch = Epoch()
        self.shown = {}
        self.asked = 0


world = World()


def is_kin(caller, owner):
    world.asked += 1
    return owner == OWNER and caller == KIN


refusal = visibility.make_refusal(is_kin)


def show(name, shown):
    world.shown[name] = visibility.answer(OWNER, shown)
    world.epoch = Epoch()


@elidable
def _answer(name, epoch):
    return world.shown[name]


def send(name, how, caller, arg):
    if refusal(_answer(name, world.epoch), how, caller) != PUBLIC:
        return -1
    return arg * 3


def checks():
    for shown in [PUBLIC, PRIVATE, PROTECTED]:
        answer = visibility.answer(OWNER, shown)
        if visibility.owner_in(answer) != OWNER or \
                visibility.shown_in(answer) != shown:
            return 1
        for how in HOWS:
            for caller in [KIN, STRANGER]:
                refused = shown != PUBLIC and how != ON_SELF
                if shown == PROTECTED and how == EXPLICIT and caller == KIN:
                    refused = False
                want = shown if refused else PUBLIC
                if refusal(answer, how, caller) != want:
                    return 2
    if world.asked != 2:
        return 3
    show(5, PUBLIC)
    if send(5, EXPLICIT, STRANGER, 2) != 6:
        return 4
    show(5, PRIVATE)
    if send(5, EXPLICIT, STRANGER, 2) != -1 or \
            send(5, ON_SELF, STRANGER, 2) != 6:
        return 5
    return 0


def make_loop(checked):
    driver = JitDriver(greens=['name'], reds=['i', 's', 'n'])

    def loop(n):
        name = promote(5)
        i = 0
        s = 0
        while i < n:
            driver.jit_merge_point(name=name, i=i, s=s, n=n)
            s += send(name, EXPLICIT, STRANGER, i) if checked else i * 3
            i += 1
        return s
    return loop


def make_red_loop(checked):
    driver = JitDriver(greens=[], reds=['i', 's', 'n', 'answers'])

    def loop(n):
        answers = [visibility.answer(OWNER, PUBLIC),
                   visibility.answer(KIN, PUBLIC)]
        i = 0
        s = 0
        while i < n:
            driver.jit_merge_point(i=i, s=s, n=n, answers=answers)
            answer = answers[i & 1]
            if checked and refusal(answer, EXPLICIT, STRANGER) != PUBLIC:
                return -1
            s += visibility.owner_in(answer)
            i += 1
        return s
    return loop


loop_red = make_red_loop(True)
loop_red_free = make_red_loop(False)
loop_checked = make_loop(True)
loop_free = make_loop(False)


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def ops(loop):
        r = Test().meta_interp(loop, [200])
        names = []
        for compiled in get_stats().get_all_loops():
            names.append([op.getopname() for op in compiled.operations
                          if op.getopname() not in ('guard_not_invalidated',
                                                    'debug_merge_point')])
        return r, names

    show(5, PUBLIC)
    checked, checked_ops = ops(loop_checked)
    free, free_ops = ops(loop_free)
    assert checked == free
    assert checked_ops == free_ops, (checked_ops, free_ops)
    red, red_ops = ops(loop_red)
    red_free, red_free_ops = ops(loop_red_free)
    assert red == red_free

    def count(traces, prefix):
        return len([name for trace in traces for name in trace
                    if name.startswith(prefix)])

    sends = count(red_ops, 'getarrayitem')
    assert sends == count(red_free_ops, 'getarrayitem') > 0
    assert count(red_ops, 'guard_') == count(red_free_ops, 'guard_') + sends
    print('jit: a visible send costs no operation in a trace, '
          'and one guard where the answer is not a constant')


def main(argv):
    if '--jit' in argv:
        check_jit()
        return 0
    failed = checks()
    print('visibility: %s' % ('ok' if failed == 0 else 'check %d' % failed))
    return failed


if __name__ == '__main__':
    sys.exit(main(sys.argv))
