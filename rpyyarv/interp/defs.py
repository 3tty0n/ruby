from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import dispatch
from rpyyarv import helpers
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv import visibility
from rpyyarv.error import UnsupportedOperation
from rpyyarv.rlib import dont_look_inside, unroll_safe
from rpyyarv.virtual import copy_slots

from rpyyarv.interp.consts_ids import ALIAS_METHOD, NEW, PROTECTED, ATTR_READER, ATTR_WRITER, CORE_ALIAS, CORE_UNDEF, INSTANCE_EVAL, INSTANCE_EXEC, MODULE_FUNCTION, PRIVATE, PRIVATE_CLASS_METHOD
from rpyyarv.interp.cref import (_cref_of, _is_toplevel, _materialize,
                                 _push_cref, _push_self_cref)
from rpyyarv.interp.args import NO_KEYWORDS


def _in_method_body(frame):
    entry = frame.entry
    return entry is not None and entry.kind != dispatch.KIND_BMETHOD


def define_method(frame, mid, w_iseq):
    node = _cref_of(frame)
    if _is_toplevel(node):
        dispatch.define(value.core_class(value.C_OBJECT), mid, w_iseq,
                        visibility.PUBLIC if _in_method_body(frame)
                        else visibility.PRIVATE, 0, node)
    elif frame.module_func:
        node = _materialize(node)
        dispatch.define(node.klass, mid, w_iseq, visibility.PRIVATE,
                        node.klass, node)
        dispatch.define_singleton(node.klass, mid, w_iseq, node.klass, node)
    else:
        node = _materialize(node)
        dispatch.define(node.klass, mid, w_iseq, frame.visibility_pragma,
                        node.klass, node, 0, 0, frame.block_only_pragma)


@unroll_safe
def _define_attrs(frame, mid, klass, recv_at, argc):
    args = copy_slots(frame, recv_at + 1, argc)
    _drop(frame, recv_at)
    ret = rubycall.call(klass, mid, args)
    _show_in_host(klass, _attr_method_names(mid, args),
                  frame.visibility_pragma)
    _install_attrs(klass, mid, args, frame.visibility_pragma)
    return ret


def _show_in_host(klass, names, shown):
    if shown != visibility.PUBLIC and len(names) > 0:
        rubycall.call(klass, PRIVATE if shown == visibility.PRIVATE
                      else PROTECTED, names)


def _attr_method_names(mid, args):
    names = []
    for i in range(len(args)):
        name = _attr_name(args[i])
        if name == '':
            continue
        if mid != ATTR_WRITER:
            names.append(rubycall.sym_value(symbols.intern(name)))
        if mid != ATTR_READER:
            names.append(rubycall.sym_value(symbols.intern(name + '=')))
    return names


@dont_look_inside
def _install_attrs(klass, mid, args, shown):
    for i in range(len(args)):
        name = _attr_name(args[i])
        if name == '':
            continue
        ivar = symbols.intern('@' + name)
        if mid != ATTR_WRITER:
            dispatch.define_attr(klass, symbols.intern(name), ivar,
                                 dispatch.KIND_ATTR_READER, shown)
        if mid != ATTR_READER:
            dispatch.define_attr(klass, symbols.intern(name + '='), ivar,
                                 dispatch.KIND_ATTR_WRITER, shown)


def _attr_name(v):
    if boot.is_symbol(v):
        return boot.sym_of(v)
    if not value.is_immediate(v) and boot.is_string(v):
        return boot.str_of(v)
    return ''


def _is_class_or_module(v):
    if value.is_immediate(v):
        return False
    kind = value.heap_type(v)
    return kind == value.T_CLASS or kind == value.T_MODULE


def _as_lambda(w_block):
    return block_mod.W_Block(w_block.w_iseq, w_block.frame, w_block.outer,
                             is_lambda=True)


@unroll_safe
def _define_bmethod(frame, mid, recv, recv_at, w_block):
    shown = frame.visibility_pragma if recv == frame.self_val \
        else visibility.PUBLIC
    name_v = frame.slots[recv_at + 1]
    _drop(frame, recv_at)
    ret = _call_with_block(recv, mid, [name_v], w_block)
    if not boot.is_symbol(ret):
        return ret
    returned_mid = symbols.intern(boot.sym_of(ret))
    search = recv if _is_class_or_module(recv) else value.class_of(recv)
    if value.is_immediate(search):
        return ret
    if boot.method_def(search, rubycall.rid(returned_mid)) != 0:
        owner = search
    else:
        owner = dispatch.owner_of(search, returned_mid)
    if value.is_immediate(owner) or owner == value.Q_NIL:
        return ret
    _show_in_host(owner, [ret], shown)
    dispatch.define_bmethod(owner, returned_mid, _as_lambda(w_block), shown)
    return ret


@unroll_safe
def _define_singleton_bmethod(frame, mid, recv, recv_at, w_block):
    name_v = frame.slots[recv_at + 1]
    _drop(frame, recv_at)
    ret = _call_with_block(recv, mid, [name_v], w_block)
    if not boot.is_symbol(ret):
        return ret
    returned_mid = symbols.intern(boot.sym_of(ret))
    dispatch.define_singleton_bmethod(recv, returned_mid, _as_lambda(w_block))
    return ret


@unroll_safe
def _define_bmethod_modfunc(frame, mid, recv, recv_at, w_block):
    name_v = frame.slots[recv_at + 1]
    _drop(frame, recv_at)
    ret = _call_with_block(recv, mid, [name_v], w_block)
    if not boot.is_symbol(ret):
        return ret
    rubycall.call(recv, MODULE_FUNCTION, [ret])
    returned_mid = symbols.intern(boot.sym_of(ret))
    lambda_block = _as_lambda(w_block)
    dispatch.define_bmethod(recv, returned_mid, lambda_block,
                            visibility.PRIVATE)
    dispatch.define_singleton_bmethod(recv, returned_mid, lambda_block)
    return ret


def _eval_cref(mid, recv, w_block):
    outer = _cref_of(w_block.frame)
    if mid == INSTANCE_EVAL or mid == INSTANCE_EXEC:
        return None if value.is_immediate(recv) \
            else _push_self_cref(outer, recv)
    return _push_cref(outer, recv, True)


def _broken(e, w_block, blockarg):
    if blockarg or e.w_block is not w_block:
        raise e
    return e.value


def _exec_as(frame, recv, recv_at, args, cref, w_block, blockarg):
    try:
        return call_block(w_block, args, NO_KEYWORDS, False, recv, cref,
                          caller=frame, caller_sp=recv_at)
    except block_mod.BlockBreak, e:
        return _broken(e, w_block, blockarg)


@unroll_safe
def _class_new_block(frame, recv, recv_at, argc, w_block, blockarg, mid=NEW):
    args = copy_slots(frame, recv_at + 1, argc)
    made = rubycall.call(recv, mid, args)
    _drop(frame, recv_at)
    return _exec_on_made(frame, made, w_block, blockarg)


def _exec_on_made(frame, made, w_block, blockarg):
    frame.push(made)
    dispatch.adopt(made)
    cref = _push_cref(_cref_of(w_block.frame), made, True)
    try:
        call_block(w_block, [made], NO_KEYWORDS, False, made, cref)
    except block_mod.BlockBreak, e:
        frame.pop()
        return _broken(e, w_block, blockarg)
    return frame.pop()


def _in_body_of(frame, recv):
    node = frame.cref
    return node is not None and not node.singleton and node.klass == recv


@unroll_safe
def _module_function(frame, recv, recv_at, argc):
    if argc == 0:
        frame.module_func = True
        frame.visibility_pragma = visibility.PRIVATE
        _drop(frame, recv_at)
        return recv
    args = copy_slots(frame, recv_at + 1, argc)
    _drop(frame, recv_at)
    entries = _own_entries(recv, args)
    ret = rubycall.call(recv, MODULE_FUNCTION, args)
    _copy_to_singleton(recv, args, entries)
    return ret


@unroll_safe
def _private_class_method(frame, recv, recv_at, argc):
    args = copy_slots(frame, recv_at + 1, argc)
    _drop(frame, recv_at)
    klass = _singleton_or_zero(recv)
    entries = _own_entries(klass, args)
    ret = rubycall.call(recv, PRIVATE_CLASS_METHOD, args)
    _hide_on_singleton(klass, args, entries)
    return ret


def _named_visibility(mid):
    if mid == PRIVATE:
        return visibility.PRIVATE
    return visibility.PROTECTED if mid == PROTECTED else visibility.PUBLIC


@unroll_safe
def _visibility_pragma(frame, mid, recv, recv_at):
    frame.visibility_pragma = _named_visibility(mid)
    frame.module_func = False
    _drop(frame, recv_at)
    return recv


@unroll_safe
def _visibility_names(frame, mid, recv, recv_at, argc):
    args = copy_slots(frame, recv_at + 1, argc)
    _drop(frame, recv_at)
    entries = _own_entries(recv, args)
    ret = rubycall.call(recv, mid, args)
    _mark_visibility(recv, args, entries, _named_visibility(mid))
    if not _in_body_of(frame, recv):
        helpers.refresh()
    return ret


@dont_look_inside
def _mark_visibility(klass, args, entries, shown):
    i = 0
    while i < len(args):
        entry = entries[i]
        if entry is not None:
            dispatch.set_visibility(klass, symbols.intern(_attr_name(args[i])),
                                    entry, shown)
        i += 1


@dont_look_inside
def _singleton_or_zero(recv):
    klass = boot.singleton_class(recv)
    if klass == 0 or value.is_immediate(klass):
        return 0
    return klass


@dont_look_inside
def _own_entries(klass, args):
    entries = []
    for v in args:
        if klass == 0:
            entries.append(None)
        else:
            entries.append(dispatch.own_lookup(klass,
                                               symbols.intern(_attr_name(v))))
    return entries


@dont_look_inside
def _hide_on_singleton(klass, args, entries):
    if klass == 0:
        return
    for i in range(len(args)):
        entry = entries[i]
        if entry is None or entry.kind != dispatch.KIND_ISEQ:
            continue
        mid = symbols.intern(_attr_name(args[i]))
        dispatch.define(klass, mid, entry.w_iseq, visibility.PRIVATE,
                        entry.cref, entry.lexical)


@dont_look_inside
def _copy_to_singleton(klass, args, entries):
    for i in range(len(args)):
        entry = entries[i]
        if entry is None or entry.kind != dispatch.KIND_ISEQ:
            continue
        mid = symbols.intern(_attr_name(args[i]))
        dispatch.define(klass, mid, entry.w_iseq, visibility.PRIVATE,
                        entry.cref, entry.lexical)
        dispatch.define_singleton(klass, mid, entry.w_iseq, entry.cref,
                                  entry.lexical)


def _core_method(frame, mid, recv, recv_at, argc):
    if argc != 3 and mid == CORE_ALIAS:
        raise UnsupportedOperation('core#set_method_alias needs 3 arguments')
    if argc != 2 and mid == CORE_UNDEF:
        raise UnsupportedOperation('core#undef_method needs 2 arguments')
    cbase = frame.slots[recv_at + 1]
    if value.is_immediate(cbase) or not boot.is_class(cbase):
        raise UnsupportedOperation('alias or undef outside a class body')
    name = _sym_mid(frame.slots[recv_at + 2])
    if mid == CORE_UNDEF:
        args = [cbase, frame.slots[recv_at + 2]]
        _drop(frame, recv_at)
        ret = rubycall.call(recv, mid, args)
        helpers.refresh()
        return ret
    old = _sym_mid(frame.slots[recv_at + 3])
    entry = dispatch.alias_source(cbase, old)
    if entry is not None and entry.kind == dispatch.KIND_ISEQ \
            and (not entry.block_only or frame.block_only_pragma):
        dispatch.define(cbase, name, entry.w_iseq, entry.visibility,
                        entry.cref, entry.lexical, entry.mid, entry.owner,
                        entry.block_only)
        _drop(frame, recv_at)
        return value.Q_NIL
    args = [cbase, frame.slots[recv_at + 2], frame.slots[recv_at + 3]]
    _drop(frame, recv_at)
    ret = rubycall.call(recv, mid, args)
    _realias(cbase, name, entry)
    helpers.refresh()
    return ret


def _is_attr_kind(kind):
    return kind == dispatch.KIND_ATTR_READER or kind == dispatch.KIND_ATTR_WRITER


def _realias(klass, name, entry):
    if entry is None:
        return
    if _is_attr_kind(entry.kind):
        dispatch.define_attr(klass, name, entry.ivar, entry.kind,
                             entry.visibility)
    elif entry.kind == dispatch.KIND_BMETHOD and entry.w_block is not None:
        dispatch.define_bmethod(klass, name, entry.w_block,
                                entry.visibility, entry.mid, entry.owner)


def _alias_method(frame, recv, recv_at):
    new_v = frame.slots[recv_at + 1]
    old_v = frame.slots[recv_at + 2]
    name = 0
    entry = None
    if boot.is_symbol(new_v) and boot.is_symbol(old_v):
        name = symbols.intern(boot.sym_of(new_v))
        old = symbols.intern(boot.sym_of(old_v))
        entry = dispatch.alias_source(recv, old)
        if entry is not None and entry.kind == dispatch.KIND_ISEQ \
                and (not entry.block_only or frame.block_only_pragma):
            dispatch.define(recv, name, entry.w_iseq, entry.visibility,
                            entry.cref, entry.lexical, entry.mid,
                            entry.owner, entry.block_only)
            _drop(frame, recv_at)
            return new_v
    args = [frame.slots[recv_at + 1], frame.slots[recv_at + 2]]
    _drop(frame, recv_at)
    ret = rubycall.call(recv, ALIAS_METHOD, args)
    _realias(recv, name, entry)
    helpers.refresh()
    return ret


@dont_look_inside
def _sym_mid(v):
    if not boot.is_symbol(v):
        raise UnsupportedOperation('alias or undef names something '
                                   'that is not a Symbol')
    return symbols.intern(boot.sym_of(v))


def _bmethod_identity(owner, rid, w_block):
    if owner == 0 or owner == value.Q_NIL:
        return None
    mid = rubycall.mid_of_rid(rid)
    if mid == rubycall.NO_MID:
        mid = rubycall.intern_rid(rid)
    if mid == rubycall.NO_MID:
        return None
    entry = dispatch.lookup_owned(owner, mid)
    if entry is not None and entry.kind == dispatch.KIND_BMETHOD \
            and entry.w_block is not None and entry.w_block.is_lambda \
            and entry.w_block.w_iseq is w_block.w_iseq \
            and entry.w_block.frame is w_block.frame:
        return entry
    return dispatch.bmethod_identity(owner, mid, w_block)


from rpyyarv.interp.blocks import call_block
from rpyyarv.interp.callbacks import _call_with_block
from rpyyarv.interp.stackops import _drop
