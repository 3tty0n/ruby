"""Blocks, procs and their handles."""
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
from rpyyarv.rlib import dont_look_inside, promote, unroll_safe

from rpyyarv.interp.consts_ids import AREF, ARITY, CALL, EQQ_, LAMBDA_P, TO_PROC, YIELD
from rpyyarv.interp.args import NO_KEYWORDS, _iseq_arity, _kw_to_positional, setup_params
from rpyyarv.interp.cref import _cref_of

class _CallbackExit(object):
    """State parked until control returns through the host's frames."""

    def __init__(self):
        self.error = None
        self.exc = []       # exceptions already raised, still rooted
        self.jump = None    # break or non-local return


class _Blocks(object):
    """Blocks C refers to by integer handle only: RPython's GC moves objects."""
    _immutable_fields_ = ['may_park?']

    def __init__(self):
        self.table = []         # handle -> W_Block, None for a free slot
        # handle -> the self it was handed over under, for instance_eval yields.
        self.selves = []
        self.nfree = 0          # None slots: handles whose GC owner died
        # Next-fit, not a free list: owners die in CRuby's sweep order, and
        # reusing their slots in that order dirties every GC card of table.
        self.cursor = 0
        self.may_park = False
        self.pending = None
        self.exit_state = _CallbackExit()

    def park(self):
        # Invalidate traces relying on normal return only once. After the
        # first exit even frequent breaks cost just a mutable pointer check.
        if not self.may_park:
            self.may_park = True
        self.pending = self.exit_state
        return self.exit_state


blocks = _Blocks()


def _alloc_handle(w_block):
    # Slots come back only when their GC owner died, so stored blocks live.
    gcroots.capture(w_block)
    last = -1
    while True:
        h = boot.pop_dead_handle()
        if h < 0:
            break
        if _release_handle(h):
            last = h
    # The sentinel, not the live receiver: a real rebind must never collide.
    here = boot.block_sentinel()
    if last >= 0:
        # Just freed, so its cards are dirty already; no next-fit scan.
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
        # The Proc died; a later escape must build a fresh one.
        w_block.proc_value = 0
        w_block.proc_handle = -1
    blocks.table[h] = None
    blocks.selves[h] = 0
    blocks.nfree += 1
    return True


@dont_look_inside
def _to_proc(w_block):
    """A real Proc for an escaping block (vm_insnhelper.c:543), memoised."""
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
    """The live block a proxyable receiver stands for; the proc itself says.
    A VALUE-keyed map could hit a stale entry once the address was recycled."""
    if value.is_immediate(recv) or \
            value.heap_type(recv) != value.T_DATA:
        return None
    h = boot.proc_handle(recv)
    if h < 0 or h >= len(blocks.table):
        return None
    return blocks.table[h]


def _is_proxy_call(mid):
    """The proxy runs the block itself for these; anything else needs a Proc."""
    return mid == CALL or mid == YIELD or mid == AREF or mid == EQQ_


def _block_from_value(frame_block, v, refs=None):
    """The block a &arg site passes on (vm_args.c:1116); takes no frame.
    refs: the site's refinements, which a &:sym send resolves under."""
    if (v & value.SYMBOL_MASK) == value.SYMBOL_FLAG and v != proxy.value:
        # Seen by the trace, so a &:sym block stays virtual with its mid known.
        return block_mod.from_symbol(_name_mid(v), refs)
    return _block_from_heap_value(frame_block, v, refs)


@dont_look_inside
def _block_from_heap_value(frame_block, v, refs):
    if v == value.Q_NIL:
        return None
    if v == proxy.value:
        # The frame's own block, without ever having built a Proc for it.
        return frame_block
    w_own = _proc_block_of(v)
    if w_own is not None:
        return w_own
    if boot.is_symbol(v):
        return block_mod.from_symbol(_name_mid(v), refs)
    if not value.is_immediate(v) and boot.is_proc(v):
        return block_mod.from_proc(v)
    # vm_to_proc, vm_args.c:1044: a refined to_proc counts there.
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
    """A &arg's block; the popped slot re-roots a Proc nothing else holds."""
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
    """A send onto a block RPyYARV holds: the proxy (compile.c:9564) or Proc."""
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
    """caller, caller_sp: whose operands still root args; see call_block."""
    if _is_proxy_call(mid):
        if w_block is None:
            _drop_caller(caller, caller_sp)
            raise UnsupportedOperation('the block parameter is nil')
        return call_block(w_block, args, kw_names, kw_splat, passed=passed,
                          caller=caller, caller_sp=caller_sp)
    if w_block is not None and w_block.kind == block_mod.KIND_ISEQ \
            and len(args) == 0 and len(kw_names) == 0 and not kw_splat:
        # The Proc wraps a C yielder, so these come from the ISeq it stands for.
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
    """Pop the caller's operands, once nothing but the callee needs them."""
    if caller is not None:
        _drop(caller, sp)


@unroll_safe
def _bind_params(b_iseq, callee, args, is_block, kw_names, kw_splat, bound):
    """setup_params, holding `bound` (the fresh &b Proc in the callee, which
    is not on the mark chain yet) across any rest or keyword allocation."""
    if value.is_immediate(bound):
        return setup_params(b_iseq, callee, args, is_block, kw_names,
                            kw_splat)
    gcroots.hold(bound)
    try:
        return setup_params(b_iseq, callee, args, is_block, kw_names,
                            kw_splat)
    finally:
        gcroots.release(bound)


@unroll_safe
def call_block(w_block, args, kw_names=NO_KEYWORDS, kw_splat=False,
               self_val=value.Q_UNDEF, cref=None, entry_override=None,
               passed=None, caller=None, caller_sp=0):
    """Run a block's ISeq in a frame chaining to the defining one's locals.

    Rooting contract, as _enter's for a method: args is an RPython list,
    which the mark hook never reads, and the callee frame is not on the mark
    chain until execute pushes it. A caller whose operand stack holds args
    passes (caller, caller_sp) instead of popping them, and they are popped
    only once the callee has bound every argument, the &b Proc and setup's
    rest and keyword containers, with no host allocation after that before
    execute. A caller without a frame must root args itself (CRuby's argv)."""
    keyed = len(kw_names) > 0 or kw_splat
    if w_block.kind != block_mod.KIND_ISEQ:
        # Dropped before host dispatch, which owns its argv from here.
        _drop_caller(caller, caller_sp)
        if keyed:
            return _call_foreign_block_kw(w_block, args, kw_names, kw_splat)
        if w_block.kind == block_mod.KIND_SYM:
            return _sym_yield(w_block, args)
        return _call_foreign_block(w_block, args)
    b_iseq = promote(w_block.w_iseq)
    callee = _block_frame(w_block, b_iseq, self_val, cref, entry_override)
    bound = value.Q_NIL
    if passed is not None and b_iseq.block_start >= 0:
        # Proc#call's block binds `&b` only; yield still takes the lep's.
        bound = _to_proc(passed)
        callee.local_set(b_iseq.block_start, bound)
        callee.block_param_set = True
    # entry_override names a bmethod invocation: define_method's block IS the
    # method body, so it owns its `return` and takes method-style arity.
    if w_block.is_lambda or entry_override is not None:
        pc = _bind_params(b_iseq, callee, args, False, kw_names, kw_splat,
                          bound)
        _drop_caller(caller, caller_sp)
        return _run_lambda(w_block, b_iseq, callee, pc)
    if b_iseq.autosplat and len(args) == 1 and not keyed:
        args = _autosplat(args)
    pc = 0
    if b_iseq.simple_params and not keyed:
        n = len(args)
        if n > b_iseq.nparams:
            n = b_iseq.nparams
        i = 0
        while i < n:
            callee.local_set(i, args[i])
            i += 1
    else:
        pc = _bind_params(b_iseq, callee, args, True, kw_names, kw_splat,
                          bound)
    _drop_caller(caller, caller_sp)
    try:
        return execute(b_iseq, callee, pc)
    except block_mod.BlockNext, e:
        return e.value


def _block_frame(w_block, b_iseq, self_val, cref, entry_override):
    """The frame an ISeq block runs in, chained to its defining frame.
    b_iseq: w_block.w_iseq, promoted by the caller so that the frame's
    arrays take constant sizes."""
    outer = w_block.frame
    if self_val == value.Q_UNDEF:
        self_val = outer.self_val
    if cref is None:
        cref = outer.cref
        # A bmethod entry is not the block's lexical home: take the writer's.
        if cref is None and entry_override is not None:
            cref = _cref_of(outer)
    entry = entry_override if entry_override is not None else outer.entry
    callee = Frame(b_iseq, self_val, cref, entry)
    callee.defining_frame = outer
    callee.block = w_block.outer
    callee.own_block = w_block
    return callee


def _plain_arity(w_block, argc, kw_splat):
    """A plain block (an ISeq, not a lambda, simple parameters, no keyword
    hash, and no lone argument it would autosplat) takes yielded words one
    to one, as call_block binds them from a list."""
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


# call_block for argc words in a host buffer, from a host iterator. The
# host keeps argv alive and marked for the whole call (CRuby:
# block_yielder's copy on the machine stack), so binding needs no other
# root (host_entry.org).
call_block_words = make_borrowed_entry(
    boot.read_value_at, boot.read_values, _plain_arity, _open_plain,
    _bind_plain, _run_plain, _call_block_list)


@unroll_safe
def _run_lambda(w_block, b_iseq, callee, pc):
    """Bound by arg_setup_method: exact arity, no autosplat
    (vm_insnhelper.c:1832)."""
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
        # A later return aimed here is the orphaned LocalJumpError.
        callee.dead = True


@unroll_safe
def _run_bmethod(entry, recv, args, kw_names=NO_KEYWORDS, kw_splat=False,
                 passed=None, caller=None, caller_sp=0):
    """entry.w_block: method-style arity; return/break leave the method.
    caller, caller_sp: as call_block's."""
    w_block = entry.w_block
    b_iseq = promote(w_block.w_iseq)
    outer = w_block.frame
    cref = outer.cref
    if cref is None:
        # The entry is not the block's lexical home: take the writer's.
        cref = _cref_of(outer)
    # The method's own identity, not the defining frame's: super needs it.
    callee = Frame(b_iseq, recv, cref, entry)
    callee.defining_frame = outer
    callee.own_block = w_block
    # yield in a bmethod body takes the defining frame's block, not the call's.
    callee.block = w_block.outer
    bound = value.Q_NIL
    if passed is not None and b_iseq.block_start >= 0:
        bound = _to_proc(passed)
        callee.local_set(b_iseq.block_start, bound)
        callee.block_param_set = True
    pc = _bind_params(b_iseq, callee, args, False, kw_names, kw_splat, bound)
    _drop_caller(caller, caller_sp)
    return _run_lambda(w_block, b_iseq, callee, pc)


@dont_look_inside
def _yield_in_frame(w_block, args, kw):
    """Still inside the trampoline frame this block came from: yield to it in
    place, so a CRuby block's rb_iter_break unwinds its own iteration.
    Q_UNDEF when the frame moved on and the Proc copy has to serve."""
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
    """Keywords as the one trailing Hash RB_PASS_KEYWORDS names."""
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
    """A foreign block: a CRuby Proc (vm_insnhelper.c:552)."""
    v = _yield_in_frame(w_block, args, False)
    if v != value.Q_UNDEF:
        return v
    return rubycall.call(w_block.proc_value, CALL, args)


@unroll_safe
def _sym_yield(w_block, args):
    """&:sym: a public send of the block's name to the first argument."""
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
    """&:sym is a public send; one RPyYARV owns need not cross to CRuby."""
    klass = promote(value.class_of(recv))
    if refs is not None and dispatch.refined_name(mid):
        # refine_sym_proc_call: the &:sym site's refinements decide.
        target = dispatch.refined_lookup(klass, mid, promote(refs))
        if target is not None:
            return _sym_send_refined(recv, mid, args, target, refs)
    entry = dispatch.lookup(klass, mid)
    if entry is not None and dispatch.skips_send(entry, klass, False):
        entry = None
    if entry is None:
        # The same core fast paths a written-out send takes.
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
    # A public send whose self is the receiver, as refine_sym_proc_call's.
    ret = boot.scoped_call(recv, recv, rubycall.rid(mid), refs.hash, 0, args,
                           value.Q_NIL, mid, 0)
    _check_block_error()
    return ret


@dont_look_inside
def _sym_send_foreign(recv, mid, args):
    return rubycall.call(recv, mid, args, True)


@dont_look_inside
def _autosplat(args):
    """TODO: CRuby asks to_ary (vm_args.c:863); this takes a real Array."""
    v = args[0]
    if value.is_immediate(v):
        return args
    if value.is_plain_array(v):
        # Read in place: a call per element showed up in the profile.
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
    """The frame `level` up the chain; its locals are heap (shares_locals)."""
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
    else:
        args = [0] * argc
        i = 0
        while i < argc:
            args[i] = frame.slots[at + i]
            i += 1
    return call_block(w_block, args, w_ci.kw_names, w_ci.kw_splat,
                      caller=frame, caller_sp=at)


# Bottom import: breaks the cycle. By the time a sibling's
# own bottom import asks this module for a name, everything
# above is already bound.
from rpyyarv.interp.builtins import proxy
from rpyyarv.interp.sends import (_kw_splat_hash, _name_mid, _native_binop,
                                  _refined_call_now,
                                  _splat_args, zero_arg_native)
from rpyyarv.interp.stackops import _drop
from rpyyarv.interp.execute import execute
from rpyyarv.interp.callbacks import _check_block_error
