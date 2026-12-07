"""Loaded code: W_ISeq.code is a flat list of ints.

Operands that are already ints (local
slots, branch targets, interned ids) sit in it directly; everything else --
literals, nested ISeqs, the W_CallInfo distilled from CALL_DATA -- goes into
consts and the code stream carries the index.
"""

from rpyyarv import insns
from rpyyarv import symbols
from rpyyarv.objects.base import W_Root
from rpyyarv.rlib import elidable

# A `send` whose call site has no block. Pool indices are >= 0.
NO_BLOCK_ISEQ = -1


@elidable
def tail_position(code, pc):
    # Forward-only, so the walk ends on cyclic bytecode.
    while pc < len(code):
        opcode = code[pc]
        if opcode == insns.LEAVE:
            return True
        if opcode == insns.NOP:
            pc += 1
        elif opcode == insns.JUMP and pc + 1 < len(code):
            target = code[pc + 1]
            if target <= pc:
                return False
            pc = target
        else:
            return False
    return False


class W_ISeq(W_Root):
    # The loader hands over finished lists; nothing appends afterwards, so the
    # JIT may fold code[pc] and consts[idx] away when pc and iseq are green.
    _immutable_fields_ = ['name', 'code[*]', 'consts[*]', 'nlocals',
                          'stack_max', 'nparams', 'simple_params', 'has_rest',
                          'path', 'opt_pcs[*]']

    def __init__(self, name, code, consts, nlocals, stack_max,
                 nparams=0, simple_params=True, has_rest=False, path='',
                 opt_pcs=None):
        self.name = name
        self.code = code
        self.consts = consts
        self.nlocals = nlocals
        self.stack_max = stack_max
        # Required parameters, which YARV puts in locals[0:nparams] in order.
        self.nparams = nparams
        # False once the loader saw post/keyword/block parameters,
        # or a rest parameter outside a method; the call path refuses those
        # rather than guessing.
        self.simple_params = simple_params
        self.has_rest = has_rest
        self.path = path
        # params[:opt] as pcs: the start for 0, 1, ... optional arguments,
        # which follow the required ones in locals
        self.opt_pcs = opt_pcs if opt_pcs is not None else []

    def repr(self):
        return '<W_ISeq %s>' % self.name


class W_CallInfo(W_Root):
    _immutable_fields_ = ['mid', 'argc', 'simple', 'fcall', 'tail', 'splat',
                          'blockarg']

    def __init__(self, mid, argc, simple=True, fcall=True, tail=None,
                 splat=False, blockarg=False):
        self.mid = mid
        self.argc = argc
        # False once the loader saw call flags outside SIMPLE_CALL_FLAGS.
        self.simple = simple
        # A receiverless call, or an explicit `self.`: may reach a private one.
        self.fcall = fcall
        # None for hand-built ISeqs.
        self.tail = tail
        self.splat = splat
        # The block is the value on top of the arguments, as in f(&b).
        self.blockarg = blockarg

    def repr(self):
        return '<W_CallInfo %s argc=%d>' % (symbols.name_of(self.mid),
                                           self.argc)

class W_Block(W_Root):
    _immutable_fields_ = ['w_iseq', 'w_self', 'outer', 'is_lambda']

    def __init__(self, w_iseq, w_self, outer, is_lambda=False):
        self.w_iseq = w_iseq
        self.w_self = w_self
        self.outer = outer
        self.is_lambda = is_lambda
        # The Proc this block became, which f(&pr) and &b must hand back
        self.w_proc = None

    def repr(self):
        return '<W_Block %s>' % self.w_iseq.name


class W_CRubyOnlyISeq(W_ISeq):
    """A body in a file CRuby evaluates that RPyYARV cannot load; only
    CRuby may run it."""
    _immutable_fields_ = ['reason']

    def __init__(self, name, reason):
        W_ISeq.__init__(self, name, [], [], 0, 0)
        self.reason = reason


class W_ConstPath(W_Root):
    _immutable_fields_ = ['mids[*]', 'absolute']

    def __init__(self, mids, absolute=False):
        self.mids = mids
        # ::A starts at Object instead of the lexical scope
        self.absolute = absolute

    def repr(self):
        return '<W_ConstPath %s>' % '::'.join(
            [symbols.name_of(mid) for mid in self.mids])
