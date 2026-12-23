from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import optable
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.dispatch.core import KIND_BMETHOD
from rpyyarv.error import RubyException, UnsupportedOperation, errinfos
from rpyyarv.frame import Frame, PENDING_BREAK, PENDING_FOREIGN, PENDING_NEXT, PENDING_NONE, PENDING_RAISE, PENDING_RETRY, PENDING_RETURN
from rpyyarv.iseq import CATCH_ENSURE, CATCH_RESCUE, CATCH_RETRY
from rpyyarv.rlib import dont_look_inside

class Throw(object):
    def __init__(self, kind, value, w_block=None, name='raise',
                 target=None):
        self.kind = kind
        self.value = value
        self.w_block = w_block
        self.target = target
        self.name = name


def _rethrow(throw):
    if throw.kind == PENDING_RAISE:
        raise RubyException(throw.value, throw.name)
    if throw.kind == PENDING_BREAK:
        raise block_mod.BlockBreak(throw.w_block, throw.value)
    if throw.kind == PENDING_RETURN:
        raise block_mod.BlockReturn(throw.target, throw.value)
    if throw.kind == PENDING_RETRY:
        raise block_mod.BlockRetry()
    if throw.kind > PENDING_FOREIGN:
        raise block_mod.ForeignTag(throw.kind - PENDING_FOREIGN, throw.value)
    raise block_mod.BlockNext(throw.value)


MAX_SCOPES = 256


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
    return RubyException(boot.local_jump_error(mesg, v, reason), 'return')


def _return(frame, v):
    target, active = _return_target(frame)
    if not active or not (target.w_iseq.catches_return
                           or _owns_return(target)):
        raise _local_jump_error('unexpected return', v, optable.TAG_RETURN)
    raise block_mod.BlockReturn(target, v)


def _throw(frame, throw_state, v):
    tag = throw_state & optable.TAG_MASK
    if tag == optable.TAG_NEXT:
        raise block_mod.BlockNext(v)
    if tag == optable.TAG_BREAK:
        w_block = frame.own_block
        if w_block is None:
            raise UnsupportedOperation('break outside a block')
        if not w_block.is_lambda and (
                w_block.closed or not _here(w_block)):
            raise _local_jump_error('break from proc-closure', v,
                                    optable.TAG_BREAK)
        raise block_mod.BlockBreak(w_block, v)
    if tag == optable.TAG_RETURN:
        _return(frame, v)
    if tag == optable.TAG_NONE:
        if frame.pending_kind == PENDING_NONE:
            raise UnsupportedOperation(
                'throw 0 outside a rescue or ensure body')
        _rethrow(Throw(frame.pending_kind, frame.pending_value,
                       frame.pending_block, 'raise', frame.pending_frame))
    if tag == optable.TAG_RETRY:
        raise block_mod.BlockRetry()
    raise UnsupportedOperation(
        'throw with tag %d (redo) is not supported' % tag)


def _catch_for(iseq, epc, kind):
    catches = iseq.catches
    i = 0
    while i < len(catches):
        entry = catches[i]
        if entry.start < epc and epc <= entry.end:
            if entry.kind == CATCH_ENSURE or \
                    (entry.kind == CATCH_RESCUE and kind == PENDING_RAISE) or \
                    (entry.kind == CATCH_RETRY and kind == PENDING_RETRY):
                return entry
        i += 1
    return None


def _run_catch(frame, entry, throw):
    w_iseq = entry.w_iseq
    callee = Frame(w_iseq, frame.self_val, frame.cref, frame.entry)
    callee.defining_frame = frame
    callee.block = frame.block
    callee.own_block = frame.own_block
    if w_iseq.nlocals > 0:
        callee.local_set(0, throw.value if throw.kind == PENDING_RAISE
                         else value.Q_NIL)
    callee.pending_kind = throw.kind
    callee.pending_value = throw.value
    callee.pending_block = throw.w_block
    callee.pending_frame = throw.target
    return _run_with_errinfo(w_iseq, callee, callee.local_get(0)
                             if w_iseq.nlocals > 0 else value.Q_NIL)


def _run_with_errinfo(w_iseq, callee, errinfo):
    errinfos.stack.append(errinfo)
    try:
        return execute(w_iseq, callee)
    finally:
        errinfos.stack.pop()


def _unwind(iseq, frame, throw, epc):
    while True:
        entry = _catch_for(iseq, epc, throw.kind)
        if entry is None:
            _rethrow(throw)
        frame.reset_sp(entry.sp)
        if entry.kind == CATCH_RETRY:
            return entry.cont
        frame.pc = entry.cont
        try:
            result = _run_catch(frame, entry, throw)
        except RubyException, e:
            throw = Throw(PENDING_RAISE, e.value, None, e.name)
        except block_mod.BlockBreak, e:
            throw = Throw(PENDING_BREAK, e.value, e.w_block)
        except block_mod.BlockReturn, e:
            throw = Throw(PENDING_RETURN, e.value, None, 'return', e.frame)
        except block_mod.BlockNext, e:
            throw = Throw(PENDING_NEXT, e.value)
        except block_mod.BlockRetry:
            throw = Throw(PENDING_RETRY, value.Q_NIL)
        except block_mod.ForeignTag, e:
            throw = Throw(PENDING_FOREIGN + e.tag, e.value)
        else:
            frame.reset_sp(entry.sp)
            frame.push(result)
            return entry.cont
        epc = entry.cont


from rpyyarv.interp.execute import execute
