from __future__ import print_function

from rpyyarv.rlib import JitDriver, unroll_safe
from rpyyarv.operators import make_operator_dispatch, make_name_table

MISS = -7
ADD, SUB, NEG, PUT3, ALWAYS, LOAD, JUMPNZ, HALT = range(8)
NAME_ADD, NAME_SUB, NAME_NEG, NAME_PUT3, NAME_ALWAYS = 101, 102, 103, 104, 105


class Frame(object):
    _virtualizable_ = ['sp', 'slots[*]']

    def __init__(self, size):
        self.slots = [0] * size
        self.sp = 0
        self.refined = False
        self.gc_pushed = False
        self.sent = 0
        self.last = 0

    def push(self, v):
        sp = self.sp
        assert sp >= 0
        self.slots[sp] = v
        self.sp = sp + 1

    def pop(self):
        sp = self.sp - 1
        assert sp >= 0
        v = self.slots[sp]
        self.slots[sp] = 0
        self.sp = sp
        return v


def add(a, b):
    if a >= 0 and b >= 0:
        return a + b
    return MISS


def sub(a, b):
    return a - b


def neg(a):
    if a == 0:
        return MISS
    return -a


def put3(a, b, c):
    return a * 100 + b * 10 + c


def steps_aside(frame, name):
    return frame.refined


@unroll_safe
def send(frame, name, argc):
    frame.sent += 1
    frame.last = name * 10 + argc
    total = 0
    i = 0
    while i <= argc:
        total += frame.pop()
        i += 1
    return total


ROWS = [
    (ADD, NAME_ADD, add, 2, True),
    (SUB, NAME_SUB, sub, 2, True),
    (NEG, NAME_NEG, neg, 1, True),
    (PUT3, NAME_PUT3, put3, 3, True),
    (ALWAYS, NAME_ALWAYS, None, 2, False),
]

run = make_operator_dispatch(ROWS, steps_aside, send, MISS)


def check_table():
    f = Frame(8)
    f.push(2)
    f.push(3)
    assert run(f, ADD) and f.sp == 1 and f.slots[0] == 5 and f.sent == 0
    f.push(-1)
    assert run(f, ADD) and f.sp == 1 and f.slots[0] == 4 and f.sent == 1
    assert f.last == NAME_ADD * 10 + 1
    f.push(7)
    assert run(f, SUB) and f.slots[0] == -3
    assert run(f, NEG) and f.slots[0] == 3 and f.sent == 1
    f.pop()
    f.push(0)
    assert run(f, NEG) and f.slots[0] == 0 and f.sent == 2
    assert f.last == NAME_NEG * 10
    f.pop()
    f.push(1)
    f.push(2)
    f.push(3)
    assert run(f, PUT3) and f.sp == 1 and f.slots[0] == 123
    f.refined = True
    f.push(5)
    assert run(f, SUB) and f.slots[0] == 128 and f.sent == 3
    assert f.last == NAME_SUB * 10 + 1
    f.refined = False
    f.push(4)
    assert run(f, ALWAYS) and f.slots[0] == 132 and f.sent == 4
    assert f.last == NAME_ALWAYS * 10 + 1
    assert not run(f, LOAD) and f.sp == 1 and f.slots[0] == 132
    print('operator table: hit, miss, step aside, unguarded send, non-operator ok')


PROGRAM = [LOAD, 0, LOAD, 1, ADD, LOAD, 2, SUB, NEG, LOAD, 3, LOAD, 4,
           PUT3, JUMPNZ, HALT]


def make_interp(factored):
    driver = JitDriver(greens=['pc'], reds=['n', 'acc', 'frame', 'locs'],
                       virtualizables=['frame'])

    def step_by_hand(frame, op):
        if op == ADD:
            b = frame.pop()
            a = frame.pop()
            v = MISS if steps_aside(frame, NAME_ADD) else add(a, b)
            if v != MISS:
                frame.push(v)
            else:
                frame.push(a)
                frame.push(b)
                frame.push(send(frame, NAME_ADD, 1))
        elif op == SUB:
            b = frame.pop()
            a = frame.pop()
            v = MISS if steps_aside(frame, NAME_SUB) else sub(a, b)
            if v != MISS:
                frame.push(v)
            else:
                frame.push(a)
                frame.push(b)
                frame.push(send(frame, NAME_SUB, 1))
        elif op == NEG:
            a = frame.pop()
            v = MISS if steps_aside(frame, NAME_NEG) else neg(a)
            if v != MISS:
                frame.push(v)
            else:
                frame.push(a)
                frame.push(send(frame, NAME_NEG, 0))
        elif op == PUT3:
            c = frame.pop()
            b = frame.pop()
            a = frame.pop()
            v = MISS if steps_aside(frame, NAME_PUT3) else put3(a, b, c)
            if v != MISS:
                frame.push(v)
            else:
                frame.push(a)
                frame.push(b)
                frame.push(c)
                frame.push(send(frame, NAME_PUT3, 2))
        else:
            return False
        return True

    def interp(n, a, b):
        frame = Frame(8)
        frame.refined = n < 0
        locs = [a, b, 1, 2, 3]
        acc = 0
        pc = 0
        while True:
            driver.jit_merge_point(pc=pc, n=n, acc=acc, frame=frame,
                                  locs=locs)
            op = PROGRAM[pc]
            pc += 1
            if op == LOAD:
                frame.push(locs[PROGRAM[pc]])
                pc += 1
            elif op == JUMPNZ:
                acc += frame.pop()
                n -= 1
                if n > 0:
                    pc = 0
                    driver.can_enter_jit(pc=pc, n=n, acc=acc, frame=frame,
                                        locs=locs)
            elif op == HALT:
                return acc + frame.sent
            elif factored:
                run(frame, op)
            else:
                step_by_hand(frame, op)
    return interp


interp_factored = make_interp(True)
interp_by_hand = make_interp(False)


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def loop_ops(interp, a, b):
        res = Test().meta_interp(interp, [40, a, b], listops=True)
        assert res == interp(40, a, b), res
        loops = []
        for loop in get_stats().get_all_loops():
            loops.append([op.getopname() for op in loop.operations
                          if op.getopname() != 'debug_merge_point'])
        return loops

    for a, b in [(2, 3), (-1, 3)]:
        factored = loop_ops(interp_factored, a, b)
        by_hand = loop_ops(interp_by_hand, a, b)
        print('operands %d %d: loop ops factored %s, by hand %s'
              % (a, b, [len(l) for l in factored], [len(l) for l in by_hand]))
        assert factored and factored == by_hand, (factored, by_hand)


def first_positive(a, b):
    if a > 0:
        return a
    return MISS


def scaled(a, b, name):
    if b == 0:
        return MISS
    return a * name


answer = make_name_table([(NAME_ADD, first_positive, False),
                          (NAME_ADD, add, False),
                          (NAME_SUB, scaled, True),
                          (NAME_NEG, first_positive, False)], MISS)


def check_names():
    assert answer(4, 9, NAME_ADD) == 4
    assert answer(0, 9, NAME_ADD) == 9
    assert answer(-4, -9, NAME_ADD) == MISS
    assert answer(2, 1, NAME_SUB) == 2 * NAME_SUB
    assert answer(2, 0, NAME_SUB) == MISS
    assert answer(-2, 0, NAME_NEG) == MISS
    assert answer(2, 0, NAME_PUT3) == MISS
    print('name table: first answer in row order, last row, unknown name ok')


def entry_point(argv):
    check_table()
    check_names()
    want = interp_by_hand(40, 2, 3)
    if interp_factored(40, 2, 3) != want \
            or interp_factored(40, -1, 3) != interp_by_hand(40, -1, 3):
        print('operator interpreters disagree')
        return 1
    print('operators ok', want)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
