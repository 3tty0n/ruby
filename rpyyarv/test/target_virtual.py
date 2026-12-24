from __future__ import print_function

from rpyyarv.virtual import make_stack_call


class Frame(object):
    def __init__(self):
        self.slots = []


def discard(frame, base):
    for i in range(base, len(frame.slots)):
        frame.slots[i] = 0


def vector_call(recv, method, args, mode):
    total = recv + method + mode
    for word in args:
        total += word
    return total


def word_call(recv, method, a, b, c, count, mode):
    assert count <= 3
    return 100 + recv + method + mode + a + b + c


send_words = make_stack_call(discard, vector_call, word_call)
send_vector = make_stack_call(discard, vector_call)


def check_stack_call():
    frame = Frame()
    for n in range(6):
        items = [i + 1 for i in range(n)]
        expected = 7 + 11 + 13 + n * (n + 1) // 2
        frame.slots = [99, 7] + items
        assert send_words(frame, 7, 1, 11, n, 13) == (
            expected + (100 if n <= 3 else 0))
        assert frame.slots == [99] + [0] * (n + 1)
        frame.slots = [99, 7] + items
        assert send_vector(frame, 7, 1, 11, n, 13) == expected
        assert frame.slots == [99] + [0] * (n + 1)


def entry_point(argv):
    check_stack_call()
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
