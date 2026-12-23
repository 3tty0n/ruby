from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv.host import arrays
from rpyyarv import dispatch
from rpyyarv import value
from rpyyarv.rlib import always_inline, promote, specialize
from rpyyarv.site_cases import ANY, TAKE, Case, Group, make_case_table
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import (_ary_op, _core_op, _cruby_owns, _dbl,
                                  _fix2, _flt2, _int_op, _owned_by_core)
from rpyyarv.helpers.array import (_ary_eq_false, ary_flatten_bang,
                                   ary_hash_freeze, ary_pop, ary_shift,
                                   ary_sub_length)
from rpyyarv.helpers.hash import hash_aref, hash_aset, hash_keys, hash_measure
from rpyyarv.helpers.numeric import (flt_abs, num_zero_p, nil_to_i)
from rpyyarv.helpers.numeric import (flt_to_i, flt_uminus, int_abs,
                                     int_bitref, int_to_s, int_uminus, to_f)
from rpyyarv.helpers.string import (_str_eq, ss_zero, str_ascii_only_p,
                                    str_bytesize, str_case, str_dup,
                                    string_measure, str_to_s, str_uminus)
from rpyyarv.helpers.symbol import _sym_eq, sym_name, sym_to_s


def instance_eval_pristine(mid):
    if mid == INSTANCE_EVAL:
        return _core_op(value.C_BASIC_OBJECT, B_BASIC_INSTANCE_EVAL,
                        INSTANCE_EVAL)
    return _core_op(value.C_BASIC_OBJECT, B_BASIC_INSTANCE_EXEC, INSTANCE_EXEC)


def identity_op(recv, mid):
    if bops.disabled:
        return False
    klass = promote(value.class_of(recv))
    if klass == 0:
        return False
    if mid == NEQ:
        return (dispatch.owns_identity(klass, NEQ)
                and dispatch.owner_of(klass, EQ)
                == value.core_class(value.C_BASIC_OBJECT))
    return dispatch.owns_identity(klass, mid)


def identity_send(recv, mid):
    if mid != EQUAL_P and _sym_eq(recv, mid):
        return True
    return identity_op(recv, mid)


def kind_of(recv, target, mid):
    bit = B_KERNEL_KIND_OF if mid == KIND_OF_P else B_KERNEL_IS_A
    if not _cruby_owns(bit):
        return value.Q_UNDEF
    if value.is_immediate(target):
        return value.Q_UNDEF
    klass = promote(value.class_of(recv))
    if klass == 0:
        return value.Q_UNDEF
    got = dispatch.kind_of(klass, target)
    if got < 0:
        return value.Q_UNDEF
    return value.newbool(got == 1)


def responds_to(recv, sym):
    if (sym & value.SYMBOL_MASK) != value.SYMBOL_FLAG:
        return value.Q_UNDEF
    klass = promote(value.class_of(recv))
    if klass == 0:
        return value.Q_UNDEF
    got = dispatch.responds(klass, sym)
    if got < 0 or got == dispatch.RESPONDS_MISSING:
        return value.Q_UNDEF
    return value.newbool(got == 1)


def _real_class_of(recv, mid):
    if modules.kernel == 0 or bops.disabled:
        return 0
    klass = promote(value.class_of(recv))
    if klass == 0:
        return 0
    if not value.is_class(klass, False):
        return 0
    if dispatch.lookup(klass, mid) is not None:
        return 0
    if dispatch.owner_of(klass, mid) != modules.kernel:
        return 0
    return klass


def instance_of(recv, target):
    klass = _real_class_of(recv, INSTANCE_OF_P)
    if klass == 0:
        return value.Q_UNDEF
    if klass == target:
        return value.Q_TRUE
    if value.is_immediate(target):
        return value.Q_UNDEF
    t = value.heap_type(target)
    if t != value.T_CLASS and t != value.T_MODULE:
        return value.Q_UNDEF
    return value.Q_FALSE


def obj_class(recv):
    klass = _real_class_of(recv, CLASS_MID)
    if klass == 0:
        return value.Q_UNDEF
    return klass


def frozen_p(recv):
    if value.is_immediate(recv):
        return value.Q_UNDEF
    if _real_class_of(recv, FROZEN_P) == 0:
        return value.Q_UNDEF
    return value.newbool(value.heap_frozen(recv))


def str_eqq(a, b):
    if not value.is_plain_string(a) \
            or not _core_op(value.C_STRING, B_STR_EQQ, EQQ):
        return value.Q_UNDEF
    v = boot.str_eq(a, b)
    if v != value.Q_UNDEF:
        return v
    if value.is_immediate(b) \
            and dispatch.owner_of(promote(value.class_of(b)),
                                  TO_STR) == value.Q_NIL:
        return value.Q_FALSE
    return value.Q_UNDEF


def mod_eqq(a, b):
    if value.is_immediate(a):
        return value.Q_UNDEF
    t = value.heap_type(a)
    if t != value.T_CLASS and t != value.T_MODULE:
        return value.Q_UNDEF
    ka = promote(value.class_of(a))
    if dispatch.owner_of(ka, EQQ) != value.core_class(value.C_MODULE) \
            or dispatch.lookup(ka, EQQ) is not None:
        return value.Q_UNDEF
    kb = promote(value.class_of(b))
    if kb == 0:
        return value.Q_UNDEF
    got = dispatch.kind_of(kb, a)
    if got < 0:
        return value.Q_UNDEF
    return value.newbool(got == 1)


def eq(a, b):
    if _fix2(a, b, B_INT_EQ):
        return value.newbool(a == b)
    if _flt2(a, b, B_FLT_EQ, True):
        return value.newbool(_dbl(a) == _dbl(b))
    if b == value.Q_NIL and value.is_fixnum(a) and _int_op(B_INT_EQ) \
            and identity_op(b, EQ):
        return value.Q_FALSE
    v = _str_eq(a, b)
    if v != value.Q_UNDEF:
        return v
    if identity_send(a, EQ):
        return value.newbool(a == b)
    if _ary_eq_false(a, b):
        return value.Q_FALSE
    return value.Q_UNDEF


def neq(a, b):
    if _fix2(a, b, B_INT_EQ):
        return value.newbool(a != b)
    if _flt2(a, b, B_FLT_EQ, True):
        return value.newbool(_dbl(a) != _dbl(b))
    if b == value.Q_NIL and value.is_fixnum(a) and _int_op(B_INT_EQ) \
            and identity_op(b, EQ):
        return value.Q_TRUE
    if value.is_plain_string(a) \
            and dispatch.owns_identity(value.core_class(value.C_STRING), NEQ):
        v = _str_eq(a, b)
        if v != value.Q_UNDEF:
            return value.newbool(v == value.Q_FALSE)
    if identity_send(a, NEQ):
        return value.newbool(a != b)
    if _ary_eq_false(a, b) \
            and dispatch.owns_identity(value.core_class(value.C_ARRAY), NEQ):
        return value.Q_TRUE
    return value.Q_UNDEF


def range_part(recv, mid):
    if value.is_immediate(recv):
        return value.Q_UNDEF
    if mid == BEGIN and _cruby_owns(B_RNG_BEGIN):
        return boot.range_part(recv, boot.RANGE_BEG)
    if mid == END and _cruby_owns(B_RNG_END):
        return boot.range_part(recv, boot.RANGE_END)
    if mid == EXCLUDE_END_P and _cruby_owns(B_RNG_EXCL):
        return boot.range_part(recv, boot.RANGE_EXCL)
    return value.Q_UNDEF


def range_include(recv, arg, mid):
    if value.is_immediate(recv) or not value.is_fixnum(arg) \
            or value.heap_type(recv) \
            != value.T_STRUCT:
        return value.Q_UNDEF
    beg = boot.range_part(recv, boot.RANGE_BEG)
    if not value.is_fixnum(beg):
        return value.Q_UNDEF
    end = boot.range_part(recv, boot.RANGE_END)
    if not value.is_fixnum(end):
        return value.Q_UNDEF
    klass = promote(value.class_of(recv))
    if dispatch.owner_of(klass, mid) != klass \
            or dispatch.lookup_core(klass, mid) is not None:
        return value.Q_UNDEF
    v = value.fix2int(arg)
    if v < value.fix2int(beg):
        return value.Q_FALSE
    e = value.fix2int(end)
    if boot.range_part(recv, boot.RANGE_EXCL) == value.Q_TRUE:
        return value.newbool(v < e)
    return value.newbool(v <= e)


def _no_context(code, ctx):
    return True


def _no_owner(name, owner, ctx):
    return True


@always_inline
def _as_is(frame, at, v, ctx):
    return v


def value_table(cases):
    @always_inline
    @specialize.arg(2)
    def operand(frame, at, i, ctx):
        return ctx[i]
    return make_case_table(cases, value.Q_UNDEF, _no_context, _no_owner,
                           operand, _as_is)


def _zero(name, answer, named=False):
    return Case(name, answer, argc=0, kind=TAKE, named=named)


def zero_arg(recv, mid):
    return _zero_arg_cases(mid, 0, None, None, 0, (recv,))


def aref(recv, idx):
    v = hash_aref(recv, idx)
    if v != value.Q_UNDEF:
        return v
    if value.is_plain_array(recv) and value.is_fixnum(idx) \
            and _ary_op(B_ARY_AREF):
        i = value.fix2int(idx)
        n = value.ary_len(recv)
        if i < 0:
            i += n
        if i >= 0 and i < n:
            return value.ary_at(recv, i)
        return value.Q_NIL
    if value.is_plain_string(recv) and value.is_fixnum(idx) \
            and dispatch.lookup_core(value.core_class(value.C_STRING),
                                     AREF) is None:
        v = boot.str_char_at(recv, idx)
        if v != value.Q_UNDEF:
            return v
    return int_bitref(recv, idx)


def aset(recv, idx, val):
    if value.is_plain_array(recv) and value.is_fixnum(idx) \
            and _ary_op(B_ARY_ASET):
        arrays.store(recv, value.fix2int(idx), val)
        return val
    v = hash_aset(recv, idx, val)
    if v != value.Q_UNDEF:
        return val
    return value.Q_UNDEF


def _measure(recv, mid):
    if value.is_plain_string(recv):
        return string_measure(recv, mid)
    if value.is_plain_hash(recv):
        return hash_measure(recv, mid)
    return value.Q_UNDEF


def length(recv):
    if value.is_plain_array(recv) and _ary_op(B_ARY_LENGTH):
        return value.int2fix(value.ary_len(recv))
    return _measure(recv, LENGTH)


def size(recv):
    if value.is_plain_array(recv) and _ary_op(B_ARY_SIZE):
        return value.int2fix(value.ary_len(recv))
    return _measure(recv, SIZE)


def empty_p(recv):
    if value.is_plain_array(recv) and _ary_op(B_ARY_EMPTY_P):
        return value.newbool(value.ary_len(recv) == 0)
    return _measure(recv, EMPTY_P)


def nil_p(recv):
    if recv == value.Q_NIL:
        if _cruby_owns(B_NIL_NIL_P) \
                and dispatch.lookup_core(value.core_class(value.C_NILCLASS),
                                         NIL_P) is None:
            return value.Q_TRUE
        return value.Q_UNDEF
    if modules.kernel == 0 or not _cruby_owns(B_KERNEL_NIL_P):
        return value.Q_UNDEF
    klass = promote(value.class_of(recv))
    if klass == 0:
        return value.Q_UNDEF
    if dispatch.lookup(klass, NIL_P) is not None:
        return value.Q_UNDEF
    if not dispatch.publicly(klass, NIL_P, modules.kernel):
        return value.Q_UNDEF
    return value.Q_FALSE


def container_dup(recv):
    if value.is_plain_array(recv):
        klass = value.core_class(value.C_ARRAY)
    elif value.is_plain_hash(recv):
        klass = value.core_class(value.C_HASH)
    else:
        return value.Q_UNDEF
    if bops.disabled or dispatch.lookup(klass, DUP) is not None \
            or dispatch.owner_of(klass, DUP) != modules.kernel \
            or not dispatch.core_intact(klass, INITIALIZE_COPY) \
            or not dispatch.core_intact(klass, INITIALIZE_DUP):
        return value.Q_UNDEF
    return boot.container_dup(recv)


def opt_not(recv):
    if bops.disabled:
        return value.Q_UNDEF
    return value.newbool(not value.is_true(recv))


ZERO_ARG_CASES = [
    _zero(CLASS_MID, obj_class),
    _zero(FROZEN_P, frozen_p),
    _zero(ABS, int_abs),
    _zero(ABS, flt_abs),
    _zero(ZERO_P, num_zero_p),
    _zero(TO_I, flt_to_i),
    _zero(TO_I, nil_to_i),
    _zero(TO_F, to_f),
    _zero(NAME, sym_name),
    _zero(TO_S, str_to_s),
    _zero(TO_S, sym_to_s),
    _zero(TO_S, int_to_s),
    _zero(UMINUS, flt_uminus),
    _zero(UMINUS, int_uminus),
    _zero(UMINUS, str_uminus),
    _zero(POP_MID, ary_pop),
    _zero(SHIFT_MID, ary_shift),
    _zero(FLATTEN_BANG_MID, ary_flatten_bang),
    _zero(FREEZE, ary_hash_freeze),
    _zero(KEYS_MID, hash_keys),
    _zero(EMPTY_P, empty_p),
    _zero(POS_MID, ss_zero, True),
    _zero(EOS_P_MID, ss_zero, True),
    _zero(MATCHED_SIZE, ss_zero, True),
    _zero(DOWNCASE, str_case, True),
    _zero(DOWNCASE_BANG, str_case, True),
    _zero(UPCASE, str_case, True),
    _zero(UPCASE_BANG, str_case, True),
    _zero(DUP, str_dup),
    _zero(DUP, container_dup),
    _zero(LENGTH, ary_sub_length, True),
    _zero(LENGTH, _measure, True),
    _zero(SIZE, ary_sub_length, True),
    _zero(SIZE, _measure, True),
    _zero(BYTESIZE, str_bytesize),
    _zero(ASCII_ONLY_P, str_ascii_only_p),
    _zero(ANY, range_part, True),
]

_zero_arg_cases = value_table([Group([], ZERO_ARG_CASES)])
