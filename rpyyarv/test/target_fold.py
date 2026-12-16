"""Portability test: translate with -Ojit or run directly. No libruby.

A pure reduction over a borrowed range (VirtualSequence.fold): a hit never
asks the host for a vector, a miss leaves the slots as they were.
"""
from __future__ import print_function

from rpyyarv.virtual import make_virtual_sequence

MISS = -1


class VectorHeap(object):
    def __init__(self):
        self.vectors = [[5, 9, 2]]
        self.made = 0

    def new(self, items):
        self.made += 1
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
    def __init__(self, words):
        self.slots = words


# The guest's ordering: words below 100 compare directly; anything else
# would need a callback, so the step declines. op 0 keeps the larger,
# op 1 the smaller, and a tie keeps the accumulator (CRuby's max/min).
def step(acc, item, op):
    if acc >= 100 or item >= 100:
        return MISS
    if op == 0:
        return item if item > acc else acc
    return item if item < acc else acc


def checks(seed):
    words = [seed + 3, seed + 7, seed + 1, seed + 7, seed + 2]
    frame = Frame(words[:])
    v = Vector.from_stack(0, 5)
    if v.fold(frame, step, 0, MISS) != seed + 7:
        return 1
    if v.fold(frame, step, 1, MISS) != seed + 1:
        return 2
    if heap.made != 0:
        return 3                      # a hit allocated
    # A tie keeps the first of the equal items: slots 1 and 3 hold seed+7.
    tie = Frame([4, 4])
    if Vector.from_stack(0, 2).fold(tie, step, 0, MISS) != 4:
        return 4
    # One item is its own answer, with no step; none is a miss.
    if Vector.from_stack(2, 1).fold(frame, step, 0, MISS) != seed + 1:
        return 5
    if Vector.from_stack(0, 0).fold(frame, step, 0, MISS) != MISS:
        return 6
    # A miss late in the range leaves every slot as it was.
    frame.slots[4] = 500
    if v.fold(frame, step, 0, MISS) != MISS:
        return 7
    if frame.slots[:4] != words[:4] or frame.slots[4] != 500:
        return 8
    # The miss path materializes once, from the untouched slots.
    h = v.materialize(frame)
    if heap.made != 1 or heap.vectors[h] != frame.slots:
        return 9
    # A template folds through the storage reads.
    t = Vector.from_template(0)
    if t.fold(frame, step, 0, MISS) != 9 or t.fold(frame, step, 1, MISS) != 2:
        return 10
    if heap.made != 1:
        return 11
    return 0


def entry_point(argv):
    failed = checks(len(argv))
    if failed:
        print('fold check failed:', failed)
        return failed
    print('fold ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
