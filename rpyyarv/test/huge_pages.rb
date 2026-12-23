PRCTL = RUBY_PLATFORM.start_with?("aarch64") ? 167 : 157
GET_THP_DISABLE = 42
DISABLED = 1
DISABLED_EXCEPT_ADVISED = 3

def thp_disable
  syscall(PRCTL, GET_THP_DISABLE, 0, 0, 0, 0)
end

def from_child
  reader, writer = IO.pipe
  pid = fork do
    reader.close
    yield writer
  end
  writer.close
  state = reader.read.to_i
  Process.wait(pid)
  state
end

def mapping_facts
  kilobytes = advised = 0
  File.foreach("/proc/self/smaps") do |line|
    case line
    when /\AAnonHugePages:\s+(\d+)/ then kilobytes += $1.to_i
    when /\AVmFlags:.* hg\b/ then advised += 1
    end
  end
  [kilobytes, advised]
end

Node = Struct.new(:text, :rest)
head = nil
400_000.times { |i| head = Node.new("node #{i} " * 5, head) }
GC.start

foreign = "print syscall(#{PRCTL}, #{GET_THP_DISABLE}, 0, 0, 0, 0)"
kilobytes, advised = mapping_facts
states = {
  "self" => thp_disable,
  "forked" => from_child { |out| out.write(thp_disable); out.close; exit!(0) },
  "executed" => from_child { |out| exec("perl", "-e", foreign, out: out) },
  "spawned" => IO.popen(["perl", "-e", foreign], &:read).to_i,
}
puts "AnonHugePages #{kilobytes} kB in #{advised} advised mappings, " \
     "PR_GET_THP_DISABLE #{states}"

wanted = ENV.fetch("RPYYARV_HUGE_PAGES") == "1"
state = wanted ? DISABLED_EXCEPT_ADVISED : DISABLED
abort "expected state #{state}" unless states.values.all?(state)
abort "expected huge pages: #{wanted}" unless [kilobytes, advised].all? { |n| (n > 0) == wanted }
