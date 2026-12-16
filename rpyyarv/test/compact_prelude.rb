GC.auto_compact = true
Thread.new do
  loop do
    sleep 0.02
    GC.verify_compaction_references(expand_heap: true, toward: :empty)
  end
end
