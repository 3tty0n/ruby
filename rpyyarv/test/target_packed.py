from __future__ import print_function

from rpyyarv.packed import make_packed_binding
from rpyyarv.rlib import JitDriver, dont_look_inside

NIL = -1


class Store(object):
    def __init__(self):
        self.seqs = []
        self.packs = 0


store = Store()


@dont_look_inside
def pack_many(values):
    store.packs += 1
    store.seqs.append([v for v in values])
    return 1000 + len(store.seqs) - 1


def seq_length(seq):
    return len(store.seqs[seq - 1000])


def seq_at(seq, i):
    return store.seqs[seq - 1000][i]


def count_word(n):
    return n * 2 + 1


class Frame(object):
    def __init__(self):
        self.locals = [NIL, NIL]


def get_local(frame, i):
    return frame.locals[i]


def set_local(frame, i, v):
    frame.locals[i] = v


bind, repack = make_packed_binding(pack_many, count_word, seq_length,
                                   seq_at, NIL, get_local, set_local)


def bound(args):
    frame = Frame()
    bind(frame, args)
    return frame.locals


def repacked(values):
    frame = Frame()
    frame.locals[0] = pack_many(values)
    repack(frame)
    return frame.locals


def check():
    ok = True
    for args in [[], [7], [7, 8], [7, 8, 9]]:
        a = bound(args)
        b = repacked(args)
        if a[1] != count_word(len(args)) or b[1] != a[1]:
            ok = False
        if len(args) == 0 and (a[0] != NIL or b[0] != NIL):
            ok = False
        if len(args) == 1 and (a[0] != 7 or b[0] != 7):
            ok = False
        if len(args) > 1:
            if store.seqs[a[0] - 1000] != args:
                ok = False
            if b[0] < 1000 or store.seqs[b[0] - 1000] != args:
                ok = False
    return ok


driver = JitDriver(greens=['width'], reds=['i', 'n', 's', 'frame'])


def loop(width, n):
    frame = Frame()
    s = 0
    i = 0
    while i < n:
        driver.jit_merge_point(width=width, i=i, n=n, s=s, frame=frame)
        if width == 1:
            bind(frame, [i])
        else:
            bind(frame, [i, i + 1])
        s += frame.locals[1]
        if width == 1:
            s += frame.locals[0]
        i += 1
    return s


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.resoperation import rop
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def calls(width):
        store.packs = 0
        r = Test().meta_interp(loop, [width, 60])
        assert r == loop(width, 60), r
        n = 0
        for l in get_stats().get_all_loops():
            for op in l.operations:
                if rop.is_call(op.getopnum()):
                    n += 1
        return n

    one = calls(1)
    two = calls(2)
    print('residual calls in the loop: one value %d, two values %d'
          % (one, two))
    assert one == 0, one
    assert two > 0, two


def entry_point(argv):
    if not check():
        print('packed binding check failed')
        return 1
    print('packed ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
