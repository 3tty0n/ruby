"""Portability test for scoped_dispatch: translate with -Ojit or run directly.

No libruby. A toy host keeps, per scope token, a table of (class, name)
overrides; a toy VM loop sends one name under one scope and sums answers.
The test counts host queries to check hit, miss and both invalidations.
"""
from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.scoped_dispatch import Epoch, Scope, make_scoped_resolver


class Answer(object):
    _immutable_fields_ = ['value']

    def __init__(self, value):
        self.value = value


class Host(object):
    """Scope token -> {(klass, name): value}; plain dispatch is klass*10+name."""
    _immutable_fields_ = ['class_version?']

    def __init__(self):
        self.overrides = {1: {(2, 3): 1000}}
        self.queries = 0
        self.class_version = Epoch()
        self.everything = Epoch()

    def redefine_plain(self):
        """An unscoped method changes: the guest's own version moves."""
        self.class_version = Epoch()


host = Host()


@dont_look_inside
def query(klass, name, token):
    host.queries += 1
    table = host.overrides.get(token, None)
    if table is None:
        return None
    value = table.get((klass, name), -1)
    if value < 0:
        return None
    return Answer(value)


def stamp(klass, name):
    return host.everything, host.everything, host.class_version


resolver = make_scoped_resolver(query, stamp)
SCOPED = Scope(1)
PLAIN = Scope(2)
driver = JitDriver(greens=['name', 'scope'], reds=['i', 'n', 'total', 'klass'])


def send(scope, klass, name):
    if resolver.scoped_name(name):
        answer = resolver.lookup(scope, klass, name)
        if answer is not None:
            return answer.value
    return klass * 10 + name


def run(n, scope, klass, name):
    total = 0
    i = 0
    while i < n:
        driver.jit_merge_point(name=name, scope=scope, i=i, n=n, total=total,
                               klass=klass)
        total += send(scope, klass, name)
        i += 1
    return total


def checks(n, name):
    """0 when every step holds, else the number of the first that failed."""
    # Inactive: no name is scoped yet, so nothing asks the host.
    if run(n, SCOPED, 2, name) != 23 * n or host.queries != 0:
        return 1
    resolver.note_name(name)
    # Hit after one miss; an unscoped (class, name) is asked once too.
    if run(n, SCOPED, 2, name) != 1000 * n:
        return 2
    if run(n, SCOPED, 4, name) != 43 * n or run(n, PLAIN, 2, name) != 23 * n:
        return 3
    if host.queries != 3:
        return 4
    # The host adds to a scope and signals it: every answer is refilled.
    host.overrides[1][(4, 3)] = 7
    resolver.invalidate()
    if run(n, SCOPED, 4, name) != 7 * n or run(n, SCOPED, 2, name) != 1000 * n:
        return 5
    if host.queries != 5:
        return 6
    # An unscoped redefinition moves the guest's version: refilled once.
    host.redefine_plain()
    if run(n, SCOPED, 2, name) != 1000 * n or host.queries != 6:
        return 7
    return 0


def entry_point(argv):
    # From argv, so the translator cannot treat the loop's inputs as constants.
    n = 10000 * len(argv)
    name = 2 + len(argv)
    failed = checks(n, name)
    if failed:
        print('scoped_dispatch check failed:', failed)
        return failed
    print(host.queries)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
