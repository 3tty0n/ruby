from __future__ import absolute_import

from rpython.rtyper.lltypesystem import rffi

from rpyyarv.boot._core import VALUE, RubyError
from rpyyarv.boot._shim import shim
from rpyyarv import value as _value


str_wrapped = shim('str_wrapped', 'str prefix, VALUE string, str suffix',
                    'VALUE', '''
    VALUE all = rb_enc_str_new_cstr(prefix, rb_enc_get(string));
    return rb_str_cat_cstr(rb_str_append(all, string), suffix);''',
                    protect='eval')

str_eq = shim('str_eq', 'VALUE a, VALUE b', 'VALUE', '''
    if (a == b) return Qtrue;
    if (!RB_TYPE_P(b, T_STRING)) return Qundef;
    return rb_str_eql_internal(a, b);''', reenters=False, gc=False)

_c_str_bytesize = shim('str_len', 'VALUE v', 'long', '''
    if (!RB_TYPE_P(v, T_STRING)) return -1;
    return RSTRING_LEN(v);''', reenters=False, gc=False)


def str_bytesize(v):
    if not _value.is_string(v):
        return -1
    return _value.str_len(v)

rb_str_ptr = shim('str_ptr', 'VALUE v', 'str', 'RSTRING_PTR(v)',
                  reenters=False, gc=False, raw=True)

_str_new = shim('str_new', 'str s, long n', 'VALUE', 'rb_str_new(s, n)',
                raises=False)

str_push = shim('str_push', 'VALUE string, VALUE other', 'VALUE', '''
    if (!RB_TYPE_P(string, T_STRING) || !RB_TYPE_P(other, T_STRING))
        return Qundef;
    return rb_str_concat(string, other);''', protect='String#<<')

int_to_s = shim('int_to_s', 'VALUE v', 'VALUE', '''
    if (!FIXNUM_P(v)) return Qundef;
    return rb_fix2str(v, 10);''', reenters=False)

str_cmp = shim('str_cmp', 'VALUE a, VALUE b', 'VALUE', '''
    if (!RB_TYPE_P(a, T_STRING) || !RB_TYPE_P(b, T_STRING)) return Qundef;
    return INT2FIX(rb_str_cmp(a, b));''', reenters=False, gc=False)

str_dup = shim('str_dup', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING) || rb_obj_class(v) != rb_cString)
        return Qundef;
    return rb_str_dup(v);''', reenters=False)

str_resurrect = shim('str_resurrect', 'VALUE v, int chilled', 'VALUE', '''
    VALUE s = rb_str_resurrect(v);
    if (chilled) FL_SET_RAW(s, STR_CHILLED_LITERAL);
    return s;''', reenters=False)

str_length = shim('str_length', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return LONG2FIX(rb_str_strlen(v));''', reenters=False, gc=False)


def str_empty_p(v):
    if not _value.is_string(v):
        return _value.Q_UNDEF
    return _value.newbool(_value.str_len(v) == 0)

str_uminus = shim('str_uminus', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return rb_str_to_interned_str(v);''', reenters=False)

str_ascii_only_p = shim('str_ascii_only_p', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return RBOOL(rb_enc_str_coderange(v) == ENC_CODERANGE_7BIT);''',
                        reenters=False, gc=False)

str_ord = shim('str_ord', 'VALUE s', 'VALUE', '''
    if (!RB_TYPE_P(s, T_STRING)) return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT) return Qundef;
    if (RSTRING_LEN(s) == 0) return Qundef;
    return INT2FIX((unsigned char)RSTRING_PTR(s)[0]);''',
                reenters=False, gc=False)


str_concat = shim('str_concat', 'VALUES parts', 'VALUE',
                  'str_concat_slow(nparts, parts)', protect='String#+',
                  before="""
    VALUE fast = str_concat_fast(nparts, parts);
    if (fast != Qundef) return fast;""")

str_start_with = shim('str_start_with', 'VALUE s, VALUE prefix', 'VALUE', """
    long n;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(prefix, T_STRING)) return Qundef;
    if (ENCODING_GET(s) != ENCODING_GET(prefix)) return Qundef;
    n = RSTRING_LEN(prefix);
    return RBOOL(n <= RSTRING_LEN(s) &&
                 memcmp(RSTRING_PTR(s), RSTRING_PTR(prefix), n) == 0);""",
                      reenters=False, gc=False)

str_casecmp = shim('str_casecmp', 'VALUE a, VALUE b', 'VALUE',
                   'str_casecmp_ascii(a, b)', reenters=False, gc=False)

str_downcase = shim('str_downcase', 'VALUE s', 'VALUE',
                    'str_change_case(s, 0, 0)', reenters=False)

str_downcase_bang = shim('str_downcase_bang', 'VALUE s', 'VALUE',
                         'str_change_case(s, 0, 1)', reenters=False)

str_upcase = shim('str_upcase', 'VALUE s', 'VALUE',
                  'str_change_case(s, 1, 0)', reenters=False)

str_upcase_bang = shim('str_upcase_bang', 'VALUE s', 'VALUE',
                       'str_change_case(s, 1, 1)', reenters=False)

str_index_of = shim('str_index_of', 'VALUE s, VALUE needle', 'VALUE',
                    'str_index_of(s, needle)', reenters=False, gc=False)

str_byteslice2 = shim('str_byteslice2', 'VALUE s, VALUE begv, VALUE lenv',
                      'VALUE', """
    long beg, len, n;
    if (!RB_TYPE_P(s, T_STRING) || !FIXNUM_P(begv) || !FIXNUM_P(lenv))
        return Qundef;
    beg = FIX2LONG(begv);
    len = FIX2LONG(lenv);
    n = RSTRING_LEN(s);
    if (len < 0) return Qnil;
    if (beg < 0) beg += n;
    if (beg < 0 || beg > n) return Qnil;
    return rb_str_subseq(s, beg, len > n - beg ? n - beg : len);""",
                      reenters=False)

unpack1_double = shim('unpack1_double', 'VALUE s, VALUE fmt, VALUE offset',
                      'VALUE', 'unpack1_double(s, fmt, offset)', raises=False)

pack_double_into = shim('pack_double_into', 'VALUE ary, VALUE fmt, VALUE buf',
                        'VALUE', 'pack_double_into(ary, fmt, buf)',
                        raises=False)

str_format = shim('str_format', 'VALUE fmt, VALUES args', 'VALUE',
                  'rb_str_format(nargs, args, fmt)', protect='format',
                  before='if (!RB_TYPE_P(fmt, T_STRING)) return Qundef;')

cgi_escape_html = shim('cgi_escape_html', 'VALUE s', 'VALUE',
                       'cgi_escape_html(s)', reenters=False)

str_append = shim('str_append', 'VALUE s, VALUE other', 'VALUE',
                  'str_append(s, other)', reenters=False)

str_char_at = shim('str_char_at', 'VALUE s, VALUE idx', 'VALUE', """
    long i, n;
    if (!RB_TYPE_P(s, T_STRING) || !FIXNUM_P(idx)) return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT) return Qundef;
    n = RSTRING_LEN(s);
    i = FIX2LONG(idx);
    if (i < 0) i += n;
    if (i < 0 || i >= n) return Qnil;
    return rb_str_subseq(s, i, 1);""", reenters=False)


def str_of(v):
    n = str_bytesize(v)
    if n < 0:
        raise RubyError('to_s')
    return rffi.charpsize2str(rffi.cast(rffi.CCHARP, _value.str_ptr(v)), n)


def str_new(s):
    return _str_new(s, len(s))


str_end_with = shim('str_end_with', 'VALUE str, VALUE suffix', 'VALUE', '''
    VALUE s = SYMBOL_P(str) ? rb_sym2str(str) : str;
    rb_encoding *enc;
    const char *p, *e, *t;
    long ls, lt;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(suffix, T_STRING)) return Qundef;
    enc = str_pair_enc(s, suffix);
    if (!enc) return Qundef;
    lt = RSTRING_LEN(suffix);
    ls = RSTRING_LEN(s);
    if (lt == 0) return Qtrue;
    if (ls < lt) return Qfalse;
    p = RSTRING_PTR(s);
    e = p + ls;
    t = e - lt;
    return RBOOL(at_char_boundary(p, t, e, enc) &&
                 memcmp(t, RSTRING_PTR(suffix), lt) == 0);''',
                    reenters=False)

str_include = shim('str_include', 'VALUE str, VALUE sub', 'VALUE', '''
    rb_encoding *enc;
    const char *p, *e, *start, *h;
    long len, pos;
    if (!RB_TYPE_P(str, T_STRING) || !RB_TYPE_P(sub, T_STRING)) return Qundef;
    enc = str_pair_enc(str, sub);
    if (!enc) return Qundef;
    if (rb_enc_str_coderange(sub) == ENC_CODERANGE_BROKEN) return Qfalse;
    if (RSTRING_LEN(str) < RSTRING_LEN(sub)) return Qfalse;
    if (RSTRING_LEN(sub) == 0) return Qtrue;
    p = RSTRING_PTR(str);
    e = p + RSTRING_LEN(str);
    start = p;
    len = RSTRING_LEN(str);
    for (;;) {
        pos = rb_memsearch(RSTRING_PTR(sub), RSTRING_LEN(sub), start, len, enc);
        if (pos < 0) return Qfalse;
        h = rb_enc_right_char_head(start, start + pos, e, enc);
        if (h == start + pos) return Qtrue;
        len -= h - start;
        if (len <= 0) return Qfalse;
        start = h;
    }''', reenters=False)
