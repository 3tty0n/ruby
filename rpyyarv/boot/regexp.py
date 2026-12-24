from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
from rpyyarv.boot._shim import shim


getspecial = shim('getspecial', 'int type', 'VALUE', 'getspecial(type)',
                  raises=False)

toregexp = shim('toregexp', 'int opt, VALUES parts', 'VALUE', """
    VALUE src;
    if (nparts == 0) rb_raise(rb_eArgError, "no arguments given");
    src = rb_str_new3(parts[0]);
    for (int i = 1; i < nparts; i++) rb_str_buf_append(src, parts[i]);
    return rb_obj_freeze(rb_reg_new_str(src, opt));""", protect='toregexp')

str_gsub2 = shim('str_gsub2',
                 'VALUE s, VALUE pat, VALUE rep, ID rid, mid mid', 'VALUE', """
    VALUE args[2] = {pat, rep};
    return rb_funcallv(s, rid, 2, args);""", fail_arg='mid', before="""
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(rep, T_STRING)) return Qundef;
    if (!RB_TYPE_P(pat, T_REGEXP) && !RB_TYPE_P(pat, T_STRING)) return Qundef;
    if (memchr(RSTRING_PTR(rep), '\\\\', RSTRING_LEN(rep))) return Qundef;
    if (!rb_enc_compatible(s, pat) || !rb_enc_compatible(s, rep))
        return Qundef;""")

str_tr1 = shim('str_tr1', 'VALUE s, VALUE frm, VALUE to', 'VALUE',
               'str_tr1(s, frm, to)', reenters=False)

str_match_p = shim('str_match_p', 'VALUE s, VALUE re', 'VALUE', """
    return RBOOL(rb_reg_onig_match(re, s, matchp_search, NULL, NULL)
                 != ONIG_MISMATCH);""", protect='match?', before="""
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(re, T_REGEXP)) return Qundef;""")

str_eq_tilde = shim('str_eq_tilde', 'VALUE a, VALUE b', 'VALUE', """
    return RB_TYPE_P(a, T_STRING) ? rb_reg_match(b, a) : rb_reg_match(a, b);""",
                    protect='=~', before="""
    if (!(RB_TYPE_P(a, T_STRING) && CLASS_OF(b) == rb_cRegexp) &&
        !(RB_TYPE_P(b, T_STRING) && CLASS_OF(a) == rb_cRegexp))
        return Qundef;""")

_REGEXP_AND_STRING = """
    if (CLASS_OF(re) != rb_cRegexp || !RB_TYPE_P(s, T_STRING)) return Qundef;"""

reg_eqq = shim('reg_eqq', 'VALUE re, VALUE s', 'VALUE',
               'RBOOL(!NIL_P(rb_reg_match(re, s)))', protect='===',
               before=_REGEXP_AND_STRING)

str_match = shim('str_match', 'VALUE s, VALUE re', 'VALUE', """
    VALUE md;
    rb_reg_match(re, s);
    md = rb_backref_get();
    if (!NIL_P(md)) rb_match_busy(md);
    return md;""", protect='match', before=_REGEXP_AND_STRING)

last_match0 = shim('last_match0', '', 'VALUE', '''
    VALUE md = rb_backref_get();
    if (NIL_P(md)) return Qnil;
    rb_match_busy(md);
    return md;''', reenters=False)

set_last_match = shim('set_last_match', 'VALUE match', 'void',
                      'rb_backref_set(match)', raises=False, reenters=False)

last_match1 = shim('last_match1', 'VALUE n', 'VALUE', '''
    VALUE md;
    if (!FIXNUM_P(n)) return Qundef;
    md = rb_backref_get();
    if (NIL_P(md)) return Qnil;
    return rb_reg_nth_match(FIX2INT(n), md);''', reenters=False)

ss_pos = shim('ss_pos', 'VALUE v', 'VALUE', """
    struct rpyyarv_ss *p = ss_of(v);
    return p ? LONG2FIX(p->curr) : Qundef;""", reenters=False, gc=False)

ss_set_pos = shim('ss_set_pos', 'VALUE v, VALUE pos', 'VALUE', """
    struct rpyyarv_ss *p = ss_of(v);
    long i;
    if (!p || !FIXNUM_P(pos)) return Qundef;
    i = FIX2LONG(pos);
    if (i < 0) i += RSTRING_LEN(p->str);
    if (i < 0 || i > RSTRING_LEN(p->str)) return Qundef;
    p->curr = i;
    return LONG2FIX(i);""", reenters=False, gc=False)

ss_eos_p = shim('ss_eos_p', 'VALUE v', 'VALUE', """
    struct rpyyarv_ss *p = ss_of(v);
    return p ? RBOOL(p->curr >= RSTRING_LEN(p->str)) : Qundef;""",
                reenters=False, gc=False)

ss_matched_size = shim('ss_matched_size', 'VALUE v', 'VALUE', """
    struct rpyyarv_ss *p = ss_of(v);
    if (!p) return Qundef;
    if (!(p->flags & 1UL)) return Qnil;
    return LONG2FIX(p->regs.end[0] - p->regs.beg[0]);""",
                       reenters=False, gc=False)

ss_skip = shim('ss_skip', 'VALUE v, VALUE re', 'VALUE',
               'ss_skip(ss_of(v), re)', protect='skip', before="""
    struct rpyyarv_ss *p = ss_of(v);
    if (!p || !RB_TYPE_P(re, T_REGEXP)) return Qundef;
    p->flags &= ~1UL;
    RB_OBJ_WRITE(v, &p->regex, re);""")
