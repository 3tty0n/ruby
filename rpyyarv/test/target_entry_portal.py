from __future__ import print_function

from rpyyarv.entry_portal import EntryTarget, make_entry_portal
from rpyyarv.rlib import JitDriver, as_gcref, hint, unroll_safe


class Lender(object):
    def __init__(self):
        self.pool = [0] * 16


lender = Lender()


class Escape(Exception):
    def __init__(self, v):
        self.v = v


class Body(EntryTarget):
    _immutable_fields_ = ['nparams', 'code']

    def __init__(self, nparams, code):
        self.nparams = nparams
        self.code = code


class Activation(object):
    _virtualizable_ = ['slots[*]']

    def __init__(self, n, recv):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.slots = [-1] * n
        self.recv = recv


def location(pc, code):
    return 'body'


bodydriver = JitDriver(greens=['pc', 'code'], reds=['frame'],
                       virtualizables=['frame'], is_recursive=True,
                       get_printable_location=location)


@unroll_safe
def sum_slots(frame):
    total = frame.recv
    i = 0
    while i < len(frame.slots):
        total = total * 3 + frame.slots[i]
        i += 1
    return total


def run_body(code, frame):
    pc = 0
    while True:
        bodydriver.jit_merge_point(pc=pc, code=code, frame=frame)
        op = ord(code[pc])
        pc += 1
        if op == ord('+'):
            frame.slots[0] = frame.slots[0] + 1
        elif op == ord('!'):
            if frame.slots[0] % 7 == 0:
                raise Escape(frame.slots[0])
        elif op == ord('~'):
            if frame.slots[0] < 0:
                pc = 0
                bodydriver.can_enter_jit(pc=pc, code=code, frame=frame)
        elif op == ord('.'):
            return sum_slots(frame)


@unroll_safe
def activate(argc, body, recv, argv, context):
    frame = Activation(body.nparams, recv)
    n = argc if argc < body.nparams else body.nparams
    i = 0
    while i < n:
        frame.slots[i] = lender.pool[argv + i]
        i += 1
    context.entered += 1
    return run_body(body.code, frame)


class Context(object):
    def __init__(self):
        self.entered = 0


def describe(body):
    return body.code


enter, entrydriver = make_entry_portal('test', activate, describe)

BODIES = [Body(1, '+.'), Body(3, '+~+.'), Body(2, '+!.')]


def drive(n):
    context = Context()
    total = 0
    if n < 0:
        BODIES[0].keep_entry(as_gcref(context), n)
    for k in range(n):
        i = 0
        while i < 8:
            lender.pool[i] = k + i
            i += 1
        body = BODIES[k % 3]
        try:
            total += enter(k % 2 + 1, body, k, k % 4, context)
        except Escape as e:
            total -= e.v
    return total * 1000 + context.entered


def model(n):
    total = 0
    for k in range(n):
        nparams = [1, 3, 2][k % 3]
        slots = [-1] * nparams
        for i in range(min(k % 2 + 1, nparams)):
            slots[i] = k + k % 4 + i
        slots[0] += [1, 2, 1][k % 3]
        if k % 3 == 2 and slots[0] % 7 == 0:
            total -= slots[0]
            continue
        v = k
        for s in slots:
            v = v * 3 + s
        total += v
    return total * 1000 + n


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    r = Test().meta_interp(drive, [600], listops=True, inline=True)
    assert r == drive(600), r
    fresh = 0
    calls = 0
    traces = 0
    for loop in get_stats().get_all_loops():
        traces += 1
        for op in loop.operations:
            name = op.getopname()
            if name.startswith('new'):
                fresh += 1
            if name.startswith('call_assembler'):
                calls += 1
    print('entry_portal jit: traces=%d allocations=%d call_assembler=%d'
          % (traces, fresh, calls))
    assert traces > 0
    assert calls == 0, calls


def entry_point(argv):
    for n in (0, 1, 6, 25):
        if drive(n) != model(n):
            print('entry portal check failed', n)
            return 1
    print('entry portal ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
