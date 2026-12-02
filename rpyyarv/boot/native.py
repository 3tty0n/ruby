"""CRuby C methods answered by one unprotected call, matched by C function."""
from __future__ import absolute_import

from rpython.rlib.objectmodel import not_rpython
from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot import _shim
from rpyyarv.boot._core import _ext, VALUE
from rpyyarv.boot._shim import shim
from rpyyarv.value import Q_UNDEF

_MAX = 64
_entries = []   # (cls, mid, argc, caller or None)

_shim._c_defs.append('static void *rpyyarv_native_funcs[%d];\n' % _MAX)


@not_rpython
def native(cls, mid, argc, body=None, guard=None, gc=True):
    """The boot-time C function of cls#mid, or body, under guard.

    body sees recv, a0..; Qundef falls back to a send.  Neither may raise
    or run Ruby, and the block is never consulted: none is passed.
    argc < 0 only names the definition for is_native().
    """
    i = len(_entries)
    assert i < _MAX
    fn = None
    if argc >= 0:
        names = ['recv'] + ['a%d' % k for k in range(argc)]
        if body is None:
            body = 'return ((VALUE (*)(%s))rpyyarv_native_funcs[%d])(%s);' % (
                ', '.join(['VALUE'] * len(names)), i, ', '.join(names))
        elif ';' not in body:
            body = 'return %s;' % body
        if guard is not None:
            body = 'if (!(%s)) return Qundef;\n    %s' % (guard, body)
        fn = shim('native_%d' % i, ', '.join('VALUE ' + n for n in names),
                  'VALUE', body, reenters=False, gc=gc)
    _entries.append((cls, mid, argc, fn))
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

/* i + 1 when klass resolves mid to entry i's function, negated if private. */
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
    while (def && def->type == VM_METHOD_TYPE_ALIAS)
        def = def->body.alias.original_me->def;
    if (!def || def->type != VM_METHOD_TYPE_CFUNC) return 0;
    for (i = 0; i < %(n)d; i++) {
        if (rpyyarv_native_funcs[i] != (void *)def->body.cfunc.func) continue;
        if (rb_method_boundp(klass, mid, 3)) return i + 1;
        if (!rb_method_boundp(klass, mid, 1)) return -(i + 1);
        return 0;
    }
    return 0;
}
'''


@not_rpython
def finish():
    """Emit the boot table, its matcher, and the dispatcher over entries."""
    n = len(_entries)
    _shim._c_defs.append(_C % {
        'n': n,
        'mids': ', '.join('"%s"' % e[1] for e in _entries),
        'classes': ', '.join(e[0] for e in _entries)})
    _shim._c_protos.append('void rpyyarv_natives_init(void);')
    _shim._c_protos.append(
        'long rpyyarv_native_index(uintptr_t klass, uintptr_t mid);')
    lines = ['def call(i, recv, argc, a0, a1):']
    ns = {'Q_UNDEF': Q_UNDEF}
    for i, (cls, mid, argc, fn) in enumerate(_entries):
        if fn is None:
            continue
        ns['f%d' % i] = fn
        args = ', '.join(['recv', 'a0', 'a1'][:argc + 1])
        lines.append('    if i == %d:' % i)
        lines.append('        return f%d(%s) if argc == %d else Q_UNDEF'
                     % (i, args, argc))
    lines.append('    return Q_UNDEF')
    exec('\n'.join(lines) + '\n', ns)
    return ns['call']


# A Hash key whose #hash and #eql? stay in C (hash.c any_hash, rb_any_cmp).
_KEY = ('(SPECIAL_CONST_P(a0) || RB_TYPE_P(a0, T_SYMBOL) || '
        '(RB_TYPE_P(a0, T_STRING) && RBASIC_CLASS(a0) == rb_cString))')
# Not frozen and not mid-iteration, where a new key raises (hash.c:1321).
_WRITABLE = ('!OBJ_FROZEN(recv) && ((RBASIC(recv)->flags >> RHASH_LEV_SHIFT)'
             ' & RHASH_LEV_MAX) == 0')

# A miss falls back: the default may be a Proc or a Ruby #default.
native('rb_cHash', '[]', 1, 'rb_hash_lookup2(recv, a0, Qundef)', guard=_KEY,
       gc=False)
native('rb_cHash', '[]=', 2, '''
    rb_hash_aset(recv, a0, a1);
    return a1;''', guard=_KEY + ' && ' + _WRITABLE)
native('rb_cHash', 'delete', 1, 'rb_hash_delete(recv, a0)',
       guard=_KEY + ' && !OBJ_FROZEN(recv)', gc=False)
native('rb_cHash', 'key?', 1,
       'rb_hash_lookup2(recv, a0, Qundef) == Qundef ? Qfalse : Qtrue',
       guard=_KEY, gc=False)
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

call = finish()
init = _ext('rpyyarv_natives_init', [], lltype.Void)
_index = _ext('rpyyarv_native_index', [VALUE, VALUE], rffi.LONG)


def index(klass, rid):
    """Entry i + 1 for klass#rid, -(i + 1) when private, 0 for none."""
    return rffi.cast(lltype.Signed, _index(rffi.cast(VALUE, klass),
                                           rffi.cast(VALUE, rid)))
