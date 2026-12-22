from __future__ import absolute_import

from types import FunctionType

from rpyyarv.rlib import (always_inline, promote, unrolling_iterable,
                          we_are_jitted)

ANSWER = 0
TAKE = 1
ENTER = 2
SETTLE = 3
BY_KEY = 0
BY_TARGET = 1


class Catch(object):
    def __init__(self, exc, applies, owns, value):
        self.exc = exc
        self.applies = applies
        self.owns = owns
        self.value = value


class Row(object):
    def __init__(self, kind, run=None, when=None, find=None, bind=None,
                 catch=None, sure=False, keyed=False, holds=None):
        self.kind = kind
        self.run = run
        self.when = when
        self.find = find
        self.bind = bind
        self.catch = catch
        self.sure = sure
        self.keyed = keyed
        self.holds = holds


def answer(run, when=None, find=None, sure=False, keyed=False, holds=None):
    return Row(ANSWER, run, when, find, None, None, sure, keyed, holds)


def take(run, when=None, find=None, sure=False, keyed=False):
    return Row(TAKE, run, when, find, None, None, sure, keyed)


def enter(bind, run, when=None, find=None, catch=None, keyed=False):
    return Row(ENTER, run, when, find, bind, catch, True, keyed)


def settle():
    return Row(SETTLE)


class Window(object):
    def __init__(self, locate, receiver, key_of, drop):
        self.locate = locate
        self.receiver = receiver
        self.key_of = key_of
        self.drop = drop


def given(resolve):
    def select(site, name, key):
        return key, resolve(site, name, key), False
    return select


def now(resolve):
    def select(site, name, key):
        key = promote(key)
        return key, resolve(site, name, key), True
    return select


def make_ladder_policy(ladder):
    assert ladder.LEVELS == 2

    def policy(resolve):
        def select(site, name, key):
            if we_are_jitted():
                if ladder.level(site) == BY_KEY:
                    key = ladder.key_int(site, BY_KEY, key)
                    return key, resolve(site, name, key), True
                target = resolve(site, name, key)
                return key, ladder.key_ref(site, BY_TARGET, target), False
            ladder.observe(site, BY_KEY, key)
            return key, resolve(site, name, key), True
        return select
    return policy


def _own(func):
    if func is None:
        return None
    copy = FunctionType(func.__code__, func.__globals__, func.__name__,
                        func.__defaults__, func.__closure__)
    copy.__dict__.update(func.__dict__)
    return always_inline(copy)


def _catching(run, catch):
    if catch is None:
        @always_inline
        def plain(site, extra, *args):
            return run(*args)
        return plain

    exc, applies, owns, value = (catch.exc, catch.applies, catch.owns,
                                 catch.value)

    @always_inline
    def caught(site, extra, *args):
        if not applies(site, extra):
            return run(*args)
        try:
            return run(*args)
        except exc as e:
            if not owns(e, site, extra):
                raise
            return value(e)
    return caught


def make_call_pipeline(window, policy, resolve, rows, miss):
    assert rows[-1].sure and rows[-1].when is None and rows[-1].find is None
    stages = unrolling_iterable([
        (r.kind, _own(r.when), _own(r.find), _own(r.bind),
         _catching(r.run, r.catch) if r.kind == ENTER else _own(r.run),
         r.sure, r.keyed, _own(r.holds)) for r in rows])
    locate, receiver, key_of, drop = (
        _own(window.locate), _own(window.receiver), _own(window.key_of),
        window.drop)
    select = _own(policy(_own(resolve)))

    @always_inline
    def call(frame, site, name, args, extra):
        at = locate(frame, args)
        recv = receiver(frame, at)
        key, target, fixed = select(site, name, key_of(recv))
        for kind, when, find, bind, run, sure, keyed, holds in stages:
            if kind == SETTLE:
                key = promote(key)
                fixed = True
            elif (not keyed or fixed) and (
                    when is None or when(frame, site, name, at, args, recv,
                                         key, target, extra)):
                t = target
                if find is not None:
                    t = find(frame, site, name, at, args, recv, key, target,
                             extra)
                if find is None or t is not None:
                    if kind == ENTER:
                        words = bind(frame, site, name, at, args, recv, key,
                                     t, extra)
                        drop(frame, at)
                        return run(site, extra, *words)
                    v = run(frame, site, name, at, args, recv, key, t, extra)
                    if sure or (v != miss if holds is None
                                else holds(v, t)):
                        if kind == ANSWER:
                            drop(frame, at)
                        return v
        return miss

    return call
