"""Portability test for site_resolution: translate with -Ojit or run directly.

A fake host has classes with a method table and a variable table, and a
generic path for each that counts its searches. Two request kinds share
one resolver with different epochs. No libruby, no Ruby semantics.
"""
from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside, elidable, promote
from rpyyarv.site_resolution import make_site_resolver


class Epoch(object):
    """Replaced, never mutated: identity is what a trace compares."""


class FakeHost(object):
    _immutable_fields_ = ['methods_epoch?', 'vars_epoch?']

    def __init__(self):
        self.methods = {}       # (klass, name) -> body number
        self.parents = {}       # klass -> superclass, 0 at the root
        self.vars = {}          # (klass, name) -> value
        self.searches = 0       # generic lookups (guest-visible work)
        self.resolves = 0
        self.retained = []
        self.methods_epoch = Epoch()
        self.vars_epoch = Epoch()

    @dont_look_inside
    def method_after(self, klass, owner, name):
        """The body a super from owner's name reaches, or -1."""
        k = klass
        while k != 0 and k != owner:
            k = self.parents.get(k, 0)
        if k == 0:
            return -1
        k = self.parents.get(k, 0)
        while k != 0:
            body = self.methods.get((k, name), -1)
            if body >= 0:
                return body
            k = self.parents.get(k, 0)
        return -1

    @dont_look_inside
    def var_holder(self, klass, name):
        k = klass
        while k != 0:
            if (k, name) in self.vars:
                return k
            k = self.parents.get(k, 0)
        return 0

    @dont_look_inside
    def generic_super(self, klass, owner, name, arg):
        self.searches += 1
        body = self.method_after(klass, owner, name)
        return run(body, arg)

    @dont_look_inside
    def generic_var(self, klass, name):
        self.searches += 1
        holder = self.var_holder(klass, name)
        return self.vars.get((holder, name), -1)


def run(body, arg):
    if body < 0:
        return -1000
    return arg * (body + 1)


SUPER, VAR = 0, 1
host = FakeHost()


@dont_look_inside
def resolve(kind, key, name, qual):
    host.resolves += 1
    if kind == SUPER:
        body = host.method_after(key, qual, name)
        return body + 1 if body >= 0 else 0
    return host.var_holder(key, name)


def retain(kind, handle):
    host.retained.append((kind, handle))


Sites = make_site_resolver(resolve, retain)


def super_site(klass, owner, name, arg):
    """A super: the resolved body, or the generic search on a miss."""
    klass = promote(klass)
    t = Sites.find(SUPER, klass, name, owner, host.methods_epoch,
                   host.methods_epoch, host.methods_epoch)
    if t is None:
        return host.generic_super(klass, owner, name, arg)
    return run(t.handle - 1, arg)


def var_site(klass, name):
    klass = promote(klass)
    t = Sites.find(VAR, klass, name, 0, host.vars_epoch, host.vars_epoch,
                   host.vars_epoch)
    if t is None:
        return host.generic_var(klass, name)
    # The holder may have lost the variable without a signal: recover.
    v = host.vars.get((t.handle, name), -1)
    if v < 0:
        return host.generic_var(klass, name)
    return v


def redefine(klass, name, body):
    """Method policy: a new epoch kills folded answers, forget refills."""
    host.methods[(klass, name)] = body
    host.methods_epoch = Epoch()
    Sites.forget(name)


def vars_moved():
    """Variable policy: one epoch and a clear, as for CRuby's cvar state."""
    host.vars_epoch = Epoch()
    Sites.clear()


def check_contract():
    # 3 < 2 < 1: class 3's super of 7 from owner 3 lands on 1's body.
    host.parents[3] = 2
    host.parents[2] = 1
    host.methods[(1, 7)] = 4
    host.methods[(3, 7)] = 0
    host.vars[(1, 9)] = 42
    # Miss: None, no generic search; the site then searches once.
    searches = host.searches
    assert Sites.find(SUPER, 3, 8, 3, host.methods_epoch, host.methods_epoch,
                      host.methods_epoch) is None
    assert host.searches == searches
    assert super_site(3, 3, 8, 2) == -1000
    assert host.searches == searches + 1
    # A miss is remembered: no second resolve.
    resolves = host.resolves
    assert super_site(3, 3, 8, 2) == -1000
    assert host.resolves == resolves
    # Hits of both kinds, with no generic search.
    searches = host.searches
    assert super_site(3, 3, 7, 2) == 10
    assert var_site(3, 9) == 42
    assert host.searches == searches
    t = Sites.find(SUPER, 3, 7, 3, host.methods_epoch, host.methods_epoch,
                   host.methods_epoch)
    assert t.kind == SUPER and t.key == 3 and t.name == 7 and t.qual == 3
    # The qualifier is part of the request: owner 2's super is its own site.
    assert super_site(3, 2, 7, 2) == 10
    assert Sites.find(SUPER, 3, 7, 2, host.methods_epoch, host.methods_epoch,
                      host.methods_epoch) is not t
    # A def between: the method policy forgets name 7 only.
    size = Sites.size()
    redefine(2, 7, 1)
    assert Sites.size() == size - 2
    assert super_site(3, 3, 7, 2) == 4
    assert var_site(3, 9) == 42
    # forget(name, only) keeps other keys' answers.
    assert super_site(2, 2, 7, 3) == 15
    size = Sites.size()
    Sites.forget(7, 2)
    assert Sites.size() == size - 1
    # The variable family is cleared as a whole by its own signal.
    host.vars[(2, 9)] = 5
    vars_moved()
    assert Sites.size() == 0
    assert var_site(3, 9) == 5
    # A stale holder (lost without a signal) recovers through the host.
    del host.vars[(2, 9)]
    searches = host.searches
    assert var_site(3, 9) == 42
    assert host.searches == searches + 1
    # Freed keys and freed qualifiers both drop their answers.
    super_site(3, 3, 7, 1)
    super_site(3, 2, 7, 1)
    assert Sites.find(SUPER, 3, 7, 3, host.methods_epoch, host.methods_epoch,
                      host.methods_epoch) is not None
    Sites.forget_keys({2: None})
    resolves = host.resolves
    Sites.find(SUPER, 3, 7, 2, host.methods_epoch, host.methods_epoch,
               host.methods_epoch)
    assert host.resolves == resolves + 1
    Sites.find(SUPER, 3, 7, 3, host.methods_epoch, host.methods_epoch,
               host.methods_epoch)
    assert host.resolves == resolves + 1
    assert len(host.retained) > 0


# Zero-cost check: one super site through the resolver or written by hand.
driver = JitDriver(greens=['factored'], reds=['n', 'total'])


class _Direct(object):
    def __init__(self):
        self.tab = {}


direct = _Direct()


@elidable
def _direct_known(key, name, qual, epoch):
    return direct.tab.get((key, name, qual), 0)


@dont_look_inside
def _direct_fill(key, name, qual):
    handle = resolve(SUPER, key, name, qual)
    direct.tab[(key, name, qual)] = handle
    return handle


def direct_site(klass, owner, name, arg):
    klass = promote(klass)
    handle = _direct_known(klass, name, owner, host.methods_epoch)
    if handle == 0:
        handle = _direct_fill(klass, name, owner)
    return run(handle - 1, arg)


def loop(n, factored):
    total = 0
    while n > 0:
        driver.jit_merge_point(factored=factored, n=n, total=total)
        if factored:
            total += super_site(3, 3, 7, n)
        else:
            total += direct_site(3, 3, 7, n)
        n -= 1
    return total


def entry_point(argv):
    check_contract()
    n = 20000
    a = loop(n, True)
    b = loop(n, False)
    if a != b:
        print(a, b)
        return 1
    print(a, Sites.size())
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
