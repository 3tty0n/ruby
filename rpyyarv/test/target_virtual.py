"""Portability test: translate with -Ojit or run directly. No libruby."""
from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside
from rpyyarv.virtual import (make_stack_call, make_virtual_sequence,
                             make_template_consumer,
                             make_read_executor, ReadPlan, ReadStep, STACK, TEMP)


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


def read_vector(handle, op):
    if op == FIRST:
        return heap.at(handle, 0)
    return -1


def restore_vector(handle, mode):
    assert mode == 42
    return heap.resurrect(handle)


consume_template = make_template_consumer(read_vector, restore_vector, -1)


class PlanFrame(Frame):
    def __init__(self):
        self.slots = [7, 9]
        self.sp = 2
        self.locals = [11, 12, 13]

    def local_get(self, i):
        return self.locals[i]

    def local_set(self, i, word):
        self.locals[i] = word

    def pop(self):
        self.sp -= 1
        self.slots[self.sp] = 0

    def push(self, word):
        self.slots[self.sp] = word
        self.sp += 1


def project_item(frame, limit, pc, vector):
    if pc >= limit:
        return -1
    return vector.at(frame, pc)


def vector_scalar(limit, pc, a, b):
    if pc == 2:
        return 3
    return a * b


execute_reads = make_read_executor(project_item, -1, 0)
execute_scalar = make_read_executor(project_item, -1, 0, vector_scalar)


def check_plan():
    frame = PlanFrame()
    source = Vector.from_stack(0, 2)
    plan = ReadPlan(0, 2, [0, 1], [ReadStep(0, -1, 2), ReadStep(1, -1, -1)])
    # A miss after a successful read must not publish the staged store.
    assert not execute_reads(plan, frame, 1, source, 0)
    assert frame.sp == 2 and frame.slots == [7, 9]
    assert frame.locals == [11, 12, 13]
    assert execute_reads(plan, frame, 2, source, 0)
    assert frame.locals == [0, 0, 7]
    assert frame.sp == 1 and frame.slots == [9, 0]


def check_scalar_plan():
    frame = PlanFrame()
    source = Vector.from_stack(0, 2)
    plan = ReadPlan(0, 5, [0, 1], [
        ReadStep(0, -1, TEMP),
        ReadStep(2, -1, TEMP, True),
        ReadStep(3, -1, 2, True, 0, 1),
        ReadStep(-1, 2, STACK, left=2),
        ReadStep(1, -1, STACK)])
    # A late miss cannot leak a scalar computed from an earlier read.
    assert not execute_scalar(plan, frame, 1, source, 0)
    assert frame.sp == 2 and frame.slots == [7, 9]
    assert frame.locals == [11, 12, 13]
    assert execute_scalar(plan, frame, 2, source, 0)
    assert frame.locals == [0, 0, 21]
    assert frame.sp == 2 and frame.slots == [21, 9]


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

    before = len(heap.vectors)
    item, consumed = consume_template(0, 42, FIRST)
    assert consumed and item == 7 and len(heap.vectors) == before
    handle, consumed = consume_template(0, 42, EXPORT)
    assert not consumed and len(heap.vectors) == before + 1
    heap.vectors[handle][0] = 42
    assert heap.at(0, 0) == 7


def discard(frame, base):
    for i in range(base, len(frame.slots)):
        frame.slots[i] = 0


def vector_call(recv, method, args, mode):
    total = recv + method + mode
    for word in args:
        total += word
    return total


def word_call(recv, method, a, b, c, count, mode):
    assert count <= 3
    return 100 + recv + method + mode + a + b + c


send_words = make_stack_call(discard, vector_call, word_call)
send_vector = make_stack_call(discard, vector_call)


def check_stack_call():
    frame = Frame()
    for n in range(6):
        items = [i + 1 for i in range(n)]
        expected = 7 + 11 + 13 + n * (n + 1) // 2
        frame.slots = [99, 7] + items
        assert send_words(frame, 7, 1, 11, n, 13) == (
            expected + (100 if n <= 3 else 0))
        assert frame.slots == [99] + [0] * (n + 1)
        frame.slots = [99, 7] + items
        assert send_vector(frame, 7, 1, 11, n, 13) == expected
        assert frame.slots == [99] + [0] * (n + 1)


def entry_point(argv):
    check_stack_call()
    check_plan()
    check_scalar_plan()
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
