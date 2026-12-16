"""Portability test for specialization: translate with -Ojit or run directly.

A fake host sends one name to objects of many classes; most classes share
one body, some have their own. The send site climbs the ladder the way
RPyYARV's send policy does: class, then target, then a generic call. No
libruby, no Ruby semantics.

Run directly (no JIT), check_contract drives the ladder by hand and the
first loop climbs through the interpreter's reports alone. Translated
with -Ojit, a second site gets its rung from its first trace and must
reach the top through guard failures, reports and retraces; the totals
must match the direct run.
"""
from __future__ import print_function

from rpyyarv.rlib import (JitDriver, dont_look_inside, elidable,
                          we_are_jitted)
try:
    from rpython.rlib.objectmodel import we_are_translated
except ImportError:
    def we_are_translated():
        return False
from rpyyarv.specialization import make_ladder

BY_CLASS, BY_TARGET, GENERIC = 0, 1, 2
LIMITS = [4, 2]


class Site(object):
    def __init__(self, name):
        self.name = name
        self.rung = None        # the ladder's


class FakeHost(object):
    def __init__(self):
        self.bodies = {}        # klass -> body number
        self.generic_calls = 0  # sends through the generic path

    @dont_look_inside
    def generic_send(self, klass, arg):
        self.generic_calls += 1
        return run(self.bodies.get(klass, 0), arg)


host = FakeHost()
Ladder = make_ladder(LIMITS)


@elidable
def lookup(klass):
    return host.bodies.get(klass, 0)


@dont_look_inside
def lookup_opaque(klass):
    return host.bodies.get(klass, 0)


def run(body, arg):
    return arg * (body + 1) + body


def send(site, klass, arg):
    """The guest policy: what each level promotes, and the generic path."""
    if not we_are_jitted():
        body = lookup(klass)
        at = Ladder.current(site)
        if at == BY_CLASS:
            Ladder.observe(site, BY_CLASS, klass)
        elif at == BY_TARGET:
            Ladder.observe(site, BY_TARGET, body)
        return run(body, arg)
    at = Ladder.level(site)
    if at == BY_CLASS:
        return run(lookup(Ladder.key_int(site, BY_CLASS, klass)), arg)
    body = lookup_opaque(klass)
    if at == BY_TARGET:
        return run(Ladder.key_int(site, BY_TARGET, body), arg)
    return host.generic_send(klass, arg)


def check_contract():
    a = Site(1)
    b = Site(2)
    # Untraced: no rung, reports are dropped, current() says so.
    Ladder.observe(a, BY_CLASS, 100)
    assert Ladder.current(a) == -1 and a.rung is None
    assert Ladder.level(a) == BY_CLASS     # a trace asks: the rung appears
    assert Ladder.current(a) == BY_CLASS
    # Repeats of one key never climb; LIMITS[0] distinct keys do not either.
    for i in range(10):
        Ladder.observe(a, BY_CLASS, 100)
    for k in range(LIMITS[0] - 1):
        Ladder.observe(a, BY_CLASS, 200 + k)
    assert Ladder.level(a) == BY_CLASS
    # One past the limit climbs one level, and only this site.
    Ladder.observe(a, BY_CLASS, 300)
    assert Ladder.level(a) == BY_TARGET
    assert Ladder.level(b) == BY_CLASS
    # A report for a level the site has left is stale: ignored.
    for k in range(3 * LIMITS[0]):
        Ladder.observe(a, BY_CLASS, 400 + k)
    assert Ladder.level(a) == BY_TARGET
    # Each level has its own limit; keys seen below do not count.
    for k in range(LIMITS[1]):
        Ladder.observe(a, BY_TARGET, 200 + k)
    assert Ladder.level(a) == BY_TARGET
    Ladder.observe(a, BY_TARGET, 500)
    assert Ladder.level(a) == GENERIC
    # The top level takes no reports and is never left.
    for k in range(3 * LIMITS[0]):
        Ladder.observe(a, GENERIC, 600 + k)
        Ladder.observe(a, BY_TARGET, 700 + k)
    assert Ladder.level(a) == GENERIC
    # Object keys go by identity; None is a key too.
    c = Site(3)
    Ladder.level(c)
    for k in range(LIMITS[0]):
        Ladder.observe_ref(c, BY_CLASS, Site(k))
    Ladder.observe_ref(c, BY_CLASS, None)
    assert Ladder.level(c) == BY_TARGET
    reports, climbs, rungs = Ladder.stats()
    assert climbs == 3 and rungs == 3
    assert Ladder.census() == [0, 0, 0]     # keep_sites() was not called
    # Every level computes the same answer for the same send.
    host.bodies[1] = 3
    s = Site(4)
    want = [send(s, k, 7) for k in range(4)]
    Ladder.level(s)
    for k in range(LIMITS[0] + 1):
        Ladder.observe(s, BY_CLASS, 900 + k)
    assert [send(s, k, 7) for k in range(4)] == want
    for k in range(LIMITS[1] + 1):
        Ladder.observe(s, BY_TARGET, 900 + k)
    assert Ladder.level(s) == GENERIC
    assert [send(s, k, 7) for k in range(4)] == want
    host.bodies.clear()


# The loop: one site, 64 classes in turn. Every fourth class has a body
# of its own among four in all: past both limits.
driver = JitDriver(greens=['site'], reds=['n', 'total'])
NCLASSES = 64


def loop(site, n):
    total = 0
    while n > 0:
        driver.jit_merge_point(site=site, n=n, total=total)
        total += send(site, n % NCLASSES, n)
        n -= 1
    return total


def setup_bodies():
    for k in range(NCLASSES):
        host.bodies[k] = k // 16 if k % 4 == 0 else 1


def _sum(n):
    want = 0
    k = n
    while k > 0:
        want += run(host.bodies.get(k % NCLASSES, 0), k)
        k -= 1
    return want


def entry_point(argv):
    check_contract()
    setup_bodies()
    n = 200000
    want = _sum(n)
    # Given a rung up front, the interpreter's reports alone climb it.
    site = Site(42)
    Ladder.level(site)
    total = loop(site, n)
    if total != want or Ladder.current(site) != GENERIC:
        print('interpreted site', total, want, Ladder.current(site))
        return 1
    # Left to the JIT: the first trace gives the rung, its guards fail,
    # the reports climb the site and it is retraced. Run directly there
    # is no trace and no rung.
    site2 = Site(43)
    total = loop(site2, n)
    expect = GENERIC if we_are_translated() else -1
    if total != want or Ladder.current(site2) != expect:
        print('traced site', total, want, Ladder.current(site2))
        return 1
    print(total, Ladder.current(site), Ladder.current(site2))
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
