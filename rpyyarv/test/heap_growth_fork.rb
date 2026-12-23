Node = Struct.new(:key, :text, :rest)

def chain(count, salt)
  head = nil
  count.times { |i| head = Node.new(i, "#{salt}-#{i}" * 3, head) }
  head
end

def digest(node)
  sum = 0
  while node
    sum = (sum * 31 + node.key + node.text.size) & 0xffffffff
    node = node.rest
  end
  sum
end

kept = Array.new(6) { |i| chain(20_000, "p#{i}") }
buffers = Array.new(4000) { |i| (i & 0xff).chr * 2000 }
GC.start
before = kept.map { |c| digest(c) }

reader, writer = IO.pipe
pid = fork do
  reader.close
  kept.each { |c| c.text << "child" }
  buffers.each { |b| b.setbyte(0, 1) }
  kept << chain(20_000, "child")
  GC.start
  writer.puts kept.map { |c| digest(c) }.inspect
  writer.close
  exit!(0)
end
writer.close
child = reader.read
Process.wait(pid)

GC.start
puts child
p before == kept.map { |c| digest(c) }
p buffers.sum { |b| b.getbyte(0) }
buffers = nil
kept.clear
GC.start
p digest(chain(50_000, "again"))
