"""symbol.c: Symbol interning and identifiers."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import _v, RubyError
from rpyyarv.boot._shim import shim


rb_sym_cstr = shim('sym_cstr', 'VALUE sym', 'cstr', '''
    if (!SYMBOL_P(sym)) return NULL;
    return rb_id2name(SYM2ID(sym));''', raw=True)

# Unmarked: only elidable lookups reach it, folded at trace time.
rb_intern_ = shim('intern', 'str name', 'VALUE', 'rb_intern(name)',
                  reenters=False, marks=False, raw=True)

sym_new = shim('sym_new', 'str name', 'VALUE', 'ID2SYM(rb_intern(name))')

str_intern = shim('str_intern', 'VALUE v', 'VALUE', 'rb_str_intern(v)',
                  protect='intern')

# Symbol#to_s itself: chilled on 4.0, the frozen name on 4.1.
sym_to_s = shim('sym_to_s', 'VALUE v', 'VALUE', '''
    if (!SYMBOL_P(v)) return Qundef;
    return rb_sym_to_s(v);''', reenters=False)

# The frozen String Symbol#name returns, or Qundef for a dynamic symbol.
sym_name = shim('sym_name', 'VALUE sym', 'VALUE', '''
    if (!RB_STATIC_SYM_P(sym)) return Qundef;
    return rb_sym2str(sym);''')

# rb_id2name; empty when the ID has no name.
id_name = shim('id_name', 'ID r', 'cstr', 'rb_id2name(r)')


def sym_of(v):
    p = rb_sym_cstr(_v(v))
    if not p:
        raise RubyError('id2name')
    return rffi.charp2str(p)


_intern_memo = {}


def intern(name):
    """rb_intern is idempotent per name; the FFI crossing is paid once."""
    if name in _intern_memo:
        return _intern_memo[name]
    with rffi.scoped_str2charp(name) as c_name:
        r = rffi.cast(lltype.Signed, rb_intern_(c_name))
    _intern_memo[name] = r
    return r
