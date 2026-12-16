"""object.c: type predicates, allocation, shapes, struct access."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP,
                                _enter_status, _leave_status, _failed)
from rpyyarv.boot._shim import shim


_c_is_array = shim('is_array', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_ARRAY)',
                reenters=False, gc=False)

_c_is_symbol = shim('is_symbol', 'VALUE v', 'bool', 'SYMBOL_P(v)',
                 reenters=False, gc=False)

is_fixnum = shim('is_fixnum', 'VALUE v', 'bool', 'FIXNUM_P(v)',
                 reenters=False, gc=False)

_c_is_string = shim('is_string', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_STRING)',
                 reenters=False, gc=False)

_c_is_hash = shim('is_hash', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_HASH)',
               reenters=False, gc=False)

is_nil = shim('is_nil', 'VALUE v', 'bool', 'NIL_P(v)',
              reenters=False, gc=False)

is_true = shim('is_true', 'VALUE v', 'bool', 'v == Qtrue',
               reenters=False, gc=False)

is_false = shim('is_false', 'VALUE v', 'bool', 'v == Qfalse',
                reenters=False, gc=False)

_c_is_class = shim('is_class', 'VALUE v', 'bool', '''
    if (SPECIAL_CONST_P(v)) return 0;
    return RB_TYPE_P(v, T_CLASS) || RB_TYPE_P(v, T_MODULE);''',
                reenters=False, gc=False)

from rpyyarv.value import is_array, is_symbol, is_string, is_hash
from rpyyarv.value import is_class_or_module as is_class

num2long = shim('num2long', 'VALUE v', 'long', '''
    if (!RB_INTEGER_TYPE_P(v)) return 0;
    return NUM2LONG(v);''')

# Unprotected: only a class dispatch.py defined, with Object's allocator.
alloc_entry = shim('alloc_entry', 'VALUE klass', 'VALUE',
                   '(VALUE)rb_rpyyarv_alloc_entry(klass)',
                   reenters=False, gc=False)

obj_alloc_checked = shim('obj_alloc_checked', 'VALUE klass', 'VALUE',
                         'rb_rpyyarv_obj_alloc(klass)',
                         marks=True, reenters=False)

alloc_with = shim('alloc_with', 'VALUE klass, VALUE func', 'VALUE',
                  'rb_rpyyarv_alloc_with(klass, (const void *)func)',
                  marks=True, reenters=False)

struct_get = shim('struct_get', 'VALUE obj, int index', 'VALUE', '''
    if (SPECIAL_CONST_P(obj) || !RB_TYPE_P(obj, T_STRUCT) ||
        index < 0 || index >= RSTRUCT_LEN(obj)) return Qundef;
    return RSTRUCT_GET(obj, index);''', reenters=False, gc=False)

struct_set = shim('struct_set', 'VALUE obj, int index, VALUE v', 'void',
                  'RSTRUCT_SET(obj, index, v)', reenters=False, gc=False)

# Unprotected: only for a class struct_arity has already blessed.
struct_alloc = shim('struct_alloc', 'VALUE klass', 'VALUE', '''
    if (SPECIAL_CONST_P(klass) || !RB_TYPE_P(klass, T_CLASS)
        || RCLASS_SINGLETON_P(klass) || !RCLASS_INITIALIZED_P(klass))
        return Qundef;
    return rb_obj_alloc(klass);''')



rb_inspect_cstr = _ext('rpyyarv_inspect_cstr', [VALUE], rffi.CCHARP, reenters=True)




















rb_special_consts = _ext('rpyyarv_special_consts',
                         [VALUEP, VALUEP, VALUEP, VALUEP], lltype.Void,
reenters=False, gc=False)


rb_core_classes = _ext('rpyyarv_core_classes', [VALUEP], lltype.Void,
                       reenters=False, gc=False)


# marks: rb_obj_alloc runs no Ruby code; only a GC can re-enter us.
rb_obj_alloc = _ext('rpyyarv_obj_alloc', [VALUE, INTP], VALUE, marks=True,
                    reenters=False)




rb_shape_iv_index = _ext('rpyyarv_shape_iv_index', # no reenters: see rb_intern_
                         [rffi.UINT, VALUE, INTP], rffi.INT,
                         reenters=False, gc=False)


rb_shape_add_ivar_fits = _ext('rpyyarv_shape_add_ivar_fits',
                              [rffi.UINT, rffi.UINT, VALUE, INTP], rffi.INT,
reenters=False, gc=False)


rb_object_layout = _ext('rpyyarv_object_layout', [rffi.LONGP], lltype.Void,
                        reenters=False, gc=False)




rb_obj_is_kind_of = _ext('rpyyarv_obj_is_kind_of', [VALUE, VALUE, INTP],
                         rffi.INT, reenters=True)


# No reenters: reads two struct fields after a type test, allocating nothing.
rb_range_part = _ext('rpyyarv_range_part', [VALUE, rffi.INT], VALUE,
                     reenters=False, gc=False)


rb_struct_member_index = _ext('rpyyarv_struct_member_index',
                              [VALUE, VALUE], rffi.INT, reenters=True)


rb_struct_layout = _ext('rpyyarv_struct_layout', [INTP], lltype.Void,
                        reenters=False, gc=False)


rb_struct_arity = _ext('rpyyarv_struct_arity', [VALUE], rffi.LONG,
                       reenters=True)








NCLASS = 14


def inspect(v):
    p = rb_inspect_cstr(_v(v))
    if not p:
        return '<inspect failed>'
    return rffi.charp2str(p)


def special_consts():
    """(Qfalse, Qnil, Qtrue, FIXNUM_FLAG) as this libruby defines them."""
    with lltype.scoped_alloc(rffi.CArray(VALUE), 4) as out:
        rb_special_consts(rffi.ptradd(out, 0), rffi.ptradd(out, 1),
                          rffi.ptradd(out, 2), rffi.ptradd(out, 3))
        return (rffi.cast(lltype.Signed, out[0]),
                rffi.cast(lltype.Signed, out[1]),
                rffi.cast(lltype.Signed, out[2]),
                rffi.cast(lltype.Signed, out[3]))


def core_classes():
    with lltype.scoped_alloc(rffi.CArray(VALUE), NCLASS) as out:
        rb_core_classes(out)
        result = [0] * NCLASS
        i = 0
        while i < NCLASS:
            result[i] = rffi.cast(lltype.Signed, out[i])
            i += 1
        return result


RANGE_BEG = 0
RANGE_END = 1
RANGE_EXCL = 2


def range_part(v, which):
    """One Range field, or Qundef when v is not a direct Range."""
    return rffi.cast(lltype.Signed,
                     rb_range_part(_v(v), rffi.cast(rffi.INT, which)))


def struct_member_index(klass, rid):
    return rffi.cast(lltype.Signed,
                     rb_struct_member_index(_v(klass), _v(rid)))


def struct_arity(klass):
    """Members of a positional Struct class, -1 otherwise; asked once."""
    return rffi.cast(lltype.Signed, rb_struct_arity(_v(klass)))


def obj_alloc(klass):
    state = _enter_status()
    v = rb_obj_alloc(_v(klass), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('allocate')
    return ret


STRUCT_LAYOUT_N = 6


def struct_layout():
    out = [0] * STRUCT_LAYOUT_N
    with lltype.scoped_alloc(INTP.TO, STRUCT_LAYOUT_N) as buf:
        rb_struct_layout(buf)
        for i in range(STRUCT_LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out


LAYOUT_N = 17


def object_layout():
    out = [0] * LAYOUT_N
    with lltype.scoped_alloc(rffi.LONGP.TO, LAYOUT_N) as buf:
        rb_object_layout(buf)
        for i in range(LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out


def shape_iv_index(shape_id, rid):
    """Slot holding rid in shape_id: >= 0 found, -1 absent, -2 no fast path."""
    with lltype.scoped_alloc(INTP.TO, 1) as idx:
        idx[0] = rffi.cast(rffi.INT, -1)
        found = rffi.cast(lltype.Signed,
                          rb_shape_iv_index(rffi.cast(rffi.UINT, shape_id),
                                            _v(rid), idx))
        slot = rffi.cast(lltype.Signed, idx[0])
    if found == 1:
        return slot
    if found == 0:
        return -1
    return -2


def shape_add_ivar_slot(before, after, rid):
    """Slot a raw store may put rid in going before->after, else -1."""
    with lltype.scoped_alloc(INTP.TO, 1) as idx:
        idx[0] = rffi.cast(rffi.INT, -1)
        ok = rffi.cast(lltype.Signed,
                       rb_shape_add_ivar_fits(rffi.cast(rffi.UINT, before),
                                              rffi.cast(rffi.UINT, after),
                                              _v(rid), idx))
        slot = rffi.cast(lltype.Signed, idx[0])
    if ok == 1:
        return slot
    return -1


def obj_is_kind_of(obj, klass):
    state = _enter_status()
    r = rffi.cast(lltype.Signed, rb_obj_is_kind_of(_v(obj), _v(klass),
                                                   state))
    failed = _leave_status(state)
    if failed:
        _failed('kind_of?')
    return r != 0
