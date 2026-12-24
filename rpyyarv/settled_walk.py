from __future__ import absolute_import

SETTLED = 1
SHIFT = 1


class WalkClock(object):

    def __init__(self):
        self.generation = 0
        self.epoch = 0
        self.unsettled_at = 0


def make_settled_walk(clock, atomic_epoch, mark_fixed, mark_mutable, parent):

    def open_walk():
        epoch = atomic_epoch()
        if epoch != 0 and epoch == clock.epoch:
            return
        clock.generation += 1
        clock.epoch = epoch
        if epoch == 0:
            clock.unsettled_at = clock.generation

    def visit(node):
        stamp = node.marked_gen
        generation = clock.generation
        settled = stamp & SETTLED
        if stamp >> SHIFT <= clock.unsettled_at:
            settled = 0
        if settled == 0 and mark_fixed(node) and clock.epoch != 0:
            settled = SETTLED
        node.marked_gen = generation << SHIFT | settled
        mark_mutable(node)

    def visit_chain(node):
        while node is not None \
                and node.marked_gen >> SHIFT != clock.generation:
            visit(node)
            node = parent(node)

    return open_walk, visit_chain
