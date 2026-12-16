class BlockRaiseMarker
  @@tag = "cruby"

  def self.tag
    @@tag
  end
end

def convert
  yield
rescue => e
  raise ArgumentError, "converted #{e.class}"
end

def swallow
  yield
rescue => e
  "swallowed #{e.class}"
end

def ensured(log)
  yield
ensure
  log << "ensure"
end
