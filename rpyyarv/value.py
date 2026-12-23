from rpyyarv.rlib import (LONG_BIT, bits2float, elidable, float2bits, intmask,
                  r_uint, header_half, header_word, ovfcheck,
                  raw_word, set_raw_half, set_raw_word)

from rpyyarv.hostconsts import (
    Q_FALSE, Q_NIL, Q_TRUE, Q_UNDEF, FIXNUM_FLAG, IMMEDIATE_MASK,
    USE_FLONUM, FLONUM_MASK, FLONUM_FLAG, SYMBOL_MASK, SYMBOL_FLAG,
    FLAGS_WORD, KLASS_WORD, FLOAT_VALUE_WORD,
    T_MASK, T_OBJECT, T_CLASS, T_MODULE, T_STRING, T_ARRAY, T_STRUCT, T_DATA,
    T_HASH, T_SYMBOL, STR_NOEMBED, STR_LEN_WORD, STR_HEAP_PTR_WORD,
    STR_EMBED_BYTE, HASH_PASS_AS_KEYWORDS, HASH_ST_TABLE,
    HASH_PROC_DEFAULT, HASH_IFNONE_WORD,
    FL_FREEZE, FL_SINGLETON, FL_SHAREABLE, FL_TYPED_DATA,
    SHAPE_SHIFT, SHAPE_ID_BITS, SHAPE_ID_FIELD, FIELDS_WORD,
    IV_HEAP_MASK, IV_HEAP_BITS, IV_HEAP_BASE, IV_HEAP_IS_OBJECT,
    SHAPE_OBJECT_MASK, SHAPE_FROZEN, SLOT_IN_HEAP,
    CLASS_FIELDS_WORD, DATA_FIELDS_WORD, RCLASS_BOXABLE,
    ARY_EMBED_FLAG, ARY_EMBED_LEN_SHIFT, ARY_EMBED_LEN_MASK,
    ARY_HEAP_LEN_WORD, ARY_HEAP_CAPA_WORD, ARY_HEAP_PTR_WORD,
    ARY_EMBED_WORD, ARY_SHARED_FLAG, ARY_SHARED_ROOT_FLAG,
    STRUCT_EMBED_LEN_SHIFT, STRUCT_EMBED_LEN_MASK, STRUCT_HEAP_LEN_WORD,
    STRUCT_HEAP_PTR_WORD, STRUCT_EMBED_WORD)

assert LONG_BIT == 64 and USE_FLONUM and not SHAPE_ID_FIELD
assert Q_FALSE == 0 and Q_NIL == 4

FLONUM_ZERO = -0x7ffffffffffffffe
FLONUM_RESERVED = 0x3000000000000000
FLONUM_ROT = 3

DECLINED_BIT = 0x10
DECLINED = Q_UNDEF | DECLINED_BIT
FAILED = Q_UNDEF | 0x40

SHAPE_MASK = (1 << SHAPE_ID_BITS) - 1
SHAPE_HALF = SHAPE_SHIFT // SHAPE_ID_BITS

IV_HEADER_MASK = -(1 << SHAPE_SHIFT) | IV_HEAP_MASK | T_MASK
IV_SET_HEADER_MASK = IV_HEADER_MASK | FL_FREEZE


def shape_id(v):
    return header_half(v, SHAPE_HALF)


def set_shape_id(v, shape):
    set_raw_half(v, SHAPE_HALF, shape)


def answered(v):
    return v & ~DECLINED_BIT != Q_UNDEF


def struct_len(v):
    flags = header_word(v, FLAGS_WORD)
    n = (flags & STRUCT_EMBED_LEN_MASK) >> STRUCT_EMBED_LEN_SHIFT
    if n != 0:
        return n
    return raw_word(v, STRUCT_HEAP_LEN_WORD)


def struct_at(v, i):
    flags = header_word(v, FLAGS_WORD)
    if flags & STRUCT_EMBED_LEN_MASK:
        return raw_word(v, STRUCT_EMBED_WORD + i)
    return raw_word(raw_word(v, STRUCT_HEAP_PTR_WORD), i)


C_OBJECT = 0
C_INTEGER = 1
C_FLOAT = 2
C_SYMBOL = 3
C_NILCLASS = 4
C_TRUECLASS = 5
C_FALSECLASS = 6
C_STRING = 7
C_ARRAY = 8
C_HASH = 9
C_CLASS = 10
C_MODULE = 11
C_BASIC_OBJECT = 12
C_MATH = 13
C_STRUCT = 14
NCLASS = 15

FIXNUM_MAX = (1 << (LONG_BIT - 2)) - 1
FIXNUM_MIN = -(1 << (LONG_BIT - 2))


def is_fixnum(v):
    return (v & FIXNUM_FLAG) != 0


def fix2int(v):
    return v >> 1


def fixable(n):
    return n >= FIXNUM_MIN and n <= FIXNUM_MAX


def int2fix(n):
    return (n << 1) | FIXNUM_FLAG


def fix_add(a, b):
    twice = b - FIXNUM_FLAG
    try:
        return ovfcheck(a + twice)
    except OverflowError:
        raise OverflowError


def fix_sub(a, b):
    try:
        twice = ovfcheck(a - b)
    except OverflowError:
        raise OverflowError
    return twice + FIXNUM_FLAG


def is_true(v):
    return (v & ~Q_NIL) != 0


def newbool(flag):
    if flag:
        return Q_TRUE
    return Q_FALSE


def is_heap_obj(v):
    return v != 0 and (v & IMMEDIATE_MASK) == 0


def is_immediate(v):
    return v == 0 or (v & IMMEDIATE_MASK) != 0


class _Classes(object):
    def __init__(self):
        self.tab = [0] * NCLASS


classes = _Classes()


def install_classes(host_class):
    classes.tab = [host_class(i) for i in range(NCLASS)]


@elidable
def core_class(i):
    return classes.tab[i]


def heap_type(v):
    return header_word(v, FLAGS_WORD) & T_MASK


def heap_frozen(v):
    return (header_word(v, FLAGS_WORD) & FL_FREEZE) != 0


def is_class(v, singleton):
    if not is_heap_obj(v):
        return False
    kind = header_word(v, FLAGS_WORD) & (T_MASK | FL_SINGLETON)
    return kind == (T_CLASS | FL_SINGLETON if singleton else T_CLASS)


def is_plain_hash(v):
    return is_heap_obj(v) and header_word(v, KLASS_WORD) == core_class(C_HASH)


def class_of(v):
    if is_heap_obj(v):
        return header_word(v, KLASS_WORD)
    if (v & FIXNUM_FLAG) != 0:
        return core_class(C_INTEGER)
    if (v & FLONUM_MASK) == FLONUM_FLAG:
        return core_class(C_FLOAT)
    if (v & SYMBOL_MASK) == SYMBOL_FLAG:
        return core_class(C_SYMBOL)
    if v == Q_FALSE:
        return core_class(C_FALSECLASS)
    if v == Q_NIL:
        return core_class(C_NILCLASS)
    if v == Q_TRUE:
        return core_class(C_TRUECLASS)
    return 0


def is_flonum(v):
    return (v & FLONUM_MASK) == FLONUM_FLAG


def is_heap_float(v):
    return (is_heap_obj(v)
            and header_word(v, KLASS_WORD) == core_class(C_FLOAT))


def is_float(v):
    return is_flonum(v) or is_heap_float(v)


def float_val(v):
    if not is_flonum(v):
        return bits2float(raw_word(v, FLOAT_VALUE_WORD))
    if v == FLONUM_ZERO:
        return 0.0
    u = r_uint(v)
    x = (r_uint(2) - (u >> (LONG_BIT - 1))) | (u & ~r_uint(FLONUM_MASK))
    return bits2float(intmask((x >> FLONUM_ROT)
                              | (x << (LONG_BIT - FLONUM_ROT))))


def dbl2flonum(v):
    w = float2bits(v)
    u = r_uint(w)
    exp3 = intmask(u >> (LONG_BIT - 4)) & 0x7
    if ((exp3 + 1) >> 1) == 2 and w != FLONUM_RESERVED:
        return intmask((((u << FLONUM_ROT)
                         | (u >> (LONG_BIT - FLONUM_ROT))) & ~r_uint(0x01))
                       | r_uint(FLONUM_FLAG))
    if w == 0:
        return FLONUM_ZERO
    return Q_UNDEF


def is_plain_array(v):
    return (is_heap_obj(v)
            and header_word(v, KLASS_WORD) == core_class(C_ARRAY))


def _made_by(v, kind, klass):
    return (is_heap_obj(v)
            and (header_word(v, KLASS_WORD) == core_class(klass)
                 or heap_type(v) == kind))


def is_array(v):
    return _made_by(v, T_ARRAY, C_ARRAY)


def is_string(v):
    return (is_heap_obj(v)
            and header_word(v, FLAGS_WORD) & T_MASK == T_STRING)


def is_hash(v):
    return _made_by(v, T_HASH, C_HASH)


def is_kw_hash(v):
    want = T_HASH | HASH_PASS_AS_KEYWORDS
    return (is_heap_obj(v)
            and header_word(v, FLAGS_WORD) & (T_MASK | HASH_PASS_AS_KEYWORDS)
            == want)


def hash_ar_table(v):
    return header_word(v, FLAGS_WORD) & HASH_ST_TABLE == 0


def hash_proc_default(v):
    return header_word(v, FLAGS_WORD) & HASH_PROC_DEFAULT != 0


def hash_ifnone(v):
    return raw_word(v, HASH_IFNONE_WORD)


def is_symbol(v):
    if (v & SYMBOL_MASK) == SYMBOL_FLAG:
        return True
    return (is_heap_obj(v)
            and header_word(v, FLAGS_WORD) & T_MASK == T_SYMBOL)


def is_class_or_module(v):
    if not is_heap_obj(v):
        return False
    t = header_word(v, FLAGS_WORD) & T_MASK
    return t == T_CLASS or t == T_MODULE


def str_len(v):
    return raw_word(v, STR_LEN_WORD)


def str_ptr(v):
    if header_word(v, FLAGS_WORD) & STR_NOEMBED:
        return raw_word(v, STR_HEAP_PTR_WORD)
    return v + STR_EMBED_BYTE


def is_plain_string(v):
    return (is_heap_obj(v)
            and header_word(v, KLASS_WORD) == core_class(C_STRING))


def ary_len(v):
    flags = header_word(v, FLAGS_WORD)
    if flags & ARY_EMBED_FLAG:
        return (flags & ARY_EMBED_LEN_MASK) >> ARY_EMBED_LEN_SHIFT
    return raw_word(v, ARY_HEAP_LEN_WORD)


def ary_at(v, i):
    flags = header_word(v, FLAGS_WORD)
    if flags & ARY_EMBED_FLAG:
        return raw_word(v, ARY_EMBED_WORD + i)
    return raw_word(raw_word(v, ARY_HEAP_PTR_WORD), i)


def ary_writable(v):
    flags = header_word(v, FLAGS_WORD)
    return (flags & (FL_FREEZE | ARY_SHARED_FLAG | ARY_SHARED_ROOT_FLAG)) == 0


def ary_set(v, i, val):
    flags = header_word(v, FLAGS_WORD)
    if flags & ARY_EMBED_FLAG:
        set_raw_word(v, ARY_EMBED_WORD + i, val)
    else:
        set_raw_word(raw_word(v, ARY_HEAP_PTR_WORD), i, val)


def ary_try_append(v, val):
    flags = header_word(v, FLAGS_WORD)
    if flags & (FL_FREEZE | ARY_SHARED_FLAG | ARY_SHARED_ROOT_FLAG):
        return False
    n = ary_len(v)
    if flags & ARY_EMBED_FLAG:
        return False
    if n >= raw_word(v, ARY_HEAP_CAPA_WORD):
        return False
    set_raw_word(raw_word(v, ARY_HEAP_PTR_WORD), n, val)
    set_raw_word(v, ARY_HEAP_LEN_WORD, n + 1)
    return True


def repr_of(v):
    if is_fixnum(v):
        return str(fix2int(v))
    if v == Q_NIL:
        return 'nil'
    if v == Q_TRUE:
        return 'true'
    if v == Q_FALSE:
        return 'false'
    if v == Q_UNDEF:
        return 'undef'
    return '<VALUE %d>' % v
