from __future__ import print_function

from rpyyarv.rlib import (JitDriver, dont_look_inside, elidable, promote,
                          specialize, unroll_safe, we_are_jitted)
from rpyyarv.site_cases import (ANY, CONTEXT, TAKE, Case, Group,
                                make_case_table)
from rpyyarv.specialization import make_ladder

MISS = -7
LOAD, CALL, ACC, JUMPNZ, HALT = range(5)
NEG, ADD, PUT, TWICE, TAKE_NAME, ASK, OTHER = 101, 102, 103, 104, 105, 106, 107
BASIC, NONNEG, SMALL = 1, 2, 3
OWN_A = 11
BY_CLASS, GENERIC = 0, 1


class Frame(object):
    _virtualizable_ = ['sp', 'slots[*]']

    def __init__(self, size):
        self.slots = [0] * size
        self.sp = 0
        self.basic = True
        self.sent = 0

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


class Site(object):
    def __init__(self, name):
        self.name = name
        self.rung = None


@unroll_safe
def drop(frame, at):
    while frame.sp > at:
        frame.pop()


@specialize.arg(0)
def holds(code, ctx):
    frame, recv, klass = ctx
    if code == BASIC:
        return frame.basic
    if code == NONNEG:
        return recv >= 0
    return recv < 100


def owner_of(klass, name):
    return OWN_A if klass == 1 else 0


@specialize.arg(1)
def owned(name, owner, ctx):
    frame, recv, klass = ctx
    return owner_of(klass, name) == owner


def operand(frame, recv_at, i, ctx):
    j = recv_at + i
    assert j >= 0
    return frame.slots[j]


def answered(frame, recv_at, v, ctx):
    drop(frame, recv_at)
    return v


def neg(recv):
    if recv == 0:
        return MISS
    return -recv


def twice(recv):
    return recv * 2


def anyname(recv, name):
    if recv == 5:
        return name
    return MISS


def add(recv, a):
    if a < 0:
        return MISS
    return recv + a


def put(recv, a, b):
    return recv * 100 + a * 10 + b


def take(frame, recv_at, ctx, name):
    assert recv_at >= 0
    v = frame.slots[recv_at] + 1000
    drop(frame, recv_at)
    return v


CASES = [
    Group([BASIC], [Case(NEG, neg, argc=0),
                    Case(NEG, twice, argc=0),
                    Case(TWICE, twice, argc=0),
                    Case(ANY, anyname, argc=0, named=True)], argc=0),
    Case(ADD, add, argc=1, needs=[NONNEG]),
    Case(PUT, put, argc=2, owner=OWN_A),
    Case(TAKE_NAME, take, reads=CONTEXT, kind=TAKE, sure=True,
         needs=[SMALL]),
]

run_cases = make_case_table(CASES, MISS, holds, owned, operand, answered)


def by_hand(name, argc, frame, recv_at, ctx):
    fr, recv, klass = ctx
    assert recv_at >= 0
    if argc == 0 and fr.basic:
        if name == NEG:
            v = neg(frame.slots[recv_at])
            if v != MISS:
                return answered(frame, recv_at, v, ctx)
            v = twice(frame.slots[recv_at])
            if v != MISS:
                return answered(frame, recv_at, v, ctx)
        elif name == TWICE:
            v = twice(frame.slots[recv_at])
            if v != MISS:
                return answered(frame, recv_at, v, ctx)
        else:
            v = anyname(frame.slots[recv_at], name)
            if v != MISS:
                return answered(frame, recv_at, v, ctx)
    if name == ADD and argc == 1 and recv >= 0:
        v = add(frame.slots[recv_at], frame.slots[recv_at + 1])
        if v != MISS:
            return answered(frame, recv_at, v, ctx)
    if name == PUT and argc == 2 and owner_of(klass, PUT) == OWN_A:
        v = put(frame.slots[recv_at], frame.slots[recv_at + 1],
                frame.slots[recv_at + 2])
        if v != MISS:
            return answered(frame, recv_at, v, ctx)
    if name == TAKE_NAME and recv < 100:
        return take(frame, recv_at, ctx, name)
    return MISS


@unroll_safe
def send(frame, name, recv_at):
    frame.sent += 1
    total = name
    while frame.sp > recv_at:
        total += frame.pop()
    return total


def check_table():
    for name, args in [(NEG, [3]), (NEG, [0]), (TWICE, [4]), (OTHER, [5]),
                       (OTHER, [6]), (ADD, [2, 3]), (ADD, [-2, 3]),
                       (ADD, [2, -3]), (PUT, [1, 2, 3]), (PUT, [2, 2, 3]),
                       (TAKE_NAME, [7]), (TAKE_NAME, [700]), (NEG, [3, 4])]:
        for basic in [True, False]:
            got = []
            for factored in [True, False]:
                f = Frame(8)
                f.basic = basic
                for a in args:
                    f.push(a)
                ctx = (f, args[0], args[0] % 4)
                if factored:
                    v = run_cases(name, len(args) - 1, None, f, 0, ctx)
                else:
                    v = by_hand(name, len(args) - 1, f, 0, ctx)
                got.append((v, f.sp))
            assert got[0] == got[1], (name, args, basic, got)
    f = Frame(8)
    f.push(0)
    assert run_cases(NEG, 0, None, f, 0, (f, 0, 0)) == 0 and f.sp == 0
    f.push(2)
    f.push(-3)
    assert run_cases(ADD, 1, None, f, 0, (f, 2, 2)) == MISS and f.sp == 2
    print('case table: rows, groups, any-name, owner, take, miss agree '
          'with the hand-written chain')


PROGRAM = [LOAD, 0, CALL, NEG, 0, ACC, LOAD, 1, LOAD, 2, CALL, ADD, 1, ACC,
           LOAD, 3, LOAD, 2, LOAD, 1, CALL, PUT, 2, ACC, LOAD, 4, CALL,
           TAKE_NAME, 0, ACC, LOAD, 5, CALL, OTHER, 0, ACC, JUMPNZ, HALT]


def make_interp(factored):
    driver = JitDriver(greens=['pc'], reds=['n', 'acc', 'frame', 'locs'],
                       virtualizables=['frame'])

    def interp(n, a, b):
        frame = Frame(8)
        locs = [a, b, 3, 1, 4, 5]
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
            elif op == CALL:
                name = PROGRAM[pc]
                argc = PROGRAM[pc + 1]
                pc += 2
                recv_at = frame.sp - argc - 1
                assert recv_at >= 0
                recv = frame.slots[recv_at]
                ctx = (frame, recv, recv % 4)
                if factored:
                    v = run_cases(name, argc, None, frame, recv_at, ctx)
                else:
                    v = by_hand(name, argc, frame, recv_at, ctx)
                if v == MISS:
                    v = send(frame, name, recv_at)
                frame.push(v)
            elif op == ACC:
                acc += frame.pop()
            elif op == JUMPNZ:
                n -= 1
                if n > 0:
                    pc = 0
                    driver.can_enter_jit(pc=pc, n=n, acc=acc, frame=frame,
                                        locs=locs)
            elif op == HALT:
                return acc + frame.sent
    return interp


interp_factored = make_interp(True)
interp_by_hand = make_interp(False)

NCLASSES = 48
Ladder = make_ladder([4], [64])


class Bodies(object):
    def __init__(self):
        self.tab = {}


bodies = Bodies()


@elidable
def body_of(klass):
    return bodies.tab.get(klass, 1)


@dont_look_inside
def generic_send(klass, v):
    return v * body_of(klass)


def declines(site, upto):
    return we_are_jitted() and Ladder.level(site) > upto


def site_operand(frame, recv_at, i, ctx):
    return ctx[1]


def site_answered(frame, recv_at, v, ctx):
    return v


def by_body(frame, recv_at, ctx, name):
    site, v, klass = ctx
    return v * body_of(klass)


def site_holds(code, ctx):
    return True


SITE_CASES = [Case(ASK, by_body, reads=CONTEXT, kind=TAKE, sure=True,
                   upto=BY_CLASS)]
run_site = make_case_table(SITE_CASES, MISS, site_holds, owned,
                           site_operand, site_answered, declines)


def ask(site, klass, v):
    if we_are_jitted():
        if Ladder.level(site) == BY_CLASS:
            klass = Ladder.key_int(site, BY_CLASS, klass)
    else:
        Ladder.observe(site, BY_CLASS, klass)
    r = run_site(ASK, 0, site, None, 0, (site, v, klass))
    if r != MISS:
        return r
    return generic_send(klass, v)


site_driver = JitDriver(greens=['site'], reds=['n', 'total', 'spread'])


def site_loop(site, n, spread):
    total = 0
    while n > 0:
        site_driver.jit_merge_point(site=site, n=n, total=total,
                                   spread=spread)
        total += ask(site, (n * 7) % spread, n)
        n -= 1
    return total


def check_ladder_budget():
    s = Site(1)
    Ladder.level(s)
    for i in range(64):
        Ladder.observe(s, BY_CLASS, 1 + (i & 1))
    assert Ladder.level(s) == BY_CLASS
    Ladder.observe(s, BY_CLASS, 1)
    assert Ladder.level(s) == GENERIC
    t = Site(2)
    Ladder.level(t)
    for i in range(10):
        Ladder.observe(t, BY_CLASS, 3)
    assert Ladder.level(t) == BY_CLASS
    print('ladder: two alternating keys climb after the miss budget, '
          'a repeated key does not')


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

    for a, b in [(2, 3), (0, -1)]:
        factored = loop_ops(interp_factored, a, b)
        by_hand_ops = loop_ops(interp_by_hand, a, b)
        print('operands %d %d: loop ops rows %s, by hand %s'
              % (a, b, [len(l) for l in factored],
                 [len(l) for l in by_hand_ops]))
        assert factored and factored == by_hand_ops, (factored, by_hand_ops)

    for k in range(NCLASSES):
        bodies.tab[k] = 2 + k % 3

    def traced(spread, limits):
        Ladder.LIMITS[0] = limits
        Ladder.BUDGETS[0] = limits * 16

        def main(n, k):
            site = Site(k)
            return site_loop(site, n, k) * 10 + Ladder.current(site)
        res = Test().meta_interp(main, [3000, spread], function_threshold=3)
        stats = get_stats()
        return res % 10, stats.compiled_count

    level_few, compiled_few = traced(3, 4)
    level_many, compiled_many = traced(NCLASSES, 4)
    level_kept, compiled_kept = traced(NCLASSES, 1000)
    Ladder.LIMITS[0] = 4
    Ladder.BUDGETS[0] = 64
    print('site with 3 classes: level %d, %d traces; 48 classes: level %d, '
          '%d traces; 48 classes never demoted: %d traces'
          % (level_few, compiled_few, level_many, compiled_many,
             compiled_kept))
    assert level_few == BY_CLASS and level_many == GENERIC
    assert compiled_many * 3 < compiled_kept
    assert compiled_many <= 8


def entry_point(argv):
    check_table()
    check_ladder_budget()
    want = interp_by_hand(40, 2, 3)
    if interp_factored(40, 2, 3) != want \
            or interp_factored(40, 0, -1) != interp_by_hand(40, 0, -1):
        print('case interpreters disagree')
        return 1
    print('site cases ok', want)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
