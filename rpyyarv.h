#ifndef RPYYARV_H
#define RPYYARV_H 1

#include "ruby/internal/config.h"
#include "ruby/internal/dllexport.h"
#include "ruby/internal/value.h"
#include "ruby/internal/iterator.h"

void rb_rpyyarv_constant_state_changed(ID id);
void rb_rpyyarv_method_state_changed(VALUE klass, ID mid);
void rb_rpyyarv_chain_moved(VALUE klass);
const struct rb_method_entry_struct *rb_rpyyarv_super_body(VALUE klass, VALUE owner, ID mid, VALUE *place);

typedef struct rb_rpyyarv_fiber_hooks {
    void (*park)(long key);
    void (*unpark)(long key, long stack_base, long stack_size);
    void (*born)(long key, long stack_base, long stack_size);
    void (*died)(long key);
    void (*mark)(long key);
} rb_rpyyarv_fiber_hooks_t;

#define RPYYARV_DECLINED ((VALUE)Qundef | 0x10)

RBIMPL_SYMBOL_EXPORT_BEGIN()
void rb_rpyyarv_set_constant_hook(void (*fn)(ID id));
void rb_rpyyarv_set_method_hook(void (*fn)(VALUE, VALUE));
void rb_rpyyarv_set_iseq_hook(const void *(*fn)(const void *));
const void *rb_rpyyarv_def_iseq(const void *def);
void rb_rpyyarv_set_fiber_hooks(const rb_rpyyarv_fiber_hooks_t *hooks);
void rb_rpyyarv_resume_jump(int tag, VALUE errinfo);
VALUE rb_rpyyarv_swap_errinfo(VALUE errinfo);
VALUE rb_rpyyarv_jump_new(int tag, VALUE owner);
VALUE rb_rpyyarv_jump_owner(VALUE errinfo);
VALUE rb_rpyyarv_frame_owner(void);
void *rb_rpyyarv_current_ec(void);
VALUE rb_rpyyarv_protect(VALUE (*proc)(VALUE), VALUE data, int *pstate);
VALUE rb_rpyyarv_protect_ec(void *ec, VALUE (*proc)(VALUE), VALUE data, int *pstate);
const void *rb_rpyyarv_send_entry(VALUE klass, ID mid);
int rb_rpyyarv_send_entry_why(VALUE klass, ID mid);
const void *rb_rpyyarv_super_entry(VALUE klass, VALUE owner, ID mid);
VALUE rb_rpyyarv_super_owner(VALUE klass, VALUE owner, ID mid);
VALUE rb_rpyyarv_super_method(VALUE klass, VALUE owner, ID mid);
void rb_rpyyarv_missing(int refusal);
VALUE rb_rpyyarv_body_owner(VALUE klass, ID mid);
int rb_rpyyarv_innermost_visibility(VALUE klass, ID mid);
VALUE rb_rpyyarv_hash_probe(VALUE hash, VALUE key);
int rb_rpyyarv_method_visibility(VALUE klass, ID mid);
int rb_rpyyarv_basic_method_p(VALUE klass, ID mid);
VALUE rb_rpyyarv_enter_entry(VALUE recv, ID mid, VALUE klass, const void *cme,
                             int argc, const VALUE *argv, int kw_splat,
                             VALUE block);
VALUE rb_rpyyarv_enter_super(VALUE recv, ID mid, VALUE klass, const void *cme,
                             int argc, const VALUE *argv, int kw_splat,
                             VALUE block);
VALUE rb_rpyyarv_cvar_holder(VALUE klass, ID id);
void rb_rpyyarv_set_cvar_hook(void (*fn)(void));
void rb_rpyyarv_cvar_state_changed(void);
long rb_rpyyarv_call_entry_declines(int which);
VALUE rb_rpyyarv_cross_entry(VALUE recv, VALUE klass, const void *cme, int mode,
                             VALUE a0, VALUE a1, VALUE a2);
VALUE rb_rpyyarv_cross_block(VALUE recv, VALUE klass, const void *cme,
                             int mode, const VALUE *argv,
                             VALUE (*lend)(void *), void *data);
VALUE rb_rpyyarv_cross_entry_ec(void *ec, VALUE recv, VALUE klass,
                                const void *cme, int mode,
                                VALUE a0, VALUE a1, VALUE a2);
VALUE rb_rpyyarv_cross_block_ec(void *ec, VALUE recv, VALUE klass,
                                const void *cme, int mode,
                                const VALUE *argv,
                                VALUE (*lend)(void *), void *data);
typedef VALUE (*rpyyarv_invoker_t)(VALUE recv, int argc, const VALUE *argv,
                                   VALUE (*func)(ANYARGS));
VALUE rb_rpyyarv_cross_code(void *ec, VALUE recv, VALUE klass, const void *cme,
                            int mode, VALUE (*func)(ANYARGS),
                            rpyyarv_invoker_t invoker,
                            VALUE a0, VALUE a1, VALUE a2);
int rb_rpyyarv_cross_take_state(void);
void rb_rpyyarv_set_alloc_hook(void (*fn)(void));
void rb_rpyyarv_alloc_changed(void);
const void *rb_rpyyarv_alloc_entry(VALUE klass);
VALUE rb_rpyyarv_alloc_with(VALUE klass, const void *func);
VALUE rb_rpyyarv_obj_alloc(VALUE klass);
VALUE rb_rpyyarv_call_entry(VALUE recv, ID mid, VALUE klass, const void *cme,
                            int argc, const VALUE *argv, int kw_splat,
                            int *pstate);
const void *rb_rpyyarv_frame_method_def(void);
int rb_rpyyarv_frame_bmethod(VALUE *owner_out, ID *mid_out, VALUE *proc_out);
const void *rb_rpyyarv_method_def(VALUE klass, ID mid);
VALUE rb_rpyyarv_method_owner(VALUE klass, ID mid);
VALUE rb_rpyyarv_gvar_defined(ID id);
VALUE rb_rpyyarv_proc_new(rb_block_call_func_t func, VALUE data, VALUE self_v);
VALUE rb_rpyyarv_ifunc_data(VALUE procval, rb_block_call_func_t func);
int rb_rpyyarv_handle_proc_p(VALUE procval);
void rb_rpyyarv_set_escape_hook(void (*fn)(VALUE));
void rb_rpyyarv_block_escaped(VALUE procval);
VALUE rb_rpyyarv_block_call_kw(VALUE obj, ID mid, int argc, const VALUE *argv,
                               rb_block_call_func_t bl_proc, VALUE data2,
                               int kw_splat, VALUE block_self);
VALUE rb_rpyyarv_call_with_proc_kw(VALUE obj, ID mid, int argc,
                                   const VALUE *argv, VALUE proc,
                                   int kw_splat, int refusal);
VALUE rb_rpyyarv_proc_from_iseq(const void *iseq, const void *cref);
void rb_rpyyarv_proc_rebind(VALUE procval);
const void *rb_rpyyarv_add_cfunc(VALUE klass, ID mid, VALUE (*func)(ANYARGS),
                                 int visi);
const void *rb_rpyyarv_method_iseq(VALUE klass, ID mid, const void *iseq,
                                    const void *cref);
VALUE rb_rpyyarv_call_method_iseq(VALUE self, const void *me, int argc,
                                  const VALUE *argv, VALUE block, int kw);
void *rb_rpyyarv_cref_new(const void *outer, VALUE klass, int by_eval);
VALUE rb_rpyyarv_using(VALUE refinements, VALUE module);
VALUE rb_rpyyarv_refine(VALUE module, VALUE klass);
void *rb_rpyyarv_cref_refined(const void *cref, VALUE refinements);
int rb_rpyyarv_refined_p(VALUE klass, ID mid);
const void *rb_rpyyarv_refined_method(VALUE klass, ID mid, VALUE refinements);
VALUE rb_rpyyarv_refined_call(VALUE self, VALUE recv, ID mid,
                              VALUE refinements, int argc, const VALUE *argv,
                              VALUE block, int kw, int fcall);
VALUE rb_rpyyarv_call_under_cref(const void *cref, VALUE self, VALUE recv,
                                 ID mid, int argc, const VALUE *argv,
                                 VALUE block, int kw, int fcall);
int rb_rpyyarv_gc_hooks_run_p(void);
VALUE rb_rpyyarv_define_scope(VALUE cbase, ID id, VALUE super, int flags);
RBIMPL_SYMBOL_EXPORT_END()

#endif
