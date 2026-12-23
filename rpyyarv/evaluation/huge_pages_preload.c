#define _GNU_SOURCE
#include <stdarg.h>
#include <stddef.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

int prctl(int op, ...)
{
    unsigned long a[4];
    va_list ap;
    va_start(ap, op);
    for (int i = 0; i < 4; i++) a[i] = va_arg(ap, unsigned long);
    va_end(ap);
    if (op == PR_SET_THP_DISABLE && a[0] == 1) a[1] = 2;
    return syscall(SYS_prctl, op, a[0], a[1], a[2], a[3]);
}

void *mmap(void *addr, size_t n, int prot, int flags, int fd, off_t off)
{
    void *p = (void *)syscall(SYS_mmap, addr, n, prot, flags, fd, off);
    if (p != MAP_FAILED && (flags & MAP_ANONYMOUS) && n >= (32UL << 20))
        madvise(p, n, MADV_HUGEPAGE);
    return p;
}

void *mmap64(void *addr, size_t n, int prot, int flags, int fd, off_t off)
{
    return mmap(addr, n, prot, flags, fd, off);
}
