from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv.host import objects
from rpyyarv.boot import native as natives
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import helpers
from rpyyarv import optable
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.error import UnsupportedOperation
from rpyyarv.frame import Frame
from rpyyarv.rlib import dont_look_inside, elidable, isconstant, promote

from rpyyarv.interp.consts_ids import EQQ, NEW, ROOT_CBASE
from rpyyarv.interp.cref import _cref_class, _cref_klass, _cref_of, _push_cref

from rpyyarv.hostconsts import (DEFINED_CONST, DEFINED_CONST_FROM, DEFINED_CVAR,
                                DEFINED_FUNC, DEFINED_GVAR, DEFINED_IVAR,
                                DEFINED_METHOD, DEFINED_YIELD)


def _const_path(frame, iseq, idx):
    base = _const_base(frame)
    entry = dispatch.const_site(iseq.path_sites[idx])
    if entry is not None and entry.base == base:
        return entry.value
    return _const_path_miss(iseq.path_sites[idx], base, _cref_of(frame),
                            iseq.paths[idx])


@dont_look_inside
def _const_path_miss(site, base, cref, path):
    v = _const_walk(cref, path)
    dispatch.const_site_fill(site, base, v)
    return v


def _const_walk(cref, path):
    if path[0] == ROOT_CBASE:
        base = value.core_class(value.C_OBJECT)
    else:
        base = _const_lexical(cref, path[0])
    i = 1
    while i < len(path):
        base = dispatch.const_get_from(base, path[i])
        i += 1
    return base


def _const_lexical(cref, mid):
    node = cref
    while node.outer is not None:
        if not node.by_eval:
            v = dispatch.const_at(node.klass, mid)
            if v != value.Q_UNDEF:
                return v
        node = node.outer
    return dispatch.const_get(_cref_klass(cref), mid)


def _run_once(frame, iseq, idx):
    body = iseq.iseqs[idx]
    callee = Frame(body, frame.self_val, _cref_of(frame), frame.entry)
    callee.defining_frame = frame
    v = execute(body, callee)
    iseq.once_cache[idx] = v
    gcroots.record_once(iseq, idx, v)
    return v


@elidable
def _cvar_base(cref):
    node = cref
    while node is not None:
        if node.klass != 0 and not node.by_eval \
                and not value.is_class(node.klass, True):
            return node.klass
        if node.outer is None:
            break
        node = node.outer
    return value.core_class(value.C_OBJECT)


def _cvar_get(cref, mid):
    base = promote(_cvar_base(cref))
    if not threading.promotion.active:
        target = dispatch.cvar_holder(base, mid)
        if target is not None:
            v = objects.class_field_peek(target.handle, mid)
            if v != value.Q_UNDEF:
                return v
    return _cvar_get_slow(base, mid)


@dont_look_inside
def _cvar_get_slow(base, mid):
    return boot.cvar_get(base, rubycall.rid(mid))


@dont_look_inside
def _cvar_set(cref, mid, v):
    boot.cvar_set(_cvar_base(cref), rubycall.rid(mid), v)


def _cbase(frame):
    node = frame.cref
    if node is not None and node.klass != 0:
        return _cref_class(node)
    return _const_base(frame)


def _const_base(frame):
    node = frame.cref
    if node is not None and node.const_base != 0:
        return node.const_base
    entry = frame.entry
    if entry is not None and entry.cref != 0:
        return entry.cref
    return value.core_class(value.C_OBJECT)


def _defined_const(cref, rid):
    node = cref
    while node.outer is not None:
        if boot.const_defined(_cref_class(node), rid, 0):
            return True
        node = node.outer
    return boot.const_defined(_cref_klass(cref), rid, 1)


VISI_PUBLIC = 1
VISI_PRIVATE = 2


def _defined(frame, kind, obj, recv):
    mid = _name_mid(obj)
    if mid == rubycall.NO_MID:
        return False
    if kind == DEFINED_IVAR:
        return objects.ivar_defined(frame.self_val, mid)
    rid = rubycall.rid(mid)
    if kind == DEFINED_CVAR:
        return boot.cvar_defined(_cvar_base(_cref_of(frame)), rid)
    if kind == DEFINED_CONST:
        return _defined_const(_cref_of(frame), rid)
    if kind == DEFINED_CONST_FROM:
        return recv != value.Q_NIL and boot.const_defined(recv, rid, 2)
    if (kind == DEFINED_FUNC or kind == DEFINED_METHOD) and \
            dispatch.refined_name(mid):
        refs = _cref_of(frame).refinements
        if refs is not None:
            visi = boot.refined_visi(value.class_of(recv), rid, refs.hash)
            if visi == VISI_PUBLIC or (visi > 0 and kind == DEFINED_FUNC):
                return True
            if visi == VISI_PRIVATE:
                return False
    if kind == DEFINED_FUNC:
        return boot.method_defined(recv, rid, 1)
    if kind == DEFINED_METHOD:
        return boot.method_defined(recv, rid, 0)
    if kind == DEFINED_GVAR:
        return boot.gvar_defined(symbols.name_of(mid))
    if kind == DEFINED_YIELD:
        return frame.block is not None
    raise UnsupportedOperation('defined? type %d is not implemented' % kind)


def _defineclass(frame, mid, w_body, cbase, super_v, is_module=False):
    if is_module:
        klass = dispatch.define_module(cbase, mid)
    else:
        klass = dispatch.define_class(cbase, mid, super_v)
    body = Frame(w_body, klass, _push_cref(_cref_of(frame), klass))
    ret = execute(w_body, body)
    helpers.refresh()
    return ret


def _definesingletonclass(frame, w_body, obj):
    klass = boot.singleton_class(obj)
    body = Frame(w_body, klass, _push_cref(_cref_of(frame), klass))
    ret = execute(w_body, body)
    helpers.refresh()
    return ret


def _opt_new_alloc(klass, site):
    klass = dispatch.site_class(site, klass)
    meta = value.class_of(klass)
    if isconstant(klass):
        meta = promote(meta)
    if dispatch.cruby_attr(meta, NEW) == \
            dispatch.NATIVE_BASE - natives.STR_S_NEW * 4:
        if klass == value.core_class(value.C_STRING) \
                or dispatch.is_known_class(klass):
            return objects.alloc(klass)
        return 0
    if not dispatch.is_known_class(klass):
        return 0
    if helpers.ary_new_pristine(klass):
        return 0
    if dispatch.owner_of(meta, NEW) != value.core_class(value.C_CLASS):
        return 0
    return objects.alloc(klass)


@dont_look_inside
def _checkmatch(target, pattern, flag, refs=None):
    if flag & optable.CHECKMATCH_ARRAY:
        if value.is_immediate(pattern) or not boot.is_array(pattern):
            raise UnsupportedOperation(
                'checkmatch with an array flag needs an Array of patterns')
        n = boot.ary_len(pattern)
        i = 0
        while i < n:
            if _match_one(target, boot.ary_entry(pattern, i), flag, refs):
                return value.Q_TRUE
            i += 1
        return value.Q_FALSE
    return value.newbool(_match_one(target, pattern, flag, refs))


def _match_one(target, pattern, flag, refs):
    kind = flag & optable.CHECKMATCH_TYPE_MASK
    if kind == optable.CHECKMATCH_TYPE_WHEN:
        return value.is_true(pattern)
    is_module = not value.is_immediate(pattern) and boot.is_class(pattern)
    if kind == optable.CHECKMATCH_TYPE_RESCUE and not is_module:
        raise UnsupportedOperation('class or module required for rescue clause')
    if is_module:
        return boot.obj_is_kind_of(target, pattern)
    if refs is not None and dispatch.refined_name(EQQ):
        return value.is_true(_refined_call_now(pattern, EQQ, [target], refs))
    return value.is_true(rubycall.call1(pattern, EQQ, target))


from rpyyarv.interp.sends import _name_mid, _refined_call_now
from rpyyarv.interp.execute import execute
