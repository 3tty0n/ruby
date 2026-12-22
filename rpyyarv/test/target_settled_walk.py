from __future__ import print_function

import random

from rpyyarv.settled_walk import WalkClock, make_settled_walk


class Obj(object):
    def __init__(self):
        self.age = 0
        self.sticky = False
        self.barriered = True
        self.marked = False


class Node(object):
    def __init__(self, fixed, mutable, parent):
        self.marked_gen = 0
        self.fixed = fixed
        self.mutable = mutable
        self.parent = parent


class Marks(object):
    generation = 0


class Host(object):
    def __init__(self):
        self.count = 0
        self.epoch = 0
        self.fixed_marks = 0
        self.visits = 0
        self.heap = []

    def new(self):
        o = Obj()
        self.heap.append(o)
        return o

    def mark(self, o):
        promoted = o.age == 3
        if not o.marked:
            o.marked = True
            if o.barriered and o.age < 3:
                o.age += 1
            if o.age == 3:
                o.sticky = True
        return promoted

    def begin(self, major):
        self.count += 1
        self.epoch = 0 if major else self.count
        for o in self.heap:
            if major:
                o.sticky = False
            o.marked = o.sticky

    def end(self):
        self.epoch = 0
        dead = [o for o in self.heap if not o.marked]
        self.heap = [o for o in self.heap if o.marked]
        return dead


def make(host):
    def mark_fixed(node):
        host.fixed_marks += 1
        old = True
        for o in node.fixed:
            if not host.mark(o):
                old = False
        return old

    def mark_mutable(node):
        host.visits += 1
        for o in node.mutable:
            host.mark(o)

    def parent(node):
        return node.parent

    clock = WalkClock()
    return make_settled_walk(Marks(), clock, lambda: host.epoch, mark_fixed,
                             mark_mutable, parent)


def collect(host, walk, roots, major):
    open_walk, visit, visit_deep = walk
    host.begin(major)
    for shallow, node in roots:
        open_walk()
        if shallow:
            visit(node)
        else:
            visit_deep(node)
    dead = host.end()
    for shallow, node in roots:
        while node is not None:
            for o in node.fixed + node.mutable:
                assert o not in dead
            node = None if shallow else node.parent


def check_random():
    for seed in range(60):
        rnd = random.Random(seed)
        host = Host()
        walk = make(host)
        nodes = []
        roots = []
        for step in range(120):
            what = rnd.random()
            if what < 0.3:
                parent = None
                live = [n for s, n in roots if not s]
                if live and rnd.random() < 0.7:
                    parent = rnd.choice(live)
                node = Node([host.new()], [host.new()], parent)
                nodes.append(node)
                roots.append((rnd.random() < 0.3, node))
            elif what < 0.5 and roots:
                rnd.choice(roots)[1].mutable[0] = host.new()
            elif what < 0.55 and roots:
                roots.pop(rnd.randrange(len(roots)))
            elif what < 0.6 and roots:
                o = rnd.choice(roots)[1].fixed[0]
                if o in host.heap:
                    o.barriered = False
                    o.age = 0
            else:
                collect(host, walk, roots, rnd.random() < 0.2)


def check_shared_chain_once():
    host = Host()
    walk = make(host)
    base = Node([host.new()], [host.new()], None)
    roots = [(False, Node([host.new()], [host.new()], base))
             for _ in range(10)]
    collect(host, walk, roots, False)
    assert host.visits == 11, host.visits
    host.visits = 0
    collect(host, walk, roots, True)
    assert host.visits == 20, host.visits


def check_settles():
    host = Host()
    walk = make(host)
    roots = [(False, Node([host.new()], [host.new()], None))]
    for _ in range(4):
        collect(host, walk, roots, False)
    n = host.fixed_marks
    for _ in range(5):
        collect(host, walk, roots, False)
    assert host.fixed_marks == n, (n, host.fixed_marks)
    collect(host, walk, roots, True)
    assert host.fixed_marks == n + 1
    collect(host, walk, roots, False)
    collect(host, walk, roots, False)
    assert host.fixed_marks == n + 2


if __name__ == '__main__':
    check_shared_chain_once()
    check_settles()
    check_random()
    print('settled walk: ok')
