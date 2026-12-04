# Prelude Hash#each/fetch and Array#any?/all?/count against CRuby's C ones.
H = {a: 1, b: [2, 3], c: nil}

def pairs
  r = []
  H.each { |k, v| r << [k, v] }
  H.each { |kv| r << kv }
  H.each { |(k, v)| r << [:d, k, v] }
  H.each { |k, *rest| r << [k, rest] }
  H.each { |k, (x, y)| r << [k, x, y] }
  H.each { |k, v, z| r << [k, v, z] }
  H.each { |k, v = 9| r << [k, v] }
  H.each { |*all| r << all }
  H.each { r << _1 }
  H.each { r << [_1, _2] }
  H.each { r << it }
  H.each_pair { |k, v| r << v }
  H.each(&->(kv) { r << kv })
  H.each(&proc { |k, v| r << [:p, k, v] })
  r << (H.each(&->(k, v) { r << [:l, k, v] }) rescue $!.class)
  H.each(&method(:sink).to_proc.curry) rescue r << $!.class
  r << H.each(&:size) rescue r << $!.class
  r << H.each.next
  r << H.each_with_index.map { |(k, v), i| [k, v, i] }
  r << H.map { |k, v| v }
  r << H.each { break 7 }
  r
end

def sink(kv) = kv

def fetches
  r = []
  r << H.fetch(:a)
  r << H.fetch(:c)
  r << H.fetch(:z, 5)
  r << H.fetch(:z, nil)
  r << H.fetch(:z, false)
  r << H.fetch(:z) { |k| "blk #{k}" }
  r << (H.fetch(:z) rescue [$!.class, $!.message, $!.key, $!.receiver.size])
  r << (H.fetch rescue [$!.class, $!.message])
  r << (H.fetch(1, 2, 3) rescue [$!.class, $!.message])
  r << Hash.new(4).fetch(:x, 3)
  r
end

def preds
  a = [1, nil, "x", 2.0]
  r = []
  r << a.any? << a.all? << [].any? << [].all?
  r << a.any?(Integer) << a.all?(Integer) << a.any?(nil) << a.all?(nil)
  r << a.any? { |x| x.nil? } << a.all? { |x| x } << [1, 2].all?(1..2)
  r << a.count << a.count(nil) << a.count { |x| x } << [nil, nil].count(nil)
  r << ([1].any?(1, 2) rescue [$!.class, $!.message])
  r << ([1].count(1, 2) rescue [$!.class, $!.message])
  r << [false].any?(false) << [1].count(1)
  r
end

3.times { p pairs, fetches, preds }
