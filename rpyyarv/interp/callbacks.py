from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv.host import objects
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import host_effects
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

def _sub_self(handle, cruby_self):
    v = boot.as_signed(cruby_self)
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
    host_effects.witness.note(host_effects.REENTRIES)
    acquired = threading.enter_callback()
    _enter_foreign_stack()
    return acquired


def _leave_callback(acquired):
    _leave_foreign_stack()
    threading.leave_callback(acquired)


def _note_block_exit(how):
    if debug.state.channels & debug.SUMMARY:
        debug.note('Ractor block ' + how)


def block_callback(handle, argc, argv, cruby_self, bowner, bmid, blockv, kw):
    debug.count_yield()
    acquired = _enter_callback()
    try:
        return _block_callback(handle, argc, argv, cruby_self, bowner, bmid,
                               blockv, kw)
    finally:
        _leave_callback(acquired)


def _passed_block(blockv):
    proc_v = boot.as_signed(blockv)
    if proc_v == value.Q_NIL:
        return None
    return block_mod.from_proc(proc_v, boot.nesting_depth(),
                               gcroots.state.stack)


def _block_callback(handle, argc, argv, cruby_self, bowner, bmid, blockv, kw):
    w_block = blocks.get(handle)
    if w_block is None:
        return _block_failed('a block was called after its handle was '
                             'released')
    n = boot.as_int(argc)
    kw_splat = boot.as_int(kw) != 0 and n > 0
    override = _bmethod_identity(boot.as_signed(bowner),
                                 boot.as_signed(bmid), w_block)
    self_val = _sub_self(handle, cruby_self)
    passed = _passed_block(blockv)
    try:
        if override is None and passed is None and not kw_splat \
                and w_block.kind == block_mod.KIND_ISEQ:
            return boot.as_value(enter_block(n, w_block.w_iseq, self_val, argv,
                                             w_block))
        words = boot.read_values(argv, n)
        if override is not None and override.w_block is not None \
                and override.w_block.is_lambda:
            return boot.as_value(_run_bmethod(override, self_val, words,
                                              NO_KEYWORDS, kw_splat, passed))
        return boot.as_value(call_block(w_block, words, NO_KEYWORDS, kw_splat,
                                        self_val, None, override, passed))
    except RubyException, e:
        _note_block_exit('raised RubyException')
        return _leave_block(TRAMP_RAISE, e.value)
    except boot.ForeignJump, e:
        return _leave_block(TRAMP_JUMP + e.tag, e.value)
    except block_mod.BlockJump, e:
        _note_block_exit('raised BlockJump')
        return _leave_block(jump_status(e), park(e))
    except RPyYarvError, e:
        return _block_failed(e.msg)
    except StackOverflow:
        debug.dump_frames('block')
        check_stack_overflow()
        return _block_failed(STACK_TOO_DEEP)
    finally:
        block_mod.close(passed)


STACK_TOO_DEEP = 'the call is nested too deeply for RPyYARV\'s stack'


TRAMP_OK = 0
TRAMP_RAISE = 1
TRAMP_UNSUPPORTED = 2
TRAMP_JUMP = 3


@dont_look_inside
def _leave_block(status, v=value.Q_NIL):
    boot.set_block_exit(status, v)
    return boot.as_value(value.Q_NIL)


@dont_look_inside
def _block_failed(msg):
    _note_block_exit('failed: %s' % msg)
    return _leave_block(TRAMP_UNSUPPORTED, _refusal(msg))


def _refusal(msg):
    return boot.str_new('[rpyyarv] %s' % msg)


def jump_status(jump):
    return TRAMP_JUMP + jump_tag(jump)


def trampoline_callback(self_v, rid, owner_v, def_v, argc, argv, blockv, kw,
                        statusp, errp):
    debug.count_trampoline(boot.as_signed(self_v), boot.as_signed(rid))
    eagerness_tick()
    acquired = _enter_callback()
    try:
        return _trampoline_callback(self_v, rid, owner_v, def_v, argc, argv,
                                    blockv, kw, statusp, errp)
    finally:
        _leave_callback(acquired)


def _trampoline_callback(self_v, rid, owner_v, def_v, argc, argv, blockv, kw,
                         statusp, errp):
    boot.store_int(statusp, TRAMP_OK)
    boot.store_value(errp, value.Q_NIL)
    recv = boot.as_signed(self_v)
    mid, entry = dispatch.trampoline_entry(boot.as_signed(rid),
                                           boot.as_signed(owner_v),
                                           boot.as_signed(def_v),
                                           value.class_of(recv))
    w_block = _passed_block(blockv)
    n = boot.as_int(argc)
    kw_splat = boot.as_int(kw) != 0
    try:
        _check_entry(mid, entry)
        if entry.kind != dispatch.KIND_ISEQ:
            return boot.as_value(_attr_from_cruby(entry, recv, argv, n,
                                                  w_block))
        if kw_splat:
            return boot.as_value(_run_method(entry, recv, argv, n, w_block,
                                             True))
        return boot.as_value(enter_method(n, entry, recv, argv, w_block))
    except block_mod.BlockBreak, e:
        if e.w_block is w_block:
            return boot.as_value(e.value)
        _tramp_jump(statusp, errp, e)
    except boot.ForeignJump, e:
        boot.store_int(statusp, TRAMP_JUMP + e.tag)
        boot.store_value(errp, e.value)
    except RubyException, e:
        boot.store_int(statusp, TRAMP_RAISE)
        boot.store_value(errp, e.value)
    except block_mod.BlockJump, e:
        _tramp_jump(statusp, errp, e)
    except block_mod.BlockNext:
        _tramp_failed(statusp, errp,
                      'next out of a method RPyYARV ran for CRuby is not '
                      'supported')
    except boot.RubyError, e:
        _tramp_failed(statusp, errp, "a call to '%s' failed" % e.mid)
    except RPyYarvError, e:
        _tramp_failed(statusp, errp, e.msg)
    except StackOverflow:
        debug.dump_frames('trampoline')
        check_stack_overflow()
        _tramp_failed(statusp, errp, STACK_TOO_DEEP)
    finally:
        block_mod.close(w_block)
    return boot.as_value(value.Q_NIL)


@dont_look_inside
def _enter_foreign_stack():
    if boot.foreign_depth() == 0:
        unchecked_stack_start()
    boot.enter_foreign_depth()


@dont_look_inside
def _leave_foreign_stack():
    if boot.leave_foreign_depth() == 0:
        unchecked_stack_stop()


@dont_look_inside
def _tramp_jump(statusp, errp, jump):
    boot.store_int(statusp, jump_status(jump))
    boot.store_value(errp, park(jump))


@dont_look_inside
def _tramp_failed(statusp, errp, msg):
    boot.store_int(statusp, TRAMP_UNSUPPORTED)
    boot.store_value(errp, _refusal(msg))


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
