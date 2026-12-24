from __future__ import print_function

from rpython.rlib.hostanswers import AnswerDomain, Signal

from rpyyarv.rlib import JitDriver, dont_look_inside, elidable, promote
from rpyyarv.host_callee import Callee, make_host_entry
from rpyyarv.virtual import make_stack_call


class HostError(Exception):
    pass


class FakeHost(object):
    _immutable_fields_ = ['moved']

    def __init__(self):
        self.methods = {}
        self.lookups = 0
        self.direct = 0
        self.coded = 0
        self.resolves = 0
        self.retained = []
        self.moved = Signal()

    def define(self, klass, name, body):
        self.methods[(klass, name)] = body

    @dont_look_inside
    def run(self, body, recv, a, b, c, count):
        if body == RAISE:
            raise HostError()
        if body == ADD:
            return recv + a + b + c + count
        if body == MUL:
            return recv * (a + 1)
        return -1

    @dont_look_inside
    def generic(self, klass, recv, name, a, b, c, count):
        self.lookups += 1
        body = self.methods.get((klass, name), -1)
        if body < 0:
            return -1000 - name
        return self.run(body, recv, a, b, c, count)


ADD, MUL, RAISE = range(3)
host = FakeHost()


def class_of(recv):
    return 1 if recv >= 0 else 2


@dont_look_inside
def resolve(key, name):
    host.resolves += 1
    body = host.methods.get((key, name), -1)
    return body + 1 if body >= 0 else 0


@dont_look_inside
def call_words(recv, key, name, handle, a, b, c, count, mode):
    if class_of(recv) != key or host.methods.get((key, name), -1) != handle - 1:
        return host.generic(class_of(recv), recv, name, a, b, c, count)
    host.direct += 1
    return host.run(handle - 1, recv, a, b, c, count)


def call_vector(recv, key, name, handle, args, mode):
    words = args + [0, 0, 0]
    return call_words(recv, key, name, handle, words[0], words[1], words[2],
                      len(args), mode)


class Code(object):
    _immutable_fields_ = ['body', 'arity']

    def __init__(self, body, arity):
        self.body = body
        self.arity = arity

    def takes(self, count, mode):
        return mode == 0 and (self.arity < 0 or self.arity == count)


ARITY = [-1, 1, -1]


def code_of(handle):
    return Code(handle - 1, ARITY[handle - 1])


@dont_look_inside
def call_code(recv, key, name, handle, code, a, b, c, count, mode):
    assert host.methods.get((key, name), -1) == code.body
    if class_of(recv) != key:
        return host.generic(class_of(recv), recv, name, a, b, c, count)
    host.coded += 1
    return host.run(code.body, recv, a, b, c, count)


def callee(key, name):
    handle = resolve(key, name)
    if handle == 0:
        return None
    host.retained.append(handle)
    return Callee(key, name, handle)


def coded_callee(key, name):
    handle = resolve(key, name)
    return None if handle == 0 else \
        Callee(key, name, handle, None, code_of(handle))


def hold(word):
    pass


def moves(key, name):
    return (host.moved,)


answers = AnswerDomain(hold)
callees = answers.table('callee', callee, moves, [0])
coded_callees = answers.table('coded callee', coded_callee, moves, [0])
plain_entry = make_host_entry(call_words, call_vector)
coded_entry = make_host_entry(call_words, call_vector, call_code)


class Frame(object):
    def __init__(self, slots):
        self.slots = slots


def drop(frame, base):
    for i in range(base, len(frame.slots)):
        frame.slots[i] = 0


enter = make_stack_call(drop, plain_entry.call_vector, plain_entry.call_words)


enter_code = make_stack_call(drop, coded_entry.call_vector,
                             coded_entry.call_words)


def generic_send(frame, recv, base, name, count):
    words = frame.slots[base + 1:base + 1 + count] + [0, 0, 0]
    drop(frame, base)
    return host.generic(class_of(recv), recv, name, words[0], words[1],
                        words[2], count)


def send(frame, base, name, count):
    recv = frame.slots[base]
    klass = promote(class_of(recv))
    callee = callees.find(klass, name)
    if callee is None:
        return generic_send(frame, recv, base, name, count)
    return enter(frame, recv, base, callee, count, 0)


def redefine(klass, name, body):
    host.define(klass, name, body)
    host.moved.fire()


def coded_send(recv, name, count, mode, swap):
    klass = promote(class_of(recv))
    frame = Frame([recv, 0, 0, 0])
    frame.slots[1] = argument(klass, name, swap)
    callee = coded_callees.find(klass, name)
    assert callee is not None
    return enter_code(frame, recv, 0, callee, count, mode)


@dont_look_inside
def argument(klass, name, swap):
    if swap >= 0:
        redefine(klass, name, swap)
    return 2


def check_code():
    redefine(1, 20, MUL)
    coded, direct = host.coded, host.direct
    assert coded_send(5, 20, 1, 0, -1) == 15
    assert (host.coded, host.direct) == (coded + 1, direct)
    assert coded_send(5, 20, 1, 1, -1) == 15
    assert coded_send(5, 20, 2, 0, -1) == 15
    assert (host.coded, host.direct) == (coded + 1, direct + 2)
    assert coded_send(5, 20, 1, 0, ADD) == 5 + 2 + 1
    assert coded_send(5, 20, 2, 0, -1) == 5 + 2 + 2
    assert (host.coded, host.direct) == (coded + 3, direct + 2)


code_driver = JitDriver(greens=['every'], reds=['n', 'total'],
                        is_recursive=True)


def redefine_loop(n, every):
    redefine(1, 20, MUL)
    total = 0
    while n > 0:
        code_driver.jit_merge_point(every=every, n=n, total=total)
        swap = -1
        if n % every == 0:
            swap = ADD if n % (2 * every) == 0 else MUL
        total += coded_send(5, 20, 1, 0, swap)
        total += coded_send(5, 20, 1, 0, -1)
        n -= 1
    return total


def expected_loop(n, every):
    total = 0
    result = 15
    while n > 0:
        if n % every == 0:
            result = 8 if n % (2 * every) == 0 else 15
        total += 2 * result
        n -= 1
    return total


def check_contract():
    host.define(1, 10, ADD)
    host.define(1, 11, RAISE)
    frame = Frame([5, 1, 2])
    lookups = host.lookups
    assert callees.find(1, 99) is None
    assert host.lookups == lookups and host.direct == 0
    assert send(frame, 0, 99, 2) == -1000 - 99
    assert host.lookups == lookups + 1 and frame.slots == [0, 0, 0]
    frame = Frame([5, 1, 2])
    lookups = host.lookups
    assert send(frame, 0, 10, 2) == 5 + 1 + 2 + 2
    assert host.lookups == lookups and host.direct == 1
    assert frame.slots == [0, 0, 0]
    resolves = host.resolves
    for n in range(6):
        frame = Frame([5] + [1] * n)
        expected = 5 + n + n if n <= 3 else -1
        got = send(frame, 0, 10, n)
        assert n > 3 or got == expected
    assert host.resolves == resolves and host.lookups == lookups
    assert len(host.retained) == 1
    redefine(1, 10, MUL)
    frame = Frame([5, 2])
    assert send(frame, 0, 10, 1) == 15
    assert host.resolves == resolves + 1 and host.lookups == lookups
    stale = callees.find(1, 10)
    host.define(1, 10, ADD)
    assert enter(Frame([5, 2]), 5, 0, stale, 1, 0) == 5 + 2 + 1
    assert host.lookups == lookups + 1
    redefine(1, 10, ADD)
    frame = Frame([5, 1])
    try:
        send(frame, 0, 11, 1)
        assert False
    except HostError:
        pass
    assert frame.slots == [0, 0]
    size = callees.size()
    resolves = host.resolves
    try:
        send(Frame([5, 1]), 0, 11, 1)
        assert False
    except HostError:
        pass
    assert host.resolves == resolves and callees.size() == size
    assert send(Frame([-5, 1]), 0, 10, 1) == -1000 - 10
    callees.forget_words({1: None})
    assert callees.find(2, 10) is None
    resolves = host.resolves
    assert callees.find(1, 10) is not None
    assert host.resolves == resolves + 1


driver = JitDriver(greens=['factored'], reds=['n', 'total', 'frame'])


class _Direct(object):
    def __init__(self):
        self.tab = {}


direct = _Direct()


@elidable
def _direct_known(key, name, epoch):
    return direct.tab.get((key, name), 0)


@dont_look_inside
def _direct_fill(key, name):
    handle = resolve(key, name)
    direct.tab[(key, name)] = handle
    return handle


def direct_send(frame, base, name):
    recv = frame.slots[base]
    klass = promote(class_of(recv))
    handle = _direct_known(klass, name, host.moved.epoch)
    if handle == 0:
        handle = _direct_fill(klass, name)
    a = frame.slots[base + 1]
    drop(frame, base)
    return call_words(recv, klass, name, handle, a, 0, 0, 1, 0)


def loop(n, factored):
    frame = Frame([0, 0])
    total = 0
    while n > 0:
        driver.jit_merge_point(factored=factored, n=n, total=total,
                               frame=frame)
        frame.slots[0] = n
        frame.slots[1] = 3
        if factored:
            total += send(frame, 0, 10, 1)
        else:
            total += direct_send(frame, 0, 10)
        n -= 1
    return total


def entry_point(argv):
    check_contract()
    check_code()
    n = 20000
    a = loop(n, True)
    b = loop(n, False)
    if a != b or a != n * (n + 1) // 2 + 4 * n:
        print(a, b)
        return 1
    for every in [7, 1000]:
        if redefine_loop(n, every) != expected_loop(n, every):
            print('redefined callee kept running', every)
            return 1
    print(a, host.direct, host.coded)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
