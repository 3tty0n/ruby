from __future__ import absolute_import

import math

from rpyyarv import boot
from rpyyarv.host import arrays
from rpyyarv import dispatch
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.rlib import INFINITY, LONG_BIT, NAN, ovfcheck
from rpyyarv.helpers.core import *
from rpyyarv.helpers.core import (_ary_op, _core_op, _cruby_owns, _dbl,
                                  _fix2, _flt2, _flt_owns, _from_dbl,
                                  _from_int, _int_op, _int_owns, _mixable,
                                  _owned_by_core)
from rpyyarv.helpers.string import str_concat


def add(a, b):
    if _fix2(a, b, B_INT_PLUS):
        try:
            return value.fix_add(a, b)
        except OverflowError:
            return rubycall.to_bignum(value.fix2int(a) + value.fix2int(b))
    if _flt2(a, b, B_FLT_PLUS):
        return _from_dbl(_dbl(a) + _dbl(b))
    return value.Q_UNDEF


def sub(a, b):
    if _fix2(a, b, B_INT_MINUS):
        try:
            return value.fix_sub(a, b)
        except OverflowError:
            return rubycall.to_bignum(value.fix2int(a) - value.fix2int(b))
    if _flt2(a, b, B_FLT_MINUS):
        return _from_dbl(_dbl(a) - _dbl(b))
    return value.Q_UNDEF


def mul(a, b):
    if _fix2(a, b, B_INT_MULT):
        try:
            return _from_int(ovfcheck(value.fix2int(a) * value.fix2int(b)))
        except OverflowError:
            pass
    elif _flt2(a, b, B_FLT_MULT):
        return _from_dbl(_dbl(a) * _dbl(b))
    return value.Q_UNDEF


def lt(a, b):
    if _fix2(a, b, B_INT_LT):
        return value.newbool(a < b)
    if _flt2(a, b, B_FLT_LT, True):
        return value.newbool(_dbl(a) < _dbl(b))
    return value.Q_UNDEF


def gt(a, b):
    if _fix2(a, b, B_INT_GT):
        return value.newbool(a > b)
    if _flt2(a, b, B_FLT_GT, True):
        return value.newbool(_dbl(a) > _dbl(b))
    return value.Q_UNDEF


def le(a, b):
    if _fix2(a, b, B_INT_LE):
        return value.newbool(a <= b)
    if _flt2(a, b, B_FLT_LE, True):
        return value.newbool(_dbl(a) <= _dbl(b))
    return value.Q_UNDEF


def ge(a, b):
    if _fix2(a, b, B_INT_GE):
        return value.newbool(a >= b)
    if _flt2(a, b, B_FLT_GE, True):
        return value.newbool(_dbl(a) >= _dbl(b))
    return value.Q_UNDEF


def math_cos(recv, arg):
    if recv != value.core_class(value.C_MATH) or not _cruby_owns(B_MATH_COS):
        return value.Q_UNDEF
    if not (value.is_float(arg) or value.is_fixnum(arg)):
        return value.Q_UNDEF
    return _from_dbl(math.cos(_dbl(arg)))


def int_pow(a, b):
    if not (value.is_fixnum(a) and value.is_fixnum(b)
            and _core_op(value.C_INTEGER, B_INT_POW, POW)):
        return value.Q_UNDEF
    e = value.fix2int(b)
    if e < 0:
        return value.Q_UNDEF
    base = value.fix2int(a)
    r = 1
    try:
        while e > 0:
            if e & 1:
                r = ovfcheck(r * base)
            e >>= 1
            if e > 0:
                base = ovfcheck(base * base)
    except OverflowError:
        return value.Q_UNDEF
    if not value.fixable(r):
        return value.Q_UNDEF
    return value.int2fix(r)


def flt_pow(a, b):
    if not (value.is_float(a) or value.is_fixnum(a)):
        return value.Q_UNDEF
    if not (value.is_float(b) or value.is_fixnum(b)):
        return value.Q_UNDEF
    if value.is_float(a):
        if not _core_op(value.C_FLOAT, B_FLT_POW, POW):
            return value.Q_UNDEF
    else:
        if not value.is_float(b):
            return value.Q_UNDEF
        if not _core_op(value.C_INTEGER, B_INT_POW, POW):
            return value.Q_UNDEF
    x = _dbl(a)
    if x < 0.0:
        return value.Q_UNDEF
    try:
        return _from_dbl(math.pow(x, _dbl(b)))
    except (OverflowError, ValueError):
        return value.Q_UNDEF


def to_f(recv):
    if value.is_float(recv):
        if _core_op(value.C_FLOAT, B_FLT_TO_F, TO_F):
            return recv
        return value.Q_UNDEF
    if value.is_fixnum(recv) and _core_op(value.C_INTEGER, B_INT_TO_F, TO_F):
        return _from_dbl(float(value.fix2int(recv)))
    return value.Q_UNDEF


def math_sqrt(recv, arg):
    if recv != value.core_class(value.C_MATH) or not _cruby_owns(B_MATH_SQRT):
        return value.Q_UNDEF
    if not (value.is_float(arg) or value.is_fixnum(arg)):
        return value.Q_UNDEF
    d = _dbl(arg)
    if d < 0.0:
        return value.Q_UNDEF
    if d == 0.0:
        return _from_dbl(0.0)
    return _from_dbl(math.sqrt(d))


def pair_minmax(a, b, mid):
    if value.is_fixnum(b):
        if not _core_op(value.C_INTEGER, B_INT_CMP, SPACESHIP):
            return value.Q_UNDEF
        if value.is_fixnum(a):
            take_b = b > a if mid == MAX else b < a
            return b if take_b else a
        if not value.is_float(a) or not _mixable(b, True):
            return value.Q_UNDEF
    elif value.is_float(b):
        if not _core_op(value.C_FLOAT, B_FLT_CMP, SPACESHIP):
            return value.Q_UNDEF
        if not value.is_float(a) and not _mixable(a, True):
            return value.Q_UNDEF
    else:
        return value.Q_UNDEF
    x = _dbl(a)
    y = _dbl(b)
    if x != x or y != y:
        return value.Q_UNDEF
    take_b = y > x if mid == MAX else y < x
    return b if take_b else a


def spaceship(recv, arg):
    if value.is_fixnum(recv) and value.is_fixnum(arg):
        if not _owned_by_core(recv, value.C_INTEGER, SPACESHIP):
            return value.Q_UNDEF
        return value.int2fix(-1 if recv < arg else (1 if recv > arg else 0))
    if not value.is_immediate(recv) and not value.is_immediate(arg) \
            and boot.is_string(recv):
        if not _owned_by_core(recv, value.C_STRING, SPACESHIP):
            return value.Q_UNDEF
        return boot.str_cmp(recv, arg)
    return value.Q_UNDEF


def int_div_word(recv, arg):
    if not (value.is_fixnum(recv) and value.is_fixnum(arg)):
        return value.Q_UNDEF
    b = value.fix2int(arg)
    if b == 0 or b == -1:
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_INTEGER, DIV_WORD):
        return value.Q_UNDEF
    return value.int2fix(value.fix2int(recv) // b)


def int_to_s(recv):
    if not value.is_fixnum(recv):
        return value.Q_UNDEF
    if not _owned_by_core(recv, value.C_INTEGER, TO_S):
        return value.Q_UNDEF
    return boot.int_to_s(recv)


def int_eqq(a, b):
    if value.is_fixnum(a) and value.is_fixnum(b) and _int_owns(EQQ):
        return value.newbool(a == b)
    return value.Q_UNDEF


def int_eqq_pristine():
    return _int_owns(EQQ)


def and_(a, b):
    if _fix2(a, b, B_INT_AND):
        return a & b
    return value.Q_UNDEF


def or_(a, b):
    if _fix2(a, b, B_INT_OR):
        return a | b
    return value.Q_UNDEF


def xor(a, b):
    if _fix2(a, b, B_INT_XOR):
        return (a ^ b) | value.FIXNUM_FLAG
    return value.Q_UNDEF


def rshift(a, b):
    if _fix2(a, b, B_INT_RSHIFT):
        n = value.fix2int(a)
        s = value.fix2int(b)
        if s >= 0:
            if s >= LONG_BIT - 1:
                s = LONG_BIT - 1
            return value.int2fix(n >> s)
    return value.Q_UNDEF


def int_abs(recv):
    if not value.is_fixnum(recv):
        return value.Q_UNDEF
    klass = value.core_class(value.C_INTEGER)
    if dispatch.owner_of(klass, ABS) != klass \
            or dispatch.lookup_core(klass, ABS) is not None:
        return value.Q_UNDEF
    n = value.fix2int(recv)
    if n >= 0:
        return recv
    if not value.fixable(-n):
        return value.Q_UNDEF
    return value.int2fix(-n)


def int_uminus(recv):
    if not value.is_fixnum(recv) or not _int_owns(UMINUS):
        return value.Q_UNDEF
    n = -value.fix2int(recv)
    if not value.fixable(n):
        return value.Q_UNDEF
    return value.int2fix(n)


def int_bitref(a, b):
    if not (value.is_fixnum(a) and value.is_fixnum(b)) or not _int_owns(AREF):
        return value.Q_UNDEF
    s = value.fix2int(b)
    if s < 0:
        return value.Q_UNDEF
    if s >= LONG_BIT - 1:
        s = LONG_BIT - 1
    return value.int2fix((value.fix2int(a) >> s) & 1)


def lshift(a, b):
    if value.is_plain_array(a) and _ary_op(B_ARY_LTLT):
        arrays.append(a, b)
        return a
    if not (value.is_fixnum(a) and value.is_fixnum(b)) or not _int_owns(LTLT):
        return str_concat(a, b)
    n = value.fix2int(a)
    s = value.fix2int(b)
    if s < 0 or s > LONG_BIT - 2:
        return value.Q_UNDEF
    limit = 1 << (LONG_BIT - 2 - s)
    if n >= limit or n < -limit:
        return value.Q_UNDEF
    return value.int2fix(n << s)


def flt_to_i(recv):
    if not value.is_float(recv) or not _flt_owns(TO_I):
        return value.Q_UNDEF
    d = value.float_val(recv)
    if d > 0.0:
        d = math.floor(d)
    elif d < 0.0:
        d = math.ceil(d)
    if not (d >= FIXNUM_MIN_DBL and d < FIXNUM_MAX_PLUS_1_DBL):
        return value.Q_UNDEF
    return value.int2fix(int(d))


def flt_abs(recv):
    if not value.is_float(recv) or not _flt_owns(ABS):
        return value.Q_UNDEF
    return _from_dbl(abs(value.float_val(recv)))


def num_zero_p(recv):
    if value.is_fixnum(recv):
        if not _int_owns(ZERO_P):
            return value.Q_UNDEF
        return value.newbool(recv == value.int2fix(0))
    if value.is_float(recv):
        if not _flt_owns(ZERO_P):
            return value.Q_UNDEF
        return value.newbool(value.float_val(recv) == 0.0)
    return value.Q_UNDEF


def nil_to_i(recv):
    if recv != value.Q_NIL:
        return value.Q_UNDEF
    klass = value.core_class(value.C_NILCLASS)
    if bops.disabled or dispatch.owner_of(klass, TO_I) != klass \
            or dispatch.lookup_core(klass, TO_I) is not None:
        return value.Q_UNDEF
    return value.int2fix(0)


def flt_uminus(recv):
    if not value.is_float(recv) or not _flt_owns(UMINUS):
        return value.Q_UNDEF
    return _from_dbl(-value.float_val(recv))


def _both_positive(a, b):
    return (value.is_fixnum(a) and value.is_fixnum(b)
            and value.fix2int(a) >= 0 and value.fix2int(b) > 0)


def _fdiv(x, y):
    if y != 0.0:
        return x / y
    if x == 0.0:
        return NAN
    return x * math.copysign(INFINITY, y)


def div(a, b):
    if _both_positive(a, b) and _int_op(B_INT_DIV):
        return value.int2fix(value.fix2int(a) // value.fix2int(b))
    if _flt2(a, b, B_FLT_DIV):
        return _from_dbl(_fdiv(_dbl(a), _dbl(b)))
    return value.Q_UNDEF


def mod(a, b):
    if _both_positive(a, b) and _int_op(B_INT_MOD):
        return value.int2fix(value.fix2int(a) % value.fix2int(b))
    return value.Q_UNDEF


def check_float_layout():
    got = boot.float_layout()
    return got == [value.FLOAT_VALUE_WORD, 1, 1]


def check_flonum_encoding():
    for d in [0.0, -0.0, 1.0, -1.0, 0.5, 1e-10, 1e10, 3.141592653589793,
              1.727233711018889e-77, 1.7272337110188893e-77, 1e300, 1e-300,
              INFINITY, -INFINITY]:
        want = boot.float_new(d)
        got = value.dbl2flonum(d)
        if value.is_flonum(want) != (got != value.Q_UNDEF):
            return False
        if got != value.Q_UNDEF and got != want:
            return False
        if value.float_val(want) != d and d == d:
            return False
    return True
