class A
  define_method(:gb) { |x, &b| b ? b.call(x) : :none }
  define_method(:kb) { |x = 1, *r, k: 2, &b| [x, r, k, b && b.call(k)] }
  define_method(:bg) { |&b| block_given? }
  def plain(x, &b) = b ? b.call(x) : :none
end
a = A.new
p a.gb(1) { |v| v + 1 }
p a.method(:gb).call(1) { |v| v + 1 }
p a.public_send(:gb, 1) { |v| v + 1 }
p a.method(:plain).call(1) { |v| v + 1 }
p a.method(:gb).to_proc.call(1) { |v| v + 1 }
p a.method(:gb).unbind.bind_call(a, 1) { |v| v + 1 }
p a.method(:kb).call(5, 6, k: 7) { |v| v * 2 }
p a.method(:gb).call(1, &:succ)
p a.method(:bg).call { }
p [1, 2].each_with_object([]).map { |x, acc| x }
p [3].map(&a.method(:gb))
