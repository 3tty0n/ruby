"""Ruby policy for the third green: which loops a block specializes.

The prelude's iterators (Array#each, Integer#times, Kernel#loop, ...)
are one ISeq shared by every caller. Without a key, the loop compiled
for the first block fails its block guard for every other block, and
each new block compiles the rest of the iteration as a bridge. The key
gives each hot (iterator, block) pair a loop of its own.

| Stage | Input | Output |
|-------+-------+--------|
| Observe | A trace entering an owned loop, or interpreted back edges | The pair |
| Validate | Table below its bound | A token, folded into that trace |
| Specialize | Token as green key | One loop and its call_assembler target |
| Recover | Proc, Symbol, Method, full table | GENERIC: today's shared loop |

A pair is admitted when a trace enters the loop with it (the caller is
hot), or when the interpreter has run HOT_ITERATIONS iterations with the
block while the loop was still GENERIC. The second rule keeps a loop the
interpreter enters itself from being compiled once as GENERIC and again
for its block. Neither rule admits a block that a boot pass runs a few
times. Entry only looks the pair up.
"""
from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import insns
from rpyyarv import optable
from rpyyarv.continuation import GENERIC, KeyTable, make_key_selector
from rpyyarv.interp import joins
from rpyyarv.rlib import promote, we_are_jitted

# Pairs per owned ISeq with their own loop; others share the GENERIC one.
BOUND = 64

# Interpreted iterations of a GENERIC frame before its block is admitted:
# well below the back-edge threshold (1039), so the GENERIC loop is not
# compiled for a block that is about to get its own.
HOT_ITERATIONS = 128

_lookup, _admit = make_key_selector(BOUND)

_BRANCHES = [insns.JUMP, insns.BRANCHIF, insns.BRANCHUNLESS, insns.BRANCHNIL]


def _scan(code):
    """(yields, loops back): one pass over the flat opcode/operand array."""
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


def mark_owned(w_iseq):
    """Run once on the prelude before any trace: the flags are immutable."""
    yields, loops = _scan(w_iseq.code)
    if yields:
        # As a block, it hands its own arguments on to the method's block.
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
    """(block ISeq, forwarded-to ISeq or None); None for a foreign block."""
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
    """The frame's specialization key; a constant in every trace.

    Only Ruby blocks have a stable RPython identity. Procs, Symbol and
    Method blocks share GENERIC, as does every block after the bound and
    a block that is not hot yet. A prelude block that yields
    (Enumerable#map over each) is keyed with the block it forwards to.
    """
    if not iseq.iterates:
        return GENERIC
    b, u = _pair(frame.block)
    if b is None:
        return GENERIC
    if we_are_jitted():
        return _admit(iseq.key_table, b, u)
    return _lookup(iseq.key_table, b, u)


def at_backedge(iseq, frame, key):
    """Interpreter only: rekey a GENERIC owned loop once its block is hot."""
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
