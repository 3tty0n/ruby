from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import optable
from rpyyarv import value
from rpyyarv.dispatch.core import KIND_BMETHOD
from rpyyarv.error import GuestExit, RubyException, UnsupportedOperation, errinfos
from rpyyarv.frame import Frame
from rpyyarv.interp.errors import guest_error
from rpyyarv.iseq import (CATCH_BREAK, CATCH_ENSURE, CATCH_NEXT, CATCH_REDO,
                          CATCH_RESCUE, CATCH_RETRY)
from rpyyarv.rlib import (StackOverflow, check_stack_overflow,
                          dont_look_inside)


MAX_SCOPES = 256


def guest_exit(e):
    if isinstance(e, GuestExit):
        return e
    return _stack_exit(e)


@dont_look_inside
def _stack_exit(e):
    try:
        raise e
    except StackOverflow:
        check_stack_overflow()
        return RubyException(boot.stack_error(), 'SystemStackError')


def _owns_return(f):
    w_block = f.own_block
    if w_block is None:
        return False
    if w_block.is_lambda:
        return True
    entry = f.entry
    return entry is not None and entry.kind == KIND_BMETHOD \
        and entry.w_block is w_block


def _here(w_block):
    return w_block.stack == gcroots.state.stack


def _return_target(frame):
    f = frame
    here = True
    n = 0
    while n < MAX_SCOPES and not _owns_return(f):
        outer = f.defining_frame
        if outer is None:
            break
        w_block = f.own_block
        if w_block is not None and w_block.frame is outer \
                and not _here(w_block):
            here = False
        f = outer
        n += 1
    return f, here and f.gc_pushed


@dont_look_inside
def _local_jump_error(mesg, v, reason):
    return guest_error(boot.local_jump_error(mesg, v, reason), 'return')


def _return(frame, v):
    target, active = _return_target(frame)
    if not active or not (target.w_iseq.catches_return
                           or _owns_return(target)):
        raise _local_jump_error('unexpected return', v, optable.TAG_RETURN)
    raise block_mod.BlockReturn(target, v)


def _throw(frame, throw_state, v):
    tag = throw_state & optable.TAG_MASK
    if tag == optable.TAG_NEXT:
        raise block_mod.EntryJump(CATCH_NEXT, v)
    if tag == optable.TAG_REDO:
        raise block_mod.EntryJump(CATCH_REDO, v)
    if tag == optable.TAG_BREAK and throw_state & optable.THROW_NO_ESCAPE:
        raise block_mod.EntryJump(CATCH_BREAK, v)
    if tag == optable.TAG_BREAK:
        w_block = frame.own_block
        if w_block is None:
            raise UnsupportedOperation('break outside a block')
        if not _owns_return(frame) and (
                w_block.closed or not _here(w_block)):
            raise _local_jump_error('break from proc-closure', v,
                                    optable.TAG_BREAK)
        raise block_mod.BlockBreak(w_block, v)
    if tag == optable.TAG_RETURN:
        _return(frame, v)
    if tag == optable.TAG_NONE:
        pending = frame.pending
        if pending is None:
            raise UnsupportedOperation(
                'throw 0 outside a rescue or ensure body')
        raise pending
    if tag == optable.TAG_RETRY:
        raise block_mod.EntryJump(CATCH_RETRY, v, frame.defining_frame)
    raise UnsupportedOperation('throw with tag %d is not supported' % tag)


def _catch_for(iseq, frame, epc, leaving):
    catches = iseq.catches
    i = 0
    while i < len(catches):
        entry = catches[i]
        if entry.start < epc and epc <= entry.end:
            if entry.kind == CATCH_ENSURE or \
                    (entry.kind == CATCH_RESCUE
                     and isinstance(leaving, RubyException)) or \
                    (isinstance(leaving, block_mod.EntryJump)
                     and leaving.lands(entry, frame)):
                return entry
        i += 1
    return None


def _run_catch(frame, entry, leaving):
    w_iseq = entry.w_iseq
    callee = Frame(w_iseq, frame.self_val, frame.cref, frame.entry)
    callee.defining_frame = frame
    callee.block = frame.block
    callee.own_block = frame.own_block
    if w_iseq.nlocals > 0:
        callee.local_set(0, leaving.value
                         if isinstance(leaving, RubyException)
                         else value.Q_NIL)
    callee.pending = leaving
    if isinstance(leaving, RubyException) and w_iseq.nlocals > 0:
        return _run_with_errinfo(w_iseq, callee, leaving.value)
    return execute(w_iseq, callee)


def _run_with_errinfo(w_iseq, callee, errinfo):
    errinfos.stack.append(errinfo)
    try:
        return execute(w_iseq, callee)
    finally:
        errinfos.stack.pop()


def _unwind(iseq, frame, leaving, epc):
    while True:
        entry = _catch_for(iseq, frame, epc, leaving)
        if entry is None:
            raise leaving
        frame.reset_sp(entry.sp)
        if entry.w_iseq is None:
            if entry.kind == CATCH_BREAK or entry.kind == CATCH_NEXT:
                frame.push(leaving.value)
            return entry.cont
        frame.pc = entry.cont
        try:
            result = _run_catch(frame, entry, leaving)
        except Exception, e:
            leaving = guest_exit(e)
        else:
            frame.reset_sp(entry.sp)
            frame.push(result)
            return entry.cont
        epc = entry.cont


from rpyyarv.interp.execute import execute
