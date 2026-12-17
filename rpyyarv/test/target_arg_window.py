from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.arg_window import make_arg_window


def mark(count):
    return (count << 1) | 1


def count_of(word):
    return word >> 1


def is_mark(word):
    return word & 1 == 1


lend, holds, spread = make_arg_window(mark, count_of, is_mark)

WIDTH = 3
FORWARD = 0
BASE = 2


class Heap(object):
    def __init__(self):
        self.vectors = []

    def reset(self):
        self.vectors = []


heap = Heap()


@dont_look_inside
def allocate(words):
    heap.vectors.append(words)
    return (len(heap.vectors) - 1) << 1


@dont_look_inside
def sink(words):
    total = 0
    for w in words:
        total += w
    return total


class Frame(object):
    def __init__(self, nlocals):
        self.locals = [0] * nlocals

    def local_get(self, i):
        return self.locals[i]

    def local_set(self, i, word):
        self.locals[i] = word


def bind(callee, base, width, args):
    if not lend(callee, FORWARD, base, width, args, 0, len(args)):
        callee.local_set(FORWARD, allocate(args[:]))


@dont_look_inside
def unpack(word):
    return heap.vectors[word >> 1][:]


def forward(callee, base):
    word = callee.local_get(FORWARD)
    if holds(word, base):
        return spread(callee, base, word, [])
    return unpack(word)


def check_contract():
    f = Frame(BASE + WIDTH)
    f.local_set(1, 77)
    assert lend(f, FORWARD, BASE, WIDTH, [5, 6, 7, 8], 1, 3)
    assert f.locals == [mark(3), 77, 6, 7, 8]
    assert holds(f.local_get(FORWARD), BASE)
    assert not holds(f.local_get(FORWARD), -1)
    assert spread(f, BASE, f.local_get(FORWARD), [1]) == [1, 6, 7, 8]
    g = Frame(BASE + WIDTH)
    assert not lend(g, FORWARD, BASE, WIDTH, [1, 2, 3, 4], 0, 4)
    assert g.locals == [0] * (BASE + WIDTH)
    assert not lend(g, FORWARD, -1, 0, [], 0, 0)
    assert g.locals == [0] * (BASE + WIDTH)
    assert lend(g, FORWARD, BASE, WIDTH, [], 0, 0)
    assert spread(g, BASE, g.local_get(FORWARD), []) == []
    heap.reset()
    h = Frame(BASE + WIDTH)
    bind(h, BASE, WIDTH, [1, 2, 3, 4])
    assert not holds(h.local_get(FORWARD), BASE)
    assert forward(h, BASE) == [1, 2, 3, 4]
    assert len(heap.vectors) == 1
    print('arg window: lend, decline, spread ok')


driver = JitDriver(greens=['argc'], reds=['n', 'total'])


def run(n, argc):
    total = 0
    while n > 0:
        driver.jit_merge_point(argc=argc, n=n, total=total)
        args = [n + i for i in range(argc)]
        callee = Frame(BASE + WIDTH)
        bind(callee, BASE, WIDTH, args)
        total += sink(forward(callee, BASE))
        n -= 1
    return total


def expected(n, argc):
    total = 0
    while n > 0:
        for i in range(argc):
            total += n + i
        n -= 1
    return total


def entry_point(argv):
    check_contract()
    for argc in [0, 2, 3, 5]:
        heap.reset()
        got = run(50, argc)
        if got != expected(50, argc):
            print('arg window loop', argc, got)
            return 1
        lent = len(heap.vectors) == 0
        if lent != (argc <= WIDTH):
            print('arg window allocation', argc, len(heap.vectors))
            return 1
    print('arg window loop ok')
    return 0


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    for argc in [0, 3, 5]:
        heap.reset()
        res = Test().meta_interp(run, [60, argc], listops=True)
        assert res == expected(60, argc), res
        loops = get_stats().get_all_loops()
        assert len(loops) == 1, loops
        calls = 0
        frames = 0
        for op in loops[0].operations:
            name = op.getopname()
            if name == 'label':
                calls = 0
                frames = 0
            if name.startswith('call'):
                calls += 1
            if name == 'new_with_vtable':
                frames += 1
        print('argc %d: %d call(s), %d frame(s) in the loop body'
              % (argc, calls, frames))
        assert frames == 0, frames
        assert calls == (1 if argc <= WIDTH else 3), calls


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
