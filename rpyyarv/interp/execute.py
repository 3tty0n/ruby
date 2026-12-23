from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv.host import arrays, objects
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import threading
from rpyyarv.frame_elision import make_frame_elision_guard, mark_unrooted
from rpyyarv import helpers
from rpyyarv import insns
from rpyyarv import loader
from rpyyarv import optable
from rpyyarv.operators import make_operator_dispatch
import os
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import RubyException, UnsupportedOperation
from rpyyarv.frame import Frame, PENDING_BREAK, PENDING_FOREIGN, PENDING_NEXT, PENDING_RAISE, PENDING_RETURN
from rpyyarv.iseq import NO_BLOCK_ISEQ, W_ISeq
from rpyyarv.rlib import (JitDriver, NULL_GCREF, always_inline, as_gcref, clock_ns,
                          dont_look_inside, no_host_collect, promote,
                          set_user_param, we_are_jitted)

from rpyyarv.interp.consts_ids import BANG, TO_S, BINDING, DUP, EACH_SLICE, EACH_WITH_INDEX, EVAL, MATCH, NEW, SEND, SEND2, STEP, SUCC, UNPACK1
from rpyyarv.interp.cref import _cref_of
from rpyyarv.interp import iteration
from rpyyarv.interp import joins
from rpyyarv.boot import native as natives

PROXY_NAME = '__rpyyarv_block_param_proxy__'


EAGER_PARAMS = 'function_threshold=100,trace_eagerness=25'
LAZY_PARAMS = 'function_threshold=1619,trace_eagerness=200'


class _Eagerness(object):

    def __init__(self):
        self.pinned = False
        self.lazy = False
        self.count = 0
        self.ticks = 0
        self.since = 0


INVAL_WINDOW_NS = 1000000000
INVAL_BUSY = 50

eagerness = _Eagerness()


def configure_jitparams():
    spec = os.environ.get('RPYYARV_JITPARAM')
    eagerness.pinned = spec is not None
    set_user_param(jitdriver, spec if spec else EAGER_PARAMS)
    set_entry_params(spec if spec else EAGER_PARAMS)
    dispatch.set_invalidation_hook(global_invalidation)


def _reconsider(now):
    st = eagerness
    if now - st.since < INVAL_WINDOW_NS:
        return
    lazy = st.count >= INVAL_BUSY
    st.count = 0
    st.since = now
    if lazy != st.lazy:
        st.lazy = lazy
        set_user_param(jitdriver, LAZY_PARAMS if lazy else EAGER_PARAMS)
        set_entry_params(LAZY_PARAMS if lazy else EAGER_PARAMS)


@dont_look_inside
def global_invalidation():
    st = eagerness
    if st.pinned:
        return
    st.count += 1
    _reconsider(clock_ns())


@dont_look_inside
def eagerness_tick():
    st = eagerness
    if st.pinned or not st.lazy:
        return
    st.ticks += 1
    if st.ticks & 1023 == 0:
        _reconsider(clock_ns())


def disable_jit_for_ractor():
    set_user_param(jitdriver, 'off')
    set_entry_params('off')


TINY_CODE_MAX = 32
OUTLINE_CODE_MIN = 120


class _Inlining(object):
    def __init__(self):
        self.enabled = True
        self.tiny_max = TINY_CODE_MAX
        self.outline_min = OUTLINE_CODE_MIN


inlining = _Inlining()


def configure_inlining():
    if os.environ.get('RPYYARV_INLINE_POLICY') == '0':
        inlining.enabled = False
        return
    spec = os.environ.get('RPYYARV_TINY_INLINE')
    if spec is not None:
        try:
            inlining.tiny_max = int(spec)
        except ValueError:
            pass
    spec = os.environ.get('RPYYARV_OUTLINE_SIZE')
    if spec is not None:
        try:
            inlining.outline_min = int(spec)
        except ValueError:
            pass


def confirm_enter_jit(pc, key, iseq, frame):
    if inlining.enabled and pc == 0 and not iseq.has_backedge \
            and len(iseq.code) <= inlining.tiny_max:
        return False
    return True


def can_never_inline(pc, key, iseq):
    if inlining.enabled and pc == 0 and not iseq.iterates \
            and not iseq.has_block_send \
            and len(iseq.code) > inlining.outline_min:
        return True
    return False


def get_cached_jitcell(pc, key, iseq):
    if pc == 0 and key == 0:
        return iseq.entry_jitcell
    return NULL_GCREF


def set_cached_jitcell(cell, pc, key, iseq):
    if pc == 0 and key == 0:
        iseq.entry_jitcell = cell


def _keep_hook_fields():
    if os.environ.get('RPYYARV_HOOK_SELFTEST') == '1':
        dummy = W_ISeq('', [], [], [], [], 0, 0)
        dummy.entry_jitcell = as_gcref(dummy)
        shape = eagerness.count - 1
        dummy.keep_entry(as_gcref(dummy), shape)
        dispatch.MethodEntry(dummy).keep_entry(as_gcref(dummy), shape)
        if dummy.has_backedge or dummy.has_block_send or dummy.entry_jitcell:
            dummy.entry_jitcell = NULL_GCREF


def install():
    _keep_hook_fields()
    configure_reselection()
    configure_inlining()
    joins.configure()
    configure_jitparams()
    boot.rb_patch_method_equality()
    natives.init()
    boot.install_block_callback(block_callback)
    boot.install_trampoline_callback(trampoline_callback)
    gcroots.register_blocks(blocks)
    proxy.value = rubycall.sym_value(rubycall.intern(PROXY_NAME))
    send_owners.kernel = dispatch.owner_of(
        value.core_class(value.C_OBJECT), SEND)
    helpers.modules.kernel = send_owners.kernel
    send_owners.basic = dispatch.owner_of(
        value.core_class(value.C_BASIC_OBJECT), SEND2)
    send_owners.eval = dispatch.owner_of(
        value.core_class(value.C_OBJECT), EVAL)
    send_owners.binding = dispatch.owner_of(
        value.core_class(value.C_OBJECT), BINDING)
    send_owners.array_each_slice = dispatch.owner_of(
        value.core_class(value.C_ARRAY), EACH_SLICE)
    send_owners.array_each_with_index = dispatch.owner_of(
        value.core_class(value.C_ARRAY), EACH_WITH_INDEX)
    send_owners.integer_step = dispatch.owner_of(
        value.core_class(value.C_INTEGER), STEP)
    send_owners.struct_class = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Struct'))
    send_owners.data_class = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Data'))
    method_classes.method = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Method'))
    method_classes.unbound = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('UnboundMethod'))
    send_owners.string_unpack1 = dispatch.owner_of(
        value.core_class(value.C_STRING), UNPACK1)
    send_owners.array_pack = dispatch.owner_of(
        value.core_class(value.C_ARRAY), helpers.PACK)
    send_owners.comparable = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Comparable'))
    encodings.value = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Encoding'))
    regexp_class.value = dispatch.const_get(
        value.core_class(value.C_OBJECT), rubycall.intern('Regexp'))


@always_inline
@no_host_collect
def _refined_op(frame, mid):
    if not dispatch.refined_name(mid):
        return False
    return promote(_cref_of(frame).refinements) is not None


def _binop(frame, recv, arg, mid):
    frame.push(recv)
    frame.push(arg)
    return _opt_send(frame, mid, 1)


def _unop(frame, recv, mid):
    frame.push(recv)
    return _opt_send(frame, mid, 0)


def get_printable_location(pc, key, iseq):
    return '%s@%d %s' % (iseq.name, pc, insns.NAMES[iseq.code[pc]])


try:
    jitdriver = JitDriver(greens=['pc', 'key', 'iseq'], reds=['frame'],
                          virtualizables=['frame'], is_recursive=True,
                          get_printable_location=get_printable_location,
                          is_join_point=joins.is_join_point,
                          get_cached_jitcell=get_cached_jitcell,
                          set_cached_jitcell=set_cached_jitcell)
except TypeError:
    try:
        jitdriver = JitDriver(greens=['pc', 'key', 'iseq'], reds=['frame'],
                              virtualizables=['frame'], is_recursive=True,
                              get_printable_location=get_printable_location,
                              is_join_point=joins.is_join_point)
    except TypeError:
        jitdriver = JitDriver(greens=['pc', 'key', 'iseq'], reds=['frame'],
                              virtualizables=['frame'], is_recursive=True,
                              get_printable_location=get_printable_location)


class _Reselection(object):
    _immutable_fields_ = ['enabled?']

    def __init__(self):
        self.enabled = True
        self.count = 0
        self.at = RESELECT_AT


RESELECT_AT = 2000000


reselection = _Reselection()


def configure_reselection():
    spec = os.environ.get('RPYYARV_RESELECT_AT')
    if spec is None:
        return
    try:
        at = int(spec)
    except ValueError:
        return
    reselection.at = at
    reselection.enabled = at > 0


def _tick_reselection():
    if reselection.enabled:
        reselection.count += 1
        if reselection.count > reselection.at:
            reselection.enabled = False


def _epc(iseq, pc):
    return pc + 1 + optable.NUM_OPERANDS[iseq.code[pc]]


def _frame_elision_ready():
    return not debug.state.enabled and not threading.promotion.active


can_elide_frame = make_frame_elision_guard(_frame_elision_ready)


def _rooted(call):
    def rooted(frame, mid, extra):
        if frame.gc_pushed:
            return call(frame, mid, extra)
        ref = gcroots.push(frame)
        try:
            return call(frame, mid, extra)
        finally:
            gcroots.pop(frame, ref)
    return rooted


@_rooted
def _ask_ivar(frame, mid, defined):
    return objects.ask_ivar(frame.self_val, mid, defined)


def _read_ivar(frame, mid, defined):
    try:
        return objects.peek_ivar(frame.self_val, mid, defined)
    except objects.NeedsHost:
        return _ask_ivar(frame, mid, defined)


def execute(iseq, frame, pc=0):
    if iseq.catches_return:
        return _execute_returnable(iseq, frame, pc)
    if can_elide_frame(iseq.no_gc_frame):
        return _execute(iseq, frame, pc)
    if len(iseq.catches) == 0:
        ref = gcroots.push(frame)
        try:
            return _execute(iseq, frame, pc)
        finally:
            gcroots.pop(frame, ref)
    return _execute_guarded(iseq, frame, pc)


def _execute_returnable(iseq, frame, pc):
    try:
        if len(iseq.catches) == 0:
            ref = gcroots.push(frame)
            try:
                return _execute(iseq, frame, pc)
            finally:
                gcroots.pop(frame, ref)
        return _execute_guarded(iseq, frame, pc)
    except block_mod.BlockReturn, e:
        if e.frame is not frame:
            raise
        return e.value


def _execute_guarded(iseq, frame, pc):
    ref = gcroots.push(frame)
    try:
        try:
            return _execute(iseq, frame, pc)
        except RubyException, e:
            throw = Throw(PENDING_RAISE, e.value, None, e.name)
        except block_mod.BlockBreak, e:
            throw = Throw(PENDING_BREAK, e.value, e.w_block)
        except block_mod.BlockReturn, e:
            throw = Throw(PENDING_RETURN, e.value, None, 'return', e.frame)
        except block_mod.BlockNext, e:
            throw = Throw(PENDING_NEXT, e.value)
        except block_mod.ForeignTag, e:
            throw = Throw(PENDING_FOREIGN + e.tag, e.value)
        return _execute_unwinding(iseq, frame, throw)
    finally:
        gcroots.pop(frame, ref)


def _execute_unwinding(iseq, frame, throw):
    while True:
        pc = _unwind(iseq, frame, throw, _epc(iseq, frame.pc))
        try:
            return _execute(iseq, frame, pc)
        except RubyException, e:
            throw = Throw(PENDING_RAISE, e.value, None, e.name)
        except block_mod.BlockBreak, e:
            throw = Throw(PENDING_BREAK, e.value, e.w_block)
        except block_mod.BlockReturn, e:
            throw = Throw(PENDING_RETURN, e.value, None, 'return', e.frame)
        except block_mod.BlockNext, e:
            throw = Throw(PENDING_NEXT, e.value)
        except block_mod.ForeignTag, e:
            throw = Throw(PENDING_FOREIGN + e.tag, e.value)


def _execute(iseq, frame, pc):
    iter_key = iteration.key_of(iseq, frame)
    while True:
        jitdriver.jit_merge_point(iseq=iseq, pc=pc, key=iter_key, frame=frame)
        frame.pc = pc
        if we_are_jitted():
            frame.trim_resume_stack(iseq.stack_max)
        code = iseq.code
        opcode = code[pc]
        if debug.state.enabled:
            debug.trace_insn(iseq, pc, frame)
        pc += 1

        if opcode == insns.NOP:
            pass
        elif opcode == insns.PUTNIL:
            frame.push(value.Q_NIL)
        elif opcode == insns.PUTSELF:
            frame.push(frame.self_val)
        elif opcode == insns.PUTOBJECT:
            idx = code[pc]
            pc += 1
            frame.push(iseq.consts[idx])
        elif opcode == insns.PUTSTRING or opcode == insns.PUTCHILLEDSTRING:
            pc = literals.put_string(frame, iseq, pc, opcode)
        elif opcode == insns.GETLOCAL:
            packed = code[pc]
            pc += 1
            idx = packed & optable.LOCAL_SLOT_MASK
            assert idx >= 0
            if packed == idx:
                frame.push(frame.local_get_iseq(iseq, idx))
            else:
                level = packed >> optable.LOCAL_LEVEL_SHIFT
                frame.push(_outer_frame(frame, level).local_get(idx))
        elif opcode == insns.SETLOCAL:
            packed = code[pc]
            pc += 1
            idx = packed & optable.LOCAL_SLOT_MASK
            assert idx >= 0
            if packed == idx:
                frame.local_set_iseq(iseq, idx, frame.pop())
            else:
                level = packed >> optable.LOCAL_LEVEL_SHIFT
                _outer_frame(frame, level).local_set(idx, frame.pop())
        elif opcode == insns.GETBLOCKPARAMPROXY:
            packed = code[pc]
            pc += 1
            idx = packed & optable.LOCAL_SLOT_MASK
            assert idx >= 0
            f = _local_frame(frame, packed)
            if f.block_param_set:
                frame.push(frame.local_get_iseq(iseq, idx) if packed == idx
                           else f.local_get(idx))
            elif f.block is None:
                frame.push(value.Q_NIL)
            else:
                frame.push(proxy.value)
        elif opcode == insns.GETBLOCKPARAM:
            packed = code[pc]
            pc += 1
            idx = packed & optable.LOCAL_SLOT_MASK
            assert idx >= 0
            f = _local_frame(frame, packed)
            if not f.block_param_set:
                proc = _to_proc(f.block)
                if packed == idx:
                    frame.local_set_iseq(iseq, idx, proc)
                else:
                    f.local_set(idx, proc)
                f.block_param_set = True
            frame.push(frame.local_get_iseq(iseq, idx) if packed == idx
                       else f.local_get(idx))
        elif opcode == insns.SETBLOCKPARAM:
            packed = code[pc]
            pc += 1
            idx = packed & optable.LOCAL_SLOT_MASK
            assert idx >= 0
            f = _local_frame(frame, packed)
            if packed == idx:
                frame.local_set_iseq(iseq, idx, frame.pop())
            else:
                f.local_set(idx, frame.pop())
            f.block_param_set = True
        elif opcode == insns.DUP:
            v = frame.pop()
            frame.push(v)
            frame.push(v)
        elif opcode == insns.POP:
            frame.pop()
        elif opcode == insns.SWAP:
            a = frame.pop()
            b = frame.pop()
            frame.push(a)
            frame.push(b)
        elif opcode == insns.EXPANDARRAY:
            n = code[pc]
            flag = code[pc + 1]
            pc += 2
            _expand(frame, frame.pop(), n, flag)
        elif opcode == insns.OBJTOSTRING:
            v = frame.pop()
            frame.push(v if value.is_string(v) else _unop(frame, v, TO_S))
        elif opcode == insns.ANYTOSTRING:
            v_str = frame.pop()
            v_val = frame.pop()
            if not rubycall.is_string(v_str):
                raise UnsupportedOperation('to_s on %s did not return a String'
                                           % value.repr_of(v_val))
            frame.push(v_str)
        elif opcode == insns.CONCATSTRINGS:
            n = code[pc]
            pc += 1
            at = frame.sp - n
            assert at >= 0
            parts = [0] * n
            i = 0
            while i < n:
                parts[i] = frame.slots[at + i]
                i += 1
            v_str = _concat(parts)
            _drop(frame, at)
            frame.push(v_str)
        elif opcode == insns.TOREGEXP:
            opt = code[pc]
            n = code[pc + 1]
            pc += 2
            at = frame.sp - n
            if at < 0:
                raise UnsupportedOperation(
                    'toregexp with %d part(s) underflows the stack' % n)
            parts = [0] * n
            i = 0
            while i < n:
                parts[i] = frame.slots[at + i]
                i += 1
            regexp = boot.toregexp(opt, parts)
            _drop(frame, at)
            frame.push(regexp)
        elif opcode == insns.INTERN:
            frame.push(boot.str_intern(frame.pop()))
        elif opcode == insns.GETINSTANCEVARIABLE:
            mid = code[pc]
            pc += 1
            frame.push(_read_ivar(frame, mid, False))
        elif opcode == insns.SETINSTANCEVARIABLE:
            mid = code[pc]
            pc += 1
            objects.ivar_set(frame.self_val, mid, frame.pop())
        elif opcode == insns.ONCE:
            idx = code[pc]
            pc += 1
            v = iseq.once_cache[idx]
            if v == value.Q_UNDEF:
                v = _run_once(frame, iseq, idx)
            frame.push(v)
        elif opcode == insns.GETCLASSVARIABLE:
            mid = code[pc]
            pc += 1
            frame.push(_cvar_get(_cref_of(frame), mid))
        elif opcode == insns.SETCLASSVARIABLE:
            mid = code[pc]
            pc += 1
            _cvar_set(_cref_of(frame), mid, frame.pop())
        elif opcode == insns.DEFINED:
            kind = code[pc]
            obj = iseq.consts[code[pc + 1]]
            pushval = iseq.consts[code[pc + 2]]
            pc += 3
            recv = frame.pop()
            frame.push(pushval if _defined(frame, kind, obj, recv)
                       else value.Q_NIL)
        elif opcode == insns.DEFINEDIVAR:
            mid = code[pc]
            pushval = iseq.consts[code[pc + 1]]
            pc += 2
            frame.push(pushval if _read_ivar(frame, mid, True) == value.Q_TRUE
                       else value.Q_NIL)
        elif opcode == insns.GETCONSTANT:
            mid = code[pc]
            pc += 1
            allow_nil = frame.pop()
            cbase = frame.pop()
            if allow_nil == value.Q_TRUE and cbase == value.Q_NIL:
                frame.push(_const_lexical(_cref_of(frame), mid))
            else:
                frame.push(dispatch.const_get_from(cbase, mid))
        elif opcode == insns.PUTSPECIALOBJECT:
            kind = code[pc]
            pc += 1
            if kind == optable.SPECIAL_OBJECT_VMCORE:
                frame.push(_vm_core())
            elif kind == optable.SPECIAL_OBJECT_CBASE:
                frame.push(_cbase(frame))
            else:
                frame.push(_const_base(frame))
        elif opcode == insns.OPT_GETCONSTANT_PATH:
            idx = code[pc]
            pc += 1
            frame.push(_const_path(frame, iseq, idx))
        elif opcode == insns.SETCONSTANT:
            mid = code[pc]
            pc += 1
            cbase = frame.pop()
            dispatch.const_set(cbase, mid, frame.pop())
        elif opcode == insns.DEFINECLASS:
            mid = code[pc]
            w_body = iseq.iseqs[code[pc + 1]]
            flags = code[pc + 2]
            pc += 3
            super_v = frame.pop()
            cbase = frame.pop()
            if flags & optable.DEFINECLASS_TYPE_MASK == \
                    optable.DEFINECLASS_TYPE_SINGLETON_CLASS:
                frame.push(_definesingletonclass(frame, w_body, cbase))
            else:
                frame.push(_defineclass(
                    frame, mid, w_body, cbase, super_v, flags))
        elif opcode == insns.OPT_NEW:
            w_ci = iseq.callinfos[code[pc]]
            target = code[pc + 1]
            pc += 2
            at = frame.sp - w_ci.argc - 1
            below = at - 1
            if below < 0:
                raise UnsupportedOperation(
                    'opt_new with %d argument(s) underflows the stack'
                    % w_ci.argc)
            assert at >= 1
            assert below >= 0
            obj = 0 if _refined_op(frame, NEW) else _opt_new_alloc(frame.slots[at], w_ci)
            if obj == 0:
                pc = target
            else:
                frame.slots[at] = obj
                frame.slots[below] = obj
        elif opcode == insns.DEFINEMETHOD:
            mid = code[pc]
            w_body = iseq.iseqs[code[pc + 1]]
            pc += 2
            define_method(frame, mid, w_body)
        elif opcode == insns.DEFINESMETHOD:
            mid = code[pc]
            w_body = iseq.iseqs[code[pc + 1]]
            pc += 2
            dispatch.define_singleton(frame.pop(), mid, w_body,
                                      _const_base(frame), _cref_of(frame))
        elif opcode == insns.OPT_SEND_WITHOUT_BLOCK:
            idx = code[pc]
            pc += 1
            frame.push(invoke(frame, iseq.callinfos[idx]))
        elif opcode == insns.SEND:
            idx = code[pc]
            block = code[pc + 1]
            pc += 2
            w_ci = iseq.callinfos[idx]
            if block != NO_BLOCK_ISEQ:
                w_block = block_mod.lent(iseq.iseqs[block], frame,
                                        gcroots.state.stack)
                try:
                    ret = invoke(frame, w_ci, w_block)
                finally:
                    w_block.closed = True
            else:
                ret = invoke(frame, w_ci, None)
            frame.push(ret)
        elif opcode == insns.INVOKEBLOCK:
            idx = code[pc]
            pc += 1
            frame.push(invoke_block(frame, iseq.callinfos[idx]))
        elif opcode == insns.SENDFORWARD:
            idx = code[pc]
            pc += 2
            w_ci = iseq.callinfos[idx]
            at = frame.sp - 1 - w_ci.argc
            assert at >= 0
            frame.push(_splat_invoke(frame, w_ci, at, w_ci.argc, frame.block,
                                     w_ci.mid))
        elif opcode == insns.INVOKESUPERFORWARD:
            idx = code[pc]
            pc += 2
            frame.push(invoke_super(frame, iseq.callinfos[idx]))
        elif opcode == insns.INVOKESUPER:
            idx = code[pc]
            block = code[pc + 1]
            pc += 2
            if block != NO_BLOCK_ISEQ:
                w_blk = block_mod.lent(iseq.iseqs[block], frame,
                                      gcroots.state.stack)
                try:
                    ret = invoke_super_block(frame, iseq.callinfos[idx],
                                             w_blk)
                finally:
                    w_blk.closed = True
                frame.push(ret)
            else:
                frame.push(invoke_super(frame, iseq.callinfos[idx]))
        elif opcode == insns.JUMP:
            target = code[pc]
            pc += 1
            backward = target < pc
            pc = target
            if backward:
                _tick_reselection()
                iter_key = iteration.at_backedge(iseq, frame, iter_key)
                jitdriver.can_enter_jit(iseq=iseq, pc=pc, key=iter_key, frame=frame)
        elif opcode == insns.BRANCHIF:
            target = code[pc]
            pc += 1
            if value.is_true(frame.pop()):
                backward = target < pc
                pc = target
                if backward:
                    _tick_reselection()
                    iter_key = iteration.at_backedge(iseq, frame, iter_key)
                    jitdriver.can_enter_jit(iseq=iseq, pc=pc, key=iter_key, frame=frame)
        elif opcode == insns.BRANCHUNLESS:
            target = code[pc]
            pc += 1
            if not value.is_true(frame.pop()):
                backward = target < pc
                pc = target
                if backward:
                    _tick_reselection()
                    iter_key = iteration.at_backedge(iseq, frame, iter_key)
                    jitdriver.can_enter_jit(iseq=iseq, pc=pc, key=iter_key, frame=frame)
        elif opcode == insns.BRANCHNIL:
            target = code[pc]
            pc += 1
            if frame.pop() == value.Q_NIL:
                backward = target < pc
                pc = target
                if backward:
                    _tick_reselection()
                    iter_key = iteration.at_backedge(iseq, frame, iter_key)
                    jitdriver.can_enter_jit(iseq=iseq, pc=pc, key=iter_key, frame=frame)
        elif opcode == insns.CHECKMATCH:
            flag = code[pc]
            pc += 1
            pattern = frame.pop()
            target = frame.pop()
            refs = None
            if dispatch.refined.active:
                refs = promote(_cref_of(frame).refinements)
            frame.push(_checkmatch(target, pattern, flag, refs))
        elif opcode == insns.CHECKKEYWORD:
            idx = code[pc]
            bit = code[pc + 1]
            pc += 2
            assert idx >= 0
            frame.push(value.newbool(
                (value.fix2int(frame.local_get_iseq(iseq, idx)) & (1 << bit)) == 0))
        elif opcode == insns.CHECKTYPE:
            kind = code[pc]
            pc += 1
            v = frame.pop()
            frame.push(value.newbool(value.is_heap_obj(v)
                                     and value.heap_type(v) == kind))
        elif opcode == insns.THROW:
            throw_state = code[pc]
            pc += 1
            _throw(frame, throw_state, frame.pop())
        elif opcode == insns.LEAVE:
            v = frame.pop()
            gcroots.settle_returning(frame)
            return v
        elif opcode == insns.SETN:
            n = code[pc]
            pc += 1
            at = frame.sp - 1 - n
            top = frame.sp - 1
            if at < 0:
                raise UnsupportedOperation('setn %d underflows the stack' % n)
            assert top >= 0
            frame.slots[at] = frame.slots[top]
        elif opcode == insns.TOPN:
            n = code[pc]
            pc += 1
            at = frame.sp - 1 - n
            if at < 0:
                raise UnsupportedOperation('topn %d underflows the stack' % n)
            frame.push(frame.slots[at])
        elif opcode == insns.DUPN:
            n = code[pc]
            pc += 1
            _dupn(frame, n)
        elif opcode == insns.ADJUSTSTACK:
            n = code[pc]
            pc += 1
            _adjuststack(frame, n)
        elif opcode == insns.OPT_REVERSE:
            n = code[pc]
            pc += 1
            _reverse(frame, n)
        elif opcode == insns.NEWARRAY:
            pc = literals.new_array(frame, iseq, pc)
        elif opcode == insns.DUPARRAY:
            pc = literals.dup_array(frame, iseq, pc)
        elif opcode == insns.NEWHASH:
            n = code[pc]
            pc += 1
            if n == 0:
                pc = literals.put_hash(frame, iseq, pc, 0)
            else:
                frame.push(_newhash(frame, n))
        elif opcode == insns.DUPHASH:
            idx = code[pc]
            pc += 1
            pc = literals.put_hash(frame, iseq, pc, iseq.consts[idx])
        elif opcode == insns.SPLATARRAY:
            idx = code[pc]
            pc += 1
            flag = value.is_true(iseq.consts[idx])
            frame.push(rubycall.splat_array(frame.pop(), flag))
        elif opcode == insns.NEWRANGE:
            flag = code[pc]
            pc += 1
            high = frame.pop()
            low = frame.pop()
            frame.push(rubycall.range_new(low, high, flag))
        elif opcode == insns.GETGLOBAL:
            mid = code[pc]
            pc += 1
            frame.push(rubycall.gvar_get(mid))
        elif opcode == insns.SETGLOBAL:
            mid = code[pc]
            pc += 1
            rubycall.gvar_set(mid, frame.pop())
        elif opcode == insns.GETSPECIAL:
            key = code[pc]
            type = code[pc + 1]
            pc += 2
            assert key == 1
            frame.push(boot.getspecial(type))
        elif opcode == insns.OPT_STR_FREEZE:
            idx = code[pc]
            pc += 1
            v_str = iseq.consts[idx]
            if helpers.str_freeze_pristine() and \
                    not _refined_op(frame, helpers.FREEZE):
                frame.push(v_str)
            else:
                frame.push(_unop(frame, rubycall.call0(v_str, DUP),
                                 helpers.FREEZE))
        elif opcode == insns.OPT_STR_UMINUS:
            idx = code[pc]
            pc += 1
            v_str = iseq.consts[idx]
            v = value.Q_UNDEF if _refined_op(frame, helpers.UMINUS) else \
                helpers.str_uminus(v_str)
            if v != value.Q_UNDEF:
                frame.push(v)
            else:
                frame.push(_unop(frame, v_str, helpers.UMINUS))
        elif opcode == insns.OPT_ARY_FREEZE or \
                opcode == insns.OPT_HASH_FREEZE:
            idx = code[pc]
            pc += 1
            frame.push(_unop(frame, rubycall.call0(iseq.consts[idx], DUP),
                             helpers.FREEZE))
        elif opcode == insns.OPT_CASE_DISPATCH:
            table = code[pc]
            else_pc = code[pc + 1]
            pc += 2
            key = frame.pop()
            if value.is_fixnum(key) and helpers.int_eqq_pristine() and \
                    not _refined_op(frame, helpers.EQQ):
                target = iseq.case_tables[table].get(value.fix2int(key), -1)
                pc = else_pc if target < 0 else target
        elif opcode == insns.OPT_NEWARRAY_SEND:
            n = code[pc]
            meth = code[pc + 1]
            pc += 2
            frame.push(literals.new_array_send(frame, n, meth))
        elif opcode == insns.PUSHTOARRAY:
            n = code[pc]
            pc += 1
            _pushtoarray(frame, n)
        elif opcode == insns.CONCATARRAY or opcode == insns.CONCATTOARRAY:
            b = frame.pop()
            a = frame.pop()
            frame.push(rubycall.concat_array(
                a, b, opcode == insns.CONCATTOARRAY))
        elif opcode == insns.SPLATKW:
            block_v = frame.pop()
            hash_v = frame.pop()
            frame.push(value.Q_NIL if hash_v == value.Q_NIL
                       else rubycall.to_hash_type(hash_v))
            frame.push(block_v)
        elif opcode == insns.OPT_DUPARRAY_SEND:
            idx = code[pc]
            mid = code[pc + 1]
            pc += 3
            if _refined_op(frame, mid):
                arg = frame.pop()
                v_ary = arrays.resurrect(iseq.consts[idx])
                frame.push(_binop(frame, v_ary, arg, mid))
            else:
                frame.push(literals.dup_array_send(frame, iseq.consts[idx],
                                                   mid))
        elif not run_operator(frame, opcode):
            raise UnsupportedOperation(
                'unknown opcode %d in %s (%s) at pc %d'
                % (opcode, iseq.name, iseq.path, pc))


def run(iseq):
    debug.dump_iseq(iseq)
    ret = execute(iseq, Frame(iseq, boot.top_self()))
    debug.summary()
    return ret


def run_in_cruby():
    return boot.run_node()


from rpyyarv.interp.builtins import _vm_core, encodings, proxy, regexp_class
from rpyyarv.interp.sends import _opt_send, _splat_invoke, invoke, method_classes, send_owners
from rpyyarv.interp.supers import invoke_super, invoke_super_block
from rpyyarv.interp.defs import define_method
from rpyyarv.interp.blocks import _outer_frame, _to_proc, blocks, invoke_block
from rpyyarv.interp.callbacks import (block_callback, set_entry_params,
                                      trampoline_callback)
from rpyyarv.interp.throws import Throw, _throw, _unwind
from rpyyarv.interp.stackops import _adjuststack, _concat, _drop, _dupn, _expand, _local_frame, _newhash, _pushtoarray, _reverse
from rpyyarv.interp.consts import _cbase, _checkmatch, _const_base, _const_lexical, _const_path, _cvar_get, _cvar_set, _defineclass, _defined, _definesingletonclass, _opt_new_alloc, _run_once

from rpyyarv.interp import literals

def _succ(recv):
    if not value.is_fixnum(recv) or not helpers._int_owns(SUCC):
        return value.Q_UNDEF
    return helpers.add(recv, value.int2fix(1))


OPERATORS = [
    (insns.OPT_PLUS, helpers.PLUS, helpers.add, 2, True),
    (insns.OPT_MINUS, helpers.MINUS, helpers.sub, 2, True),
    (insns.OPT_MULT, helpers.MULT, helpers.mul, 2, True),
    (insns.OPT_DIV, helpers.DIV, helpers.div, 2, True),
    (insns.OPT_MOD, helpers.MOD, helpers.mod, 2, True),
    (insns.OPT_EQ, helpers.EQ, helpers.eq, 2, True),
    (insns.OPT_NEQ, helpers.NEQ, helpers.neq, 2, True),
    (insns.OPT_LT, helpers.LT, helpers.lt, 2, True),
    (insns.OPT_LE, helpers.LE, helpers.le, 2, True),
    (insns.OPT_GT, helpers.GT, helpers.gt, 2, True),
    (insns.OPT_GE, helpers.GE, helpers.ge, 2, True),
    (insns.OPT_AND, helpers.AND, helpers.and_, 2, True),
    (insns.OPT_OR, helpers.OR, helpers.or_, 2, True),
    (insns.OPT_LTLT, helpers.LTLT, helpers.lshift, 2, True),
    (insns.OPT_AREF, helpers.AREF, helpers.aref, 2, True),
    (insns.OPT_ASET, helpers.ASET, helpers.aset, 3, True),
    (insns.OPT_LENGTH, helpers.LENGTH, helpers.length, 1, True),
    (insns.OPT_SIZE, helpers.SIZE, helpers.size, 1, True),
    (insns.OPT_EMPTY_P, helpers.EMPTY_P, helpers.empty_p, 1, True),
    (insns.OPT_NIL_P, helpers.NIL_P, helpers.nil_p, 1, True),
    (insns.OPT_NOT, BANG, helpers.opt_not, 1, True),
    (insns.OPT_SUCC, SUCC, _succ, 1, True),
    (insns.OPT_REGEXPMATCH2, MATCH, None, 2, False),
]

unrooted_primitives = {insns.GETINSTANCEVARIABLE: objects.peek_ivar,
                       insns.DEFINEDIVAR: objects.peek_ivar}
for _row in OPERATORS:
    unrooted_primitives[_row[0]] = _row[2]
mark_unrooted(loader.frame_elision_ops, unrooted_primitives)

run_operator = make_operator_dispatch(OPERATORS, _refined_op,
                                      _rooted(_opt_send), value.Q_UNDEF)
