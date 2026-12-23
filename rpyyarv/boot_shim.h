#ifndef RPYYARV_BOOT_SHIM_H
#define RPYYARV_BOOT_SHIM_H

#include <stdint.h>

#define RPYYARV_FAILED ((uintptr_t)Qundef | 0x40)

#ifdef __cplusplus
extern "C" {
#endif

void *rpyyarv_boot(int argc, char **argv, int *status_out,
                   int wants_huge_pages);
void rpyyarv_refresh_ec(void);

int rpyyarv_cleanup(int status);

void rpyyarv_set_thread_callbacks(void (*enter)(void), void (*leave)(void),
                                  void (*acquire)(void),
                                  void (*release)(void));
void rpyyarv_activate_threads(void);
int rpyyarv_ractor_callback_p(void);
int rpyyarv_native_ractors_p(void);
void rpyyarv_native_ractors_poll(uintptr_t waited);

int rpyyarv_run_node(void *n);

uintptr_t rpyyarv_call0(uintptr_t recv, const char *mid, int *state);

uintptr_t rpyyarv_getspecial(int type, int *state);

uintptr_t rpyyarv_str_char_at(uintptr_t str, uintptr_t idx);

uintptr_t rpyyarv_toregexp(int opt, int n, const uintptr_t *parts,
                           int *state);

#define RPYYARV_MAX_ARGC 256

#define RPYYARV_CALL_KW       2
#define RPYYARV_CALL_BLOCKING 4

uintptr_t rpyyarv_funcallv_id(uintptr_t recv, uintptr_t mid, int argc,
                              const uintptr_t *argv, int flags, int *state);
uintptr_t rpyyarv_funcall3_id(uintptr_t recv, uintptr_t mid, int argc,
                              uintptr_t a0, uintptr_t a1, uintptr_t a2,
                              int flags, int *state);
uintptr_t rpyyarv_cross_code3(uintptr_t recv, uintptr_t klass, uintptr_t cme,
                              int mode, uintptr_t func, uintptr_t invoker,
                              uintptr_t a0, uintptr_t a1, uintptr_t a2);
uintptr_t rpyyarv_cross_entry3(uintptr_t recv, uintptr_t klass, uintptr_t cme,
                               int mode, uintptr_t a0, uintptr_t a1,
                               uintptr_t a2);
int rpyyarv_cross_fault(void);
uintptr_t rpyyarv_cross_block3(uintptr_t recv, uintptr_t klass, uintptr_t cme,
                               int mode, uintptr_t a0, uintptr_t a1,
                               uintptr_t a2, long handle);
uintptr_t rpyyarv_call_entryv(uintptr_t recv, uintptr_t mid, uintptr_t klass,
                              uintptr_t cme, int argc, const uintptr_t *argv,
                              int flags, int *state);

uintptr_t rpyyarv_top_self(void);

void rpyyarv_special_consts(uintptr_t *qfalse, uintptr_t *qnil,
                            uintptr_t *qtrue, uintptr_t *fixnum_flag);

uintptr_t rpyyarv_iseqw_new(void *iseq);
uintptr_t rpyyarv_iseqw_iseq(uintptr_t iseqw);
uintptr_t rpyyarv_iseq_children(uintptr_t iseq);
void *rb_rpyyarv_cref_new(const void *outer, uintptr_t klass, int by_eval);
void *rb_rpyyarv_cref_refined(const void *cref, uintptr_t refinements);
int rb_rpyyarv_gc_hooks_run_p(void);
uintptr_t rb_rpyyarv_hash_probe(uintptr_t hash, uintptr_t key);
long rb_rpyyarv_hash_iter_begin(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_iter_begin_slow(uintptr_t hash);
long rb_rpyyarv_hash_iter_next(uintptr_t hash, long token, long last);
long rb_rpyyarv_hash_iter_advance(uintptr_t hash, long token, long last);
uintptr_t rb_rpyyarv_hash_iter_verify(uintptr_t hash, long last);
uintptr_t rb_rpyyarv_hash_iter_key(uintptr_t hash, long i);
uintptr_t rb_rpyyarv_hash_iter_value(uintptr_t hash, long i);
long rb_rpyyarv_hash_iter_delete(uintptr_t hash, long token, long i);
uintptr_t rb_rpyyarv_hash_iter_delete_slow(uintptr_t hash, long i);
uintptr_t rb_rpyyarv_hash_iter_fail(uintptr_t hash, long code);
long rb_rpyyarv_hash_iter_end(uintptr_t hash, long token);
uintptr_t rb_rpyyarv_hash_iter_end_slow(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_dup_plain(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_compact(uintptr_t hash);

const char *rpyyarv_inspect_cstr(uintptr_t obj);

void rpyyarv_patch_method_equality(void);

void rpyyarv_gc_set_mark_hook(void (*fn)(void));

int rpyyarv_gc_mark_value(uintptr_t v);

void rpyyarv_gc_mark_maybe(uintptr_t v);

long rpyyarv_atomic_mark_epoch(void);

long rpyyarv_perm_root_add(uintptr_t v);
void rpyyarv_perm_root_clear(long root);
long rpyyarv_perm_root_count(int unbarriered);

int rpyyarv_weak_class_p(uintptr_t v);
void rpyyarv_weak_class_add(uintptr_t v);
void rpyyarv_set_classes_gone_hook(void (*fn)(long), long *nocollect_count);
uintptr_t rpyyarv_gone_class(long i);
extern long rpyyarv_classes_gone_pending;
void rpyyarv_flush_classes_gone(void);
static inline void
rpyyarv_maybe_flush_classes_gone(void)
{
    if (__builtin_expect(rpyyarv_classes_gone_pending != 0, 0))
        rpyyarv_flush_classes_gone();
}

void rpyyarv_pin_load_tree(uintptr_t v);
void rpyyarv_unpin_load_trees(void);

uintptr_t rpyyarv_str_gsub2(uintptr_t str, uintptr_t pat, uintptr_t rep,
                            uintptr_t mid, int *state);
uintptr_t rpyyarv_str_casecmp(uintptr_t a, uintptr_t b);
uintptr_t rpyyarv_str_downcase(uintptr_t s);
uintptr_t rpyyarv_str_downcase_bang(uintptr_t s);
uintptr_t rpyyarv_str_upcase(uintptr_t s);
uintptr_t rpyyarv_str_upcase_bang(uintptr_t s);
uintptr_t rpyyarv_str_tr1(uintptr_t str, uintptr_t from, uintptr_t to);
uintptr_t rpyyarv_str_index_of(uintptr_t str, uintptr_t needle);
uintptr_t rpyyarv_str_match_p(uintptr_t str, uintptr_t re, int *state);
uintptr_t rpyyarv_str_eq_tilde(uintptr_t a, uintptr_t b, int *state);
uintptr_t rpyyarv_reg_eqq(uintptr_t re, uintptr_t str, int *state);
uintptr_t rpyyarv_str_match(uintptr_t str, uintptr_t re, int *state);
uintptr_t rpyyarv_hash_keys_fast(uintptr_t hash, int *state);
uintptr_t rpyyarv_ary_flatten_bang1(uintptr_t v);
uintptr_t rpyyarv_ss_pos(uintptr_t v);
uintptr_t rpyyarv_ss_set_pos(uintptr_t v, uintptr_t posv);
uintptr_t rpyyarv_ss_eos_p(uintptr_t v);
uintptr_t rpyyarv_ss_matched_size(uintptr_t v);
uintptr_t rpyyarv_ss_skip(uintptr_t v, uintptr_t re, int *state);
uintptr_t rpyyarv_str_byteslice2(uintptr_t str, uintptr_t begv, uintptr_t lenv);
uintptr_t rpyyarv_unpack1_double(uintptr_t str, uintptr_t fmt, uintptr_t offv);
uintptr_t rpyyarv_pack_double_into(uintptr_t ary, uintptr_t fmt, uintptr_t buf);

uintptr_t rpyyarv_sprintf(int argc, const uintptr_t *argv, uintptr_t fmt,
                          int *state);
uintptr_t rpyyarv_cgi_escape_html(uintptr_t str);



typedef void *(*rpyyarv_fiber_save_fn)(long key);
typedef void *(*rpyyarv_fiber_arrive_fn)(long key, long stack_base, long stack_size);
typedef void (*rpyyarv_fiber_born_fn)(long key, long stack_base, long stack_size);
typedef void (*rpyyarv_fiber_key_fn)(long key);
void rpyyarv_set_fiber_hooks(rpyyarv_fiber_save_fn park,
                             rpyyarv_fiber_arrive_fn unpark,
                             rpyyarv_fiber_born_fn born,
                             rpyyarv_fiber_key_fn died,
                             rpyyarv_fiber_key_fn mark,
                             void **base_slot, void **top_slot);

typedef void (*rpyyarv_handle_mark_fn)(long handle);
void rpyyarv_set_handle_mark_callback(rpyyarv_handle_mark_fn fn);

void rpyyarv_set_const_hook(void (*fn)(uintptr_t id));

void rpyyarv_set_method_hook(void (*fn)(uintptr_t, uintptr_t));
void rpyyarv_set_cvar_hook(void (*fn)(void));
void rpyyarv_set_alloc_hook(void (*fn)(void));
uintptr_t rpyyarv_call_super_entry(uintptr_t recv, uintptr_t mid,
                                   uintptr_t klass, uintptr_t cme, int argc,
                                   const uintptr_t *argv, int kw,
                                   uintptr_t proc, int *state);
uintptr_t rpyyarv_call_super_lent(uintptr_t recv, uintptr_t mid,
                                  uintptr_t klass, uintptr_t cme, uintptr_t m,
                                  int argc, const uintptr_t *argv, int kw,
                                  long handle, int *state);

void rpyyarv_gc_start(void);

uintptr_t rpyyarv_ary_new(int n, const uintptr_t *elems);
uintptr_t rpyyarv_str_concat(int n, const uintptr_t *parts, int *state);

#define RPYYARV_NCLASS 15
void rpyyarv_core_classes(uintptr_t *out);

int rpyyarv_class_le(uintptr_t klass, uintptr_t target);

int rpyyarv_responds(uintptr_t klass, uintptr_t sym);

uintptr_t rpyyarv_current_receiver(void);

uintptr_t rpyyarv_dir_of(uintptr_t path);

uintptr_t rpyyarv_str_append(uintptr_t str, uintptr_t other);

uintptr_t rpyyarv_call_super_method(uintptr_t m, uintptr_t recv, int argc,
                                    const uintptr_t *argv, int kw,
                                    uintptr_t proc, int *state);

void rpyyarv_float_layout(int *out);

uintptr_t rpyyarv_obj_alloc(uintptr_t klass, int *state);
int rpyyarv_wb_direct(void);

#define RPYYARV_LAYOUT_N 12
int rpyyarv_shape_iv_index(unsigned int shape_id, uintptr_t id, int *index);
void rpyyarv_object_layout(long *out);

int rpyyarv_shape_add_ivar_fits(unsigned int before, unsigned int after,
                                uintptr_t id, int *index);

#define RPYYARV_ARRAY_LAYOUT_N 10
void rpyyarv_array_layout(int *out);
void rpyyarv_struct_layout(int *out);

uintptr_t rpyyarv_ary_new_filled(long len, uintptr_t val, int *state);
void rpyyarv_ary_cat(uintptr_t ary, int n, const uintptr_t *elems, int *state);
typedef uintptr_t (*rpyyarv_block_fn)(long handle, int argc,
                                      uintptr_t *argv, uintptr_t sub_self,
                                      uintptr_t bowner, uintptr_t bmid,
                                      uintptr_t blockarg, int kw);
void rpyyarv_set_block_callback(rpyyarv_block_fn fn);
uintptr_t rpyyarv_call_with_block(uintptr_t recv, uintptr_t mid, int argc,
                                  const uintptr_t *argv, long handle,
                                  void *native_iseq, void *native_cref, int kw,
                                  uintptr_t klass, uintptr_t cme, int *state);
uintptr_t rpyyarv_call_with_proc(uintptr_t recv, uintptr_t mid, int argc,
                                 const uintptr_t *argv, uintptr_t proc, int kw,
                                 int refusal, int *state);

#define RPYYARV_SCOPED_KW 1
#define RPYYARV_SCOPED_FCALL 2
#define RPYYARV_SCOPED_UNDER_CREF 4
uintptr_t rpyyarv_scoped_call(uintptr_t self, uintptr_t recv, uintptr_t mid,
                              uintptr_t refs, void *cref, int argc,
                              const uintptr_t *argv, uintptr_t proc,
                              int flags, int *state);

void rpyyarv_set_block_exit(int status, uintptr_t v);
int rpyyarv_take_failure(void);
uintptr_t rpyyarv_take_errinfo(void);

#define RPYYARV_TRAMP_OK          0
#define RPYYARV_TRAMP_RAISE       1
#define RPYYARV_TRAMP_UNSUPPORTED 2
#define RPYYARV_TRAMP_JUMP        3

uintptr_t rpyyarv_jump_new(int tag, long index, uintptr_t value);
long rpyyarv_jump_take(uintptr_t errinfo);
long rpyyarv_pop_dead_jump(void);

#define RPYYARV_STR_WRITABLE(s) \
    (!FL_ANY_RAW((s), FL_FREEZE | FL_USER7 | STR_CHILLED))

#define RPYYARV_HASH_WRITABLE(h) \
    (!RB_OBJ_FROZEN_RAW(h) && \
     ((RBASIC(h)->flags >> RHASH_LEV_SHIFT) & RHASH_LEV_MAX) == 0)

typedef uintptr_t (*rpyyarv_tramp_fn)(uintptr_t self, uintptr_t mid,
                                      uintptr_t owner, uintptr_t defkey,
                                      int argc,
                                      uintptr_t *argv, uintptr_t blockproc,
                                      int kw, int *status, uintptr_t *errval);
void rpyyarv_set_trampoline_callback(rpyyarv_tramp_fn fn);
uintptr_t rpyyarv_define_method(uintptr_t klass, uintptr_t mid, int visibility,
                                void *native_iseq, void *native_cref,
                                int *state);

uintptr_t rpyyarv_proc_new(long handle, int *state);

long rpyyarv_pop_dead_handle(void);
long rpyyarv_dead_handle_count(void);
uintptr_t rpyyarv_block_sentinel(void);
long rpyyarv_proc_handle(uintptr_t v);
uintptr_t rpyyarv_str_start_with(uintptr_t str, uintptr_t prefix);
uintptr_t rpyyarv_swap_errinfo(uintptr_t v);

uintptr_t rpyyarv_local_jump_error(const char *mesg, uintptr_t value,
                                   int reason, int *state);

int rpyyarv_obj_is_kind_of(uintptr_t obj, uintptr_t klass, int *state);

uintptr_t rpyyarv_splat_array(uintptr_t ary, int flag, int *state);

uintptr_t rpyyarv_concat_array(uintptr_t ary1, uintptr_t ary2, int to,
                               int *state);

void rpyyarv_gc_register_mark_object(uintptr_t v);

uintptr_t rpyyarv_arity_error(int given, int min, int max, int *state);

uintptr_t rpyyarv_keyword_error(const char *kind, uintptr_t keys, int *state);

uintptr_t rpyyarv_bop_mask(int *count);

#define RPYYARV_RANGE_BEG  0
#define RPYYARV_RANGE_END  1
#define RPYYARV_RANGE_EXCL 2
uintptr_t rpyyarv_range_part(uintptr_t range, int which);
long rpyyarv_struct_arity(uintptr_t klass);
uintptr_t rpyyarv_yield_values(int argc, const uintptr_t *argv, int kw,
                               int *state);
uintptr_t rb_rpyyarv_require_begin(uintptr_t fname);
void rb_rpyyarv_require_end(uintptr_t ticket, int loaded);

#include "boot_gen.h"

#ifdef __cplusplus
}
#endif

#endif
