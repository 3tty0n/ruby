from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, INTP, _enter_status,
                                _leave_status, _failed)
from rpyyarv.boot._shim import shim


hash_aref = shim('hash_aref', 'VALUE hash_v, str key', 'VALUE', '''
    if (!RB_TYPE_P(hash_v, T_HASH)) return Qnil;
    return rb_hash_aref(hash_v, ID2SYM(rb_intern(key)));''')

hash_new = shim('hash_new_capa', 'long capa', 'VALUE',
                'rb_hash_new_capa(capa)', protect='Hash.new')

hash_new_capa_fast = shim('hash_new_capa_fast', 'long capa', 'VALUE',
                          'rb_hash_new_capa(capa)')

hash_aset = shim('hash_aset', 'VALUE hash_v, VALUE key, VALUE val', 'void',
                 'rb_hash_aset(hash_v, key, val)', protect='Hash#[]=')

hash_resurrect = shim('hash_resurrect', 'VALUE hash_v', 'VALUE',
                      'rb_hash_dup(hash_v)', protect='Hash#dup')

hash_size = shim('hash_size', 'VALUE hash_v', 'long',
                 '(long)rb_hash_size_num(hash_v)', reenters=False, gc=False)

hash_lookup = shim('hash_lookup', 'VALUE hash_v, VALUE key', 'VALUE',
                   'rb_hash_lookup2(hash_v, key, Qundef)', protect='Hash#[]')

hash_aref_value = shim('hash_aref_v', 'VALUE hash_v, VALUE key', 'VALUE',
                       'rb_hash_aref(hash_v, key)', protect='Hash#[]')



hash_lookup_fast = shim('hash_lookup_fast', 'VALUE hash_v, VALUE key',
                        'VALUE', 'rb_hash_lookup2(hash_v, key, Qundef)')

hash_lookup_sym = shim('hash_lookup_sym', 'VALUE hash_v, VALUE key', 'VALUE',
                       '''
    const ar_table *tab;
    unsigned i, bound;
    if (!STATIC_SYM_P(key) || !RB_TYPE_P(hash_v, T_HASH) ||
        !RHASH_AR_TABLE_P(hash_v))
        return Qundef;
    tab = RHASH_AR_TABLE(hash_v);
    bound = (unsigned)((RBASIC(hash_v)->flags >> RHASH_AR_TABLE_BOUND_SHIFT)
                       & (RHASH_AR_TABLE_BOUND_MASK >>
                          RHASH_AR_TABLE_BOUND_SHIFT));
    for (i = 0; i < bound && i < RHASH_AR_TABLE_MAX_SIZE; i++) {
        VALUE k = tab->pairs[i].key;
        if (k == key) return tab->pairs[i].val;
        if (!UNDEF_P(k) && !SYMBOL_P(k)) return Qundef;
    }
    return Qundef;''', reenters=False, gc=False)

hash_has_sym = shim('hash_has_sym', 'VALUE hash_v, VALUE key', 'long', '''
    const ar_table *tab;
    unsigned i, bound;
    if (!STATIC_SYM_P(key) || !RB_TYPE_P(hash_v, T_HASH) ||
        !RHASH_AR_TABLE_P(hash_v))
        return -1;
    tab = RHASH_AR_TABLE(hash_v);
    bound = (unsigned)((RBASIC(hash_v)->flags >> RHASH_AR_TABLE_BOUND_SHIFT)
                       & (RHASH_AR_TABLE_BOUND_MASK >>
                          RHASH_AR_TABLE_BOUND_SHIFT));
    for (i = 0; i < bound && i < RHASH_AR_TABLE_MAX_SIZE; i++) {
        VALUE k = tab->pairs[i].key;
        if (k == key) return 1;
        if (!UNDEF_P(k) && !SYMBOL_P(k)) return -1;
    }
    return 0;''', reenters=False, gc=False)

hash_store_sym = shim('hash_store_sym', 'VALUE hash_v, VALUE key, VALUE val',
                      'long', '''
    ar_table *tab;
    unsigned i, bound;
    if (!STATIC_SYM_P(key) || !RB_TYPE_P(hash_v, T_HASH) ||
        !RHASH_AR_TABLE_P(hash_v) || RB_OBJ_FROZEN_RAW(hash_v))
        return 0;
#if USE_MODULAR_GC
    if (!RB_SPECIAL_CONST_P(val)) return 0;
#endif
    tab = RHASH_AR_TABLE(hash_v);
    bound = (unsigned)((RBASIC(hash_v)->flags >> RHASH_AR_TABLE_BOUND_SHIFT)
                       & (RHASH_AR_TABLE_BOUND_MASK >>
                          RHASH_AR_TABLE_BOUND_SHIFT));
    for (i = 0; i < bound && i < RHASH_AR_TABLE_MAX_SIZE; i++) {
        ar_table_pair *pair = &tab->pairs[i];
        if (pair->key == key) {
            RB_OBJ_WRITE(hash_v, &pair->val, val);
            return 1;
        }
        if (!UNDEF_P(pair->key) && !SYMBOL_P(pair->key)) return 0;
    }
    return 0;''', reenters=False, gc=False)

hash_aset_fast = shim('hash_aset_fast',
                      'VALUE hash_v, VALUE key, VALUE val', 'VALUE',
                      'rb_hash_aset(hash_v, key, val)')

hash_empty_p = shim('hash_empty_p', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_HASH)) return Qundef;
    return rb_hash_size_num(v) == 0 ? Qtrue : Qfalse;''',
                    reenters=False, gc=False)

rb_hash_keys_fast = _ext('rpyyarv_hash_keys_fast', [VALUE, INTP], VALUE,
                         reenters=True)

hash_delete = shim('hash_delete', 'VALUE hash_v, VALUE key', 'void',
                   'rb_hash_delete(hash_v, key)', protect='Hash#delete')

hash_keys = shim('hash_keys', 'VALUE hash_v', 'VALUE',
                 'rb_funcall(hash_v, rb_intern("keys"), 0)',
                 protect='Hash#keys')

to_hash_type = shim('to_hash_type', 'VALUE v', 'VALUE',
                    'rb_convert_type(v, T_HASH, "Hash", "to_hash")',
                    protect='Hash()')


_LONG = rffi.LONG

_hash_iter_lock = _ext('rb_rpyyarv_hash_iter_begin', [VALUE], _LONG,
                       reenters=False, gc=False)

_hash_iter_step = _ext('rb_rpyyarv_hash_iter_next', [VALUE, _LONG, _LONG],
                       _LONG, reenters=False, gc=False)

_hash_iter_advance = _ext('rb_rpyyarv_hash_iter_advance',
                          [VALUE, _LONG, _LONG], _LONG, reenters=False,
                          gc=False)

_hash_iter_key = _ext('rb_rpyyarv_hash_iter_key', [VALUE, _LONG], VALUE,
                      reenters=False, gc=False)

_hash_iter_value = _ext('rb_rpyyarv_hash_iter_value', [VALUE, _LONG], VALUE,
                        reenters=False, gc=False)

_hash_iter_remove = _ext('rb_rpyyarv_hash_iter_delete',
                         [VALUE, _LONG, _LONG], _LONG, reenters=False,
                         gc=False)

_hash_iter_unlock = _ext('rb_rpyyarv_hash_iter_end', [VALUE, _LONG], _LONG,
                         reenters=False, gc=False)


def _signed(n):
    return rffi.cast(lltype.Signed, n)


def hash_iter_lock(hash_v):
    return _signed(_hash_iter_lock(_v(hash_v)))


def hash_iter_step(hash_v, token, last):
    return _signed(_hash_iter_step(_v(hash_v), token, last))


def hash_iter_advance(hash_v, token, last):
    return _signed(_hash_iter_advance(_v(hash_v), token, last))


def hash_iter_key(hash_v, i):
    return rffi.cast(lltype.Signed, _hash_iter_key(_v(hash_v), i))


def hash_iter_value(hash_v, i):
    return rffi.cast(lltype.Signed, _hash_iter_value(_v(hash_v), i))


def hash_iter_remove(hash_v, token, i):
    return _signed(_hash_iter_remove(_v(hash_v), token, i))


def hash_iter_unlock(hash_v, token):
    return _signed(_hash_iter_unlock(_v(hash_v), token))

hash_iter_lock_slow = shim('hash_iter_lock_slow', 'VALUE hash_v', 'VALUE',
                           'rb_rpyyarv_hash_iter_begin_slow(hash_v)',
                           protect='Hash#each')

hash_iter_verify = shim('hash_iter_verify', 'VALUE hash_v, long last',
                        'VALUE', 'rb_rpyyarv_hash_iter_verify(hash_v, last)',
                        protect='Hash#each')

hash_iter_remove_slow = shim('hash_iter_remove_slow', 'VALUE hash_v, long i',
                             'VALUE',
                             'rb_rpyyarv_hash_iter_delete_slow(hash_v, i)',
                             protect='Hash#delete_if')

hash_iter_fail = shim('hash_iter_fail', 'VALUE hash_v, long code', 'VALUE',
                      'rb_rpyyarv_hash_iter_fail(hash_v, code)',
                      protect='Hash#each')

hash_iter_unlock_slow = shim('hash_iter_unlock_slow', 'VALUE hash_v',
                             'VALUE', 'rb_rpyyarv_hash_iter_end_slow(hash_v)',
                             protect='Hash#each')

hash_dup_plain = shim('hash_dup_plain', 'VALUE hash_v', 'VALUE',
                      'rb_rpyyarv_hash_dup_plain(hash_v)', protect='Hash#dup')

hash_compact = shim('hash_compact', 'VALUE hash_v', 'VALUE',
                    'rb_rpyyarv_hash_compact(hash_v)', protect='Hash#delete')

hash_check_frozen = shim('hash_check_frozen', 'VALUE hash_v', 'void',
                         'rb_check_frozen(hash_v)', protect='Hash#delete')


def hash_keys_fast(hash_v):
    state = _enter_status()
    v = rb_hash_keys_fast(_v(hash_v), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('Hash#keys')
    return ret

_DEFAULT_ID = '''
    static ID id_default;
    if (!id_default) id_default = rb_intern("default");'''

hash_miss_value = shim('hash_miss_value', 'VALUE hash_v', 'VALUE', _DEFAULT_ID + '''
    if (FL_TEST_RAW(hash_v, RHASH_PROC_DEFAULT) ||
        !rb_method_basic_definition_p(CLASS_OF(hash_v), id_default))
        return Qundef;
    return RHASH_IFNONE(hash_v);''', reenters=False)

hash_default_proc = shim('hash_default_proc', 'VALUE hash_v', 'VALUE', _DEFAULT_ID + '''
    if (!RB_TYPE_P(hash_v, T_HASH) || !FL_TEST_RAW(hash_v, RHASH_PROC_DEFAULT) ||
        !rb_method_basic_definition_p(CLASS_OF(hash_v), id_default))
        return Qnil;
    return RHASH_IFNONE(hash_v);''', reenters=False)
