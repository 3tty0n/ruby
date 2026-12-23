from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import _v, RubyError
from rpyyarv.boot._shim import shim


rb_sym_cstr = shim('sym_cstr', 'VALUE sym', 'cstr', '''
    if (!SYMBOL_P(sym)) return NULL;
    return rb_id2name(SYM2ID(sym));''', raw=True, raises=False)

rb_intern_ = shim('intern', 'str name', 'VALUE', '''
    return rb_intern3(name, strlen(name), rb_utf8_encoding());''',
                  reenters=False, marks=False, raw=True)

id_symbol = shim('id_symbol', 'ID r', 'VALUE', 'ID2SYM(r)', raises=False)

str_intern = shim('str_intern', 'VALUE v', 'VALUE', 'rb_str_intern(v)',
                  protect='intern')

sym_to_s = shim('sym_to_s', 'VALUE v', 'VALUE', '''
    if (!SYMBOL_P(v)) return Qundef;
    return rb_sym_to_s(v);''', reenters=False)

sym_name = shim('sym_name', 'VALUE sym', 'VALUE', '''
    if (!RB_STATIC_SYM_P(sym)) return Qundef;
    return rb_sym2str(sym);''', raises=False)

name_id = shim('name_id', 'VALUE v', 'long', '''
    volatile VALUE name = v;
    if (SYMBOL_P(v)) return (long)SYM2ID(v);
    if (!RB_TYPE_P(v, T_STRING) ||
        rb_enc_str_coderange(v) == ENC_CODERANGE_BROKEN) return 0;
    return (long)rb_check_id(&name);''', reenters=False)

id_name = shim('id_name', 'ID r', 'cstr', 'rb_id2name(r)', raises=False)

id_string = shim('id_string', 'ID r', 'VALUE', 'rb_id2str(r)', raises=False)


def sym_of(v):
    p = rb_sym_cstr(_v(v))
    if not p:
        raise RubyError('id2name')
    return rffi.charp2str(p)


_intern_memo = {}


def intern(name):
    if name in _intern_memo:
        return _intern_memo[name]
    with rffi.scoped_str2charp(name) as c_name:
        r = rffi.cast(lltype.Signed, rb_intern_(c_name))
    _intern_memo[name] = r
    return r
