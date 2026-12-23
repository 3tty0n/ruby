$o = []
def rep(n)
  $o = []
  v = begin
    yield
  rescue LocalJumpError => e
    [e.class, e.message, e.reason, e.exit_value]
  rescue Exception => e
    [e.class, e.message[0, 50]]
  end
  puts "#{n}: #{v.inspect} #{$o.inspect} #{$!.inspect}"
end
def keep(&b) = b
def mkb = keep { |x| begin; break x; ensure; $o << :ens; end }
def mkr = keep { |x| begin; return x; ensure; $o << :ens; end }
def mkbs = keep { |x| begin; [1].each { begin; break x; ensure; $o << :i; end }; ensure; $o << :ens; end }
def mkrn = keep { |x| begin; [1].each { begin; return x; ensure; $o << :i; end }; ensure; $o << :ens; end }
def pb = proc { |x| begin; break x; ensure; $o << :ens; end }
def pr = proc { |x| begin; return x; ensure; $o << :ens; end }
def npb = Proc.new { |x| begin; break x; ensure; $o << :ens; end }
def lb = lambda { |x = 0, *| begin; break x; ensure; $o << :ens; end }
def lr = lambda { |x = 0, *| begin; return x; ensure; $o << :ens; end }
def lrn = lambda { |x = 0, *| [1].each { begin; return x; ensure; $o << :ens; end }; :after }
MK = %i[mkb mkr mkbs mkrn pb pr npb lb lr lrn]
def wrap(p) = (begin; p.call(1); ensure; $o << :caller; end)
class K; end
3.times do
MK.each do |m|
  rep("#{m} call") { send(m).call(1) }
  rep("#{m} ()") { send(m).(2) }
  rep("#{m} []") { send(m)[3] }
  rep("#{m} wrap") { wrap(send(m)) }
  rep("#{m} yield") { [4].each(&send(m)) }
  rep("#{m} map") { [4].map(&send(m)) }
  rep("#{m} sort_by") { [2, 1].sort_by(&send(m)) }
  rep("#{m} each_entry") { [2, 1].each_entry(&send(m)) }
  rep("#{m} min") { {a: 1}.min_by(&send(m)) }
  rep("#{m} hash") { Hash.new(&send(m))[:k] }
  rep("#{m} hash2") { h = Hash.new { |hh, k| send(m).call(k) }; h[:z] }
  rep("#{m} defm") { K.send(:define_method, :"x#{m}", &send(m)); K.new.send(:"x#{m}", 5) }
  rep("#{m} iexec") { 7.instance_exec(8, &send(m)) }
  rep("#{m} tap") { 7.tap(&send(m)) }
  rep("#{m} catch") { catch(:q, &send(m)) }
  rep("#{m} send") { send(m).send(:call, 6) }
  rep("#{m} meth") { send(m).method(:call).call(6) }
  rep("#{m} curry") { send(m).curry.call(6) }
  rep("#{m} comp") { (send(m) >> ->(x) { [x] }).call(6) }
  rep("#{m} fiber") { Fiber.new(&send(m)).resume(9) }
  rep("#{m} fiber2") { q = send(m); Fiber.new { q.call(9) }.resume }
  rep("#{m} fiber3") { q = send(m); f = Fiber.new { Fiber.yield(1); q.call(9) }; f.resume; f.resume }
  rep("#{m} enum") { q = send(m); e = Enumerator.new { |y| y << 1; q.call(9) }; [e.next, e.next] }
  rep("#{m} lazy") { [1, 2].lazy.map(&send(m)).first(1) }
  rep("#{m} gsub") { "abc".gsub(/b/, &send(m)) }
  rep("#{m} to_proc") { o = Object.new; q = send(m); o.define_singleton_method(:to_proc) { q }; [4].each(&o) }
end
def frame_break = (q = nil; r = keep { |x| break x }; r)
rep("nested keep") { frame_break.call(1) }
def alive = (q = proc { |x| begin; return x; ensure; $o << :ens; end }; wrap(q); :no)
rep("alive ret") { alive }
def alive2 = (q = proc { |x| return x }; [5].each(&q); :no)
rep("alive ret2") { alive2 }
def alive3 = (q = proc { |x| return x }; [5].sort_by(&q); :no)
rep("alive ret3") { alive3 }
def alive4 = (q = proc { |x| return x }; Fiber.new { q.call(3) }.resume; :no)
rep("alive fiber") { alive4 }
def alive5 = (q = proc { |x| return x }; e = Enumerator.new { |y| q.call(3) }; e.next; :no)
rep("alive enum") { alive5 }
def alive6 = (r = keep { |x| break x }; [1].each { r.call(3) }; :no)
rep("break from own frame") { alive6 }
def alive7 = [1, 2].each { |x| Fiber.new { break x }.resume }
rep("break fiber literal") { alive7 }
def alive8 = [1, 2].each { |x| [1].each { Fiber.new { [2].each { return x } }.resume } }
rep("return fiber literal") { alive8 }
def twice(&b) = [b.call(1), b.call(2)]
rep("live break") { twice { |x| begin; break x; ensure; $o << :ens; end } }
def outer(&b) = (begin; [7].each_entry(&b); ensure; $o << :o; end)
rep("live break thru") { outer { |x| break x } }
def rec(n, &b) = n == 0 ? b.call(1) : rec(n - 1, &b)
rep("live break rec") { rec(5) { |x| break x * 2 } }
end
