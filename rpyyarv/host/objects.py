from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import host_effects
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv.rlib import (elidable, dont_look_inside, header_word, isconstant,
                          promote, raw_word, set_raw_word, we_are_jitted)
from rpyyarv.site_resolution import make_site_resolver


@dont_look_inside
def _alloc_checked(klass):
    obj = boot.obj_alloc_checked(klass)
    if obj == value.Q_UNDEF:
        return 0
    return obj


@dont_look_inside
def _alloc_with(klass, func):
    return boot.alloc_with(klass, func)


class _AllocVersion(object):
    pass


class _AllocState(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = _AllocVersion()


alloc_state = _AllocState()
ALLOCATOR = 0


@dont_look_inside
def _resolve_allocator(kind, key, name, qual):
    func = boot.alloc_entry(key)
    if func != 0:
        gcroots.register_class(key)
    return func


allocators = make_site_resolver(_resolve_allocator)


def allocators_changed():
    host_effects.witness.note(host_effects.INVALIDATIONS)
    alloc_state.version = _AllocVersion()
    allocators.clear()


def alloc(klass):
    if not we_are_jitted() or isconstant(klass):
        v = alloc_state.version
        target = allocators.find(ALLOCATOR, klass, 0, 0, v, v, v)
        if target is not None:
            return _alloc_with(klass, target.handle)
    return _alloc_checked(klass)


def can_store_any():
    return barrier.direct


def can_store(v):
    return value.is_immediate(v) or can_store_any()


def written(owner, v):
    if not value.is_immediate(v):
        boot.obj_written(owner, v)


_SLOT_COUNT = 4096


class _Slots(object):
    def __init__(self):
        self.shapes = [-1] * _SLOT_COUNT
        self.ids = [0] * _SLOT_COUNT
        self.indices = [0] * _SLOT_COUNT


slots = _Slots()


@elidable
def iv_slot(shape_id, rid):
    i = (shape_id ^ (rid >> 4) ^ (rid >> 11)) & (_SLOT_COUNT - 1)
    if slots.shapes[i] == shape_id and slots.ids[i] == rid:
        return slots.indices[i]
    index = boot.shape_iv_index(shape_id, rid)
    slots.shapes[i] = shape_id
    slots.ids[i] = rid
    slots.indices[i] = index
    return index


def _data_fields(obj, flags):
    if (flags & value.T_MASK) == value.T_DATA \
            and (flags & (value.FL_TYPED_DATA | value.FL_SHAREABLE)) \
            == value.FL_TYPED_DATA:
        return raw_word(obj, value.FIELDS_WORD)
    return 0


def _class_fields(obj, hdr):
    if hdr & value.RCLASS_BOXABLE:
        return 0
    return raw_word(obj, value.CLASS_FIELDS_WORD)


def _fields(obj, flags, hdr, writing):
    kind = hdr & value.T_MASK
    if kind == value.T_OBJECT:
        return obj
    if not writing and (kind == value.T_CLASS or kind == value.T_MODULE):
        return _class_fields(obj, hdr)
    return _data_fields(obj, flags)


def _shape_id(hdr):
    return (hdr >> value.SHAPE_SHIFT) & value.SHAPE_MASK


def _heap_fields(hdr):
    return (hdr & value.IV_HEAP_MASK) == value.IV_HEAP_BITS


def _field(fields, in_heap, slot):
    if in_heap:
        return raw_word(raw_word(fields, value.FIELDS_WORD),
                        value.IV_HEAP_BASE + slot)
    return raw_word(fields, value.FIELDS_WORD + slot)


def _place_in_heap(place):
    return place & value.SLOT_IN_HEAP != 0


def _place_slot(place):
    return place & ~value.SLOT_IN_HEAP


class NeedsHost(Exception):
    pass


_needs_host = NeedsHost()


def _missing(place, defined):
    if place == -1:
        return value.Q_FALSE if defined else value.Q_NIL
    raise _needs_host


def peek_ivar(obj, mid, defined):
    if value.is_immediate(obj):
        raise _needs_host
    shape_id = promote(value.shape_id(obj))
    if shape_id & value.SHAPE_OBJECT_MASK == 0:
        return _read_fields(obj, mid, defined)
    place = iv_slot(shape_id, rubycall.const_rid(mid))
    if place < 0:
        return _missing(place, defined)
    if defined:
        return value.Q_TRUE
    return _field(obj, _place_in_heap(place), _place_slot(place))


def _read_fields(obj, mid, defined):
    rid = rubycall.const_rid(mid)
    flags = header_word(obj, value.FLAGS_WORD)
    hdr = promote(flags & value.IV_HEADER_MASK)
    kind = hdr & value.T_MASK
    fields = _fields(obj, flags, hdr, False)
    if fields == 0:
        raise _needs_host
    if kind != value.T_OBJECT:
        hdr = promote(header_word(fields, value.FLAGS_WORD)
                      & value.IV_HEADER_MASK)
    place = iv_slot(_shape_id(hdr), rid)
    if place < 0:
        return _missing(place, defined)
    if defined:
        return value.Q_TRUE
    got = _field(fields, _heap_fields(hdr), _place_slot(place))
    if (kind == value.T_CLASS or kind == value.T_MODULE) \
            and threading.promotion.active and not (
                value.is_immediate(got) or header_word(got, value.FLAGS_WORD)
                & value.FL_SHAREABLE):
        raise _needs_host
    return got


def class_field_peek(klass, mid):
    if value.is_immediate(klass):
        return value.Q_UNDEF
    rid = rubycall.const_rid(mid)
    hdr = promote(header_word(klass, value.FLAGS_WORD) & value.IV_HEADER_MASK)
    kind = hdr & value.T_MASK
    if kind != value.T_CLASS and kind != value.T_MODULE:
        return value.Q_UNDEF
    fields = _class_fields(klass, hdr)
    if fields == 0:
        return value.Q_UNDEF
    fhdr = promote(header_word(fields, value.FLAGS_WORD)
                   & value.IV_HEADER_MASK)
    place = iv_slot(_shape_id(fhdr), rid)
    if place < 0:
        return value.Q_UNDEF
    got = _field(fields, _heap_fields(fhdr), _place_slot(place))
    if threading.promotion.active and not (
            value.is_immediate(got) or header_word(got, value.FLAGS_WORD)
            & value.FL_SHAREABLE):
        return value.Q_UNDEF
    return got


def _read(obj, mid, defined):
    try:
        return peek_ivar(obj, mid, defined)
    except NeedsHost:
        return ask_ivar(obj, mid, defined)


def ivar_get(obj, mid):
    return _read(obj, mid, False)


def ivar_defined(obj, mid):
    return _read(obj, mid, True) == value.Q_TRUE


@dont_look_inside
def ask_ivar(obj, mid, defined):
    rid = rubycall.rid(mid)
    if defined:
        return value.newbool(boot.ivar_defined(obj, rid))
    return boot.ivar_get(obj, rid)


class _Barrier(object):
    _immutable_fields_ = ['direct?']

    def __init__(self):
        self.direct = False


barrier = _Barrier()


class TransEntry(object):
    _immutable_fields_ = ['after', 'place']

    def __init__(self, after, place):
        self.after = after
        self.place = place


class _TransitionVersion(object):
    pass


class _Trans(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.tab = {}
        self.version = _TransitionVersion()


trans = _Trans()


@elidable
def _iv_transition(shape_id, rid, version):
    return trans.tab.get((shape_id, rid), None)


def _store_field(fields, in_heap, slot, v):
    if in_heap:
        store = raw_word(fields, value.FIELDS_WORD)
        set_raw_word(store, value.IV_HEAP_BASE + slot, v)
        if value.IV_HEAP_IS_OBJECT:
            return store
    else:
        set_raw_word(fields, value.FIELDS_WORD + slot, v)
    return fields


def ivar_set(obj, mid, v):
    if value.is_immediate(obj) or not can_store(v):
        _ivar_set_slow(obj, mid, v)
        return
    rid = rubycall.const_rid(mid)
    shape_id = promote(value.shape_id(obj))
    by_shape = shape_id & value.SHAPE_OBJECT_MASK != 0
    if by_shape:
        hdr = 0
        fields = obj
        own = True
        frozen = shape_id & value.SHAPE_FROZEN != 0
    else:
        flags = header_word(obj, value.FLAGS_WORD)
        hdr = promote(flags & value.IV_SET_HEADER_MASK)
        frozen = hdr & value.FL_FREEZE != 0
        fields = _fields(obj, flags, hdr, True)
        own = (hdr & value.T_MASK) == value.T_OBJECT
    if frozen or fields == 0:
        _ivar_set_slow(obj, mid, v)
        return
    if not own:
        hdr = promote(header_word(fields, value.FLAGS_WORD)
                      & value.IV_SET_HEADER_MASK)
        shape_id = _shape_id(hdr)
    place = iv_slot(shape_id, rid)
    after = shape_id
    if place == -1 and own:
        entry = _iv_transition(shape_id, rid, trans.version)
        if entry is None:
            _ivar_add_slow(obj, shape_id, rid, v)
            return
        after = entry.after
        place = entry.place
    if place < 0:
        _ivar_set_slow(obj, mid, v)
        return
    in_heap = _place_in_heap(place) if by_shape else _heap_fields(hdr)
    fields = _store_field(fields, in_heap, _place_slot(place), v)
    if after != shape_id:
        value.set_shape_id(obj, after)
    written(fields, v)


@dont_look_inside
def _ivar_add_slow(obj, before, rid, v):
    boot.ivar_set(obj, rid, v)
    if (before, rid) in trans.tab:
        return
    after = value.shape_id(obj)
    place = boot.shape_add_ivar_slot(before, after, rid)
    if place < 0:
        return
    trans.tab[(before, rid)] = TransEntry(after, place)
    trans.version = _TransitionVersion()


@dont_look_inside
def _ivar_set_slow(obj, mid, v):
    boot.ivar_set(obj, rubycall.rid(mid), v)


def check_object_layout():
    got = boot.object_layout()
    want = [value.SHAPE_SHIFT, value.SHAPE_ID_BITS, value.IV_HEAP_MASK,
            value.FIELDS_WORD, value.T_MASK, value.T_OBJECT,
            value.FL_FREEZE, value.SHAPE_ID_IN_FLAGS, value.T_DATA,
            value.FL_TYPED_DATA, value.FIELDS_WORD, value.FL_SHAREABLE,
            value.CLASS_FIELDS_WORD, value.RCLASS_BOXABLE,
            value.IV_HEAP_BITS, value.IV_HEAP_BASE, value.IV_HEAP_IS_OBJECT,
            value.SHAPE_OBJECT_MASK, value.SHAPE_FROZEN, value.SLOT_IN_HEAP]
    return got == want


def install():
    value.install_classes(boot.core_classes())
    barrier.direct = boot.wb_direct()
    boot.set_alloc_hook(allocators_changed)


def check_struct_layout():
    got = boot.struct_layout()
    want = [value.STRUCT_EMBED_LEN_MASK, value.STRUCT_EMBED_LEN_SHIFT,
            value.STRUCT_HEAP_LEN_WORD, value.STRUCT_HEAP_PTR_WORD,
            value.STRUCT_EMBED_WORD, value.T_STRUCT]
    return got == want
