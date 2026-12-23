from __future__ import absolute_import

from rpyyarv.error import GuestExit
from rpyyarv.rlib import specialize

KIND_ISEQ = 0
KIND_PROC = 1
KIND_SYM = 2


class W_Block(object):
    _immutable_fields_ = ['kind', 'w_iseq', 'frame', 'outer', 'mid',
                          'is_lambda', 'at_depth', 'refs', 'stack']

    refs = None
    closed = False

    def __init__(self, w_iseq, frame, outer, kind=KIND_ISEQ, proc_value=0,
                 mid=0, is_lambda=False, at_depth=-1, stack=0):
        self.kind = kind
        self.w_iseq = w_iseq
        self.frame = frame
        self.outer = outer
        self.proc_value = proc_value
        self.mid = mid
        self.is_lambda = is_lambda
        self.at_depth = at_depth
        self.stack = stack


@specialize.arg(3)
def lending(w_iseq, frame, stack, call, w_ci):
    w_block = W_Block(w_iseq, frame, frame.block, stack=stack)
    try:
        return call(frame, w_ci, w_block)
    finally:
        w_block.closed = True


@specialize.call_location()
def with_own_break(w_block, call, *args):
    try:
        return call(*args)
    except BlockBreak, e:
        if e.w_block is not w_block:
            raise
        return e.value


def from_proc(v, at_depth=-1, stack=0):
    return W_Block(None, None, None, KIND_PROC, v, 0, False, at_depth, stack)


def close(w_block):
    if w_block is not None:
        w_block.closed = True


def from_symbol(mid, refs=None):
    w_block = W_Block(None, None, None, KIND_SYM, 0, mid)
    if refs is not None:
        w_block.refs = refs
    return w_block


class BlockJump(GuestExit):
    pass


class BlockReturn(BlockJump):
    def __init__(self, frame, value):
        BlockJump.__init__(self, value)
        self.frame = frame


class BlockBreak(BlockJump):
    def __init__(self, w_block, value):
        BlockJump.__init__(self, value)
        self.w_block = w_block


class EntryJump(GuestExit):
    def __init__(self, kind, value, frame=None):
        GuestExit.__init__(self, value)
        self.kind = kind
        self.frame = frame

    def lands(self, entry, frame):
        return entry.kind == self.kind and (
            self.frame is None or self.frame is frame)
