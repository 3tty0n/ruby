from __future__ import absolute_import, print_function

import sys

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.host_effects import REENTRANT, LEAF, check_exits
from rpyyarv.host_stubs import HostStubs, c_names, prototype

WORD = rffi.ULONG
FAILED = 99


class Failure(Exception):
    pass


class Host(object):
    def __init__(self):
        self.depth = 0
        self.packed = 0
        self.answer = 0
        self.seen = None
        self.declared = {}


host = Host()


def extern(name, args, result, reenters, gc, raises):
    check_exits(name, REENTRANT if reenters else LEAF, raises)
    host.declared[name] = prototype(name, args, result, c_names('WORD', WORD))

    def fn(*args):
        host.seen = (host.depth,) + args
        return rffi.cast(result, host.answer)
    return fn


def open_call():
    host.depth += 1
    return host.depth - 1


def close_call(depth):
    host.depth = depth


def take_vector(n):
    host.packed += 1
    return [0] * n


def give_vector(vector):
    host.packed -= 1


def fail(name):
    raise Failure(name)


stub = HostStubs(
    extern=extern, prefix='h_', value=('WORD', WORD), words=('NAME',),
    failed=('H_FAILED', FAILED), labels={'where': 'at %d'.__mod__},
    protect='h_catch', swallow='h_swallow', drain='h_drain();',
    open_call=open_call, close_call=close_call, limit=3, refuse=fail,
    take_vector=take_vector, give_vector=give_vector, fail=fail)


def check(cond, what):
    if not cond:
        print('FAIL', what)
        sys.exit(1)
    print('ok  ', what)


def raised(fn, *args):
    try:
        fn(*args)
    except Failure as e:
        return e.args[0]
    return None


def refused(**kwargs):
    try:
        stub('bad', 'WORD a', kwargs.pop('ret', 'WORD'), 'a', **kwargs)
    except (AssertionError, ValueError):
        return True
    return False


def main():
    total = stub('total', 'WORD a, WORDS rest, where at', 'WORD',
                 'sum(a, nrest, rest)', fail_arg='at')
    check(host.declared['h_total'] ==
          'WORD h_total(WORD, int, const WORD *);', 'prototype')
    host.answer = 7
    check(total(1, [2, 3], 5) == 7, 'answer')
    check(host.seen == (1, 1, 2, [2, 3]), 'called one level down, array packed')
    check(host.depth == 0 and host.packed == 0, 'level and array given back')
    host.answer = FAILED
    check(raised(total, 1, [], 5) == 'at 5', 'failure named by an argument')
    check(host.depth == 0 and host.packed == 0, 'given back before failing')
    check(raised(total, 1, [0] * 4, 6) == 'at 6', 'too long an array refused')
    text = ''.join(stub.definitions)
    check('WORD rest[nrest + 1];' in text and 'h_catch(' in text and
          text.count('h_drain();') == 1, 'copied, drained and caught in C')

    del stub.definitions[:]
    known = stub('known', 'WORD a', 'int', 'known(a)', otherwise='-1')
    host.answer = -1
    check(known(3) == -1, 'swallowed failure is an answer')
    check('h_swallow(' in stub.definitions[0], 'the swallowing catch')

    del stub.definitions[:]
    held = stub('host_held', 'WORD a', 'bool', reenters=False, gc=False)
    host.answer = 1
    check(held(3) is True and not stub.definitions and
          'host_held' in host.declared, 'a host function called as it is')

    check(refused(), 'reentrant without a way to end')
    check(refused(protect='p', otherwise='0'), 'two ways to end')
    check(refused(protect='p', ret='long'), 'no spare answer for a failure')
    check(refused(fail_arg='b'), 'a failure named by no argument')
    check(refused(catches=True), 'a catch that nobody asks about')
    check(refused(protect='p', reenters=False), 'a catch in a leaf')
    check(not refused(raises=False), 'reentrant and declared not to raise')
    print('host_stubs: all checks passed')


if __name__ == '__main__':
    main()
