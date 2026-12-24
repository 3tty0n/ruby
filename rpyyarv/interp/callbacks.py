from __future__ import absolute_import

from rpython.rlib.hoststubs import Envelope

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv.host import objects
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.error import RPyYarvError, RubyException, UnsupportedOperation
from rpyyarv.entry_portal import make_entry_portal
from rpyyarv.frame import Frame
from rpyyarv.rlib import (StackOverflow, check_stack_overflow,
                          dont_look_inside, set_user_param,
                          unchecked_stack_start, unchecked_stack_stop)

from rpyyarv.interp.consts_ids import NEW
from rpyyarv.interp.jumps import jump_tag, park
from rpyyarv.interp.args import NO_KEYWORDS, _arity_error, _refuse_iseq, setup_params

def _sub_self(handle, v):
    if v == blocks.word(handle):
        return value.Q_UNDEF
    return v


def _activate_block(argc, b_iseq, self_val, argv, w_block):
    return call_block(w_block, boot.read_values(argv, argc), NO_KEYWORDS,
                      False, self_val)


def _activate_method(argc, entry, recv, argv, w_block):
    return _run_method(entry, recv, argv, argc, w_block, False)


def _describe_block(b_iseq):
    return b_iseq.name


def _describe_method(entry):
    return entry.w_iseq.name


enter_block, block_driver = make_entry_portal(
    'yield', _activate_block, _describe_block)
enter_method, method_driver = make_entry_portal(
    'method', _activate_method, _describe_method)


def set_entry_params(spec):
    set_user_param(block_driver, spec)
    set_user_param(method_driver, spec)


def _enter_callback():
    state = threading.enter_callback()
    if threading.promotion.active:
        _enter_foreign_stack()
        state |= FOREIGN_STACK
    return state


def _leave_callback(state):
    if state & FOREIGN_STACK:
        _leave_foreign_stack()
    threading.leave_callback(state)


def _passed_block(proc_v):
    if proc_v == value.Q_NIL:
        return None
    return block_mod.from_proc(proc_v, boot.nesting_depth(),
                               gcroots.state.stack)


def run_block(handle, n, argv, cruby_self, bowner, bmid, blockv, kw):
    debug.count_yield()
    w_block = blocks.get(handle)
    if w_block is None:
        raise UnsupportedOperation('a block was called after its handle was '
                                   'released')
    kw_splat = kw and n > 0
    override = _bmethod_identity(bowner, bmid, w_block)
    self_val = _sub_self(handle, cruby_self)
    passed = _passed_block(blockv)
    try:
        if override is None and passed is None and not kw_splat \
                and w_block.kind == block_mod.KIND_ISEQ:
            return enter_block(n, w_block.w_iseq, self_val, argv, w_block)
        words = boot.read_values(argv, n)
        if override is not None and override.w_block is not None \
                and override.w_block.is_lambda:
            return _run_bmethod(override, self_val, words, NO_KEYWORDS,
                                kw_splat, passed)
        return call_block(w_block, words, NO_KEYWORDS, kw_splat, self_val,
                          None, override, passed)
    finally:
        block_mod.close(passed)


def run_method(recv, rid, owner_v, def_v, n, argv, blockv, kw_splat):
    debug.count_trampoline(recv, rid)
    eagerness_tick()
    mid, entry = dispatch.trampoline_entry(rid, owner_v, def_v,
                                           value.class_of(recv))
    w_block = _passed_block(blockv)
    try:
        _check_entry(mid, entry)
        if entry.kind != dispatch.KIND_ISEQ:
            return _attr_from_cruby(entry, recv, argv, n, w_block)
        if kw_splat:
            return _run_method(entry, recv, argv, n, w_block, True)
        return enter_method(n, entry, recv, argv, w_block)
    except block_mod.BlockBreak, e:
        if e.w_block is w_block:
            return e.value
        raise e
    finally:
        block_mod.close(w_block)


STACK_TOO_DEEP = 'the call is nested too deeply for RPyYARV\'s stack'


FOREIGN_STACK = 4

TRAMP_RAISE = 1
TRAMP_UNSUPPORTED = 2
TRAMP_JUMP = 3


@dont_look_inside
def _report_exit(e):
    try:
        raise e
    except RubyException, e:
        boot.set_guest_exit(TRAMP_RAISE, e.value)
    except boot.ForeignJump, e:
        boot.set_guest_exit(TRAMP_JUMP + e.tag, e.value)
    except block_mod.BlockJump, e:
        boot.set_guest_exit(TRAMP_JUMP + jump_tag(e), park(e))
    except block_mod.BlockNext:
        _refuse('next out of a method RPyYARV ran for CRuby is not supported')
    except boot.RubyError, e:
        _refuse("a call to '%s' failed" % e.mid)
    except RPyYarvError, e:
        _refuse(e.msg)
    except StackOverflow:
        check_stack_overflow()
        boot.set_guest_exit(TRAMP_RAISE, boot.stack_error())


def _refuse(msg):
    boot.set_guest_exit(TRAMP_UNSUPPORTED, boot.str_new('[rpyyarv] %s' % msg))


@dont_look_inside
def _enter_foreign_stack():
    if boot.foreign_depth() == 0:
        unchecked_stack_start()
    boot.enter_foreign_depth()


@dont_look_inside
def _leave_foreign_stack():
    if boot.leave_foreign_depth() == 0:
        unchecked_stack_stop()


_guest = Envelope(_enter_callback, _leave_callback, _report_exit,
                  value.FAILED)
install_run_block = boot.run_block(run_block, _guest)
install_run_method = boot.run_method(run_method, _guest)


def _check_entry(mid, entry):
    if mid == rubycall.NO_MID:
        raise UnsupportedOperation(
            'CRuby dispatched a method name RPyYARV never interned')
    if entry is None:
        raise UnsupportedOperation(
            "CRuby dispatched '%s' to RPyYARV, which no longer defines it"
            % symbols.name_of(mid))


def _run_method(entry, recv, argv, argc, w_block, kw_splat):
    callee_iseq = entry.w_iseq
    callee = Frame(callee_iseq, recv, None, entry)
    callee.block = w_block
    _refuse_iseq(callee_iseq, entry.mid)
    pc = setup_params(callee_iseq, callee, boot.read_values(argv, argc), False,
                      NO_KEYWORDS, kw_splat)
    debug.count_native()
    return execute(callee_iseq, callee, pc)


def _attr_from_cruby(entry, recv, argv, argc, w_block):
    if entry.kind == dispatch.KIND_BMETHOD:
        debug.count_native()
        args = boot.read_values(argv, argc)
        return _run_bmethod(entry, recv, args, NO_KEYWORDS, False, w_block)
    if entry.kind == dispatch.KIND_ATTR_READER:
        if argc != 0:
            _arity_error(argc, 0, 0)
        debug.count_native()
        return objects.ivar_get(recv, entry.ivar)
    if argc != 1:
        _arity_error(argc, 1, 1)
    v = boot.read_value_at(argv, 0)
    objects.ivar_set(recv, entry.ivar, v)
    debug.count_native()
    return v


@dont_look_inside
def _call_with_block(recv, mid, args, w_block, kw=False, target=None):
    prev = debug.enter_block_send(mid, recv)
    try:
        return _lend_block(recv, mid, args, w_block, kw, target)
    finally:
        debug.leave_block_send(prev)


def _lend_block(recv, mid, args, w_block, kw, target):
    if w_block.kind == block_mod.KIND_PROC:
        return rubycall.call_with_proc(recv, mid, args, w_block.proc_value,
                                       kw)
    handle = _alloc_handle(w_block)
    native = 0
    native_cref = 0
    if mid == NEW and w_block.w_iseq is not None \
            and boot.ractor_class_p(recv):
        written = None
        if w_block.frame is not None:
            written = w_block.frame.cref
            if written is None and w_block.frame.entry is not None:
                written = w_block.frame.entry.lexical
        native = w_block.w_iseq.native
        native_cref = boot.native_cref(written)
    if target is not None and mid != NEW and len(args) <= 3:
        return rubycall.call_block_entry(recv, mid, target.key, target.handle,
                                         args, kw, handle)
    klass = 0
    cme = 0
    if target is not None and native == 0:
        klass = target.key
        cme = target.handle
    return rubycall.call_with_block(
        recv, mid, args, handle, native, native_cref, kw, klass, cme)


from rpyyarv.interp.defs import _bmethod_identity
from rpyyarv.interp.blocks import (_alloc_handle, _run_bmethod, blocks,
                                   call_block)
from rpyyarv.interp.execute import eagerness_tick, execute
