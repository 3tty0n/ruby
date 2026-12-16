#ifndef RPYYARV_HOST_COMPAT_H
#define RPYYARV_HOST_COMPAT_H

#include <stddef.h>
#include "ruby/version.h"

#define RPYYARV_HOST_VERSION \
    (RUBY_API_VERSION_MAJOR * 100 + RUBY_API_VERSION_MINOR)

#if RPYYARV_HOST_VERSION >= 401
# define RPYYARV_IV_HEAP_MASK \
    (((VALUE)SHAPE_ID_LAYOUT_MASK << SHAPE_FLAG_SHIFT) | RUBY_T_MASK)
# define RPYYARV_IV_HEAP_BITS \
    (((VALUE)SHAPE_ID_LAYOUT_EXTENDED << SHAPE_FLAG_SHIFT) | RUBY_T_OBJECT)
# define RPYYARV_IV_HEAP_BASE \
    (offsetof(struct rb_fields, as.embed.fields) / SIZEOF_VALUE)
# define RPYYARV_IV_HEAP_IS_OBJECT 1
# define RPYYARV_IV_RAW_ADD_P(shape_id) (!rb_shape_extended_p(shape_id))
# define RPYYARV_SHAPE_PARENT(shape) ((shape)->parent_offset)
# define rb_shape_too_complex_p rb_shape_complex_p
# define RPYYARV_FL_TYPED_DATA 0
#else
# define RPYYARV_IV_HEAP_MASK ROBJECT_HEAP
# define RPYYARV_IV_HEAP_BITS ROBJECT_HEAP
# define RPYYARV_IV_HEAP_BASE 0
# define RPYYARV_IV_HEAP_IS_OBJECT 0
# define RPYYARV_IV_RAW_ADD_P(shape_id) 1
# define RPYYARV_SHAPE_PARENT(shape) ((shape)->parent_id)
# define RPYYARV_FL_TYPED_DATA RUBY_TYPED_FL_IS_TYPED_DATA
#endif

#endif
