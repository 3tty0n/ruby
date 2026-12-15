"""string.c, sprintf.c, pack.c, encoding: String operations."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP, MAX_ARGC,
                                _enter_status, _leave_status, _enter_argv,
                                _leave_argv, _failed, RubyError)
from rpyyarv.boot._shim import shim
from rpyyarv import value as _value


# No reenters: rb_str_eql_internal neither allocates nor raises.
str_eq = shim('str_eq', 'VALUE a, VALUE b', 'VALUE', '''
    if (a == b) return Qtrue;
    if (!RB_TYPE_P(b, T_STRING)) return Qundef;
    return rb_str_eql_internal(a, b);''', reenters=False, gc=False)

_c_str_bytesize = shim('str_len', 'VALUE v', 'long', '''
    if (!RB_TYPE_P(v, T_STRING)) return -1;
    return RSTRING_LEN(v);''', reenters=False, gc=False)


def str_bytesize(v):
    """RSTRING_LEN, or -1 for a non-String: the C twin above, by hand."""
    if not _value.is_string(v):
        return -1
    return _value.str_len(v)

# The header facts value.py's raw String/Hash/Symbol tests compile in,
# read back from the linked libruby (check_string_layout).
str_layout = shim('str_layout', 'int i', 'long', '''
    switch (i) {
      case 0: return T_STRING;
      case 1: return T_HASH;
      case 2: return T_SYMBOL;
      case 3: return RSTRING_NOEMBED;
      case 4: return offsetof(struct RString, len) / SIZEOF_VALUE;
      case 5: return offsetof(struct RString, as.heap.ptr) / SIZEOF_VALUE;
      case 6: return offsetof(struct RString, as.embed.ary);
      case 7: return RHASH_PASS_AS_KEYWORDS;
      case 8: return T_MASK;
      case 9: return RHASH_ST_TABLE_FLAG;
    }
    return -1;''', reenters=False, gc=False)



def check_string_layout():
    """value.py tests String, Hash and Symbol headers by hand: refuse a
    CRuby whose layout it would misread."""
    want = [_value.T_STRING, _value.T_HASH, _value.T_SYMBOL,
            _value.STR_NOEMBED, _value.STR_LEN_WORD, _value.STR_HEAP_PTR_WORD,
            _value.STR_EMBED_BYTE, _value.HASH_PASS_AS_KEYWORDS,
            _value.T_MASK, _value.HASH_ST_TABLE]
    i = 0
    while i < len(want):
        if str_layout(i) != want[i]:
            return False
        i += 1
    return True


rb_str_ptr = shim('str_ptr', 'VALUE v', 'cstr', 'RSTRING_PTR(v)',
                  reenters=False, gc=False, raw=True)

rb_str_new = shim('str_new', 'str s, long n', 'VALUE', 'rb_str_new(s, n)',
                  raw=True)

# String#<< needing encoding negotiation or the frozen check: both raise.
str_push = shim('str_push', 'VALUE string, VALUE other', 'VALUE', '''
    if (!RB_TYPE_P(string, T_STRING) || !RB_TYPE_P(other, T_STRING))
        return Qundef;
    return rb_str_concat(string, other);''', protect='String#<<')

# Integer#to_s, no base: rb_fix2str never re-enters Ruby for a FIXNUM.
int_to_s = shim('int_to_s', 'VALUE v', 'VALUE', '''
    if (!FIXNUM_P(v)) return Qundef;
    return rb_fix2str(v, 10);''', reenters=False)

# String#<=> for two Strings.
str_cmp = shim('str_cmp', 'VALUE a, VALUE b', 'VALUE', '''
    if (!RB_TYPE_P(a, T_STRING) || !RB_TYPE_P(b, T_STRING)) return Qundef;
    return INT2FIX(rb_str_cmp(a, b));''', reenters=False, gc=False)

# String#dup on the exact class, whose initialize_copy is C.
str_dup = shim('str_dup', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING) || rb_obj_class(v) != rb_cString)
        return Qundef;
    return rb_str_dup(v);''', reenters=False)

# putstring/putchilledstring: rb_ec_str_resurrect, which libruby keeps local.
str_resurrect = shim('str_resurrect', 'VALUE v, int chilled', 'VALUE', '''
    VALUE s = rb_str_resurrect(v);
    if (chilled) FL_SET_RAW(s, STR_CHILLED_LITERAL);
    return s;''', reenters=False)

# String#length: rb_str_strlen counts characters without allocating.
str_length = shim('str_length', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return LONG2FIX(rb_str_strlen(v));''', reenters=False, gc=False)

_c_str_empty_p = shim('str_empty_p', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return RSTRING_LEN(v) == 0 ? Qtrue : Qfalse;''',
                   reenters=False, gc=False)


def str_empty_p(v):
    """The C twin above, by hand: Qundef for a non-String."""
    if not _value.is_string(v):
        return _value.Q_UNDEF
    return _value.newbool(_value.str_len(v) == 0)

# String#-@: the deduplicated frozen copy, or the receiver if interned.
str_uminus = shim('str_uminus', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return rb_str_to_interned_str(v);''', reenters=False)

# No reenters: scans and caches a coderange in the flags, allocating nothing.
str_ascii_only_p = shim('str_ascii_only_p', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_STRING)) return Qundef;
    return RBOOL(rb_enc_str_coderange(v) == ENC_CODERANGE_7BIT);''',
                        reenters=False, gc=False)

# Unprotected: Qundef unless 7-bit and non-empty.
str_ord = shim('str_ord', 'VALUE s', 'VALUE', '''
    if (!RB_TYPE_P(s, T_STRING)) return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT) return Qundef;
    if (RSTRING_LEN(s) == 0) return Qundef;
    return INT2FIX((unsigned char)RSTRING_PTR(s)[0]);''',
                reenters=False, gc=False)









rb_str_concat = _ext('rpyyarv_str_concat', [rffi.INT, VALUEP], VALUE, reenters=True)






rb_str_start_with = _ext('rpyyarv_str_start_with', [VALUE, VALUE], VALUE,
                         reenters=False, gc=False)




rb_str_casecmp_fast = _ext('rpyyarv_str_casecmp', [VALUE, VALUE], VALUE,
                           reenters=False, gc=False)




rb_str_downcase_fast = _ext('rpyyarv_str_downcase', [VALUE], VALUE,
                            reenters=False)


rb_str_downcase_bang = _ext('rpyyarv_str_downcase_bang', [VALUE], VALUE,
                            reenters=False)


rb_str_upcase_fast = _ext('rpyyarv_str_upcase', [VALUE], VALUE, reenters=False)


rb_str_upcase_bang = _ext('rpyyarv_str_upcase_bang', [VALUE], VALUE,
                          reenters=False)






rb_str_index_of = _ext('rpyyarv_str_index_of', [VALUE, VALUE], VALUE,
                       reenters=False, gc=False)






rb_str_byteslice2 = _ext('rpyyarv_str_byteslice2', [VALUE, VALUE, VALUE],
                         VALUE, reenters=False)


rb_unpack1_double = _ext('rpyyarv_unpack1_double', [VALUE, VALUE, VALUE],
                         VALUE, reenters=True)




rb_pack_double_into = _ext('rpyyarv_pack_double_into', [VALUE, VALUE, VALUE],
                           VALUE, reenters=True)


rb_sprintf_ = _ext('rpyyarv_sprintf', [rffi.INT, VALUEP, VALUE, INTP], VALUE,
                   reenters=True)


rb_cgi_escape_html = _ext('rpyyarv_cgi_escape_html', [VALUE], VALUE,
                          reenters=False)


rb_str_append = _ext('rpyyarv_str_append', [VALUE, VALUE], VALUE,
                     reenters=True)




rb_str_char_at = _ext('rpyyarv_str_char_at', [VALUE, VALUE], VALUE,
                      reenters=False)


def str_of(v):
    # rb_string_value_cstr raises on embedded NUL: longjmp past this frame.
    n = str_bytesize(v)
    if n < 0:
        raise RubyError('to_s')
    return rffi.charpsize2str(rffi.cast(rffi.CCHARP, _value.str_ptr(v)), n)


def str_concat(parts):
    n = len(parts)
    if n > MAX_ARGC:
        raise RubyError('String#concat')
    with lltype.scoped_alloc(rffi.CArray(VALUE), n + 1) as buf:
        i = 0
        while i < n:
            buf[i] = rffi.cast(VALUE, parts[i])
            i += 1
        return rffi.cast(lltype.Signed,
                         rb_str_concat(rffi.cast(rffi.INT, n), buf))


def str_new(s):
    # Length-carrying, so a literal holding NUL bytes survives the round trip.
    with rffi.scoped_str2charp(s) as c_s:
        return rffi.cast(lltype.Signed, rb_str_new(c_s, len(s)))


def str_append(string, other):
    """String#<< of String onto String; Qundef when only rb_str_concat can."""
    return rffi.cast(lltype.Signed, rb_str_append(_v(string), _v(other)))


def str_char_at(string, idx):
    """Unprotected: Qundef unless 7-bit."""
    return rffi.cast(lltype.Signed, rb_str_char_at(_v(string), _v(idx)))


# String/Symbol#end_with? of one String (string.c rb_str_end_with); Qundef
# where rb_enc_check could raise.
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

# String#include? of a String (string.c strseq_core); Qundef where it may raise.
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


def str_start_with(string, prefix):
    return rffi.cast(lltype.Signed, rb_str_start_with(_v(string), _v(prefix)))


def str_casecmp(a, b):
    return rffi.cast(lltype.Signed, rb_str_casecmp_fast(_v(a), _v(b)))


def str_downcase(s):
    return rffi.cast(lltype.Signed, rb_str_downcase_fast(_v(s)))


def str_downcase_bang(s):
    return rffi.cast(lltype.Signed, rb_str_downcase_bang(_v(s)))


def str_upcase(s):
    return rffi.cast(lltype.Signed, rb_str_upcase_fast(_v(s)))


def str_upcase_bang(s):
    return rffi.cast(lltype.Signed, rb_str_upcase_bang(_v(s)))


def str_index_of(s, needle):
    return rffi.cast(lltype.Signed, rb_str_index_of(_v(s), _v(needle)))


def str_format(fmt, args):
    """Kernel#format; the caller keeps len(args) within MAX_ARGC."""
    argc = len(args)
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    state = _enter_status()
    v = rb_sprintf_(rffi.cast(rffi.INT, argc), argv, _v(fmt), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv(argv)
    if failed:
        _failed('format')
    return ret


def cgi_escape_html(s):
    return rffi.cast(lltype.Signed, rb_cgi_escape_html(_v(s)))


def str_byteslice2(s, beg, length):
    return rffi.cast(lltype.Signed,
                     rb_str_byteslice2(_v(s), _v(beg), _v(length)))


def unpack1_double(s, fmt, offset):
    """Unprotected unpack1: Qundef unless format "E" and 8 bytes in range."""
    return rffi.cast(lltype.Signed,
                     rb_unpack1_double(_v(s), _v(fmt), _v(offset)))


def pack_double_into(ary, fmt, buf):
    """Unprotected pack: Qundef unless format "E" and a writable buffer."""
    return rffi.cast(lltype.Signed,
                     rb_pack_double_into(_v(ary), _v(fmt), _v(buf)))
