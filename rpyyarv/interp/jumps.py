from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import optable
from rpyyarv.rlib import dont_look_inside


def jump_tag(jump):
    if isinstance(jump, block_mod.BlockReturn):
        return optable.TAG_RETURN
    return optable.TAG_BREAK


class _Jumps(boot.GuestJumps):
    def __init__(self):
        self.parked = []
        self.free = []

    @dont_look_inside
    def park(self, jump):
        self._reclaim()
        if len(self.free) > 0:
            index = self.free.pop()
            self.parked[index] = jump
        else:
            index = len(self.parked)
            self.parked.append(jump)
        return boot.jump_new(jump_tag(jump), index, jump.value)

    @dont_look_inside
    def resume(self, index):
        jump = self.parked[index]
        self._release(index)
        raise jump

    def _reclaim(self):
        index = boot.pop_dead_jump()
        while index >= 0:
            self._release(index)
            index = boot.pop_dead_jump()

    def _release(self, index):
        self.parked[index] = None
        self.free.append(index)


jumps = _Jumps()
boot.failures.jumps = jumps
