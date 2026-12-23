from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP,
                                _enter_status, _leave_status, _failed)
from rpyyarv.boot._shim import shim
from rpyyarv import value as _value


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

from rpyyarv.value import is_array, is_symbol, is_string, is_hash
from rpyyarv.value import is_class_or_module as is_class

_CORE_CLASSES = [
    (_value.C_OBJECT, 'rb_cObject'),
    (_value.C_INTEGER, 'rb_cInteger'),
    (_value.C_FLOAT, 'rb_cFloat'),
    (_value.C_SYMBOL, 'rb_cSymbol'),
    (_value.C_NILCLASS, 'rb_cNilClass'),
    (_value.C_TRUECLASS, 'rb_cTrueClass'),
    (_value.C_FALSECLASS, 'rb_cFalseClass'),
    (_value.C_STRING, 'rb_cString'),
    (_value.C_ARRAY, 'rb_cArray'),
    (_value.C_HASH, 'rb_cHash'),
    (_value.C_CLASS, 'rb_cClass'),
    (_value.C_MODULE, 'rb_cModule'),
    (_value.C_BASIC_OBJECT, 'rb_cBasicObject'),
    (_value.C_MATH, 'rb_mMath'),
    (_value.C_STRUCT, 'rb_cStruct'),
]
core_class = shim(
    'core_class', 'int which', 'VALUE', 'switch (which) {%s default: return 0; }'
    % ''.join(' case %d: return %s;' % row for row in _CORE_CLASSES),
    reenters=False, gc=False)

num2long = shim('num2long', 'VALUE v', 'long',
                'FIXNUM_P(v) ? FIX2LONG(v) : 0', reenters=False, gc=False)

alloc_entry = shim('alloc_entry', 'VALUE klass', 'VALUE',
                   '(VALUE)rb_rpyyarv_alloc_entry(klass)',
                   reenters=False, gc=False)

obj_alloc_checked = shim('obj_alloc_checked', 'VALUE klass', 'VALUE',
                         'rb_rpyyarv_obj_alloc(klass)',
                         reenters=False)

alloc_with = shim('alloc_with', 'VALUE klass, VALUE func', 'VALUE',
                  'rb_rpyyarv_alloc_with(klass, (const void *)func)',
                  reenters=False)

struct_set = shim('struct_set', 'VALUE obj, int index, VALUE v', 'void',
                  'RSTRUCT_SET(obj, index, v)', reenters=False, gc=False)

struct_alloc = shim('struct_alloc', 'VALUE klass', 'VALUE', '''
    if (SPECIAL_CONST_P(klass) || !RB_TYPE_P(klass, T_CLASS)
        || RCLASS_SINGLETON_P(klass) || !RCLASS_INITIALIZED_P(klass))
        return Qundef;
    return rb_obj_alloc(klass);''', raises=False)



rb_inspect_cstr = _ext('rpyyarv_inspect_cstr', [VALUE], rffi.CCHARP, reenters=True,
                       raises=False)




















rb_special_consts = _ext('rpyyarv_special_consts',
                         [VALUEP, VALUEP, VALUEP, VALUEP], lltype.Void,
reenters=False, gc=False)


rb_shape_iv_index = _ext('rpyyarv_shape_iv_index',
                         [rffi.UINT, VALUE, INTP], rffi.INT,
                         reenters=False, gc=False)


rb_shape_add_ivar_fits = _ext('rpyyarv_shape_add_ivar_fits',
                              [rffi.UINT, rffi.UINT, VALUE, INTP], rffi.INT,
reenters=False, gc=False)


rb_object_layout = _ext('rpyyarv_object_layout', [rffi.LONGP], lltype.Void,
                        reenters=False, gc=False)




rb_obj_is_kind_of = _ext('rpyyarv_obj_is_kind_of', [VALUE, VALUE, INTP],
                         rffi.INT, reenters=True)


rb_range_part = _ext('rpyyarv_range_part', [VALUE, rffi.INT], VALUE,
                     reenters=False, gc=False)


rb_struct_layout = _ext('rpyyarv_struct_layout', [INTP], lltype.Void,
                        reenters=False, gc=False)


rb_struct_arity = _ext('rpyyarv_struct_arity', [VALUE], rffi.LONG,
                       reenters=True, raises=False)








def inspect(v):
    p = rb_inspect_cstr(_v(v))
    if not p:
        return '<inspect failed>'
    return rffi.charp2str(p)


def special_consts():
    with lltype.scoped_alloc(rffi.CArray(VALUE), 4) as out:
        rb_special_consts(rffi.ptradd(out, 0), rffi.ptradd(out, 1),
                          rffi.ptradd(out, 2), rffi.ptradd(out, 3))
        return (rffi.cast(lltype.Signed, out[0]),
                rffi.cast(lltype.Signed, out[1]),
                rffi.cast(lltype.Signed, out[2]),
                rffi.cast(lltype.Signed, out[3]))


RANGE_BEG = 0
RANGE_END = 1
RANGE_EXCL = 2


def range_part(v, which):
    return rffi.cast(lltype.Signed,
                     rb_range_part(_v(v), rffi.cast(rffi.INT, which)))


def struct_arity(klass):
    return rffi.cast(lltype.Signed, rb_struct_arity(_v(klass)))


STRUCT_LAYOUT_N = 6


def struct_layout():
    out = [0] * STRUCT_LAYOUT_N
    with lltype.scoped_alloc(INTP.TO, STRUCT_LAYOUT_N) as buf:
        rb_struct_layout(buf)
        for i in range(STRUCT_LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out


LAYOUT_N = 20


def object_layout():
    out = [0] * LAYOUT_N
    with lltype.scoped_alloc(rffi.LONGP.TO, LAYOUT_N) as buf:
        rb_object_layout(buf)
        for i in range(LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out


def shape_iv_index(shape_id, rid):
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
