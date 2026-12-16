"""Storage for borrowed CRuby VALUEs.

Callers keep operands rooted across calls that can allocate. A fields pointer
is valid only until the next such call. Cache immutable shape IDs and offsets,
never object addresses. Method lookup and visibility belong to dispatch.
"""
from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import host_effects
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv.rlib import (elidable, dont_look_inside, intmask, isconstant,
                          promote, r_uint, raw_word, set_raw_word,
                          we_are_jitted)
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
    host_effects.witness.invalidated()
    alloc_state.version = _AllocVersion()
    allocators.clear()


def alloc(klass):
    """A fresh instance, or 0 where Class#new would raise before
    initialize; the caller then sends new. Unprotected otherwise."""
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
    """After a direct store, report the actual GC owner of the slot."""
    if not value.is_immediate(v):
        boot.obj_written(owner, v)


# A collision costs one host lookup. Keep both tags so hits need no
# tuple allocation in the interpreter, including after a guard failure.
_SLOT_COUNT = 4096


class _Slots(object):
    def __init__(self):
        self.shapes = [-1] * _SLOT_COUNT
        self.ids = [0] * _SLOT_COUNT
        self.indices = [0] * _SLOT_COUNT


slots = _Slots()


@elidable
def iv_slot(shape_id, rid):
    """A shape fixes the slot, including absent (-1) and unsupported (-2)."""
    i = (shape_id ^ (rid >> 4) ^ (rid >> 11)) & (_SLOT_COUNT - 1)
    if slots.shapes[i] == shape_id and slots.ids[i] == rid:
        return slots.indices[i]
    index = boot.shape_iv_index(shape_id, rid)
    slots.shapes[i] = shape_id
    slots.ids[i] = rid
    slots.indices[i] = index
    return index


def _data_fields(obj, flags):
    """A typed T_DATA's fields; 0 for a shareable one (variable.c:1220)."""
    if (flags & value.T_MASK) == value.T_DATA \
            and (flags & (value.FL_TYPED_DATA | value.FL_SHAREABLE)) \
            == value.FL_TYPED_DATA:
        return raw_word(obj, value.FIELDS_WORD)
    return 0


def _class_fields(obj, hdr):
    """A class's fields object; 0 for a boxable one (internal/class.h:314)."""
    if hdr & value.RCLASS_BOXABLE:
        return 0
    return raw_word(obj, value.CLASS_FIELDS_WORD)


def _fields(obj, flags, hdr, writing):
    """Resolve the owner afresh. Growing ivars can replace a fields object."""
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


def _read(obj, mid, defined):
    """Specialize on the query. Presence never loads the slot or tests nil."""
    if value.is_immediate(obj):
        return _read_slow(obj, mid, defined)
    rid = rubycall.const_rid(mid)
    flags = raw_word(obj, value.FLAGS_WORD)
    hdr = promote(flags & value.IV_HEADER_MASK)
    kind = hdr & value.T_MASK
    fields = _fields(obj, flags, hdr, False)
    if fields == 0:
        return _read_slow(obj, mid, defined)
    if kind != value.T_OBJECT:
        hdr = promote(raw_word(fields, value.FLAGS_WORD) & value.IV_HEADER_MASK)
    slot = iv_slot(_shape_id(hdr), rid)
    if slot == -1:
        return value.Q_FALSE if defined else value.Q_NIL
    if slot < 0:
        return _read_slow(obj, mid, defined)
    if defined:
        return value.Q_TRUE
    if _heap_fields(hdr):
        got = raw_word(raw_word(fields, value.FIELDS_WORD),
                       value.IV_HEAP_BASE + slot)
    else:
        got = raw_word(fields, value.FIELDS_WORD + slot)
    if (kind == value.T_CLASS or kind == value.T_MODULE) \
            and threading.promotion.active and not (
                value.is_immediate(got) or raw_word(got, value.FLAGS_WORD)
                & value.FL_SHAREABLE):
        return _read_slow(obj, mid, defined)
    return got


def class_field_peek(klass, mid):
    if value.is_immediate(klass):
        return value.Q_UNDEF
    rid = rubycall.const_rid(mid)
    hdr = promote(raw_word(klass, value.FLAGS_WORD) & value.IV_HEADER_MASK)
    kind = hdr & value.T_MASK
    if kind != value.T_CLASS and kind != value.T_MODULE:
        return value.Q_UNDEF
    fields = _class_fields(klass, hdr)
    if fields == 0:
        return value.Q_UNDEF
    fhdr = promote(raw_word(fields, value.FLAGS_WORD) & value.IV_HEADER_MASK)
    slot = iv_slot(_shape_id(fhdr), rid)
    if slot < 0:
        return value.Q_UNDEF
    if _heap_fields(fhdr):
        got = raw_word(raw_word(fields, value.FIELDS_WORD),
                       value.IV_HEAP_BASE + slot)
    else:
        got = raw_word(fields, value.FIELDS_WORD + slot)
    if threading.promotion.active and not (
            value.is_immediate(got) or raw_word(got, value.FLAGS_WORD)
            & value.FL_SHAREABLE):
        return value.Q_UNDEF
    return got


def ivar_get(obj, mid):
    return _read(obj, mid, False)


def ivar_defined(obj, mid):
    return _read(obj, mid, True) == value.Q_TRUE


@dont_look_inside
def _read_slow(obj, mid, defined):
    rid = rubycall.rid(mid)
    if defined:
        return value.newbool(boot.ivar_defined(obj, rid))
    return boot.ivar_get(obj, rid)


class _Barrier(object):
    # Quasi-immutable: install() writes it once, before any Ruby code runs.
    _immutable_fields_ = ['direct?']

    def __init__(self):
        self.direct = False


barrier = _Barrier()


class TransEntry(object):
    _immutable_fields_ = ['after', 'slot']

    def __init__(self, after, slot):
        self.after = after
        self.slot = slot


class _TransitionVersion(object):
    pass


class _Trans(object):
    # Quasi-immutable: recording an edge drops traces that folded its absence.
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.tab = {}       # (shape_id, CRuby ID) -> TransEntry
        self.version = _TransitionVersion()


trans = _Trans()


@elidable
def _iv_transition(shape_id, rid, version):
    return trans.tab.get((shape_id, rid), None)


def ivar_set(obj, mid, v):
    if value.is_immediate(obj) or not can_store(v):
        _ivar_set_slow(obj, mid, v)
        return
    rid = rubycall.const_rid(mid)
    flags = raw_word(obj, value.FLAGS_WORD)
    hdr = promote(flags & value.IV_SET_HEADER_MASK)
    if hdr & value.FL_FREEZE:
        _ivar_set_slow(obj, mid, v)
        return
    fields = _fields(obj, flags, hdr, True)
    if fields == 0:
        _ivar_set_slow(obj, mid, v)
        return
    own = (hdr & value.T_MASK) == value.T_OBJECT
    if not own:
        hdr = promote(raw_word(fields, value.FLAGS_WORD)
                      & value.IV_SET_HEADER_MASK)
    shape_id = _shape_id(hdr)
    slot = iv_slot(shape_id, rid)
    after = shape_id
    if slot == -1 and own:
        entry = _iv_transition(shape_id, rid, trans.version)
        if entry is None:
            _ivar_add_slow(obj, shape_id, rid, v)
            return
        after = entry.after
        slot = entry.slot
    if slot < 0:
        _ivar_set_slow(obj, mid, v)
        return

    if _heap_fields(hdr):
        store = raw_word(fields, value.FIELDS_WORD)
        set_raw_word(store, value.IV_HEAP_BASE + slot, v)
        if value.IV_HEAP_IS_OBJECT:
            fields = store
    else:
        set_raw_word(fields, value.FIELDS_WORD + slot, v)
    if after != shape_id:
        # Publish the shape only after initializing the newly visible slot.
        set_raw_word(obj, value.FLAGS_WORD,
                     intmask((r_uint(flags) & r_uint(value.SHAPE_FLAG_MASK))
                             | (r_uint(after) << value.SHAPE_SHIFT)))
    written(fields, v)


@dont_look_inside
def _ivar_add_slow(obj, before, rid, v):
    """First store allocates the edge in CRuby; the edge is permanent."""
    boot.ivar_set(obj, rid, v)
    if (before, rid) in trans.tab:
        return
    after = _shape_id(raw_word(obj, value.FLAGS_WORD))
    slot = boot.shape_add_ivar_slot(before, after, rid)
    if slot < 0:
        return
    trans.tab[(before, rid)] = TransEntry(after, slot)
    trans.version = _TransitionVersion()


@dont_look_inside
def _ivar_set_slow(obj, mid, v):
    boot.ivar_set(obj, rubycall.rid(mid), v)


def check_object_layout():
    """The ivar fast path reads RObject by hand; refuse a bad CRuby."""
    got = boot.object_layout()
    want = [value.SHAPE_SHIFT, value.SHAPE_ID_BITS, value.IV_HEAP_MASK,
            value.FIELDS_WORD, value.T_MASK, value.T_OBJECT,
            value.FL_FREEZE, value.SHAPE_ID_IN_FLAGS, value.T_DATA,
            value.FL_TYPED_DATA, value.FIELDS_WORD, value.FL_SHAREABLE,
            value.CLASS_FIELDS_WORD, value.RCLASS_BOXABLE,
            value.IV_HEAP_BITS, value.IV_HEAP_BASE, value.IV_HEAP_IS_OBJECT]
    return got == want


def install():
    value.install_classes(boot.core_classes())
    barrier.direct = boot.wb_direct()
    boot.set_alloc_hook(allocators_changed)


def check_struct_layout():
    """The Struct fast paths read RStruct by hand; refuse a bad CRuby."""
    got = boot.struct_layout()
    want = [value.STRUCT_EMBED_LEN_MASK, value.STRUCT_EMBED_LEN_SHIFT,
            value.STRUCT_HEAP_LEN_WORD, value.STRUCT_HEAP_PTR_WORD,
            value.STRUCT_EMBED_WORD, value.T_STRUCT]
    return got == want
