from __future__ import print_function

from rpyyarv.handle_table import make_handle_table


class Thing(object):
    def __init__(self, name):
        self.name = name


class Host(object):
    def __init__(self):
        self.dead = []
        self.released = []


host = Host()


def pop_dead():
    if len(host.dead) == 0:
        return -1
    return host.dead.pop()


def released(h, thing):
    host.released.append((h, thing.name))


table = make_handle_table(pop_dead, released)
plain = make_handle_table(pop_dead)


def check_reuse():
    a = table.take(Thing('a'), 10)
    b = table.take(Thing('b'), 20)
    assert a != b and table.live() == 2
    assert table.get(a).name == 'a' and table.word(b) == 20
    host.dead.append(a)
    assert table.get(a).name == 'a' and host.released == []
    c = table.take(Thing('c'), 30)
    assert c == a and host.released == [(a, 'a')]
    assert table.get(c).name == 'c' and table.word(c) == 30
    host.dead.extend([b, c])
    d = table.take(Thing('d'))
    assert host.released == [(a, 'a'), (c, 'c'), (b, 'b')]
    assert table.live() == 1 and table.size() == 2
    assert table.get(d).name == 'd' and table.word(d) == 0
    assert table.get(a + b - d) is None


def check_release():
    h = plain.take(Thing('x'))
    assert plain.release(h).name == 'x'
    assert plain.release(h) is None and plain.live() == 0
    assert plain.get(h) is None
    assert plain.get(-1) is None and plain.get(plain.size()) is None
    assert plain.take(Thing('y')) == h
    assert plain.take(Thing('z')) != h


def entry_point(argv):
    check_reuse()
    check_release()
    print('handle table ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
