def resident
  File.foreach("/proc/self/status") { |l| return l.split[1].to_i if l.start_with?("VmRSS") }
end

class Table < Hash; end
class Shelf < Array; end

def fill(boxes, n)
  i = 0
  while i < n
    boxes[i % boxes.size].[]=(i & 7, i)
    i += 1
  end
end

boxes = [{}, Table.new, [], Shelf.new]
fill(boxes, 4_000_000)
GC.start
before = resident
fill(boxes, 4_000_000)
GC.start
p(resident - before < 12_000)
p boxes
