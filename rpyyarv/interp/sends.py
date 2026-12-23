from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv.host import objects
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import helpers
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.boot import native as natives
from rpyyarv.error import RubyException, UnsupportedOperation
from rpyyarv.frame import Frame
from rpyyarv.leaf_callee import LEAF_NONE, make_leaf_callee
from rpyyarv import threading
from rpyyarv.site_cases import ANY, CONTEXT, TAKE, Case, Group, make_case_table
from rpyyarv.virtual import make_stack_call, copy_slots
from rpyyarv.rlib import always_inline, dont_look_inside, elidable, promote, specialize, unroll_safe, we_are_jitted

from rpyyarv.interp.consts_ids import (ARRAY_ENTRY_PRIM, ARRAY_LENGTH_PRIM,
                                       BSEARCH_SIGN_PRIM)
from rpyyarv.interp.consts_ids import ABS, ALIAS_METHOD, ARITY, ATTR_ACCESSOR, ATTR_READER, ATTR_WRITER, BACKTRACE_PRIM, BINDING, BLOCK_EACH_ONLY_PRIM, BLOCK_GIVEN, BLOCK_ONLY_PRIM, BUFFER, CALLEE_UNDERSCORE, CGI_CONST, CLASS_EVAL, CLASS_EXEC, CORE_ALIAS, CORE_GVAR_ALIAS, CORE_LAMBDA, CORE_UNDEF, DEFINE, DEFINE_METHOD, DEFINE_SINGLETON_METHOD, DIR_UNDERSCORE, EACH_SLICE, EACH_WITH_INDEX, ENC_FIND, EVAL, FIRST, HASH_COERCE, HASH_MERGE_BANG_KWD, HASH_MERGE_BANG_PTR, HASH_MERGE_KWD, HASH_MERGE_PTR, INDEX, INITIALIZE, INSTANCE_EVAL, INSTANCE_EXEC, ITSELF, KERNEL_PROC, LAMBDA_P, LAST, MATCH, METHOD_MISSING, METHOD_UNDERSCORE, MODULE_EVAL, MODULE_EXEC, MODULE_FUNCTION, NEGATIVE_P, NEW, OFFSET, ORD, OWNER, PAIR_YIELD_PRIM, PARAMETERS, PRIVATE, PRIVATE_CLASS_METHOD, PROTECTED, PUBLIC, PUBLIC_SEND, R1_COLLECT_PRIM, R1_STATS_PRIM, REQUIRE_PRIM, REVERSE_EACH, RUBY2_KEYWORDS, SEND, SEND2, SLICE, SOURCE_LOCATION, STEP, TO_A, TO_I, TO_INT, TO_SYM, UNPACK1
from rpyyarv.interp.args import NO_KEYWORDS, _arity_error, _kw_to_positional, _refuse_iseq, setup_params, spread_window, window_holds
from rpyyarv.interp.consts_ids import USING, REFINE, METHOD_M, PUBLIC_METHOD, INSTANCE_METHOD, PUBLIC_INSTANCE_METHOD, RESPOND_TO, RESPOND_TO_MISSING, USED_MODULES, USED_REFINEMENTS
from rpyyarv.interp.cref import _cref_of, _is_toplevel, _push_cref, _using_cref


BASIC, FIXNUM, FLONUM, PLAIN_ARRAY, PLAIN_STRING, SYMBOL_CLASS = range(1, 7)
OWN_SELF, OWN_ARRAY, OWN_INTEGER, OWN_FLOAT, OWN_STRING = range(1, 6)


@always_inline
@specialize.arg(0)
def _recv_holds(code, ctx):
    recv, klass = ctx
    if code == BASIC:
        return not helpers.bops.disabled
    if code == FIXNUM:
        return value.is_fixnum(recv)
    if code == FLONUM:
        return value.is_flonum(recv)
    if code == PLAIN_ARRAY:
        return value.is_plain_array(recv)
    if code == PLAIN_STRING:
        return value.is_plain_string(recv)
    assert code == SYMBOL_CLASS
    return klass == value.core_class(value.C_SYMBOL)


@always_inline
@specialize.arg(0)
def _core_owner(owner, klass):
    if owner == OWN_SELF:
        return klass
    if owner == OWN_ARRAY:
        return value.core_class(value.C_ARRAY)
    if owner == OWN_INTEGER:
        return value.core_class(value.C_INTEGER)
    if owner == OWN_FLOAT:
        return value.core_class(value.C_FLOAT)
    assert owner == OWN_STRING
    return value.core_class(value.C_STRING)


@always_inline
@specialize.arg(0, 1)
def _recv_owned(name, owner, ctx):
    recv, klass = ctx
    return dispatch.owner_of(klass, name) == _core_owner(owner, klass)


@always_inline
@specialize.arg(2)
def _recv_operand(frame, at, i, ctx):
    return ctx[0]


@always_inline
def _itself(recv):
    return recv


@always_inline
def _negative_p(recv):
    return value.newbool(value.fix2int(recv) < 0)


@always_inline
def _ary_first(recv):
    if value.ary_len(recv) == 0:
        return value.Q_NIL
    return value.ary_at(recv, 0)


@always_inline
def _ary_last(recv):
    n = value.ary_len(recv)
    return value.Q_NIL if n == 0 else value.ary_at(recv, n - 1)


@always_inline
def _flo_abs(recv):
    d = value.float_val(recv)
    if d < 0.0:
        d = -d
    if d != 0.0:
        v = value.dbl2flonum(d)
        if v != value.Q_UNDEF:
            return v
    return value.Q_UNDEF


def _native0(name, answer, needs, owner):
    return Case(name, answer, argc=0, needs=needs, owner=owner, kind=TAKE)


ZERO_ARG_NATIVES = [
    _native0(TO_SYM, _itself, [SYMBOL_CLASS], OWN_SELF),
    _native0(TO_A, _itself, [PLAIN_ARRAY], OWN_ARRAY),
    _native0(NEGATIVE_P, _negative_p, [FIXNUM], OWN_INTEGER),
    _native0(FIRST, _ary_first, [PLAIN_ARRAY], OWN_ARRAY),
    _native0(LAST, _ary_last, [PLAIN_ARRAY], OWN_ARRAY),
    _native0(TO_I, _itself, [FIXNUM], OWN_INTEGER),
    _native0(TO_INT, _itself, [FIXNUM], OWN_INTEGER),
    _native0(ABS, _flo_abs, [FLONUM], OWN_FLOAT),
    _native0(TO_SYM, boot.str_intern, [PLAIN_STRING], OWN_STRING),
    _native0(ORD, boot.str_ord, [PLAIN_STRING], OWN_STRING),
]

_zero_arg_natives = make_case_table([Group([BASIC], ZERO_ARG_NATIVES)],
                                    value.Q_UNDEF, _recv_holds, _recv_owned,
                                    _recv_operand, helpers.object._as_is)


@always_inline
def zero_arg_native(recv, klass, mid):
    return _zero_arg_natives(mid, 0, None, None, 0, (recv, klass))

@unroll_safe
def invoke(frame, w_ci, w_block=None):
    if w_ci.blockarg:
        top = frame.sp - 1
        if top < 0:
            raise UnsupportedOperation(
                "call to '%s' passes a &block the stack does not hold"
                % symbols.name_of(w_ci.mid))
        w_block = _blockarg(frame, top)
    mid = w_ci.mid
    argc = w_ci.argc
    fcall = w_ci.fcall
    if mid == rubycall.REQUIRE_RELATIVE:
        rubycall.relative.path = frame.w_iseq.path
    recv_at = frame.sp - argc - 1
    if recv_at < 0:
        raise UnsupportedOperation(
            "call to '%s' with %d argument(s) underflows the stack"
            % (symbols.name_of(mid), argc))
    kw_splat = False
    if not w_ci.simple:
        if len(w_ci.kw_names) == 0 and not w_ci.kw_splat and not w_ci.splat:
            raise UnsupportedOperation(
                "call to '%s' passes arguments RPyYARV does not support"
                % symbols.name_of(mid))
        if w_ci.kw_splat:
            _kw_splat_hash(frame, recv_at + argc)
        if w_ci.splat:
            return _splat_invoke(frame, w_ci, recv_at, argc, w_block, mid, fcall)
        kw_splat = w_ci.kw_splat
        if kw_splat:
            at = recv_at + argc
            assert at >= 0
            if _empty_kw(frame.slots[at]):
                frame.pop()
                argc -= 1
                kw_splat = False
    rubycall.gc_stress_point()
    recv = frame.slots[recv_at]
    klass = value.class_of(recv)
    while mid == SEND or mid == SEND2 or mid == PUBLIC_SEND:
        klass = dispatch.site_class(w_ci, klass)
        public = mid == PUBLIC_SEND
        target = _send_target(frame, klass, mid, argc - len(w_ci.kw_names),
                              recv_at)
        if target == rubycall.NO_MID:
            break
        _shift_off(frame, recv_at)
        argc -= 1
        mid = target
        fcall = not public
    target_r = None
    if dispatch.refined.active:
        if dispatch.refined_name(mid):
            target_r = _site_target(frame, klass, mid)
        if target_r is None and _scope_sensitive(mid) and w_ci.simple \
                and _site_refinements(frame) is not None:
            return _scoped_invoke(frame, recv, recv_at, argc, mid, fcall,
                                  w_block, w_ci.blockarg)
    if target_r is not None:
        entry = target_r.entry
    else:
        entry = dispatch.site_lookup(w_ci, klass, mid)
        if entry is not None and dispatch.skips_send(entry, klass,
                                                     w_block is not None):
            entry = None
        if entry is None:
            r = dispatch.resident_entry(w_ci, klass, mid, not fcall,
                                        w_block is not None)
            if r is not None:
                return _call_entry(frame, r, recv, recv_at, argc, mid,
                                   w_block, w_ci.blockarg, w_ci.kw_names,
                                   kw_splat)
    if _protected_ok(frame, entry, fcall):
        fcall = True
    if entry is not None and (fcall or not (entry.private or entry.prot)):
        return _call_entry(frame, entry, recv, recv_at, argc, mid, w_block,
                           w_ci.blockarg, w_ci.kw_names, kw_splat)
    if target_r is not None:
        if not w_ci.simple:
            return _refined_kw_foreign(frame, w_ci, recv, recv_at, argc, mid,
                                       fcall, w_block, kw_splat)
        return _refined_invoke(frame, target_r, recv, recv_at, argc, mid,
                               fcall, w_block, w_ci.blockarg)
    klass = dispatch.site_class(w_ci, klass)
    if not w_ci.simple:
        return _kw_fallback(frame, w_ci, w_block, recv, recv_at, klass, mid,
                            argc, fcall, entry, kw_splat)
    return _simple_fallback(frame, w_ci, w_block, recv, recv_at, klass, mid,
                            argc, fcall, entry)


@unroll_safe
def _simple_fallback(frame, w_ci, w_block, recv, recv_at, klass, mid, argc,
                     fcall, entry):
    v = _native_send(frame, w_ci, w_block, recv, recv_at, klass, mid, argc,
                     fcall, entry)
    if v != value.Q_UNDEF:
        return v
    if entry is None:
        if w_block is None and not dispatch.site_declines_class(w_ci):
            v = _cruby_attr_send(frame, recv, recv_at, klass, mid, argc, fcall)
            if v != value.Q_UNDEF:
                return v
        v = _fallback_cases(mid, argc, w_ci, frame, recv_at,
                            (w_block, recv, klass))
        if v != value.Q_UNDEF:
            return v
        v = _method_missing(frame, klass, recv, recv_at, argc, mid, w_block,
                            w_ci.blockarg)
        if v != value.Q_UNDEF:
            return v
    public_only = entry is not None and not fcall
    if w_block is None and not debug.state.enabled:
        callee = _host_callee(klass, mid, entry)
        if callee is not None:
            ret = _callee_send(frame, recv, recv_at, callee, argc,
                               rubycall.callee_mode(not fcall, False))
        else:
            note_generic('', mid, recv, entry, None, False)
            ret = _host_send(frame, recv, recv_at, mid, argc, public_only)
        _check_block_error()
        return ret
    target = _block_callee(klass, mid, entry, w_block)
    if target is None:
        note_generic('', mid, recv, entry, w_block, w_ci.blockarg)
    args = copy_slots(frame, recv_at + 1, argc)
    _drop(frame, recv_at)
    if w_block is not None:
        if w_ci.blockarg:
            return _call_with_block(recv, mid, args, w_block, False, target)
        try:
            return _call_with_block(recv, mid, args, w_block, False, target)
        except block_mod.BlockBreak, e:
            if e.w_block is not w_block:
                raise
            return e.value
    debug.trace_enter(mid, args)
    ret = rubycall.call(recv, mid, args, public_only)
    _check_block_error()
    debug.trace_leave(mid, ret)
    return ret


@always_inline
def _answered(frame, recv_at, v):
    _drop(frame, recv_at)
    debug.count_native()
    return v


@unroll_safe
def _native_send(frame, w_ci, w_block, recv, recv_at, klass, mid, argc, fcall,
                 entry):
    if mid == USING and fcall and argc == 1 and w_block is None \
            and entry is None:
        v = _using(frame, recv, recv_at, klass)
        if v != value.Q_UNDEF:
            return v
    if mid == REFINE and fcall and argc == 1 and w_block is not None \
            and not w_ci.blockarg and w_block.kind == block_mod.KIND_ISEQ \
            and entry is None and _in_body_of(frame, recv) \
            and not boot.is_refinement(recv) \
            and dispatch.owner_of(klass, REFINE) == \
            value.core_class(value.C_MODULE):
        return _refine(frame, recv, recv_at, w_block)
    v = _send_cases(mid, argc, w_ci, frame, recv_at,
                    (w_ci, w_block, recv, klass, fcall, entry))
    if v != value.Q_UNDEF:
        return v
    if entry is None and argc == 1 and mid == ENC_FIND \
            and encodings.value != 0 and recv == encodings.value:
        v = _encoding_find(frame, recv, recv_at)
        if v != value.Q_UNDEF:
            return v
    if entry is None and argc == 0 and mid == helpers.LAST_MATCH \
            and regexp_class.value != 0 and recv == regexp_class.value:
        v = helpers.last_match0()
        return _answered(frame, recv_at, v)
    if entry is None and argc == 1 and mid == helpers.LAST_MATCH \
            and regexp_class.value != 0 and recv == regexp_class.value:
        v = helpers.last_match1(frame.slots[recv_at + 1])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 1 and mid == helpers.ESCAPE_HTML_MID \
            and recv == dispatch.const_at(value.core_class(value.C_OBJECT),
                                          CGI_CONST):
        v = helpers.cgi_escape_html(frame.slots[recv_at + 1])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 2 and mid == helpers.BYTESLICE:
        v = helpers.str_byteslice(recv, frame.slots[recv_at + 1],
                                  frame.slots[recv_at + 2])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 2 and mid == helpers.TR:
        v = helpers.str_tr(recv, frame.slots[recv_at + 1],
                           frame.slots[recv_at + 2])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 2 and w_block is None \
            and (mid == helpers.GSUB or mid == helpers.GSUB_BANG
                 or mid == helpers.SUB or mid == helpers.SUB_BANG):
        v = helpers.str_gsub2(recv, frame.slots[recv_at + 1],
                              frame.slots[recv_at + 2], mid)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and fcall and w_block is None and argc >= 2 \
            and argc - 1 <= boot.MAX_ARGC \
            and (mid == helpers.FORMAT_MID or mid == helpers.SPRINTF_MID):
        fmt = frame.slots[recv_at + 1]
        args = []
        i = 0
        while i < argc - 1:
            args.append(frame.slots[recv_at + 2 + i])
            i += 1
        v = helpers.kernel_format(recv, fmt, args, mid)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 1 and w_block is None \
            and mid == helpers.MATCH_MID:
        v = helpers.str_match(recv, frame.slots[recv_at + 1])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 2 and mid == helpers.ASET:
        v = helpers.hash_aset(recv, frame.slots[recv_at + 1],
                              frame.slots[recv_at + 2])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and argc == 3 and mid == helpers.ASET:
        v = helpers.ary_splice_set(recv, frame.slots[recv_at + 1],
                                   frame.slots[recv_at + 2],
                                   frame.slots[recv_at + 3])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and mid == BINDING and fcall and argc == 0 \
            and w_block is None \
            and dispatch.owner_of(klass, BINDING) == send_owners.binding:
        v = _binding_rpy(frame)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and mid == EVAL and fcall \
            and (argc == 1 or (argc == 3 \
                              and frame.slots[recv_at + 2] == value.Q_NIL)):
        v = _eval_rpy(frame, klass, recv, frame.slots[recv_at + 1])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and mid == EVAL and fcall and argc >= 1 \
            and (argc == 1 or frame.slots[recv_at + 2] == value.Q_NIL) \
            and dispatch.owner_of(klass, EVAL) == send_owners.eval \
            and not _is_toplevel(_cref_of(frame)):
        return _scoped_invoke(frame, recv, recv_at, argc, mid, fcall, w_block,
                              w_ci.blockarg)
    if entry is None and (mid == CLASS_EVAL or mid == MODULE_EVAL) and \
            w_block is None and argc >= 1 and argc <= 3 and \
            _eval_receiver(recv):
        v = _module_eval_rpy(frame, recv, frame.slots[recv_at + 1],
                             frame.slots[recv_at + 2] if argc >= 2
                             else value.Q_NIL,
                             frame.slots[recv_at + 3] if argc >= 3 else 0)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if mid == NEW and w_block is not None and entry is None and argc <= 1 \
            and w_block.kind == block_mod.KIND_ISEQ \
            and (recv == value.core_class(value.C_CLASS)
                 or (argc == 0
                     and recv == value.core_class(value.C_MODULE))) \
            and dispatch.owner_of(klass, NEW) == \
            value.core_class(value.C_CLASS):
        return _class_new_block(frame, recv, recv_at, argc, w_block,
                                w_ci.blockarg)
    if mid == NEW and w_block is not None and entry is None \
            and w_block.kind == block_mod.KIND_ISEQ \
            and send_owners.struct_class != 0 \
            and recv == send_owners.struct_class:
        return _class_new_block(frame, recv, recv_at, argc, w_block,
                                w_ci.blockarg)
    if mid == DEFINE and w_block is not None and entry is None \
            and w_block.kind == block_mod.KIND_ISEQ \
            and send_owners.data_class != 0 \
            and recv == send_owners.data_class:
        return _class_new_block(frame, recv, recv_at, argc, w_block,
                                w_ci.blockarg, DEFINE)
    if w_block is not None and entry is None:
        v = _eval_block(frame, klass, mid, recv, recv_at, argc, w_block,
                        w_ci.blockarg)
        if v != value.Q_UNDEF:
            return v
    if _is_attr_mid(mid) and argc > 0 and not value.is_immediate(recv) \
            and (dispatch.is_known_class(recv)
                 or dispatch.is_known_module(recv)):
        return _define_attrs(frame, mid, recv, recv_at, argc)
    if mid == DEFINE_METHOD and argc == 1 \
            and w_block is not None and w_block.kind == block_mod.KIND_ISEQ \
            and not frame.module_func \
            and _attr_name(frame.slots[recv_at + 1]) != '':
        return _define_bmethod(frame, mid, recv, recv_at, w_block,
                               frame.private_pragma)
    if mid == DEFINE_SINGLETON_METHOD and argc == 1 \
            and w_block is not None and w_block.kind == block_mod.KIND_ISEQ \
            and not value.is_immediate(recv) \
            and _attr_name(frame.slots[recv_at + 1]) != '':
        return _define_singleton_bmethod(frame, mid, recv, recv_at, w_block)
    if mid == DEFINE_METHOD and argc == 1 and frame.module_func \
            and _attr_name(frame.slots[recv_at + 1]) != '':
        return _define_bmethod_modfunc(frame, mid, recv, recv_at, w_block)
    if mid == BLOCK_GIVEN and fcall and argc == 0:
        _drop(frame, recv_at)
        return value.newbool(frame.block is not None)
    if (mid == METHOD_UNDERSCORE or mid == CALLEE_UNDERSCORE) \
            and fcall and argc == 0 and entry is None:
        _drop(frame, recv_at)
        debug.count_native()
        return _running_method(frame)
    if mid == BACKTRACE_PRIM and fcall and argc == 0:
        _drop(frame, recv_at)
        debug.count_native()
        return _backtrace()
    if mid == REQUIRE_PRIM and fcall and argc == 1:
        v = rubycall.hooks.require.from_cruby(frame.slots[recv_at + 1])
        _drop(frame, recv_at)
        return v
    if mid == ARRAY_LENGTH_PRIM and fcall and argc == 0 and value.is_array(recv):
        _drop(frame, recv_at)
        return value.int2fix(value.ary_len(recv))
    if mid == ARRAY_ENTRY_PRIM and fcall and argc == 1 and value.is_array(recv):
        index = frame.slots[recv_at + 1]
        if value.is_fixnum(index):
            i = value.fix2int(index)
            _drop(frame, recv_at)
            if 0 <= i < value.ary_len(recv):
                return value.ary_at(recv, i)
            return value.Q_NIL
    if mid == BSEARCH_SIGN_PRIM and fcall and argc == 1:
        result = frame.slots[recv_at + 1]
        if not value.is_fixnum(result):
            result = boot.bsearch_sign(result)
        _drop(frame, recv_at)
        return result
    if fcall and iteration.is_cursor_mid(mid):
        v = iteration.cursor_send(frame, recv_at, mid, argc)
        if v != value.Q_UNDEF:
            return v
    if (mid == BLOCK_ONLY_PRIM or mid == BLOCK_EACH_ONLY_PRIM) \
            and fcall and argc == 0:
        frame.block_only_pragma = dispatch.BLOCK_ONLY \
            if mid == BLOCK_ONLY_PRIM else dispatch.BLOCK_EACH_ONLY
        _drop(frame, recv_at)
        return value.Q_NIL
    if mid == PAIR_YIELD_PRIM and fcall and argc == 0:
        _drop(frame, recv_at)
        b = frame.block
        return value.newbool(b is not None and b.kind == block_mod.KIND_ISEQ
                             and not b.is_lambda and b.w_iseq is not None
                             and b.w_iseq.nparams + b.w_iseq.post_num > 1)
    if mid == R1_STATS_PRIM and fcall and argc == 0 and debug.coverage.enabled:
        _drop(frame, recv_at)
        return _r1_stats()
    if mid == R1_COLLECT_PRIM and fcall and argc == 0 and debug.coverage.enabled:
        _drop(frame, recv_at)
        return _r1_collect()
    if mid == DIR_UNDERSCORE and fcall and argc == 0:
        v = _dir_of(frame)
        if v != value.Q_UNDEF:
            _drop(frame, recv_at)
            return v
    if mid == NEW and helpers.ary_new_pristine(promote(recv)):
        if w_block is None:
            size = frame.slots[recv_at + 1] if argc >= 1 else value.Q_NIL
            fill = frame.slots[recv_at + 2] if argc == 2 else value.Q_NIL
            v = _array_new(size, fill, argc)
            if v != value.Q_UNDEF:
                _drop(frame, recv_at)
        else:
            v = _array_new_block(frame, recv_at, argc, w_block)
        if v != value.Q_UNDEF:
            debug.count_native()
            return v
    if w_block is not None and mid == NEW \
            and dispatch.is_known_class(recv):
        init = dispatch.lookup(promote(recv), INITIALIZE)
        if init is not None and init.kind == dispatch.KIND_ISEQ:
            return _new_with_block(frame, init, recv, recv_at, argc, w_block)
    if w_block is not None and entry is None and argc == 0 \
            and value.is_plain_array(recv) and value.ary_len(recv) == 0 \
            and dispatch.owner_of(klass, mid) == value.core_class(value.C_ARRAY):
        if mid == REVERSE_EACH:
            _drop(frame, recv_at)
            return recv
        if mid == INDEX:
            _drop(frame, recv_at)
            return value.Q_NIL
    if w_block is not None and mid == EACH_SLICE and argc == 1 and \
            entry is None and value.is_plain_array(recv) and \
            dispatch.owner_of(klass, EACH_SLICE) == \
            send_owners.array_each_slice:
        size = frame.slots[recv_at + 1]
        if value.is_fixnum(size) and value.fix2int(size) > 0:
            _drop(frame, recv_at)
            try:
                return _array_each_slice(recv, value.fix2int(size), w_block)
            except block_mod.BlockBreak, e:
                if e.w_block is not w_block:
                    raise
                return e.value
    if mid == PARAMETERS and argc == 0 and entry is None and w_block is None:
        v = _parameters_of(recv)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if mid == NEW and entry is None and w_block is None \
            and send_owners.struct_class != 0 \
            and dispatch.owner_of(promote(recv), INITIALIZE) == \
            send_owners.struct_class:
        v = _struct_new(frame, recv, recv_at, argc)
        if v != value.Q_UNDEF:
            debug.count_native()
            return v
    if w_block is not None and mid == STEP and entry is None \
            and (argc == 1 or argc == 2) and value.is_fixnum(recv) \
            and send_owners.integer_step != 0 \
            and dispatch.owner_of(klass, STEP) == send_owners.integer_step:
        limit = frame.slots[recv_at + 1]
        step = frame.slots[recv_at + 2] if argc == 2 else value.int2fix(1)
        if value.is_fixnum(limit) and value.is_fixnum(step) \
                and value.fix2int(step) != 0:
            _drop(frame, recv_at)
            try:
                return _integer_step(recv, limit, step, w_block)
            except block_mod.BlockBreak, e:
                if e.w_block is not w_block:
                    raise
                return e.value
    if w_block is not None and mid == EACH_WITH_INDEX and argc == 0 and \
            entry is None and value.is_plain_array(recv) and \
            dispatch.owner_of(klass, EACH_WITH_INDEX) == \
            send_owners.array_each_with_index:
        _drop(frame, recv_at)
        try:
            return _array_each_with_index(recv, w_block)
        except block_mod.BlockBreak, e:
            if e.w_block is not w_block:
                raise
            return e.value
    if entry is None and w_block is None and not value.is_immediate(recv) \
            and value.heap_type(recv) == value.T_STRUCT:
        writer = _is_setter(mid)
        if (argc == 1 and writer) or (argc == 0 and not writer):
            index = dispatch.struct_member_index(klass, mid)
            if index >= 0:
                if argc == 0 and index < value.struct_len(recv):
                    _drop(frame, recv_at)
                    return value.struct_at(recv, index)
                elif not value.heap_frozen(recv):
                    out = frame.slots[recv_at + 1]
                    boot.struct_set(recv, index, out)
                    _drop(frame, recv_at)
                    return out
    if proxy.value != 0 and recv == proxy.value:
        return _block_send(frame, mid, recv_at, argc, frame.block,
                           passed=w_block)
    if _is_proxy_call(mid) or mid == ARITY or mid == LAMBDA_P:
        w_own = _proc_block_of(recv)
        if w_own is not None:
            return _block_send(frame, mid, recv_at, argc, w_own,
                               passed=w_block)
    if w_block is not None and entry is None and fcall and argc == 0 \
            and not w_ci.blockarg \
            and (mid == CORE_LAMBDA or mid == KERNEL_PROC) \
            and w_block.kind == block_mod.KIND_ISEQ \
            and helpers.modules.kernel != 0 \
            and dispatch.owner_of(klass, mid) == helpers.modules.kernel:
        _drop(frame, recv_at)
        debug.count_native()
        if mid == CORE_LAMBDA:
            return _to_proc(block_mod.W_Block(
                w_block.w_iseq, w_block.frame, w_block.outer, is_lambda=True))
        return _to_proc(w_block)
    if mid == MODULE_FUNCTION and fcall \
            and (_in_body_of(frame, recv)
                 or (argc > 0 and dispatch.is_known_module(recv))):
        return _module_function(frame, recv, recv_at, argc)
    if mid == PRIVATE_CLASS_METHOD and argc > 0 \
            and (dispatch.is_known_class(recv)
                 or dispatch.is_known_module(recv)):
        return _private_class_method(frame, recv, recv_at, argc)
    if (mid == PRIVATE or mid == PUBLIC or mid == PROTECTED) \
            and fcall and argc == 0 and _in_body_of(frame, recv):
        return _visibility_pragma(frame, mid, recv, recv_at)
    if (mid == PRIVATE or mid == PUBLIC or mid == PROTECTED) \
            and fcall and argc > 0 \
            and (dispatch.is_known_class(recv)
                 or dispatch.is_known_module(recv)):
        return _visibility_names(frame, mid, recv, recv_at, argc)
    if mid == RUBY2_KEYWORDS and fcall and argc == 1:
        owner = recv
        if value.is_immediate(recv) or not _is_class_or_module(recv):
            owner = value.core_class(value.C_OBJECT) \
                if _is_toplevel(frame.cref) \
                else 0
        if owner != 0:
            v = _ruby2_keywords(frame, owner, recv_at)
            if v != value.Q_UNDEF:
                return v
    if mid == CORE_ALIAS or mid == CORE_UNDEF:
        return _core_method(frame, mid, recv, recv_at, argc)
    if mid == ALIAS_METHOD and argc == 2 and entry is None \
            and not value.is_immediate(recv) and boot.is_class(recv) \
            and dispatch.owner_of(klass, mid) == \
            value.core_class(value.C_MODULE):
        return _alias_method(frame, recv, recv_at)
    if vm_core.value != 0 and recv == vm_core.value \
            and (mid == vm_core.merge_in_place or mid == HASH_MERGE_PTR) \
            and argc >= 1 and (argc & 1) == 1 \
            and value.is_plain_hash(frame.slots[recv_at + 1]):
        if mid != vm_core.merge_in_place:
            frame.slots[recv_at + 1] = rubycall.call1(
                recv, HASH_MERGE_PTR, frame.slots[recv_at + 1])
        h = frame.slots[recv_at + 1]
        i = 0
        while i < argc - 1:
            rubycall.hash_aset(h, frame.slots[recv_at + 2 + i],
                               frame.slots[recv_at + 3 + i])
            i += 2
        return _answered(frame, recv_at, h)
    if vm_core.value != 0 and recv == vm_core.value \
            and mid != HASH_MERGE_PTR and mid != HASH_MERGE_KWD \
            and mid != HASH_MERGE_BANG_PTR and mid != HASH_MERGE_BANG_KWD \
            and mid != HASH_COERCE:
        if mid == CORE_GVAR_ALIAS and argc == 2:
            boot.alias_variable(frame.slots[recv_at + 1],
                                frame.slots[recv_at + 2])
            _drop(frame, recv_at)
            debug.count_native()
            return value.Q_NIL
        if mid == CORE_LAMBDA and w_block is not None \
                and w_block.kind == block_mod.KIND_ISEQ:
            _drop(frame, recv_at)
            debug.count_native()
            return _to_proc(block_mod.W_Block(
                w_block.w_iseq, w_block.frame, w_block.outer,
                is_lambda=True))
        raise UnsupportedOperation(
            "RubyVM::FrozenCore#%s is not supported"
            % symbols.name_of(mid))
    return value.Q_UNDEF


@unroll_safe
def _method_missing(frame, klass, recv, recv_at, argc, mid, w_block,
                    blockarg):
    if dispatch.owner_of(klass, mid) != value.Q_NIL:
        return value.Q_UNDEF
    mm = dispatch.lookup(klass, METHOD_MISSING)
    if mm is None or mm.kind != dispatch.KIND_ISEQ:
        return value.Q_UNDEF
    args = [0] * (argc + 1)
    args[0] = rubycall.sym_value(mid)
    i = 0
    while i < argc:
        args[i + 1] = frame.slots[recv_at + 1 + i]
        i += 1
    return _call_entry(frame, mm, recv, recv_at, args, METHOD_MISSING,
                       w_block, blockarg)


def _protected_ok(frame, entry, fcall):
    if fcall or entry is None or not entry.prot:
        return False
    return dispatch.kind_of(promote(value.class_of(frame.self_val)),
                            entry.shown_by) == 1


@elidable
def _is_setter(mid):
    return symbols.name_of(mid).endswith('=')


def _evals_with_args(mid):
    return mid == INSTANCE_EXEC or mid == CLASS_EXEC or mid == MODULE_EXEC


def _evals_with_self(mid):
    return mid == INSTANCE_EVAL or mid == CLASS_EVAL or mid == MODULE_EVAL


def _eval_owner(mid):
    if mid == INSTANCE_EVAL or mid == INSTANCE_EXEC:
        return value.core_class(value.C_BASIC_OBJECT)
    return value.core_class(value.C_MODULE)


@specialize.argtype(5)
def _eval_block(frame, klass, mid, recv, recv_at, args, w_block, blockarg):
    if _evals_with_args(mid):
        given = _arg_list(frame, args, recv_at)
    elif _evals_with_self(mid) and _count(args) == 0:
        given = [recv]
    else:
        return value.Q_UNDEF
    owner = _eval_owner(mid)
    if w_block.kind != block_mod.KIND_ISEQ \
            or dispatch.owner_of(klass, mid) != owner:
        return value.Q_UNDEF
    if owner == value.core_class(value.C_MODULE):
        if not _eval_receiver(recv):
            return value.Q_UNDEF
    elif not helpers.instance_eval_pristine(mid):
        return value.Q_UNDEF
    return _exec_as(frame, recv, recv_at, given,
                    _eval_cref(mid, recv, w_block), w_block, blockarg)


def _is_attr_mid(mid):
    return (mid == ATTR_READER or mid == ATTR_WRITER
            or mid == ATTR_ACCESSOR)


class _MethodClasses(object):
    _immutable_fields_ = ['method?', 'unbound?']

    def __init__(self):
        self.method = 0
        self.unbound = 0


method_classes = _MethodClasses()


class _SendOwners(object):
    _immutable_fields_ = ['kernel?', 'basic?', 'array_each_slice?',
                          'array_each_with_index?', 'integer_step?',
                          'struct_class?', 'data_class?', 'comparable?',
                          'string_unpack1?', 'array_pack?']

    def __init__(self):
        self.kernel = 0
        self.basic = 0
        self.eval = 0
        self.binding = 0
        self.array_each_slice = 0
        self.array_each_with_index = 0
        self.integer_step = 0
        self.struct_class = 0
        self.data_class = 0
        self.comparable = 0
        self.string_unpack1 = 0
        self.array_pack = 0


send_owners = _SendOwners()


def _send_target(frame, klass, mid, argc, recv_at):
    if argc < 1:
        return rubycall.NO_MID
    return _send_target_of(klass, mid, frame.slots[recv_at + 1])


def _send_target_of(klass, mid, name):
    if mid == SEND:
        if not helpers.kernel_send_pristine():
            return rubycall.NO_MID
        owner = send_owners.kernel
    elif mid == PUBLIC_SEND:
        if not helpers.kernel_public_send_pristine():
            return rubycall.NO_MID
        owner = send_owners.kernel
    else:
        if not helpers.basic_send_pristine():
            return rubycall.NO_MID
        owner = send_owners.basic
    if owner == 0 or dispatch.owner_of(klass, mid) != owner:
        return rubycall.NO_MID
    if dispatch.lookup(klass, mid) is not None:
        return rubycall.NO_MID
    return _name_mid(name)


def _name_mid(v):
    if (v & value.SYMBOL_MASK) == value.SYMBOL_FLAG:
        v = promote(v)
        mid = _static_sym_cached(v)
        if mid == rubycall.NO_MID:
            mid = _static_sym_fill(v)
        return promote(mid)
    return _dynamic_name_mid(v)


class _StaticSyms(object):
    def __init__(self):
        self.tab = {}


static_syms = _StaticSyms()


@elidable
def _static_sym_cached(v):
    return static_syms.tab.get(v, rubycall.NO_MID)


@dont_look_inside
def _static_sym_fill(v):
    mid = symbols.intern(boot.sym_of(v))
    static_syms.tab[v] = mid
    return mid


@dont_look_inside
def _dynamic_name_mid(v):
    if boot.is_symbol(v):
        return symbols.intern(boot.sym_of(v))
    if not value.is_immediate(v) and boot.is_string(v):
        return symbols.intern(boot.str_of(v))
    return rubycall.NO_MID


@unroll_safe
def _shift_off(frame, recv_at):
    i = recv_at + 1
    assert i >= 0
    while i < frame.sp - 1:
        frame.slots[i] = frame.slots[i + 1]
        i += 1
    frame.pop()


@always_inline
def _reg_or_str_match_p(recv, arg):
    if regexp_class.value != 0 and not value.is_immediate(recv) \
            and value.class_of(recv) == regexp_class.value:
        return helpers.reg_match_p(recv, arg, regexp_class.value)
    return helpers.str_match_p(recv, arg)


@always_inline
def _identity_op(recv, arg, mid):
    if not helpers.identity_send(recv, mid):
        return value.Q_UNDEF
    same = recv == arg
    if mid == helpers.NEQ:
        same = not same
    return value.newbool(same)


def _binary(name, answer, named=False):
    return Case(name, answer, argc=1, kind=TAKE, named=named)


BINARY_NATIVES = [
    _binary(helpers.EQQ, helpers.int_eqq),
    _binary(helpers.EQQ, helpers.sym_eqq),
    _binary(helpers.EQQ, helpers.str_eqq),
    _binary(helpers.EQQ, helpers.reg_eqq),
    _binary(helpers.EQQ, helpers.mod_eqq),
    _binary(MATCH, helpers.str_eq_tilde),
    _binary(helpers.KIND_OF_P, helpers.kind_of, True),
    _binary(helpers.IS_A_P, helpers.kind_of, True),
    _binary(helpers.INSTANCE_OF_P, helpers.instance_of),
    _binary(helpers.INCLUDE_P, helpers.range_include, True),
    _binary(helpers.COVER_P, helpers.range_include, True),
    _binary(helpers.MEMBER_P, helpers.range_include, True),
    _binary(helpers.INCLUDE_P, helpers.str_include),
    _binary(helpers.START_WITH_P, helpers.str_start_with),
    _binary(helpers.XOR, helpers.xor),
    _binary(helpers.RSHIFT, helpers.rshift),
    _binary(helpers.LTLT, helpers.lshift),
    _binary(helpers.CASECMP, helpers.str_casecmp),
    _binary(helpers.INDEX_MID, helpers.str_index),
    _binary(helpers.MATCH_P, _reg_or_str_match_p),
    _binary(helpers.END_WITH_P, helpers.str_end_with),
    _binary(helpers.PUSH_MID, helpers.ary_push_one),
    _binary(helpers.UNSHIFT_MID, helpers.ary_unshift1),
    _binary(helpers.ROTATE_BANG, helpers.ary_rotate_bang),
    _binary(helpers.SKIP_MID, helpers.ss_skip),
    _binary(helpers.POS_SET, helpers.ss_set_pos),
    _binary(helpers.SPACESHIP, helpers.spaceship),
    _binary(helpers.DIV_WORD, helpers.int_div_word),
    _binary(helpers.AREF, helpers.hash_aref),
    _binary(helpers.AREF, helpers.int_bitref),
    _binary(helpers.AREF, helpers.ary_sub_aref),
    _binary(helpers.SQRT, helpers.math_sqrt),
    _binary(helpers.COS, helpers.math_cos),
    _binary(helpers.POW, helpers.int_pow),
    _binary(helpers.POW, helpers.flt_pow),
    _binary(helpers.RESPOND_TO_P, helpers.responds_to),
    _binary(helpers.EQ, _identity_op, True),
    _binary(helpers.NEQ, _identity_op, True),
    _binary(helpers.EQUAL_P, _identity_op, True),
]

_binary_natives = helpers.object.value_table([Group([], BINARY_NATIVES)])


def _native_binop(recv, arg, mid):
    return _binary_natives(mid, 1, None, None, 0, (recv, arg))


def _cruby_attr_send(frame, recv, recv_at, klass, mid, argc, fcall):
    if argc > 2 or helpers.bops.disabled or debug.state.enabled:
        return value.Q_UNDEF
    got = dispatch.cruby_attr(klass, mid)
    if got <= dispatch.NATIVE_BASE:
        n = dispatch.NATIVE_BASE - got
        if n & 1 and not fcall:
            return value.Q_UNDEF
        if n & 2 and not fcall and dispatch.kind_of(
                promote(value.class_of(frame.self_val)),
                dispatch.owner_of(klass, mid)) != 1:
            return value.Q_UNDEF
        v = natives.call_from_send(
            n >> 2, recv, argc,
            frame.slots[recv_at + 1] if argc > 0 else 0,
            frame.slots[recv_at + 2] if argc > 1 else 0)
        if v != value.Q_UNDEF:
            _drop(frame, recv_at)
            debug.count_native()
        elif n >> 2 == natives.HASH_AREF and argc == 1:
            v = hash_default.aref_tail(frame, recv_at, recv,
                                       frame.slots[recv_at + 1], v)
        return v
    if argc > 1 or value.is_immediate(recv):
        return value.Q_UNDEF
    if got == dispatch.ATTR_NONE or argc != (got & 1) \
            or (got & 2 and not fcall):
        return value.Q_UNDEF
    ivar = got >> 2
    debug.count_native()
    if argc == 0:
        _drop(frame, recv_at)
        return objects.ivar_get(recv, ivar)
    v = frame.slots[recv_at + 1]
    objects.ivar_set(recv, ivar, v)
    _drop(frame, recv_at)
    return v


@specialize.argtype(0)
def _count(args):
    if isinstance(args, int):
        return args
    return len(args)


@specialize.argtype(1)
def _arg(frame, args, recv_at, i):
    if isinstance(args, int):
        return frame.slots[recv_at + 1 + i]
    return args[i]


@always_inline
@specialize.argtype(1)
@unroll_safe
def _arg_list(frame, args, recv_at):
    if not isinstance(args, int):
        return args
    given = [0] * args
    i = 0
    while i < args:
        given[i] = frame.slots[recv_at + 1 + i]
        i += 1
    return given


@always_inline
@specialize.argtype(4)
def _call_entry(frame, entry, recv, recv_at, args, mid, w_block, blockarg,
                kw_names=NO_KEYWORDS, kw_splat=False):
    if entry.kind != dispatch.KIND_ISEQ:
        return _attr_send(frame, entry, recv, recv_at, args, w_block,
                          kw_names, kw_splat)
    if w_block is None or blockarg:
        return _enter(frame, entry, recv, recv_at, args, mid, w_block,
                      kw_names, kw_splat)
    try:
        return _enter(frame, entry, recv, recv_at, args, mid, w_block,
                      kw_names, kw_splat)
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
        return e.value


@specialize.argtype(4)
@unroll_safe
def _attr_send(frame, entry, recv, recv_at, args, w_block=None,
               kw_names=NO_KEYWORDS, kw_splat=False):
    argc = _count(args)
    if entry.kind == dispatch.KIND_BMETHOD:
        given = _arg_list(frame, args, recv_at)
        debug.count_native()
        return _run_bmethod(entry, recv, given, kw_names, kw_splat, w_block,
                            frame, recv_at)
    if entry.kind == dispatch.KIND_ATTR_READER:
        if argc != 0:
            _arity_error(argc, 0, 0)
        _drop(frame, recv_at)
        debug.count_native()
        return objects.ivar_get(recv, entry.ivar)
    if argc != 1:
        _arity_error(argc, 1, 1)
    v = _arg(frame, args, recv_at, 0)
    objects.ivar_set(recv, entry.ivar, v)
    return _answered(frame, recv_at, v)


@dont_look_inside
def _parameters_of(recv):
    w_block = _proc_block_of(recv)
    if w_block is not None:
        if w_block.w_iseq is None:
            return value.Q_UNDEF
        return _iseq_parameters(w_block.w_iseq, not w_block.is_lambda)
    if value.is_immediate(recv):
        return value.Q_UNDEF
    klass = value.class_of(recv)
    if klass != method_classes.method and klass != method_classes.unbound:
        return value.Q_UNDEF
    if rubycall.call0(recv, SOURCE_LOCATION) != value.Q_NIL:
        return value.Q_UNDEF
    owner = rubycall.call0(recv, OWNER)
    sym = rubycall.call0(recv, helpers.NAME)
    if value.is_immediate(owner) \
            or value.class_of(sym) != value.core_class(value.C_SYMBOL):
        return value.Q_UNDEF
    entry = dispatch.lookup_owned(owner, symbols.intern(boot.sym_of(sym)))
    if entry is None:
        return value.Q_UNDEF
    if entry.kind == dispatch.KIND_BMETHOD and entry.w_block is not None:
        if entry.w_block.w_iseq is None:
            return value.Q_UNDEF
        return _iseq_parameters(entry.w_block.w_iseq, False)
    if entry.kind != dispatch.KIND_ISEQ or entry.w_iseq is None:
        return value.Q_UNDEF
    return _iseq_parameters(entry.w_iseq, False)


@unroll_safe
def _struct_new(frame, recv, recv_at, argc):
    n = dispatch.struct_arity(promote(recv))
    if n < 0 or argc > n:
        return value.Q_UNDEF
    obj = boot.struct_alloc(recv)
    if obj == value.Q_UNDEF:
        return value.Q_UNDEF
    frame.slots[recv_at] = obj
    i = 0
    while i < argc:
        boot.struct_set(obj, i, frame.slots[recv_at + 1 + i])
        i += 1
    _drop(frame, recv_at)
    return obj


def _new_with_block(frame, entry, klass, recv_at, argc, w_block):
    obj = objects.alloc(klass)
    if obj == 0:
        return value.Q_UNDEF
    frame.slots[recv_at] = obj
    _enter(frame, entry, obj, recv_at, argc, INITIALIZE, w_block)
    return obj


@unroll_safe
def _kw_splat_hash(frame, at):
    assert at >= 0
    v = frame.slots[at]
    if v == value.Q_NIL or (not value.is_immediate(v) and _is_hash(v)):
        return
    frame.slots[at] = rubycall.to_hash_type(v)


@dont_look_inside
def _is_hash(v):
    return boot.is_hash(v)


@dont_look_inside
def _empty_kw(v):
    if v == value.Q_NIL:
        return True
    return not value.is_immediate(v) and _is_hash(v) \
        and boot.hash_empty_p(v) != 0


def _makes_class(recv, mid):
    if mid == NEW:
        return send_owners.struct_class != 0 \
            and recv == send_owners.struct_class
    if mid == DEFINE:
        return send_owners.data_class != 0 and recv == send_owners.data_class
    return False


@unroll_safe
def _kw_fallback(frame, w_ci, w_block, recv, recv_at, klass, mid, argc,
                 fcall, entry, kw_splat):
    if entry is None and w_block is None and argc == 2 and mid == UNPACK1 \
            and len(w_ci.kw_names) == 1 and w_ci.kw_names[0] == OFFSET \
            and send_owners.string_unpack1 != 0 \
            and dispatch.owner_of(klass, UNPACK1) == \
            send_owners.string_unpack1:
        v = boot.unpack1_double(recv, frame.slots[recv_at + 1],
                                frame.slots[recv_at + 2])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if entry is None and w_block is None and argc == 2 \
            and mid == helpers.PACK \
            and len(w_ci.kw_names) == 1 and w_ci.kw_names[0] == BUFFER \
            and send_owners.array_pack != 0 \
            and dispatch.owner_of(klass, helpers.PACK) == \
            send_owners.array_pack:
        v = boot.pack_double_into(recv, frame.slots[recv_at + 1],
                                  frame.slots[recv_at + 2])
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if proxy.value != 0 and recv == proxy.value:
        return _block_send(frame, mid, recv_at, argc, frame.block,
                           w_ci.kw_names, kw_splat, w_block)
    if _is_proxy_call(mid):
        w_own = _proc_block_of(recv)
        if w_own is not None:
            return _block_send(frame, mid, recv_at, argc, w_own,
                               w_ci.kw_names, kw_splat, w_block)
    kw_names = w_ci.kw_names
    nkw = len(kw_names)
    base = recv_at + 1
    n = argc - nkw
    assert base >= 0
    assert n >= 0
    pass_kw = kw_splat or nkw > 0
    if nkw > 0:
        rubycall.ensure_rid(mid)
        i = 0
        while i < nkw:
            rubycall.sym_value(kw_names[i])
            i += 1
        h = rubycall.hash_new(nkw)
        i = 0
        while i < nkw:
            rubycall.hash_aset(h, rubycall.sym_value(kw_names[i]),
                               frame.slots[base + n + i])
            i += 1
        frame.slots[base + n] = h
        argc = n + 1
    if w_block is None:
        public_only = entry is not None and not fcall
        callee = _host_callee(klass, mid, entry)
        if callee is not None:
            ret = _callee_send(frame, recv, recv_at, callee, argc,
                               rubycall.callee_mode(not fcall, pass_kw))
        elif pass_kw:
            note_generic('kw', mid, recv, entry, None, False)
            ret = _host_send_kw(frame, recv, recv_at, mid, argc, public_only)
        else:
            note_generic('', mid, recv, entry, None, False)
            ret = _host_send(frame, recv, recv_at, mid, argc, public_only)
        _check_block_error()
        return ret
    target = _block_callee(klass, mid, entry, w_block)
    if target is None:
        note_generic('kw' if pass_kw else '', mid, recv, entry, w_block,
                     w_ci.blockarg)
    args = copy_slots(frame, base, argc)
    _drop(frame, recv_at)
    if entry is None and not w_ci.blockarg \
            and w_block.kind == block_mod.KIND_ISEQ \
            and _makes_class(recv, mid):
        if pass_kw:
            made = rubycall.call_kw(recv, mid, args)
        else:
            made = rubycall.call(recv, mid, args)
        return _exec_on_made(frame, made, w_block, False)
    if w_ci.blockarg:
        return _call_with_block(recv, mid, args, w_block, pass_kw, target)
    try:
        return _call_with_block(recv, mid, args, w_block, pass_kw, target)
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
        return e.value


@dont_look_inside
def _ary_len(v):
    if value.is_immediate(v) or not boot.is_array(v):
        raise UnsupportedOperation('a *splat argument is not an Array')
    return boot.ary_len(v)


@dont_look_inside
def _ary_entry(ary, i):
    return boot.ary_entry(ary, i)


@unroll_safe
def _splat_trailing(frame, args, at, npos, trailing):
    i = 0
    while i < trailing:
        j = at + npos + i
        assert j >= 0
        args.append(frame.slots[j])
        i += 1
    return args


def _splat_args(frame, at, npos, trailing):
    args = _splat_list(frame, at, npos, trailing)
    if not we_are_jitted():
        frame.splat_args = args
    return args


@unroll_safe
def _splat_list(frame, at, npos, trailing):
    assert at >= 0
    args = []
    i = 0
    while i < npos - 1:
        j = at + i
        assert j >= 0
        args.append(frame.slots[j])
        i += 1
    splat_at = at + npos - 1
    assert splat_at >= 0
    ary = frame.slots[splat_at]
    base = frame.w_iseq.forward_base
    if window_holds(ary, base):
        spread_window(frame, base, ary, args)
        return _splat_trailing(frame, args, at, npos, trailing)
    if value.is_plain_array(ary):
        n = promote(value.ary_len(ary))
        i = 0
        while i < n:
            args.append(value.ary_at(ary, i))
            i += 1
        return _splat_trailing(frame, args, at, npos, trailing)
    n = promote(_ary_len(ary))
    i = 0
    while i < n:
        args.append(_ary_entry(ary, i))
        i += 1
    i = 0
    while i < trailing:
        j = at + npos + i
        assert j >= 0
        args.append(frame.slots[j])
        i += 1
    return args


def _splat_kw(args, kw_splat, trailing):
    if kw_splat or trailing != 0 or len(args) == 0:
        return kw_splat
    return boot.kw_hash_p(args[len(args) - 1])


@unroll_safe
def _splat_invoke(frame, w_ci, recv_at, argc, w_block, mid, fcall):
    assert recv_at >= 0
    kw_names = w_ci.kw_names
    nkw = len(kw_names)
    trailing = 1 if w_ci.kw_splat else nkw
    args = _splat_args(frame, recv_at + 1, argc - trailing, trailing)
    kw_splat = _splat_kw(args, w_ci.kw_splat, trailing)
    if kw_splat and len(args) > 0 and _empty_kw(args[len(args) - 1]):
        args.pop()
        kw_splat = False
        trailing = 0
    rubycall.gc_stress_point()
    recv = frame.slots[recv_at]
    klass = value.class_of(recv)
    while mid == SEND or mid == SEND2 or mid == PUBLIC_SEND:
        klass = promote(klass)
        public = mid == PUBLIC_SEND
        if len(args) - trailing < 1:
            break
        target = _send_target_of(klass, mid, args[0])
        if target == rubycall.NO_MID:
            break
        args = args[1:]
        mid = target
        fcall = not public
    target_r = None
    if dispatch.refined_name(mid):
        target_r = _site_target(frame, klass, mid)
    if target_r is not None:
        entry = target_r.entry
    else:
        entry = dispatch.site_lookup(w_ci, klass, mid)
        if entry is not None and dispatch.skips_send(entry, klass,
                                                     w_block is not None):
            entry = None
        if entry is None:
            r = dispatch.resident_entry(w_ci, klass, mid, not fcall,
                                        w_block is not None)
            if r is not None:
                return _call_entry(frame, r, recv, recv_at, args, mid,
                                   w_block, w_ci.blockarg, kw_names, kw_splat)
    if _protected_ok(frame, entry, fcall):
        fcall = True
    if entry is not None and (fcall or not (entry.private or entry.prot)):
        return _call_entry(frame, entry, recv, recv_at, args, mid, w_block,
                           w_ci.blockarg, kw_names, kw_splat)
    if target_r is not None:
        if nkw > 0:
            args = _kw_to_positional(args, kw_names)
        _drop(frame, recv_at)
        return _refined_foreign(frame, recv, mid, args, w_block,
                                w_ci.blockarg, fcall, kw_splat or nkw > 0)
    klass = promote(klass)
    if proxy.value != 0 and recv == proxy.value:
        return _block_send_args(mid, frame.block, args, kw_names,
                                kw_splat, w_block, frame, recv_at)
    if _is_proxy_call(mid):
        w_proc = _proc_block_of(recv)
        if w_proc is not None:
            return _block_send_args(mid, w_proc, args, kw_names, kw_splat,
                                    w_block, frame, recv_at)
    pass_kw = kw_splat or nkw > 0
    if w_block is not None and entry is None and not pass_kw:
        v = _eval_block(frame, klass, mid, recv, recv_at, args, w_block,
                        w_ci.blockarg)
        if v != value.Q_UNDEF:
            return v
    if debug.coverage.enabled:
        reason = 'splat block' if w_block is not None else 'splat'
        if _host_callee(klass, mid, entry) is None:
            reason += ' (unresolvable)'
        debug.count_decline(reason, mid, recv)
    if nkw > 0:
        rubycall.ensure_rid(mid)
        args = _kw_to_positional(args, kw_names)
    _drop(frame, recv_at)
    if w_block is not None:
        if w_ci.blockarg:
            return _call_with_block(recv, mid, args, w_block, pass_kw)
        try:
            return _call_with_block(recv, mid, args, w_block, pass_kw)
        except block_mod.BlockBreak, e:
            if e.w_block is not w_block:
                raise
            return e.value
    public_only = entry is not None and not fcall
    if pass_kw:
        ret = rubycall.call_kw(recv, mid, args, public_only)
    else:
        ret = rubycall.call(recv, mid, args, public_only)
    _check_block_error()
    return ret


@always_inline
def _leaf_ready(recv):
    return not debug.state.enabled and not threading.promotion.active


@always_inline
def _leaf_settable(recv):
    return not value.is_immediate(recv) and not value.heap_frozen(recv)


_leaf_admits, _leaf_answer, _leaf_holds = make_leaf_callee(
    value.Q_NIL, _leaf_ready, objects.ivar_get, _leaf_settable,
    objects.ivar_set, value.is_true)


@specialize.argtype(4)
@unroll_safe
def _enter(frame, entry, recv, recv_at, args, mid, w_block=None,
           kw_names=NO_KEYWORDS, kw_splat=False):
    callee_iseq = promote(entry.w_iseq)
    kind = callee_iseq.leaf_kind
    if isinstance(args, int) and kind != LEAF_NONE and \
            len(kw_names) == 0 and not kw_splat and \
            args == callee_iseq.nparams and _leaf_admits(kind, recv):
        first = frame.slots[recv_at + 1] if args > 0 else value.Q_NIL
        v = _leaf_answer(kind, callee_iseq.leaf_operand, callee_iseq.consts,
                         recv, first)
        if _leaf_holds(kind, v):
            _drop(frame, recv_at)
            debug.count_native()
            return v
    callee = Frame(callee_iseq, recv, None, entry)
    callee.block = w_block
    pc = 0
    argc = _count(args)
    if callee_iseq.simple_params and len(kw_names) == 0 and not kw_splat:
        if argc != callee_iseq.nparams:
            _arity_error(argc, callee_iseq.nparams, callee_iseq.nparams)
        i = 0
        while i < argc:
            callee.local_set(i, _arg(frame, args, recv_at, i))
            i += 1
    else:
        _refuse_iseq(callee_iseq, mid)
        pc = setup_params(callee_iseq, callee, _arg_list(frame, args, recv_at),
                          False, kw_names, kw_splat)
    _drop(frame, recv_at)
    debug.count_native()
    if not debug.state.enabled:
        return execute(callee_iseq, callee, pc)
    traced = _arg_list(frame, args, recv_at) if not isinstance(args, int) \
        else _locals(callee, argc)
    debug.trace_enter(mid, traced)
    ret = execute(callee_iseq, callee, pc)
    debug.trace_leave(mid, ret)
    return ret


@unroll_safe
def _locals(callee, argc):
    args = []
    i = 0
    while i < argc:
        args.append(callee.local_get(i))
        i += 1
    return args


def _site_refinements(frame):
    return promote(_cref_of(frame).refinements)


def _site_target(frame, klass, mid):
    refs = _site_refinements(frame)
    if refs is None:
        return None
    return dispatch.refined_lookup(klass, mid, refs)


_SCOPE_SENSITIVE = {}
for _mid in [RESPOND_TO, METHOD_M, PUBLIC_METHOD, INSTANCE_METHOD,
             PUBLIC_INSTANCE_METHOD, SEND, SEND2, PUBLIC_SEND, USED_MODULES,
             USED_REFINEMENTS]:
    _SCOPE_SENSITIVE[_mid] = None


@elidable
def _scope_sensitive(mid):
    return mid in _SCOPE_SENSITIVE


@unroll_safe
def _refined_invoke(frame, target, recv, recv_at, argc, mid, fcall, w_block,
                    blockarg):
    entry = target.entry
    if entry is not None:
        if _protected_ok(frame, entry, fcall):
            fcall = True
        if fcall or not (entry.private or entry.prot):
            return _call_entry(frame, entry, recv, recv_at, argc, mid,
                               w_block, blockarg)
    args = _arg_list(frame, argc, recv_at)
    _drop(frame, recv_at)
    return _refined_foreign(frame, recv, mid, args, w_block, blockarg, fcall,
                            False)


@unroll_safe
def _refined_kw_foreign(frame, w_ci, recv, recv_at, argc, mid, fcall,
                        w_block, kw_splat):
    kw_names = w_ci.kw_names
    nkw = len(kw_names)
    n = argc - nkw
    base = recv_at + 1
    assert base >= 0
    assert n >= 0
    args = []
    i = 0
    while i < n:
        args.append(frame.slots[base + i])
        i += 1
    if nkw > 0:
        rubycall.rid(mid)
        i = 0
        while i < nkw:
            rubycall.sym_value(kw_names[i])
            i += 1
        h = rubycall.hash_new(nkw)
        i = 0
        while i < nkw:
            rubycall.hash_aset(h, rubycall.sym_value(kw_names[i]),
                               frame.slots[base + n + i])
            i += 1
        args.append(h)
    _drop(frame, recv_at)
    return _refined_foreign(frame, recv, mid, args, w_block, w_ci.blockarg,
                            fcall, kw_splat or nkw > 0)


def _refined_foreign(frame, recv, mid, args, w_block, blockarg, fcall, kw):
    debug.count_decline('refined, CRuby method', mid, recv)
    refs = _site_refinements(frame)
    flags = (boot.SCOPED_FCALL if fcall else 0) | (boot.SCOPED_KW if kw else 0)
    return _scoped_call(frame, recv, mid, args, w_block, blockarg, refs.hash,
                        None, flags)


@unroll_safe
def _scoped_invoke(frame, recv, recv_at, argc, mid, fcall, w_block, blockarg):
    debug.count_decline('reads the caller cref', mid, recv)
    args = _arg_list(frame, argc, recv_at)
    _drop(frame, recv_at)
    flags = boot.SCOPED_UNDER_CREF | (boot.SCOPED_FCALL if fcall else 0)
    return _scoped_call(frame, recv, mid, args, w_block, blockarg, 0,
                        _cref_of(frame), flags)


def _scoped_call(frame, recv, mid, args, w_block, blockarg, refs_hash, cref,
                 flags):
    if w_block is None or blockarg:
        return _scoped_call_now(frame.self_val, recv, mid, args, w_block,
                                refs_hash, cref, flags)
    try:
        return _scoped_call_now(frame.self_val, recv, mid, args, w_block,
                                refs_hash, cref, flags)
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
        return e.value


@dont_look_inside
def _scoped_call_now(self_v, recv, mid, args, w_block, refs_hash, cref,
                     flags):
    native = boot.native_cref(cref) if cref is not None else 0
    proc = _to_proc(w_block)
    try:
        ret = boot.scoped_call(self_v, recv, rubycall.rid(mid), refs_hash,
                               native, args, proc, mid, flags)
    except boot.ForeignJump:
        raise block_mod.ForeignTag()
    except RubyException:
        _check_block_error()
        raise
    _check_block_error()
    return ret


@dont_look_inside
def _refined_call_now(recv, mid, args, refs):
    ret = boot.scoped_call(recv, recv, rubycall.rid(mid), refs.hash, 0, args,
                           value.Q_NIL, mid, boot.SCOPED_FCALL)
    _check_block_error()
    return ret


def _using(frame, recv, recv_at, klass):
    node = frame.cref
    if _is_toplevel(node):
        if frame.entry is not None or recv != boot.top_self() or \
                dispatch.owner_of(klass, USING) != klass:
            return value.Q_UNDEF
    elif not _in_body_of(frame, recv) or dispatch.owner_of(klass, USING) != \
            value.core_class(value.C_MODULE):
        return value.Q_UNDEF
    module = frame.slots[recv_at + 1]
    frame.cref = _using_scope(_cref_of(frame), module)
    _drop(frame, recv_at)
    return recv


@dont_look_inside
def _using_scope(node, module):
    old = node.refinements
    hash = boot.using_refinements(value.Q_NIL if old is None else old.hash,
                                  module)
    if hash == value.Q_NIL:
        return node
    refs = dispatch.new_scope(hash)
    dispatch.note_refinement_names(refs)
    dispatch.bump_refinements()
    return _using_cref(node, refs)


def _refine(frame, recv, recv_at, w_block):
    target = frame.slots[recv_at + 1]
    refinement = boot.refine_setup(recv, target)
    refs = dispatch.refine_scope(boot.activated_refinements(recv))
    dispatch.adopt(refinement)
    dispatch.bump_refinements()
    frame.slots[recv_at + 1] = refinement
    cref = _using_cref(_push_cref(_cref_of(w_block.frame), refinement, True),
                       refs)
    try:
        call_block(w_block, [], NO_KEYWORDS, False, refinement, cref)
    except block_mod.BlockBreak, e:
        if e.w_block is not w_block:
            raise
    helpers.refresh()
    _drop(frame, recv_at)
    return refinement


@unroll_safe
def _opt_send(frame, mid, argc):
    recv_at = frame.sp - argc - 1
    assert recv_at >= 0
    rubycall.gc_stress_point()
    recv = frame.slots[recv_at]
    klass = promote(value.class_of(recv))
    if dispatch.refined_name(mid):
        target_r = _site_target(frame, klass, mid)
        if target_r is not None:
            return _refined_invoke(frame, target_r, recv, recv_at, argc, mid,
                                   False, None, False)
    entry = dispatch.lookup(klass, mid)
    if entry is not None and dispatch.skips_send(entry, klass, False):
        entry = None
    if entry is None:
        r = dispatch.resident_for(klass, mid, True, False)
        if r is not None:
            return _call_entry(frame, r, recv, recv_at, argc, mid, None,
                               False)
    if entry is not None and not entry.private:
        return _call_entry(frame, entry, recv, recv_at, argc, mid, None, False)
    if entry is None and argc <= 1:
        if argc == 1:
            v = _native_binop(recv, frame.slots[recv_at + 1], mid)
        else:
            v = helpers.zero_arg(recv, mid)
        if v != value.Q_UNDEF:
            return _answered(frame, recv_at, v)
    if not helpers.bops.disabled and entry is None and argc == 1 \
            and (mid == helpers.LT or mid == helpers.GT
                 or mid == helpers.LE or mid == helpers.GE) \
            and send_owners.comparable != 0 \
            and dispatch.owner_of(klass, mid) == send_owners.comparable:
        return _comparable_op(frame, mid, recv_at)
    if entry is None:
        v = _cruby_attr_send(frame, recv, recv_at, klass, mid, argc, False)
        if v != value.Q_UNDEF:
            return v
    callee = _host_callee(klass, mid, entry)
    if callee is not None:
        return _callee_send(frame, recv, recv_at, callee, argc,
                            rubycall.callee_mode(False, False))
    note_generic('', mid, recv, entry, None, False)
    return _host_send(frame, recv, recv_at, mid, argc, False)


def note_generic(shape, mid, recv, entry, w_block, blockarg):
    if not debug.coverage.enabled:
        return
    if w_block is not None:
        if w_block.kind == block_mod.KIND_SYM:
            reason = 'block &:sym'
        elif blockarg:
            reason = 'block &arg'
        else:
            reason = 'block'
    elif debug.state.enabled:
        reason = 'debug'
    elif entry is not None:
        reason = 'rpyyarv entry not callable here'
    elif rubycall.has_send_policy(mid):
        reason = 'send policy'
    else:
        reason = 'host'
    if shape != '':
        reason = reason + ' (' + shape + ')' if reason != 'host' else reason
    debug.count_decline(reason, mid, recv)


def _host_callee(klass, mid, entry):
    if entry is not None or rubycall.has_send_policy(mid):
        return None
    return dispatch.host_callee(klass, mid)


def _block_callee(klass, mid, entry, w_block):
    if w_block is None or w_block.kind == block_mod.KIND_PROC \
            or debug.state.enabled:
        return None
    return _host_callee(klass, mid, entry)


from rpyyarv.interp.builtins import _iseq_parameters, _array_each_slice, _array_each_with_index, _integer_step, _array_new, _array_new_block, _backtrace, _comparable_op, _dir_of, _encoding_find, _r1_collect, _r1_stats, _running_method, encodings, proxy, regexp_class, vm_core
from rpyyarv.interp.supers import _ruby2_keywords
from rpyyarv.interp.defs import _class_new_block, _exec_on_made, _alias_method, _attr_name, _is_class_or_module, _core_method, _define_attrs, _define_bmethod, _define_bmethod_modfunc, _define_singleton_bmethod, _eval_cref, _exec_as, _in_body_of, _module_function, _private_class_method, _visibility_names, _visibility_pragma
from rpyyarv.interp.evalsrc import _binding_rpy, _eval_receiver, _eval_rpy, _module_eval_rpy
from rpyyarv.interp.blocks import _blockarg, _block_send, _block_send_args, _is_proxy_call, _proc_block_of, _run_bmethod, _to_proc, call_block
from rpyyarv.interp.callbacks import _call_with_block, _check_block_error
from rpyyarv.interp.stackops import _drop
from rpyyarv.interp import iteration
from rpyyarv.interp import hash_default
from rpyyarv.interp.execute import execute

_host_send = make_stack_call(_drop, rubycall.call, rubycall.calln)
_host_send_kw = make_stack_call(_drop, rubycall.call_kw, rubycall.call_kw_words)
_callee_send = make_stack_call(_drop, dispatch.callees.call_vector,
                               dispatch.callees.call_words)


S_NO_ENTRY, S_NO_BLOCK, S_BASIC, S_KEEPS_CLASS, S_PLAIN_ARRAY = range(1, 6)
SO_KERNEL, SO_ARRAY, SO_UNPACK1, SO_COMPARABLE = range(1, 5)


@always_inline
@specialize.arg(0)
def _send_holds(code, ctx):
    w_ci, w_block, recv, klass, fcall, entry = ctx
    if code == S_NO_ENTRY:
        return entry is None
    if code == S_NO_BLOCK:
        return w_block is None
    if code == S_BASIC:
        return not helpers.bops.disabled
    if code == S_KEEPS_CLASS:
        return not dispatch.site_declines_class(w_ci)
    assert code == S_PLAIN_ARRAY
    return value.is_plain_array(recv)


@always_inline
@specialize.arg(0, 1)
def _send_owned(name, owner, ctx):
    w_ci, w_block, recv, klass, fcall, entry = ctx
    if owner == SO_KERNEL:
        return dispatch.owner_of(klass, name) == send_owners.kernel
    if owner == SO_ARRAY:
        return dispatch.owner_of(klass, name) == \
            value.core_class(value.C_ARRAY)
    if owner == SO_UNPACK1:
        return send_owners.string_unpack1 != 0 and \
            dispatch.owner_of(klass, name) == send_owners.string_unpack1
    assert owner == SO_COMPARABLE
    return send_owners.comparable != 0 and \
        dispatch.owner_of(klass, name) == send_owners.comparable


@always_inline
@specialize.arg(2)
def _send_operand(frame, recv_at, i, ctx):
    if i == 0:
        return ctx[2]
    return frame.slots[recv_at + i]


@always_inline
def _send_answered(frame, recv_at, v, ctx):
    return _answered(frame, recv_at, v)


@always_inline
def _zero_natives(frame, recv_at, ctx, name):
    return zero_arg_native(ctx[2], ctx[3], name)


@always_inline
def _fixnum_pair(frame, recv_at, ctx):
    return value.is_fixnum(frame.slots[recv_at + 1]) and \
        value.is_fixnum(frame.slots[recv_at + 2])


@always_inline
def _ary_slice(recv, beg, length):
    ibeg = value.fix2int(beg)
    if ibeg < 0:
        ibeg += value.ary_len(recv)
    return value.Q_NIL if ibeg < 0 else \
        boot.ary_subseq(recv, ibeg, value.fix2int(length))


@always_inline
def _unpack1(recv, fmt):
    return boot.unpack1_double(recv, fmt, value.int2fix(0))


@always_inline
def _comparable(frame, recv_at, ctx, name):
    return _comparable_op(frame, name, recv_at)


def _compare(name):
    return Case(name, _comparable, argc=1, needs=[S_BASIC, S_NO_ENTRY],
                owner=SO_COMPARABLE, reads=CONTEXT, kind=TAKE, sure=True)


SEND_CASES = [
    Case(ITSELF, _itself, argc=0, owner=SO_KERNEL, sure=True),
    Case(ANY, _zero_natives, argc=0, needs=[S_NO_ENTRY, S_NO_BLOCK],
         reads=CONTEXT),
    Case(SLICE, _ary_slice, argc=2, needs=[S_BASIC, S_NO_ENTRY, S_PLAIN_ARRAY],
         owner=SO_ARRAY, then=_fixnum_pair, sure=True),
    Case(UNPACK1, _unpack1, argc=1, needs=[S_BASIC, S_NO_ENTRY, S_NO_BLOCK],
         owner=SO_UNPACK1),
    Group([S_NO_ENTRY, S_KEEPS_CLASS],
          [Case(ANY, _native_binop, argc=1, named=True),
           Case(ANY, helpers.zero_arg, argc=0, named=True)], atmost=1),
    _compare(helpers.LT),
    _compare(helpers.GT),
    _compare(helpers.LE),
    _compare(helpers.GE),
]

_send_cases = make_case_table(SEND_CASES, value.Q_UNDEF, _send_holds,
                              _send_owned, _send_operand, _send_answered)

F_NO_BLOCK = 1


@always_inline
@specialize.arg(0)
def _fallback_holds(code, ctx):
    assert code == F_NO_BLOCK
    return ctx[0] is None


@always_inline
def _no_owner(name, owner, ctx):
    return True


@always_inline
@specialize.arg(2)
def _fallback_operand(frame, recv_at, i, ctx):
    return frame.slots[recv_at + i]


@always_inline
def _fallback_declines(site, upto, ctx):
    return we_are_jitted() and dispatch.send_ladder.level(site) > upto


def _respond_via_missing(frame, recv_at, ctx, name):
    w_block, recv, klass = ctx
    sym = frame.slots[recv_at + 1]
    if not value.is_symbol(sym):
        return value.Q_UNDEF
    klass = promote(klass)
    if dispatch.responds(klass, sym) != dispatch.RESPONDS_MISSING:
        return value.Q_UNDEF
    rtm = dispatch.lookup(klass, RESPOND_TO_MISSING)
    if rtm is None:
        rtm = dispatch.resident_for(klass, RESPOND_TO_MISSING, False, False)
    if rtm is None:
        return value.Q_UNDEF
    v = _call_entry(frame, rtm, recv, recv_at, [sym, value.Q_FALSE],
                    RESPOND_TO_MISSING, None, False)
    return value.newbool(value.is_true(v))


FALLBACK_CASES = [
    Case(RESPOND_TO, _respond_via_missing, argc=1, needs=[F_NO_BLOCK],
         reads=CONTEXT, kind=TAKE, upto=dispatch.BY_CLASS),
]

_fallback_cases = make_case_table(FALLBACK_CASES, value.Q_UNDEF,
                                  _fallback_holds, _no_owner,
                                  _fallback_operand, _send_answered,
                                  _fallback_declines)
