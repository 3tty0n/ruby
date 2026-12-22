class Host
end

module Names
end

ONCE = [3, 1, 2]

def once_pair(a, b)
  [/#{a}-#{"x" * 30}/o, /#{b}-#{"y" * 30}/o]
end

def read_const(k)
  [Names::CUR, Names::OTHER, Names.const_get(:"K#{k % 7}")]
end

def reassign(k)
  Names.send(:remove_const, :CUR) if Names.const_defined?(:CUR)
  Names.const_set(:CUR, "cur-#{k}-" + "c" * 40)
  Names.send(:remove_const, :"K#{k % 7}") if Names.const_defined?(:"K#{k % 7}")
  Names.const_set(:"K#{k % 7}", ["k", k, "z" * 40])
end

Names.const_set(:OTHER, "other" * 10)
7.times { |i| Names.const_set(:"K#{i}", ["k", i, "z" * 40]) }

def declined(k)
  Host.class_eval(<<~RUBY)
    def bad_#{k}; Thread.new { "never-#{k}-#{"n" * 40}" }; end
    def lit_#{k}; ["declined-#{k}-#{"d" * 40}", :"sym-#{k}", #{k}.5e200, 2**70]; end
  RUBY
end

def accepted(k)
  Host.class_eval(<<~RUBY)
    def ok_#{k}; ["accepted-#{k}-#{"a" * 40}", "tail#{k}", 1#{k}1111111111111111111111, [1, "in#{k}"]]; end
    def rx_#{k}(s); s =~ /r#{k}-\#{s}/o; end
    def rx2_#{k}(s); /q\#{s}/o.source; end
  RUBY
end

sums = Hash.new(0)
host = Host.new
120.times do |k|
  reassign(k)
  declined(k) if k % 3 == 0
  accepted(k)
  40.times do
    a, b, c = read_const(k)
    raise "cur #{k}" unless a == "cur-#{k}-" + "c" * 40
    raise "other #{k}" unless b == "other" * 10
    raise "key #{k}" unless c == ["k", k, "z" * 40]
    host.rx_0("warm")
  end
  host.send(:"rx2_#{k}", "s#{k}" * 10)
  GC.start if k % 10 == 0
  GC.compact if k % 40 == 0
  j = k * 7 % (k + 1)
  raise "ok #{j}" unless host.send(:"ok_#{j}")[0] == "accepted-#{j}-" + "a" * 40
  raise "tail #{j}" unless host.send(:"ok_#{j}")[1, 3] == ["tail#{j}", "1#{j}1111111111111111111111".to_i, [1, "in#{j}"]]
  raise "once #{j}" unless host.send(:"rx2_#{j}", "changed") == "q" + "s#{j}" * 10
  d = k - k % 3
  raise "lit #{d}" unless host.send(:"lit_#{d}")[0] == "declined-#{d}-" + "d" * 40
  sums[:ok] += 1
  a, b = once_pair(k, k + 1)
  raise "pair" unless a.source == "0-" + "x" * 30 && b.source == "1-" + "y" * 30
end
p sums
