from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import optable
from rpyyarv.handle_table import make_handle_table
from rpyyarv.rlib import dont_look_inside


def jump_tag(jump):
    if isinstance(jump, block_mod.BlockReturn):
        return optable.TAG_RETURN
    return optable.TAG_BREAK


parked = make_handle_table(boot.pop_dead_jump)


@dont_look_inside
def park(jump):
    return boot.jump_new(jump_tag(jump), parked.take(jump), jump.value)


class _Jumps(boot.GuestJumps):
    @dont_look_inside
    def resume(self, index):
        raise parked.release(index)


boot.failures.jumps = _Jumps()
