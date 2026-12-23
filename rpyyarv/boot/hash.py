from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
from rpyyarv.boot._shim import shim


hash_aref = shim('hash_aref', 'VALUE hash_v, str key', 'VALUE', '''
    if (!RB_TYPE_P(hash_v, T_HASH)) return Qnil;
    return rb_hash_aref(hash_v, ID2SYM(rb_intern(key)));''', raises=False)

hash_new = shim('hash_new_capa', 'long capa', 'VALUE',
                'rb_hash_new_capa(capa)', protect='Hash.new')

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

hash_store_quiet = shim('hash_store_quiet',
                        'VALUE hash_v, VALUE key, VALUE val', 'bool', '''
    if (!RPYYARV_HASH_WRITABLE(hash_v)) return 0;
    if (RHASH_AR_TABLE_P(hash_v) &&
        RHASH_AR_TABLE_SIZE_RAW(hash_v) >= RHASH_AR_TABLE_MAX_SIZE) return 0;
    rb_hash_aset(hash_v, key, val);
    return 1;''', reenters=False)

container_dup = shim('container_dup', 'VALUE v', 'VALUE', '''
    if (rb_ivar_count(v) != 0) return Qundef;
    return RB_TYPE_P(v, T_ARRAY) ? rb_ary_dup(v) : rb_hash_dup(v);''',
                     reenters=False)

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

hash_empty_p = shim('hash_empty_p', 'VALUE v', 'VALUE', '''
    if (!RB_TYPE_P(v, T_HASH)) return Qundef;
    return rb_hash_size_num(v) == 0 ? Qtrue : Qfalse;''',
                    reenters=False, gc=False)

hash_keys_fast = shim('hash_keys_fast', 'VALUE hash_v', 'VALUE',
                      'hash_keys_fast(hash_v)', raises=False)

hash_delete = shim('hash_delete', 'VALUE hash_v, VALUE key', 'void',
                   'rb_hash_delete(hash_v, key)', protect='Hash#delete')

hash_keys = shim('hash_keys', 'VALUE hash_v', 'VALUE',
                 'rb_funcall(hash_v, rb_intern("keys"), 0)',
                 protect='Hash#keys')

to_hash_type = shim('to_hash_type', 'VALUE v', 'VALUE',
                    'rb_convert_type(v, T_HASH, "Hash", "to_hash")',
                    protect='Hash()')


hash_probe = shim('rb_rpyyarv_hash_probe', 'VALUE hash_v, VALUE key', 'VALUE',
                  reenters=False, gc=False)

hash_iter_lock = shim('rb_rpyyarv_hash_iter_begin', 'VALUE hash_v', 'long',
                      reenters=False, gc=False)

hash_iter_step = shim('rb_rpyyarv_hash_iter_next',
                      'VALUE hash_v, long token, long last', 'long',
                      reenters=False, gc=False)

hash_iter_advance = shim('rb_rpyyarv_hash_iter_advance',
                         'VALUE hash_v, long token, long last', 'long',
                         reenters=False, gc=False)

hash_iter_key = shim('rb_rpyyarv_hash_iter_key', 'VALUE hash_v, long i',
                     'VALUE', reenters=False, gc=False)

hash_iter_value = shim('rb_rpyyarv_hash_iter_value', 'VALUE hash_v, long i',
                       'VALUE', reenters=False, gc=False)

hash_iter_remove = shim('rb_rpyyarv_hash_iter_delete',
                        'VALUE hash_v, long token, long i', 'long',
                        reenters=False, gc=False)

hash_iter_unlock = shim('rb_rpyyarv_hash_iter_end', 'VALUE hash_v, long token',
                        'long', reenters=False, gc=False)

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
