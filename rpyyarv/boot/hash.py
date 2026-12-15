"""hash.c: Hash and Set operations."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, INTP, _enter_status,
                                _leave_status, _failed)
from rpyyarv.boot._shim import shim


# hash[:key], for the to_a side tables (misc, params, call data).
hash_aref = shim('hash_aref', 'VALUE hash_v, str key', 'VALUE', '''
    if (!RB_TYPE_P(hash_v, T_HASH)) return Qnil;
    return rb_hash_aref(hash_v, ID2SYM(rb_intern(key)));''')

hash_new = shim('hash_new_capa', 'long capa', 'VALUE',
                'rb_hash_new_capa(capa)', protect='Hash.new')

hash_aset = shim('hash_aset', 'VALUE hash_v, VALUE key, VALUE val', 'void',
                 'rb_hash_aset(hash_v, key, val)', protect='Hash#[]=')

hash_resurrect = shim('hash_resurrect', 'VALUE hash_v', 'VALUE',
                      'rb_hash_dup(hash_v)', protect='Hash#dup')

# Not RHASH_SIZE: internal/hash.h undefines it.
hash_size = shim('hash_size', 'VALUE hash_v', 'long',
                 '(long)rb_hash_size_num(hash_v)', reenters=False, gc=False)

# Qundef when the key is absent.
hash_lookup = shim('hash_lookup', 'VALUE hash_v, VALUE key', 'VALUE',
                   'rb_hash_lookup2(hash_v, key, Qundef)', protect='Hash#[]')

# Hash#[] with defaults, VALUE-keyed unlike hash_aref's C-string key.
hash_aref_value = shim('hash_aref_v', 'VALUE hash_v, VALUE key', 'VALUE',
                       'rb_hash_aref(hash_v, key)', protect='Hash#[]')

rb_hash_pairs = _ext('rpyyarv_hash_pairs', [VALUE, INTP], VALUE,
                     reenters=True)


# Unprotected: only for a key that cannot call Ruby; Q_UNDEF on miss.
# reenters: rb_hash_lookup2/rb_hash_aset call the key's #hash and #eql?.
hash_lookup_fast = shim('hash_lookup_fast', 'VALUE hash_v, VALUE key',
                        'VALUE', 'rb_hash_lookup2(hash_v, key, Qundef)')

# Hash#[] of a static Symbol in an ar_table Hash, by identity alone. When
# every key ahead of the match is a Symbol, rb_any_cmp compares them by
# identity (hash.c, its SYMBOL_P arm) and never reaches rb_eql, and an ar
# table hashes with objhash, so the key's own entry carries a matching
# hint: this scan is ar_lookup's answer. It only reads memory: no Ruby, no
# allocation, no raise, hence reenters=False, gc=False. Qundef: a miss, an
# st table, or a non-Symbol key ahead of the match, where rb_eql may run
# Ruby. hash_has_sym below tells a definite miss apart.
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

# Hash#key? of a static Symbol, decided the same way: 1 found, 0 a miss
# (every live key a Symbol, so rb_any_cmp never reached rb_eql), -1 open.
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

# Hash#[]= of a static Symbol already in the table, found the same way:
# rb_hash_aset then only stores the value (hash.c ar_update, hash_aset) and
# runs the write barrier. As for every gc=False barrier here (dispatch's
# barrier.direct), a heap value is taken only when that barrier is the
# built-in one, not a modular GC's. 1 stored, 0 not this case: frozen, a
# new key, a non-Symbol key ahead of it, or a heap value under modular GC.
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

# Unprotected: only an unfrozen plain Hash, key that cannot call Ruby.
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

# What rb_to_hash_type is (hash.c:1869); that one is not exported.
to_hash_type = shim('to_hash_type', 'VALUE v', 'VALUE',
                    'rb_convert_type(v, T_HASH, "Hash", "to_hash")',
                    protect='Hash()')


def hash_pairs(hash_v):
    """[k0, v0, k1, v1, ...] of a Hash in entry order, one C call."""
    state = _enter_status()
    v = rb_hash_pairs(_v(hash_v), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('Hash#each')
    return ret


def hash_keys_fast(hash_v):
    """[k0, k1, ...] in entry order; not rubycall.hash_keys (error path)."""
    state = _enter_status()
    v = rb_hash_keys_fast(_v(hash_v), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('Hash#keys')
    return ret
