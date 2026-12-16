"""Trace-local sequences of machine words, independent of the guest language.

The factory runs at translation time. A descriptor borrows slots from the
current frame or a constant template. Neither the slots nor an interior
pointer are retained. Finish all guarded reads before changing the source.
"""
from __future__ import absolute_import

from rpyyarv.rlib import always_inline, newlist_hint, unroll_safe


@always_inline
def short_slots(frame, start, count):
    """Read a short operand range before dropping slots or entering the host."""
    assert start >= 0 and 0 <= count <= 3
    a = frame.slots[start] if count else 0
    b = frame.slots[start + 1] if count > 1 else 0
    c = frame.slots[start + 2] if count > 2 else 0
    return a, b, c


@unroll_safe
def copy_slots(frame, start, count):
    assert start >= 0
    # Reserve the full range without zero-filling a list before overwriting it.
    items = newlist_hint(count)
    i = 0
    while i < count:
        items.append(frame.slots[start + i])
        i += 1
    return items


def make_stack_call(drop, call_vector, call_words=None):
    """Bind a host ABI at translation time. The receiver precedes the args.

    Snapshot operands before releasing the stack range. Neither a frame nor
    an interior pointer crosses the re-entrant call. The adapter owns the
    method token, call mode and any rooting needed once the range is gone.
    """
    @always_inline
    def invoke(frame, recv, base, method, count, mode):
        if call_words is not None and count <= 3:
            a, b, c = short_slots(frame, base + 1, count)
            drop(frame, base)
            return call_words(recv, method, a, b, c, count, mode)
        args = copy_slots(frame, base + 1, count)
        drop(frame, base)
        return call_vector(recv, method, args, mode)
    return invoke


def make_virtual_sequence(storage, new_short=None):
    """Bind new, resurrect, length and at statically, outside the trace."""
    class VirtualSequence(object):
        _immutable_fields_ = ['start', 'count', 'template']

        @staticmethod
        def allocate(frame, start, count):
            # The optional scalar ABI is selected when building the adapter.
            if new_short is not None and count <= 3:
                a, b, c = short_slots(frame, start, count)
                return new_short(count, a, b, c)
            return storage.new(copy_slots(frame, start, count))

        def __init__(self, start, count, template):
            self.start = start
            self.count = count
            self.template = template

        @staticmethod
        def from_stack(start, count):
            assert start >= 0 and count >= 0
            return VirtualSequence(start, count, 0)

        @staticmethod
        def from_template(template):
            return VirtualSequence(-1, storage.length(template), template)

        @unroll_safe
        def at(self, frame, index):
            """Caller has normalized and checked the guest index."""
            if self.start < 0:
                return storage.at(self.template, index)
            # A dynamic virtualizable index can force the whole frame.
            start = self.start
            assert start >= 0
            i = 0
            while i < self.count:
                if i == index:
                    return frame.slots[start + i]
                i += 1
            raise AssertionError("index outside borrowed slots")

        def materialize(self, frame):
            if self.start < 0:
                return storage.resurrect(self.template)
            return VirtualSequence.allocate(frame, self.start, self.count)

        @unroll_safe
        def fold(self, frame, step, op, miss):
            """step(acc, item, op) over the items, left to right.

            step does no guest-visible work. A miss at any item returns
            miss with the source untouched; the caller then materializes
            once. An empty sequence answers miss as well.
            """
            if self.count == 0:
                return miss
            acc = self.at(frame, 0)
            i = 1
            while i < self.count:
                acc = step(acc, self.at(frame, i), op)
                if acc == miss:
                    return miss
                i += 1
            return acc

    return VirtualSequence


def make_template_consumer(read, restore, miss):
    """Bind a pure projection and a fresh allocation fallback.

    A miss must be side-effect free. Only a successful read consumes the
    following instruction. The template stays rooted by the caller.
    """
    @always_inline
    def consume(template, mode, operation):
        result = read(template, operation)
        if result != miss:
            return result, True
        return restore(template, mode), False

    return consume


# Each result is a word. Only the stack and local destinations are
# published. A temporary can feed a later operation without escaping.
STACK = -1
TEMP = -2


class ReadStep(object):
    """One projection, scalar instruction, local load or prior result."""
    _immutable_fields_ = ['pc', 'local', 'dest', 'scalar', 'left', 'right']

    def __init__(self, pc, local, dest, scalar=False, left=-1, right=-1):
        self.pc = pc
        self.local = local
        self.dest = dest
        self.scalar = scalar
        self.left = left
        self.right = right

    def to(self, dest):
        return ReadStep(self.pc, self.local, dest, self.scalar,
                        self.left, self.right)


class ReadPlan(object):
    _immutable_fields_ = ['start', 'end', 'aliases[*]', 'steps[*]']

    def __init__(self, start, end, aliases, steps):
        self.start = start
        self.end = end
        self.aliases = aliases
        self.steps = steps


def make_read_executor(project, miss, cleared, scalar=None):
    """Stage pure reads before committing any stack or local changes.

    The source stays rooted until the last guard. A failed plan leaves the
    original producer state available for one ordinary materialization.
    """
    @unroll_safe
    def execute(plan, frame, code_owner, source, drop_to):
        results = [0] * len(plan.steps)
        for i in range(len(plan.steps)):
            step = plan.steps[i]
            if step.scalar:
                if scalar is None:
                    return False
                a = results[step.left] if step.left >= 0 else 0
                b = results[step.right] if step.right >= 0 else 0
                result = scalar(code_owner, step.pc, a, b)
            elif step.left >= 0:
                result = results[step.left]
            elif step.local >= 0:
                result = frame.local_get(step.local)
            else:
                result = project(frame, code_owner, step.pc, source)
            if result == miss:
                return False
            results[i] = result
        while frame.sp > drop_to:
            frame.pop()
        for slot in plan.aliases:
            frame.local_set(slot, cleared)
        for i in range(len(plan.steps)):
            dest = plan.steps[i].dest
            if dest >= 0:
                frame.local_set(dest, results[i])
            elif dest == STACK:
                frame.push(results[i])
        return True

    return execute
