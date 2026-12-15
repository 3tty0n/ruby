"""Portability test for host_callee: translate with -Ojit or run directly.

A fake host owns classes, methods and a generic send that counts its
lookups. No libruby, no Ruby semantics.
"""
from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside, elidable, promote
from rpyyarv.host_callee import make_callee_cache
from rpyyarv.virtual import make_stack_call


class HostError(Exception):
    pass


class Epoch(object):
    """Replaced, never mutated: identity is what a trace compares."""


class FakeHost(object):
    """Methods are numbered bodies; a handle is the body number plus one."""
    _immutable_fields_ = ['epoch?']

    def __init__(self):
        self.methods = {}       # (klass, name) -> body
        self.lookups = 0        # generic sends that searched the table
        self.direct = 0         # calls entered through a resolved handle
        self.resolves = 0
        self.retained = []
        self.epoch = Epoch()    # one epoch for every name, for brevity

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
            return -1000 - name     # method_missing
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


def retain(handle):
    host.retained.append(handle)


@dont_look_inside
def call_words(recv, key, name, handle, a, b, c, count, mode):
    # The host's own check: a stale handle takes the generic path.
    if class_of(recv) != key or host.methods.get((key, name), -1) != handle - 1:
        return host.generic(class_of(recv), recv, name, a, b, c, count)
    host.direct += 1
    return host.run(handle - 1, recv, a, b, c, count)


def call_vector(recv, key, name, handle, args, mode):
    words = args + [0, 0, 0]
    return call_words(recv, key, name, handle, words[0], words[1], words[2],
                      len(args), mode)


Callees = make_callee_cache(resolve, call_words, call_vector, retain)


class Frame(object):
    def __init__(self, slots):
        self.slots = slots


def drop(frame, base):
    for i in range(base, len(frame.slots)):
        frame.slots[i] = 0


enter = make_stack_call(drop, Callees.call_vector, Callees.call_words)


def generic_send(frame, recv, base, name, count):
    words = frame.slots[base + 1:base + 1 + count] + [0, 0, 0]
    drop(frame, base)
    return host.generic(class_of(recv), recv, name, words[0], words[1],
                        words[2], count)


def send(frame, base, name, count):
    """The site: ask, and on a miss do the ordinary send."""
    recv = frame.slots[base]
    klass = promote(class_of(recv))
    callee = Callees.find(klass, name, host.epoch, host.epoch, host.epoch)
    if callee is None:
        return generic_send(frame, recv, base, name, count)
    return enter(frame, recv, base, callee, count, 0)


def redefine(klass, name, body):
    """The policy's signal: a new epoch kills folded answers, forget refills."""
    host.define(klass, name, body)
    host.epoch = Epoch()
    Callees.forget(name)


def check_contract():
    host.define(1, 10, ADD)
    host.define(1, 11, RAISE)
    # Miss: no callee, no host call, and the ordinary send runs after it.
    frame = Frame([5, 1, 2])
    lookups = host.lookups
    assert Callees.find(1, 99, host.epoch, host.epoch, host.epoch) is None
    assert host.lookups == lookups and host.direct == 0
    assert send(frame, 0, 99, 2) == -1000 - 99
    assert host.lookups == lookups + 1 and frame.slots == [0, 0, 0]
    # Hit: the resolved handle, no generic lookup, the stack dropped first.
    frame = Frame([5, 1, 2])
    lookups = host.lookups
    assert send(frame, 0, 10, 2) == 5 + 1 + 2 + 2
    assert host.lookups == lookups and host.direct == 1
    assert frame.slots == [0, 0, 0]
    resolves = host.resolves
    for n in range(6):
        frame = Frame([5] + [1] * n)
        expected = 5 + n + n if n <= 3 else -1   # four words exceed the body
        got = send(frame, 0, 10, n)
        assert n > 3 or got == expected
    assert host.resolves == resolves and host.lookups == lookups
    assert len(host.retained) == 1
    # Invalidation after a hit: the next find resolves the new body.
    redefine(1, 10, MUL)
    frame = Frame([5, 2])
    assert send(frame, 0, 10, 1) == 15
    assert host.resolves == resolves + 1 and host.lookups == lookups
    # A handle used past an unsignalled change still sends correctly.
    stale = Callees.find(1, 10, host.epoch, host.epoch, host.epoch)
    host.define(1, 10, ADD)
    assert enter(Frame([5, 2]), 5, 0, stale, 1, 0) == 5 + 2 + 1
    assert host.lookups == lookups + 1
    redefine(1, 10, ADD)
    # A raising callee: the operands are already gone, the answer stays.
    frame = Frame([5, 1])
    try:
        send(frame, 0, 11, 1)
        assert False
    except HostError:
        pass
    assert frame.slots == [0, 0]
    size = Callees.size()
    resolves = host.resolves
    try:
        send(Frame([5, 1]), 0, 11, 1)
        assert False
    except HostError:
        pass
    assert host.resolves == resolves and Callees.size() == size
    # A freed class loses its answers; another class never shared them.
    assert send(Frame([-5, 1]), 0, 10, 1) == -1000 - 10
    Callees.forget_keys({1: None})
    assert Callees.find(2, 10, host.epoch, host.epoch, host.epoch) is None
    resolves = host.resolves
    assert Callees.find(1, 10, host.epoch, host.epoch, host.epoch) is not None
    assert host.resolves == resolves + 1


# Zero-cost check: one site, factored through the adapter or written by
# hand, in the same loop. Compare the two optimized loops in jit-log-opt.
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
    handle = _direct_known(klass, name, host.epoch)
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
    n = 20000
    a = loop(n, True)
    b = loop(n, False)
    if a != b or a != n * (n + 1) // 2 + 4 * n:
        print(a, b)
        return 1
    print(a, host.direct)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
