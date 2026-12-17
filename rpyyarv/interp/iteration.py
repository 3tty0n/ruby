from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import insns
from rpyyarv import optable
from rpyyarv.continuation import GENERIC, KeyTable, make_key_selector
from rpyyarv.interp import joins
from rpyyarv.rlib import promote, we_are_jitted

BOUND = 64

HOT_ITERATIONS = 128

_lookup, _admit = make_key_selector(BOUND)

_BRANCHES = [insns.JUMP, insns.BRANCHIF, insns.BRANCHUNLESS, insns.BRANCHNIL]


def _scan(code):
    yields = False
    loops = False
    pc = 0
    while pc < len(code):
        op = code[pc]
        if op == insns.INVOKEBLOCK:
            yields = True
        elif op in _BRANCHES and code[pc + 1] <= pc:
            loops = True
        pc += 1 + optable.NUM_OPERANDS[op]
    return yields, loops


PACKED_COUNT = 'argc'


def _packs_values(w_iseq):
    return (w_iseq.rest_start == 0 and w_iseq.nparams == 0
            and len(w_iseq.opt_table) == 0 and w_iseq.post_num == 0
            and len(w_iseq.kw_table) == 0 and w_iseq.kwrest < 0
            and w_iseq.block_start < 0 and len(w_iseq.local_names) >= 2
            and w_iseq.local_names[1] == PACKED_COUNT)


def mark_owned(w_iseq):
    if _packs_values(w_iseq):
        w_iseq.packs_values = True
    yields, loops = _scan(w_iseq.code)
    if yields:
        w_iseq.forwards = True
        if loops:
            w_iseq.iterates = True
            w_iseq.key_table = KeyTable()
    joins.prepare(w_iseq)
    for w in w_iseq.iseqs:
        if w is not None:
            mark_owned(w)
    for entry in w_iseq.catches:
        if entry.w_iseq is not None:
            mark_owned(entry.w_iseq)


def _pair(w_block):
    if w_block is None or w_block.kind != block_mod.KIND_ISEQ:
        return None, None
    b = promote(w_block.w_iseq)
    u = None
    if b.forwards:
        outer = w_block.outer
        if outer is not None and outer.kind == block_mod.KIND_ISEQ:
            u = promote(outer.w_iseq)
    return b, u


def key_of(iseq, frame):
    if not iseq.iterates:
        return GENERIC
    b, u = _pair(frame.block)
    if b is None:
        return GENERIC
    if we_are_jitted():
        return _admit(iseq.key_table, b, u)
    return _lookup(iseq.key_table, b, u)


def at_backedge(iseq, frame, key):
    if we_are_jitted() or key != GENERIC or not iseq.iterates:
        return key
    b, u = _pair(frame.block)
    if b is None:
        return GENERIC
    table = iseq.key_table
    if len(table.primary) >= BOUND:
        return _lookup(table, b, u)
    ident = b if u is None else u
    ident.iter_hits += 1
    if ident.iter_hits < HOT_ITERATIONS:
        return _lookup(table, b, u)
    return _admit(table, b, u)
