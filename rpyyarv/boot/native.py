"""Guarded host operations for C methods and send-free Ruby return paths."""
from __future__ import absolute_import

from rpython.rlib.objectmodel import not_rpython
from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot import _shim
from rpyyarv.boot._core import _ext, VALUE
from rpyyarv.boot._shim import shim
from rpyyarv.boot.hash import hash_has_sym, hash_lookup_sym, hash_store_sym
from rpyyarv.value import (Q_FALSE, Q_TRUE, Q_UNDEF, SYMBOL_FLAG, SYMBOL_MASK,
                           hash_ar_table, is_hash)

_MAX = 64
_entries = []   # (cls, mid, argc, caller or None, fast path or None)

_shim._c_defs.append('static void *rpyyarv_native_funcs[%d];\n' % _MAX)


@not_rpython
def native(cls, mid, argc, body=None, guard=None, gc=True, variadic=False,
           reenters=False, fast=None):
    """The boot-time C function of cls#mid, or body, under guard.

    body sees recv, a0..; Qundef falls back to a send.  Neither may raise,
    nor run Ruby unless reenters, and the block is never consulted.
    Without a body the function itself is called, variadic as (argc, argv,
    self).  Entries may repeat cls#mid for other argcs.  argc < 0 only
    names the definition, for a caller that compares entry numbers.
    fast, an RPython function of the same arguments, is tried first; its
    Qundef leaves the call to the entry.
    """
    i = len(_entries)
    assert i < _MAX
    fn = None
    if argc >= 0:
        names = ['recv'] + ['a%d' % k for k in range(argc)]
        f = 'rpyyarv_native_funcs[%d]' % i
        if body is None and variadic:
            body = ('const VALUE argv[] = {%s};\n    return ((VALUE (*)(int, '
                    'const VALUE *, VALUE))%s)(%d, argv, recv);'
                    % (', '.join(names[1:]), f, argc))
        elif body is None:
            body = 'return ((VALUE (*)(%s))%s)(%s);' % (
                ', '.join(['VALUE'] * len(names)), f, ', '.join(names))
        elif ';' not in body:
            body = 'return %s;' % body
        if guard is not None:
            body = 'if (!(%s)) return Qundef;\n    %s' % (guard, body)
        fn = shim('native_%d' % i, ', '.join('VALUE ' + n for n in names),
                  'VALUE', body, reenters=reenters, gc=gc)
    _entries.append((cls, mid, argc, fn, fast))
    return i


_C = '''
void
rpyyarv_natives_init(void)
{
    static const char *const mids[] = {%(mids)s};
    VALUE classes[] = {%(classes)s};
    int i;
    for (i = 0; i < %(n)d; i++) {
        const rb_method_definition_t *def =
            rb_rpyyarv_method_def(classes[i], rb_intern(mids[i]));
        while (def && def->type == VM_METHOD_TYPE_ALIAS)
            def = def->body.alias.original_me->def;
        if (def && def->type == VM_METHOD_TYPE_CFUNC)
            rpyyarv_native_funcs[i] = (void *)def->body.cfunc.func;
    }
}

/* A host ISeq may have lexical refinements. Only consume a path
   consisting entirely of a load and a return, with no method dispatch.
   The memoized form is getinstancevariable, dup, branchif <leave>.
   The untaken arm stays in CRuby, including every call and ivar write. */
enum leaf_kind { LEAF_NONE, LEAF_LITERAL, LEAF_IVAR, LEAF_MEMO };
static enum leaf_kind
rpyyarv_leaf(const rb_method_definition_t *def, int fill, VALUE *operand)
{
    if (!def || def->type != VM_METHOD_TYPE_ISEQ) return LEAF_NONE;
    const rb_iseq_t *iseq = def->body.iseq.iseqptr;
    if (!iseq || !ISEQ_BODY(iseq)) return LEAF_NONE;
    const struct rb_iseq_constant_body *body = ISEQ_BODY(iseq);
    unsigned int n = body->iseq_size;
    if (body->param.size || body->catch_table || n < 3 || n > 32 ||
        iseq->aux.exec.local_hooks_cnt || iseq->aux.exec.global_trace_events)
        return LEAF_NONE;
    const VALUE *code = ISEQ_ORIGINAL_ISEQ(iseq);
    if (!code && fill) code = rb_iseq_original_iseq(iseq);
    if (!code || code[n-1] != BIN(leave)) return LEAF_NONE;
    *operand = code[1];
    if (n == 3 && code[0] == BIN(putobject)) return LEAF_LITERAL;
    if (code[0] != BIN(getinstancevariable)) return LEAF_NONE;
    if (n == 4) return LEAF_IVAR;
    if (n >= 7 && code[3] == BIN(dup) && code[4] == BIN(branchif) &&
        code[5] == n - 7) return LEAF_MEMO;
    return LEAF_NONE;
}

/* i * 4 + 1 when klass resolves mid to entry i's function; + 1 if
   private, + 2 if protected; 0 for none. */
long
rpyyarv_native_index(uintptr_t klass_v, uintptr_t mid_v)
{
    VALUE klass = (VALUE)klass_v, owner;
    ID mid = (ID)mid_v;
    const rb_method_definition_t *def;
    int i;
    if (!RB_TYPE_P(klass, T_CLASS)) return 0;
    owner = rb_rpyyarv_method_owner(klass, mid);
    if (NIL_P(owner)) return 0;
    def = rb_rpyyarv_method_def(owner, mid);
    if (owner == klass && def && def->type == VM_METHOD_TYPE_ISEQ) {
        VALUE ignored;
        if (mid <= (LONG_MAX / 4 - %(limit)d - 1) &&
            rb_method_boundp(klass, mid, 3) &&
            rpyyarv_leaf(def, 1, &ignored) != LEAF_NONE)
            return ((long)mid + %(limit)d) * 4 + 1;
        return 0;
    }
    while (def && def->type == VM_METHOD_TYPE_ALIAS)
        def = def->body.alias.original_me->def;
    if (!def || def->type != VM_METHOD_TYPE_CFUNC) return 0;
    for (i = 0; i < %(n)d; i++) {
        if (rpyyarv_native_funcs[i] != (void *)def->body.cfunc.func) continue;
        if (rb_method_boundp(klass, mid, 3)) return i * 4 + 1;
        return i * 4 + (rb_method_boundp(klass, mid, 1) ? 3 : 2);
    }
    return 0;
}
'''


@not_rpython
def finish():
    """Emit the boot table, its matcher, and the dispatcher over entries."""
    n = len(_entries)
    _shim._c_defs.append(_C % {
        'n': n, 'limit': _MAX,
        'mids': ', '.join('"%s"' % e[1] for e in _entries),
        'classes': ', '.join(e[0] for e in _entries)})
    _shim._c_protos.append('void rpyyarv_natives_init(void);')
    _shim._c_protos.append(
        'long rpyyarv_native_index(uintptr_t klass, uintptr_t mid);')
    lines = ['def call(i, recv, argc, a0, a1):']
    ns = {'Q_UNDEF': Q_UNDEF}
    first = {}
    for i, (cls, mid, argc, fn, fast) in enumerate(_entries):
        if fn is None:
            continue
        ns['f%d' % i] = fn
        # The matcher only ever names the first entry of a method.
        head = first.setdefault((cls, mid), i)
        args = ', '.join(['recv', 'a0', 'a1'][:argc + 1])
        lines.append('    if i == %d and argc == %d:' % (head, argc))
        if fast is not None:
            ns['p%d' % i] = fast
            lines.append('        v = p%d(%s)' % (i, args))
            lines.append('        if v != Q_UNDEF:')
            lines.append('            return v')
        lines.append('        return f%d(%s)' % (i, args))
    lines.append('    return Q_UNDEF')
    exec('\n'.join(lines) + '\n', ns)
    return ns['call']


# A probe whose #hash stays in C (hash.c any_hash); rb_any_cmp still
# sends it #eql? (object.c rb_eql), which may run Ruby, so these reenter.
_KEY = ('(SPECIAL_CONST_P(a0) || RB_TYPE_P(a0, T_SYMBOL) || '
        '(RB_TYPE_P(a0, T_STRING) && RBASIC_CLASS(a0) == rb_cString))')
# Not frozen and not mid-iteration, where a new key raises (hash.c:1321).
_WRITABLE = ('!OBJ_FROZEN(recv) && ((RBASIC(recv)->flags >> RHASH_LEV_SHIFT)'
             ' & RHASH_LEV_MAX) == 0')



def _hash_aref_sym(recv, a0):
    """A static Symbol in an all-Symbol ar table: no Ruby can run."""
    if (a0 & SYMBOL_MASK) != SYMBOL_FLAG or not is_hash(recv) \
            or not hash_ar_table(recv):
        return Q_UNDEF
    return hash_lookup_sym(recv, a0)


def _hash_key_p_sym(recv, a0):
    if (a0 & SYMBOL_MASK) != SYMBOL_FLAG or not is_hash(recv) \
            or not hash_ar_table(recv):
        return Q_UNDEF
    found = hash_has_sym(recv, a0)
    if found < 0:
        return Q_UNDEF
    return Q_TRUE if found else Q_FALSE


def _hash_aset_sym(recv, a0, a1):
    if (a0 & SYMBOL_MASK) != SYMBOL_FLAG or not is_hash(recv) \
            or not hash_ar_table(recv):
        return Q_UNDEF
    if hash_store_sym(recv, a0, a1) != 0:
        return a1
    return Q_UNDEF


# A miss falls back: the default may be a Proc or a Ruby #default.
native('rb_cHash', '[]', 1, 'rb_hash_lookup2(recv, a0, Qundef)', guard=_KEY,
       reenters=True, fast=_hash_aref_sym)
native('rb_cHash', '[]=', 2, '''
    rb_hash_aset(recv, a0, a1);
    return a1;''', guard=_KEY + ' && ' + _WRITABLE, reenters=True,
       fast=_hash_aset_sym)
native('rb_cHash', 'delete', 1, 'rb_hash_delete(recv, a0)',
       guard=_KEY + ' && !OBJ_FROZEN(recv)', reenters=True)
native('rb_cHash', 'key?', 1,
       'rb_hash_lookup2(recv, a0, Qundef) == Qundef ? Qfalse : Qtrue',
       guard=_KEY, reenters=True, fast=_hash_key_p_sym)
native('rb_cHash', 'empty?', 0, gc=False)
# rb_obj_dup minus the initialize_copy send, when that is the core one.
native('rb_mKernel', 'dup', 0, '''
    VALUE k = RBASIC_CLASS(recv);
    static ID init_copy, init_dup;
    if (!init_copy) {
        init_copy = rb_intern("initialize_copy");
        init_dup = rb_intern("initialize_dup");
    }
    if ((k != rb_cArray && k != rb_cHash) ||
        rb_ivar_count(recv) != 0 ||
        !rb_method_basic_definition_p(k, init_copy) ||
        !rb_method_basic_definition_p(k, init_dup))
        return Qundef;
    return k == rb_cArray ? rb_ary_dup(recv) : rb_hash_dup(recv);''',
       guard='!SPECIAL_CONST_P(recv)')
native('rb_cString', 'b', 0)
native('rb_cString', '+@', 0)
native('rb_cString', 'valid_encoding?', 0, gc=False)
# rb_str_init with one String and no keywords is rb_str_replace.
native('rb_cString', 'initialize', 1, '''
    rb_str_replace(recv, a0);
    return recv;''', guard='RB_TYPE_P(a0, T_STRING) && !OBJ_FROZEN(recv)')
# rb_str_s_new: Class#new for any subclass (string.c:2040).
STR_S_NEW = native('rb_singleton_class(rb_cString)', 'new', -1)
native('rb_cNilClass', 'to_s', 0, gc=False)
# Integer#== on a Symbol/nil/true/false: false, unless their == is Ruby's.
native('rb_cInteger', '==', 1, 'recv == a0 ? Qtrue : Qfalse',
       guard='FIXNUM_P(recv) && (FIXNUM_P(a0) || ((STATIC_SYM_P(a0) || '
       'NIL_P(a0) || a0 == Qtrue || a0 == Qfalse) && '
       'rb_method_basic_definition_p(CLASS_OF(a0), idEq)))')
native('rb_cThread', '[]', 1, 'rb_thread_local_aref(recv, SYM2ID(a0))',
       guard='STATIC_SYM_P(a0)', gc=False)
native('rb_singleton_class(rb_cThread)', 'current', 0, gc=False)
native('rb_singleton_class(rb_const_get(rb_cObject, rb_intern("Fiber")))',
       'current', 0)
native('rb_cBasicObject', 'initialize', 0, '(void)recv, Qnil', gc=False)
native('rb_cBasicObject', '==', 1, 'recv == a0 ? Qtrue : Qfalse', gc=False)
native('rb_mKernel', 'freeze', 0,
       'SPECIAL_CONST_P(recv) ? recv : rb_obj_freeze(recv)')
native('rb_cSet', 'include?', 1, 'rb_set_lookup(recv, a0) ? Qtrue : Qfalse',
       guard=_KEY, reenters=True)
# Not frozen, chilled (it warns) or STR_TMPLOCK-ed (FL_USER7): no raise.
_MUTABLE = '!FL_ANY_RAW(recv, FL_FREEZE | FL_USER7 | STR_CHILLED)'
native('rb_cString', 'getbyte', 1, '''
    long i = FIX2LONG(a0), len = RSTRING_LEN(recv);
    if (i < 0) i += len;
    if (i < 0 || i >= len) return Qnil;
    return INT2FIX((unsigned char)RSTRING_PTR(recv)[i]);''',
       guard='FIXNUM_P(a0)', gc=False)
native('rb_cString', 'setbyte', 2, '''
    long i = FIX2LONG(a0), len = RSTRING_LEN(recv);
    if (i < 0) i += len;
    if (i < 0 || i >= len) return Qundef;
    rb_str_modify(recv);
    RSTRING_PTR(recv)[i] = (char)(FIX2LONG(a1) & 0xff);
    ENC_CODERANGE_CLEAR(recv);
    return a1;''', guard='FIXNUM_P(a0) && FIXNUM_P(a1) && ' + _MUTABLE)
# Only between encodings of one unit width, so no broken-string raise.
native('rb_cString', 'force_encoding', 1, '''
    int idx = rb_to_encoding_index(a0), old = ENCODING_GET(recv);
    rb_encoding *enc;
    if (idx < 0) return Qundef;
    if (idx == old) return recv;
    enc = rb_enc_from_index(idx);
    if (!enc || rb_enc_mbminlen(enc) != rb_enc_mbminlen(rb_enc_from_index(old)))
        return Qundef;
    rb_enc_associate_index(recv, idx);
    if (!(ENC_CODERANGE(recv) == ENC_CODERANGE_7BIT && rb_enc_asciicompat(enc)))
        ENC_CODERANGE_CLEAR(recv);
    return recv;''',
       guard=_MUTABLE + ' && rb_obj_is_kind_of(a0, rb_cEncoding)')
native('rb_cModule', '===', 1, gc=False)
native('rb_cArray', 'none?', 0, '''
    long i;
    for (i = 0; i < RARRAY_LEN(recv); i++)
        if (RTEST(RARRAY_AREF(recv, i))) return Qfalse;
    return Qtrue;''', gc=False)
# All Strings of one encoding: no to_s, no $, warning, no encoding raise.
_JOIN = '''
    long i;
    int enc = %s;
    for (i = 0; i < RARRAY_LEN(recv); i++) {
        VALUE e = RARRAY_AREF(recv, i);
        if (!RB_TYPE_P(e, T_STRING)) return Qundef;
        if (enc < 0) enc = ENCODING_GET(e);
        if (ENCODING_GET(e) != enc) return Qundef;
    }
    return rb_ary_join(recv, %s);'''
native('rb_cArray', 'join', 0, _JOIN % ('-1', 'Qnil'),
       guard='NIL_P(rb_output_fs)')
native('rb_cArray', 'join', 1, _JOIN % ('ENCODING_GET(a0)', 'a0'),
       guard='RB_TYPE_P(a0, T_STRING)')
native('rb_cInteger', '>=', 1, guard='FIXNUM_P(a0) || RB_BIGNUM_TYPE_P(a0)',
       gc=False)
_SAME_ENC = 'RB_TYPE_P(a0, T_STRING) && ENCODING_GET(recv) == ENCODING_GET(a0)'
native('rb_cString', '<<', 1, guard=_MUTABLE + ' && ' + _SAME_ENC)
native('rb_cString', 'chomp', 1, guard=_SAME_ENC, variadic=True)
# Clocks that clock_gettime(2) always has, so no Errno raise.
native('rb_singleton_class(rb_mProcess)', 'clock_gettime', 1,
       guard='a0 == INT2FIX(CLOCK_MONOTONIC) || a0 == INT2FIX(CLOCK_REALTIME)',
       variadic=True)
# rb_obj_alloc raises for none of these: a plain class with Object's alloc.
native('rb_cClass', 'allocate', 0, 'rb_obj_alloc(recv)',
       guard='RB_TYPE_P(recv, T_CLASS) && !RCLASS_SINGLETON_P(recv) && '
       'RCLASS_INITIALIZED_P(recv) && '
       'rb_get_alloc_func(recv) == rb_get_alloc_func(rb_cObject)')

call = finish()
init = _ext('rpyyarv_natives_init', [], lltype.Void)
_index = _ext('rpyyarv_native_index', [VALUE, VALUE], rffi.LONG)


def index(klass, rid):
    """Entry * 4 + 1, + 1 if private, + 2 if protected; 0 for none."""
    return rffi.cast(lltype.Signed, _index(rffi.cast(VALUE, klass),
                                           rffi.cast(VALUE, rid)))


# Cache only the method ID in the existing invalidation-aware native index.
# Recheck hooks on every hit. No pointer to a movable ISeq or literal escapes.
_leaf_value = shim('leaf_value', 'VALUE recv, ID mid', 'VALUE', """
    if (!RB_TYPE_P(recv, T_OBJECT)) return Qundef;
    VALUE operand;
    const rb_method_definition_t *def =
        rb_rpyyarv_method_def(RBASIC_CLASS(recv), mid);
    enum leaf_kind kind = rpyyarv_leaf(def, 0, &operand);
    if (kind == LEAF_NONE) return Qundef;
    if (kind == LEAF_LITERAL) return operand;
    VALUE v = rb_ivar_get(recv, (ID)operand);
    return kind == LEAF_MEMO && !RTEST(v) ? Qundef : v;
""", reenters=False, gc=False)


def call_from_send(i, recv, argc, a0, a1):
    # A super call starts lookup elsewhere and uses the C-only dispatcher.
    if i >= _MAX:
        if argc:
            return Q_UNDEF
        return _leaf_value(recv, i - _MAX)
    return call(i, recv, argc, a0, a1)
