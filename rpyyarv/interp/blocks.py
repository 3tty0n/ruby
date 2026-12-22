from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv.borrowed import make_borrowed_entry
from rpyyarv.host import objects
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import helpers
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import UnsupportedOperation
from rpyyarv.frame import Frame
from rpyyarv.host import arrays
from rpyyarv.packed import make_packed_binding
from rpyyarv.rlib import dont_look_inside, promote, specialize, unroll_safe

from rpyyarv.interp.consts_ids import AREF, ARITY, CALL, EQQ_, LAMBDA_P, TO_PROC, YIELD
from rpyyarv.interp.args import NO_KEYWORDS, _iseq_arity, _kw_to_positional, setup_params
from rpyyarv.interp.cref import _cref_of

class _CallbackExit(object):

    def __init__(self):
        self.error = None
        self.exc = []
        self.jump = None


def _local_get(frame, i):
    return frame.local_get(i)


def _local_set(frame, i, v):
    frame.local_set(i, v)


_bind_packed, _repack = make_packed_binding(
    arrays.new, value.int2fix, value.ary_len, value.ary_at, value.Q_NIL,
    _local_get, _local_set)


class _Blocks(object):
    _immutable_fields_ = ['may_park?']

    def __init__(self):
        self.table = []
        self.selves = []
        self.nfree = 0
        self.cursor = 0
        self.may_park = False
        self.pending = None
        self.exit_state = _CallbackExit()

    def park(self):
        if not self.may_park:
            self.may_park = True
        self.pending = self.exit_state
        return self.exit_state


blocks = _Blocks()


def _alloc_handle(w_block):
    gcroots.capture(w_block)
    last = -1
    while True:
        h = boot.pop_dead_handle()
        if h < 0:
            break
        if _release_handle(h):
            last = h
    here = boot.block_sentinel()
    if last >= 0:
        blocks.nfree -= 1
        blocks.table[last] = w_block
        blocks.selves[last] = here
        return last
    if blocks.nfree > 0:
        n = len(blocks.table)
        h = blocks.cursor
        while blocks.table[h] is not None:
            h = h + 1 if h + 1 < n else 0
        blocks.cursor = h + 1 if h + 1 < n else 0
        blocks.nfree -= 1
        blocks.table[h] = w_block
        blocks.selves[h] = here
        return h
    blocks.table.append(w_block)
    blocks.selves.append(here)
    return len(blocks.table) - 1


def _release_handle(h):
    w_block = blocks.table[h]
    if w_block is None:
        return False
    if w_block.proc_handle == h:
        w_block.proc_value = 0
        w_block.proc_handle = -1
    blocks.table[h] = None
    blocks.selves[h] = 0
    blocks.nfree += 1
    return True


@dont_look_inside
def _to_proc(w_block):
    if w_block is None:
        return value.Q_NIL
    if w_block.proc_value != 0:
        return w_block.proc_value
    h = _alloc_handle(w_block)
    v = boot.proc_new(h)
    w_block.proc_value = v
    w_block.proc_handle = h
    return v


def _proc_block_of(recv):
    if value.is_immediate(recv) or \
            value.heap_type(recv) != value.T_DATA:
        return None
    h = boot.proc_handle(recv)
    if h < 0 or h >= len(blocks.table):
        return None
    return blocks.table[h]


def _is_proxy_call(mid):
    return mid == CALL or mid == YIELD or mid == AREF or mid == EQQ_


def _block_from_value(frame_block, v, refs=None):
    if (v & value.SYMBOL_MASK) == value.SYMBOL_FLAG and v != proxy.value:
        return block_mod.from_symbol(_name_mid(v), refs)
    return _block_from_heap_value(frame_block, v, refs)


@dont_look_inside
def _block_from_heap_value(frame_block, v, refs):
    if v == value.Q_NIL:
        return None
    if v == proxy.value:
        return frame_block
    w_own = _proc_block_of(v)
    if w_own is not None:
        return w_own
    if boot.is_symbol(v):
        return block_mod.from_symbol(_name_mid(v), refs)
    if not value.is_immediate(v) and boot.is_proc(v):
        return block_mod.from_proc(v)
    if refs is not None and dispatch.refined_name(TO_PROC):
        p = _refined_call_now(v, TO_PROC, [], refs)
    else:
        p = rubycall.call0(v, TO_PROC)
    if value.is_immediate(p) or not boot.is_proc(p):
        raise UnsupportedOperation(
            'a &block argument that is not a Proc, a Symbol or nil and whose '
            '#to_proc did not answer a Proc is not supported')
    return block_mod.from_proc(p)


def _blockarg(frame, top):
    refs = None
    if dispatch.refined.active:
        refs = promote(_cref_of(frame).refinements)
    w_block = _block_from_value(frame.block, frame.slots[top], refs)
    frame.pop()
    if w_block is not None and w_block.kind == block_mod.KIND_PROC:
        frame.slots[top] = w_block.proc_value
    return w_block


@unroll_safe
def _block_send(frame, mid, recv_at, argc, w_block,
                kw_names=NO_KEYWORDS, kw_splat=False, passed=None):
    args = [0] * argc
    i = 0
    while i < argc:
        args[i] = frame.slots[recv_at + 1 + i]
        i += 1
    return _block_send_args(mid, w_block, args, kw_names, kw_splat, passed,
                            frame, recv_at)


@unroll_safe
def _block_send_args(mid, w_block, args, kw_names=NO_KEYWORDS,
                     kw_splat=False, passed=None, caller=None, caller_sp=0):
    if _is_proxy_call(mid):
        if w_block is None:
            _drop_caller(caller, caller_sp)
            raise UnsupportedOperation('the block parameter is nil')
        return call_block(w_block, args, kw_names, kw_splat, passed=passed,
                          caller=caller, caller_sp=caller_sp)
    if w_block is not None and w_block.kind == block_mod.KIND_ISEQ \
            and len(args) == 0 and len(kw_names) == 0 and not kw_splat:
        if mid == ARITY:
            _drop_caller(caller, caller_sp)
            return value.int2fix(_iseq_arity(w_block.w_iseq))
        if mid == LAMBDA_P:
            _drop_caller(caller, caller_sp)
            return value.newbool(w_block.is_lambda)
    if len(kw_names) > 0:
        args = _kw_to_positional(args, kw_names)
    proc = _to_proc(w_block)
    _drop_caller(caller, caller_sp)
    if len(kw_names) > 0 or kw_splat:
        return rubycall.call_kw(proc, mid, args)
    return rubycall.call(proc, mid, args)


def _drop_caller(caller, sp):
    if caller is not None:
        _drop(caller, sp)


@unroll_safe
def _bind_params(b_iseq, callee, args, is_block, kw_names, kw_splat, bound):
    if value.is_immediate(bound):
        return setup_params(b_iseq, callee, args, is_block, kw_names,
                            kw_splat)
    gcroots.hold(bound)
    try:
        return setup_params(b_iseq, callee, args, is_block, kw_names,
                            kw_splat)
    finally:
        gcroots.release(bound)


@specialize.argtype(0)
def _bcount(args):
    if isinstance(args, int):
        return args
    return len(args)


@specialize.argtype(1)
def _barg(caller, args, caller_sp, i):
    if isinstance(args, int):
        return caller.slots[caller_sp + i]
    return args[i]


@specialize.argtype(1)
@unroll_safe
def _barg_list(caller, args, caller_sp):
    if not isinstance(args, int):
        return args
    given = [0] * args
    i = 0
    while i < args:
        given[i] = caller.slots[caller_sp + i]
        i += 1
    return given


@specialize.argtype(1)
@unroll_safe
def call_block(w_block, args, kw_names=NO_KEYWORDS, kw_splat=False,
               self_val=value.Q_UNDEF, cref=None, entry_override=None,
               passed=None, caller=None, caller_sp=0):
    keyed = len(kw_names) > 0 or kw_splat
    if w_block.kind != block_mod.KIND_ISEQ:
        arg_list = _barg_list(caller, args, caller_sp)
        _drop_caller(caller, caller_sp)
        if keyed:
            return _call_foreign_block_kw(w_block, arg_list, kw_names, kw_splat)
        if w_block.kind == block_mod.KIND_SYM:
            return _sym_yield(w_block, arg_list)
        return _call_foreign_block(w_block, arg_list)
    b_iseq = promote(w_block.w_iseq)
    callee = _block_frame(w_block, b_iseq, self_val, cref, entry_override)
    bound = value.Q_NIL
    if passed is not None and b_iseq.block_start >= 0:
        bound = _to_proc(passed)
        callee.local_set(b_iseq.block_start, bound)
        callee.block_param_set = True
    if w_block.is_lambda or entry_override is not None:
        arg_list = _barg_list(caller, args, caller_sp)
        pc = _bind_params(b_iseq, callee, arg_list, False, kw_names, kw_splat,
                          bound)
        if b_iseq.packs_values:
            _repack(callee)
        _drop_caller(caller, caller_sp)
        return _run_lambda(w_block, b_iseq, callee, pc)
    argc = _bcount(args)
    pc = 0
    if b_iseq.autosplat and argc == 1 and not keyed:
        arg_list = _autosplat(_barg_list(caller, args, caller_sp))
        if b_iseq.packs_values:
            _bind_packed(callee, arg_list)
        elif b_iseq.simple_params:
            n = len(arg_list)
            if n > b_iseq.nparams:
                n = b_iseq.nparams
            i = 0
            while i < n:
                callee.local_set(i, arg_list[i])
                i += 1
        else:
            pc = _bind_params(b_iseq, callee, arg_list, True, kw_names, kw_splat,
                              bound)
            if b_iseq.packs_values:
                _repack(callee)
    elif b_iseq.packs_values and not keyed:
        _bind_packed(callee, _barg_list(caller, args, caller_sp))
    elif b_iseq.simple_params and not keyed:
        n = argc
        if n > b_iseq.nparams:
            n = b_iseq.nparams
        i = 0
        while i < n:
            callee.local_set(i, _barg(caller, args, caller_sp, i))
            i += 1
    else:
        arg_list = _barg_list(caller, args, caller_sp)
        pc = _bind_params(b_iseq, callee, arg_list, True, kw_names, kw_splat,
                          bound)
        if b_iseq.packs_values:
            _repack(callee)
    _drop_caller(caller, caller_sp)
    try:
        return execute(b_iseq, callee, pc)
    except block_mod.BlockNext, e:
        return e.value


def _block_frame(w_block, b_iseq, self_val, cref, entry_override):
    outer = w_block.frame
    if self_val == value.Q_UNDEF:
        self_val = outer.self_val
    if cref is None:
        cref = outer.cref
        if cref is None and entry_override is not None:
            cref = _cref_of(outer)
    entry = entry_override if entry_override is not None else outer.entry
    callee = Frame(b_iseq, self_val, cref, entry)
    callee.defining_frame = outer
    callee.block = w_block.outer
    callee.own_block = w_block
    return callee


def _plain_arity(w_block, argc, kw_splat):
    if w_block.kind == block_mod.KIND_ISEQ and not w_block.is_lambda \
            and not kw_splat:
        b_iseq = promote(w_block.w_iseq)
        if b_iseq.simple_params and not (b_iseq.autosplat and argc == 1):
            return b_iseq.nparams
    return -1


def _open_plain(w_block, self_val):
    return _block_frame(w_block, promote(w_block.w_iseq), self_val, None, None)


def _bind_plain(callee, i, word):
    callee.local_set(i, word)


def _run_plain(w_block, callee):
    try:
        return execute(promote(w_block.w_iseq), callee, 0)
    except block_mod.BlockNext, e:
        return e.value


def _call_block_list(w_block, words, kw_splat, self_val):
    return call_block(w_block, words, NO_KEYWORDS, kw_splat, self_val)


call_block_words = make_borrowed_entry(
    boot.read_value_at, boot.read_values, _plain_arity, _open_plain,
    _bind_plain, _run_plain, _call_block_list)


@unroll_safe
def _run_lambda(w_block, b_iseq, callee, pc):
    try:
        return execute(b_iseq, callee, pc)
    except block_mod.BlockNext, e:
        return e.value
    except block_mod.BlockReturn, e:
        if e.frame is not callee:
            raise
        return e.value
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
        return e.value
    finally:
        callee.dead = True


@unroll_safe
def _run_bmethod(entry, recv, args, kw_names=NO_KEYWORDS, kw_splat=False,
                 passed=None, caller=None, caller_sp=0):
    w_block = entry.w_block
    b_iseq = promote(w_block.w_iseq)
    outer = w_block.frame
    cref = outer.cref
    if cref is None:
        cref = _cref_of(outer)
    callee = Frame(b_iseq, recv, cref, entry)
    callee.defining_frame = outer
    callee.own_block = w_block
    callee.block = w_block.outer
    bound = value.Q_NIL
    if passed is not None and b_iseq.block_start >= 0:
        bound = _to_proc(passed)
        callee.local_set(b_iseq.block_start, bound)
        callee.block_param_set = True
    pc = _bind_params(b_iseq, callee, args, False, kw_names, kw_splat, bound)
    if b_iseq.packs_values:
        _repack(callee)
    _drop_caller(caller, caller_sp)
    return _run_lambda(w_block, b_iseq, callee, pc)


@dont_look_inside
def _yield_in_frame(w_block, args, kw):
    if w_block.at_depth < 0 or w_block.at_depth != boot.nesting_depth():
        return value.Q_UNDEF
    v, state = boot.yield_values(args, kw)
    if state == boot.YIELD_BREAK:
        raise block_mod.BlockBreak(w_block, v)
    if state == boot.YIELD_TAG:
        raise block_mod.ForeignTag()
    return v


@dont_look_inside
def _call_foreign_block_kw(w_block, args, kw_names, kw_splat):
    if w_block.kind != block_mod.KIND_PROC:
        raise UnsupportedOperation('a &:symbol block takes no keywords')
    if not kw_splat:
        args = _kw_to_positional(args, kw_names)
    elif len(args) > 0 and args[len(args) - 1] == value.Q_NIL:
        end = len(args) - 1
        assert end >= 0
        return rubycall.call(w_block.proc_value, CALL, args[:end])
    return rubycall.call_kw(w_block.proc_value, CALL, args)


@dont_look_inside
def _call_foreign_block(w_block, args):
    v = _yield_in_frame(w_block, args, False)
    if v != value.Q_UNDEF:
        return v
    return rubycall.call(w_block.proc_value, CALL, args)


@unroll_safe
def _sym_yield(w_block, args):
    if len(args) == 0:
        raise UnsupportedOperation('a &:symbol block needs a receiver')
    rest = [0] * (len(args) - 1)
    i = 0
    while i < len(rest):
        rest[i] = args[i + 1]
        i += 1
    return _sym_send(args[0], promote(w_block.mid), rest, w_block.refs)


@unroll_safe
def _sym_send(recv, mid, args, refs=None):
    klass = promote(value.class_of(recv))
    if refs is not None and dispatch.refined_name(mid):
        target = dispatch.refined_lookup(klass, mid, promote(refs))
        if target is not None:
            return _sym_send_refined(recv, mid, args, target, refs)
    entry = dispatch.lookup(klass, mid)
    if entry is not None and dispatch.skips_send(entry, klass, False):
        entry = None
    if entry is None:
        v = value.Q_UNDEF
        if len(args) == 0:
            v = zero_arg_native(recv, klass, mid)
            if v == value.Q_UNDEF:
                v = helpers.zero_arg(recv, mid)
        elif len(args) == 1:
            v = _native_binop(recv, args[0], mid)
        if v != value.Q_UNDEF:
            debug.count_native()
            return v
    elif not (entry.private or entry.prot):
        if entry.kind == dispatch.KIND_ATTR_READER and len(args) == 0:
            debug.count_native()
            return objects.ivar_get(recv, entry.ivar)
        if entry.kind == dispatch.KIND_ISEQ and entry.w_iseq.simple_params \
                and len(args) == entry.w_iseq.nparams:
            callee = Frame(entry.w_iseq, recv, None, entry)
            i = 0
            while i < len(args):
                callee.local_set(i, args[i])
                i += 1
            debug.count_native()
            return execute(entry.w_iseq, callee, 0)
    return _sym_send_foreign(recv, mid, args)


def _sym_send_refined(recv, mid, args, target, refs):
    entry = target.entry
    if entry is not None and not (entry.private or entry.prot):
        if entry.kind == dispatch.KIND_ATTR_READER and len(args) == 0:
            debug.count_native()
            return objects.ivar_get(recv, entry.ivar)
        if entry.kind == dispatch.KIND_ISEQ and entry.w_iseq.simple_params \
                and len(args) == entry.w_iseq.nparams:
            callee = Frame(entry.w_iseq, recv, None, entry)
            i = 0
            while i < len(args):
                callee.local_set(i, args[i])
                i += 1
            debug.count_native()
            return execute(entry.w_iseq, callee, 0)
    return _sym_send_refined_foreign(recv, mid, args, refs)


@dont_look_inside
def _sym_send_refined_foreign(recv, mid, args, refs):
    ret = boot.scoped_call(recv, recv, rubycall.rid(mid), refs.hash, 0, args,
                           value.Q_NIL, mid, 0)
    _check_block_error()
    return ret


@dont_look_inside
def _sym_send_foreign(recv, mid, args):
    return rubycall.call(recv, mid, args, True)


@dont_look_inside
def _autosplat(args):
    v = args[0]
    if value.is_immediate(v):
        return args
    if value.is_plain_array(v):
        n = value.ary_len(v)
        out = [0] * n
        i = 0
        while i < n:
            out[i] = value.ary_at(v, i)
            i += 1
        return out
    if not boot.is_array(v):
        return args
    n = boot.ary_len(v)
    out = [0] * n
    i = 0
    while i < n:
        out[i] = boot.ary_entry(v, i)
        i += 1
    return out


@unroll_safe
def _outer_frame(frame, level):
    f = frame
    i = 0
    while i < level:
        f = f.defining_frame
        if f is None:
            raise UnsupportedOperation(
                'a local at level %d has no enclosing scope in %s (%s)'
                % (level, frame.w_iseq.name, frame.w_iseq.path))
        i += 1
    return f


@unroll_safe
def invoke_block(frame, w_ci):
    w_block = frame.block
    if w_block is None:
        raise UnsupportedOperation('yield without a block')
    argc = w_ci.argc
    at = frame.sp - argc
    if at < 0:
        raise UnsupportedOperation(
            'yield with %d argument(s) underflows the stack' % argc)
    if w_ci.kw_splat:
        _kw_splat_hash(frame, at + argc - 1)
    if w_ci.splat:
        trailing = 1 if w_ci.kw_splat else len(w_ci.kw_names)
        args = _splat_args(frame, at, argc - trailing, trailing)
        return call_block(w_block, args, w_ci.kw_names, w_ci.kw_splat,
                          caller=frame, caller_sp=at)
    return call_block(w_block, argc, w_ci.kw_names, w_ci.kw_splat,
                      caller=frame, caller_sp=at)


def call_proc(w_block, args, caller, caller_sp):
    if w_block.is_lambda:
        return call_block(w_block, args, caller=caller, caller_sp=caller_sp)
    try:
        return call_block(w_block, args, caller=caller, caller_sp=caller_sp)
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
        raise _local_jump_error('break from proc-closure', e.value,
                                optable.TAG_BREAK)


from rpyyarv import optable
from rpyyarv.interp.throws import _local_jump_error
from rpyyarv.interp.builtins import proxy
from rpyyarv.interp.sends import (_kw_splat_hash, _name_mid, _native_binop,
                                  _refined_call_now,
                                  _splat_args, zero_arg_native)
from rpyyarv.interp.stackops import _drop
from rpyyarv.interp.execute import execute
from rpyyarv.interp.callbacks import _check_block_error
