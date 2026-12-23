from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import debug
from rpyyarv import helpers
from rpyyarv import value
from rpyyarv.interp.stackops import _drop
from rpyyarv.tail_callback import make_tail_callback


def _simple_key(key):
    return (value.is_immediate(key) or value.is_plain_string(key)
            or value.heap_type(key) == value.T_SYMBOL)


def _guest_default_proc(h):
    proc = helpers.hash_default_proc(h)
    if proc == value.Q_NIL:
        return None
    w_block = _proc_block_of(proc)
    if w_block is None or w_block.kind != block_mod.KIND_ISEQ:
        return None
    return w_block


def _call_default(w_block, frame, at, h, key):
    debug.count_native()
    return call_block(w_block, [h, key], caller=frame, caller_sp=at)


_finish = make_tail_callback(_guest_default_proc, _call_default,
                             value.Q_UNDEF)


def aref_tail(frame, at, h, key, probed):
    if probed != value.Q_UNDEF or not value.is_hash(h) \
            or not _simple_key(key):
        return probed
    v = helpers.hash_miss(h)
    if v != value.Q_UNDEF:
        _drop(frame, at)
        debug.count_native()
        return v
    return _finish(frame, at, h, key, probed)


from rpyyarv.interp.blocks import _proc_block_of, call_block
