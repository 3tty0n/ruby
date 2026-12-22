from __future__ import print_function

from rpyyarv.lexical_split import NO_LOCAL_MAP, compute_split, is_private, slot_index
from rpyyarv.rlib import JitDriver, hint, promote


class SplitISeq(object):
    _immutable_fields_ = ['stack_max', 'nlocals', 'shared_count',
                          'private_count', 'local_map[*]']

    def __init__(self, stack_max, nlocals, captured, force_all=False):
        self.stack_max = stack_max
        self.nlocals = nlocals
        shares, sc, pc, lmap = compute_split(nlocals, captured, force_all)
        self.shares = shares
        self.shared_count = sc
        self.private_count = pc
        self.local_map = lmap


class Shared(object):
    _immutable_fields_ = ['values']

    def __init__(self, n):
        self.values = [0] * n


class SplitFrame(object):
    _virtualizable_ = ['slots[*]']
    _immutable_fields_ = ['iseq', 'locals_at', 'shared']

    def __init__(self, iseq):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.iseq = iseq
        self.locals_at = iseq.stack_max
        if iseq.shared_count > 0:
            self.slots = [0] * (iseq.stack_max + iseq.private_count)
            self.shared = Shared(iseq.shared_count)
        else:
            self.slots = [0] * (iseq.stack_max + iseq.nlocals)
            self.shared = None

    def local_get(self, idx):
        m = self.iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = self.locals_at + at
                assert pos >= 0
                return self.slots[pos]
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            return s.values[si]
        s = self.shared
        if s is not None:
            return s.values[idx]
        at = self.locals_at + idx
        assert at >= 0
        return self.slots[at]

    def local_set(self, idx, v):
        m = self.iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = self.locals_at + at
                assert pos >= 0
                self.slots[pos] = v
                return
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            s.values[si] = v
            return
        s = self.shared
        if s is not None:
            s.values[idx] = v
            return
        at = self.locals_at + idx
        assert at >= 0
        self.slots[at] = v


def check_contract():
    shares, sc, pc, lmap = compute_split(0, None, False)
    assert not shares and sc == 0 and pc == 0 and lmap is NO_LOCAL_MAP

    shares, sc, pc, lmap = compute_split(4, [], False)
    assert not shares and sc == 0 and pc == 4 and len(lmap) == 0

    shares, sc, pc, lmap = compute_split(4, [-1, 99], False)
    assert not shares and sc == 0 and pc == 4 and len(lmap) == 0

    shares, sc, pc, lmap = compute_split(5, [1, 3, 1], False)
    assert shares and sc == 2 and pc == 3 and len(lmap) == 5
    assert is_private(lmap[0]) and slot_index(lmap[0]) == 0
    assert not is_private(lmap[1]) and slot_index(lmap[1]) == 0
    assert is_private(lmap[2]) and slot_index(lmap[2]) == 1
    assert not is_private(lmap[3]) and slot_index(lmap[3]) == 1
    assert is_private(lmap[4]) and slot_index(lmap[4]) == 2

    shares, sc, pc, lmap = compute_split(3, [0, 1, 2], False)
    assert shares and sc == 3 and pc == 0 and len(lmap) == 0

    shares, sc, pc, lmap = compute_split(3, [1], True)
    assert shares and sc == 3 and pc == 0 and len(lmap) == 0

    shares, sc, pc, lmap = compute_split(3, [], True)
    assert shares and sc == 3 and pc == 0 and len(lmap) == 0

    # Verify Frame sizing and zero cross-talk across private and shared slots.
    iseq_none = SplitISeq(2, 4, [])
    f_none = SplitFrame(iseq_none)
    assert f_none.shared is None and len(f_none.slots) == 6

    iseq_part = SplitISeq(2, 5, [1, 3])
    f_part = SplitFrame(iseq_part)
    assert f_part.shared is not None
    assert len(f_part.shared.values) == 2
    assert len(f_part.slots) == 5  # stack_max(2) + private_count(3)
    for i in range(5):
        f_part.local_set(i, 100 + i)
    for i in range(5):
        assert f_part.local_get(i) == 100 + i
    assert f_part.slots[2] == 100
    assert f_part.slots[3] == 102
    assert f_part.slots[4] == 104
    assert f_part.shared.values[0] == 101
    assert f_part.shared.values[1] == 103

    iseq_all = SplitISeq(2, 3, [0, 1, 2])
    f_all = SplitFrame(iseq_all)
    assert f_all.shared is not None
    assert len(f_all.shared.values) == 3
    assert len(f_all.slots) == 2  # stack_max(2) + private_count(0)
    for i in range(3):
        f_all.local_set(i, 200 + i)
    for i in range(3):
        assert f_all.local_get(i) == 200 + i

    print('lexical split: contract and frame sizing ok')


driver = JitDriver(greens=['iseq'], reds=['n', 'total', 'frame'],
                   virtualizables=['frame'])

PARTIAL_ISEQ = SplitISeq(1, 5, [1, 3])
ISEQS = [PARTIAL_ISEQ]


def run_loop(n, iseq_id):
    iseq = promote(ISEQS[iseq_id])
    frame = SplitFrame(iseq)
    total = 0
    while n > 0:
        driver.jit_merge_point(iseq=iseq, n=n, total=total, frame=frame)
        # Slots 0, 2, 4 are private (Frame.slots); 1 and 3 are shared.
        frame.local_set(0, n)
        frame.local_set(2, n + 1)
        frame.local_set(4, frame.local_get(0) + frame.local_get(2))
        total += frame.local_get(4)
        n -= 1
    return total


def expected(n):
    total = 0
    while n > 0:
        total += n + (n + 1)
        n -= 1
    return total


def entry_point(argv):
    check_contract()
    got = run_loop(50, 0)
    if got != expected(50):
        print('lexical split loop mismatch', got)
        return 1
    print('lexical split: loop ok')
    return 0


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    res = Test().meta_interp(run_loop, [60, 0], listops=True)
    assert res == expected(60), res
    loops = get_stats().get_all_loops()
    assert len(loops) == 1, loops
    array_ops = 0
    in_body = False
    for op in loops[0].operations:
        name = op.getopname()
        if name == 'label':
            in_body = True
            array_ops = 0
            continue
        if in_body and ('getarrayitem' in name or 'setarrayitem' in name):
            array_ops += 1
    print('private locals in split frame: %d array op(s) in loop body'
          % array_ops)
    assert array_ops == 0, array_ops


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
