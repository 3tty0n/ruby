"""array.c: Array construction, access, and mutation."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP, MAX_ARGC,
                                _enter_status, _leave_status, _enter_argv,
                                _leave_argv, _failed)
from rpyyarv.boot._shim import shim


# The uncommon bsearch result can run a user-defined <=> or raise.
bsearch_sign = shim('bsearch_sign', 'VALUE v', 'VALUE', """
    if (!rb_obj_is_kind_of(v, rb_cNumeric))
        rb_raise(rb_eTypeError, "wrong argument type %"PRIsVALUE
                 " (must be numeric, true, false or nil)", rb_obj_class(v));
    VALUE zero = INT2FIX(0);
    VALUE cmp = rb_funcallv(v, rb_intern("<=>"), 1, &zero);
    return INT2FIX(rb_cmpint(cmp, v, zero));""", protect='Array#bsearch_index')

cmp_sign = shim('cmp_sign', 'VALUE cmp, VALUE lhs, VALUE rhs', 'VALUE', """
    return INT2FIX(rb_cmpint(cmp, lhs, rhs));""", protect='rb_cmpint')


# Short literals can stay in registers until their elements are on the
# machine stack, where a GC during allocation sees them.
ary_new_short = shim('ary_new_short', 'int n, VALUE a, VALUE b, VALUE c',
                     'VALUE', """
    const VALUE values[3] = {a, b, c};
    return rb_ary_new_from_values(n, values);""")


ary_len = shim('ary_len', 'VALUE v', 'long', '''
    if (!RB_TYPE_P(v, T_ARRAY)) return -1;
    return RARRAY_LEN(v);''', reenters=False, gc=False)

ary_entry = shim('ary_entry', 'VALUE v, long i', 'VALUE', 'rb_ary_entry(v, i)')

ary_subseq = shim('ary_subseq', 'VALUE v, long beg, long length', 'VALUE',
                  'rb_ary_subseq(v, beg, length)')

ary_resurrect = shim('ary_resurrect', 'VALUE ary', 'VALUE',
                     'rb_ary_resurrect(ary)', protect='Array#dup')

ary_store = shim('ary_store', 'VALUE ary, long idx, VALUE val', 'void',
                 'rb_ary_store(ary, idx, val)', protect='Array#[]=')

# No rb_protect: a fresh array, unfrozen, unshared, 0 <= idx < capacity.
ary_store_fresh = shim('ary_store_fresh', 'VALUE ary, long idx, VALUE val',
                       'void', 'rb_ary_store(ary, idx, val)')

ary_new_capa = shim('ary_new_capa', 'long capa', 'VALUE',
                    'rb_ary_new_capa(capa)', protect='Array.new')

# No rb_protect: interp.py checks 0 <= capa; only NoMemoryError remains.
ary_new_capa_fast = shim('ary_new_capa_fast', 'long capa', 'VALUE',
                         'rb_ary_new_capa(capa)')

ary_pop = shim('ary_pop_fast', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_ARRAY) || OBJ_FROZEN(v)) return Qundef;
    return rb_ary_pop(v);''', reenters=False)

ary_push1 = shim('ary_push1', 'VALUE v, VALUE elt', 'VALUE', '''
    if (!RB_TYPE_P(v, T_ARRAY) || OBJ_FROZEN(v)) return Qundef;
    return rb_ary_push(v, elt);''', reenters=False)

ary_shift = shim('ary_shift_fast', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_ARRAY) || OBJ_FROZEN(v)) return Qundef;
    return rb_ary_shift(v);''', reenters=False)

ary_unshift1 = shim('ary_unshift1', 'VALUE v, VALUE elt', 'VALUE', '''
    if (!RB_TYPE_P(v, T_ARRAY) || OBJ_FROZEN(v)) return Qundef;
    return rb_ary_unshift(v, elt);''', reenters=False)

ary_hash_freeze = shim('ary_hash_freeze', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_ARRAY) && !RB_TYPE_P(v, T_HASH)) return Qundef;
    return rb_obj_freeze(v);''', reenters=False)


# to_ary when the object has one, otherwise a one-element Array.
ary_to_ary = shim('ary_to_ary', 'VALUE obj', 'VALUE', 'rb_ary_to_ary(obj)',
                  protect='to_ary')









rb_ary_new = _ext('rpyyarv_ary_new', [rffi.INT, VALUEP], VALUE, reenters=True)


rb_array_layout = _ext('rpyyarv_array_layout', [INTP], lltype.Void,
                       reenters=False, gc=False)












rb_ary_new_filled_fast = _ext('rpyyarv_ary_new_filled_fast', [rffi.LONG, VALUE],
                              VALUE, reenters=True)


rb_ary_new_filled = _ext('rpyyarv_ary_new_filled', [rffi.LONG, VALUE, INTP],
                         VALUE, reenters=True)


rb_ary_cat = _ext('rpyyarv_ary_cat', [VALUE, rffi.INT, VALUEP, INTP],
                  lltype.Void, reenters=True)













rb_ary_flatten_bang1 = _ext('rpyyarv_ary_flatten_bang1', [VALUE], VALUE,
                            reenters=False)


rb_splat_array = _ext('rpyyarv_splat_array', [VALUE, rffi.INT, INTP], VALUE, reenters=True)


rb_concat_array = _ext('rpyyarv_concat_array', [VALUE, VALUE, rffi.INT, INTP], VALUE, reenters=True)




def ary_new(values):
    n = len(values)
    if n > MAX_ARGC:
        return _ary_new_chunked(values)
    buf = _enter_argv(n)
    i = 0
    while i < n:
        buf[i] = rffi.cast(VALUE, values[i])
        i += 1
    ret = rffi.cast(lltype.Signed, rb_ary_new(rffi.cast(rffi.INT, n), buf))
    _leave_argv(buf)
    return ret


def _ary_new_chunked(values):
    """`ary` is an RPython local; the conservative stack scan covers it."""
    n = len(values)
    ary = ary_new_capa(n)
    at = 0
    while at < n:
        count = n - at
        if count > MAX_ARGC:
            count = MAX_ARGC
        with lltype.scoped_alloc(rffi.CArray(VALUE), count + 1) as buf:
            i = 0
            while i < count:
                buf[i] = rffi.cast(VALUE, values[at + i])
                i += 1
            state = _enter_status()
            rb_ary_cat(rffi.cast(VALUE, ary), rffi.cast(rffi.INT, count),
                       buf, state)
            failed = _leave_status(state)
        if failed:
            _failed('Array#concat')
        at += count
    return ary


def ary_new_filled_fast(n, val):
    return rffi.cast(lltype.Signed,
                     rb_ary_new_filled_fast(rffi.cast(rffi.LONG, n), _v(val)))


def ary_new_filled(n, val):
    state = _enter_status()
    v = rb_ary_new_filled(rffi.cast(rffi.LONG, n), _v(val), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('Array.new')
    return ret


ARRAY_LAYOUT_N = 10


def array_layout():
    out = [0] * ARRAY_LAYOUT_N
    with lltype.scoped_alloc(INTP.TO, ARRAY_LAYOUT_N) as buf:
        rb_array_layout(buf)
        for i in range(ARRAY_LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out


def ary_flatten_bang1(v):
    return rffi.cast(lltype.Signed, rb_ary_flatten_bang1(_v(v)))


def splat_array(ary, flag):
    state = _enter_status()
    v = rb_splat_array(_v(ary), rffi.cast(rffi.INT, flag), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('to_a')
    return ret


def concat_array(ary1, ary2, to):
    state = _enter_status()
    v = rb_concat_array(_v(ary1), _v(ary2), rffi.cast(rffi.INT, 1 if to else 0),
                        state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('to_a')
    return ret
