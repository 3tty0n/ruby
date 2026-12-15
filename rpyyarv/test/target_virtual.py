"""Portability test: translate with -Ojit or run directly. No libruby."""
from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.virtual import make_virtual_sequence


class VectorHeap(object):
    """The host uses integer handles. Zero names a constant vector."""
    def __init__(self):
        self.vectors = [[7, 9]]

    @dont_look_inside
    def new(self, items):
        self.vectors.append(items)
        return len(self.vectors) - 1

    def resurrect(self, handle):
        return self.new(self.vectors[handle][:])

    def length(self, handle):
        return len(self.vectors[handle])

    def at(self, handle, i):
        return self.vectors[handle][i]


heap = VectorHeap()
Vector = make_virtual_sequence(heap)


class Frame(object):
    def __init__(self):
        self.slots = [0, 0]


# A register VM. PAIR and CONST write a vector handle to register zero.
# FIRST reads a scalar. EXPORT requires a real, independently mutable vector.
LOAD, PAIR, CONST, FIRST, EXPORT, NEXT = range(6)
CODE = [LOAD, PAIR, FIRST, CONST, FIRST, LOAD, PAIR, EXPORT, CONST, EXPORT, NEXT]
driver = JitDriver(greens=['pc', 'borrow'], reds=['n', 'total', 'frame'])


@dont_look_inside
def export(handle):
    vec = heap.vectors[handle]
    vec[1] += 1
    return vec[1]


def run(n, borrow):
    frame = Frame()
    total = 0
    pc = 0
    while True:
        driver.jit_merge_point(pc=pc, borrow=borrow, frame=frame, n=n, total=total)
        op = CODE[pc]
        pc += 1
        if op == LOAD:
            frame.slots[0] = n
            frame.slots[1] = 3
        elif op == PAIR or op == CONST:
            if op == PAIR:
                vec = Vector.from_stack(0, 2)
            else:
                vec = Vector.from_template(0)
            if borrow and CODE[pc] == FIRST:
                total += vec.at(frame, 0)
                pc += 1
            else:
                frame.slots[0] = vec.materialize(frame)
        elif op == FIRST:
            total += heap.at(frame.slots[0], 0)
        elif op == EXPORT:
            total += export(frame.slots[0])
        else:
            n -= 1
            if not n:
                return total
            pc = 0
            driver.can_enter_jit(pc=pc, borrow=borrow, frame=frame, n=n, total=total)


# A second adapter can take scalar arguments. The original Vector above
# exercises hosts which only accept a list.
class ScalarHeap(VectorHeap):
    def __init__(self):
        VectorHeap.__init__(self)
        self.calls = 0

    def new_short(self, count, a, b, c):
        self.calls += 1
        words = [a, b, c]
        assert words[count:] == [0] * (3 - count)
        return self.new(words[:count])


scalar_heap = ScalarHeap()
ScalarVector = make_virtual_sequence(scalar_heap, scalar_heap.new_short)


def check_materialization():
    frame = Frame()
    for count in range(6):
        # An exact end boundary catches speculative reads of unused slots.
        frame.slots = [99] + [i + 1 for i in range(count)]
        expected = frame.slots[1:]
        proxy = ScalarVector.from_stack(1, count)
        handle = proxy.materialize(frame)
        assert scalar_heap.vectors[handle] == expected
        if count:
            frame.slots[1] = 0
        assert scalar_heap.vectors[handle] == expected
    assert scalar_heap.calls == 4


def entry_point(argv):
    check_materialization()
    n = 20000
    for borrow in [False, True]:
        before = len(heap.vectors)
        total = run(n, borrow)
        allocations = len(heap.vectors) - before
        if total != n * (n + 1) // 2 + 21 * n or heap.at(0, 1) != 9:
            return 1
        if allocations != n * (2 if borrow else 4):
            return 2
        print(total, allocations)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
