def stressed
  GC.stress = true
  yield
ensure
  GC.stress = false
end

def hashed(i, *rest) = Hash.new(*rest, &lambda { |h, k| k + i })

puts "lent #{40.times.count { |i| stressed { hashed(i) }[1] != i + 1 }}"

def churn = Array.new(20) { |i| "junk#{i}" * 3 }

def stored(i)
  text = "text#{i}" * 5
  Hash.new { text }.default_proc
end

def yielding = (churn; yield)

puts "passed #{6.times.count { |i| stressed { yielding(&stored(i)) } != "text#{i}" * 5 }}"

LIVE = ObjectSpace::WeakMap.new
RUNS = [0, 0]

def overwrite_host_stack
  eval("[1, [2, 3 + 4]].flatten.map { |x| x.to_s.tr('a', 'b') }")
  Regexp.new("(a|b)*c" * 9).match("abab" * 20)
end

def hash_of(i)
  text = "text#{i}" * 5
  LIVE[text] = i
  Hash.new do
    if (RUNS[0] += 1) % 50 == 0
      overwrite_host_stack
      GC.start
      RUNS[1] += 1 unless LIVE.key?(text)
    end
    i
  end
end

def plain_yield = yield
def called(i) = hash_of(i).default_proc.call(1, 2)
def splatted(i, *rest) = hash_of(i).default_proc.call(*rest)
def missed(i) = hash_of(i)[i]
def yielded(i) = plain_yield(&hash_of(i).default_proc)

def lost(name)
  RUNS[1] = 0
  yield
  puts "#{name} #{RUNS[1]}"
end

lost("called") { 3000.times { |i| called(i) } }
lost("splatted") { 3000.times { |i| splatted(i) } }
lost("missed") { 3000.times { |i| missed(i) } }
lost("yielded") { 3000.times { |i| yielded(i) } }

def wrapped(i)
  text = "text#{i}" * 5
  -> { yield + (text == "text#{i}" * 5 ? 1 : 0) }
end

chain = -> { 0 }
300.times do |i|
  chain = wrapped(i, &chain)
  GC.start(full_mark: i % 50 == 0) if i % 5 == 0
  churn
end
5.times { GC.start(full_mark: false) }
churn
puts "wrapped #{chain.call}"
