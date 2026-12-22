from __future__ import absolute_import

SETTLED = 1
DEEP = 2
SHIFT = 2


class WalkClock(object):

    def __init__(self):
        self.epoch = 0
        self.unsettled_at = 0


def make_settled_walk(marks, clock, atomic_epoch, mark_fixed, mark_mutable,
                      parent):

    def open_walk():
        epoch = atomic_epoch()
        if epoch != 0 and epoch == clock.epoch:
            return
        marks.generation += 1
        clock.epoch = epoch
        if epoch == 0:
            clock.unsettled_at = marks.generation

    def visit(node):
        stamp = node.marked_gen
        generation = marks.generation
        if stamp >> SHIFT == generation:
            return
        settled = stamp & SETTLED
        if stamp >> SHIFT <= clock.unsettled_at:
            settled = 0
        if settled == 0 and mark_fixed(node) and clock.epoch != 0:
            settled = SETTLED
        node.marked_gen = generation << SHIFT | settled
        mark_mutable(node)

    def visit_deep(node):
        while node is not None:
            visit(node)
            if node.marked_gen & DEEP:
                return
            node.marked_gen |= DEEP
            node = parent(node)

    return open_walk, visit, visit_deep
