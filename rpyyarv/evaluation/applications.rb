#!/usr/bin/env ruby
# frozen_string_literal: true

require "fileutils"
require "optparse"
require "shellwords"
require_relative "run"
require_relative "memory"

module Applications
  App = Struct.new(:warmup, :measured, :first, :rounds)

  APPS = {
    "railsbench" => App.new(60, 20, 30, 3),
    "lobsters" => App.new(40, 20, 20, 4),
    "rubocop" => App.new(150, 40, 30, 6),
    "hexapdf" => App.new(14, 10, 5, 6),
    "erubi-rails" => App.new(30, 15, 10, 6),
  }.freeze

  HEADERS = %w[
    series app variant stream round exit_status load_s first_window_ms
    last_window_median_ms total_s peak_rss_kib major_gcs cycles instructions
    cpu_s wall_s involuntary_switches dropped
  ].freeze

  COUNTERS = %w[perf stat -x, -e cycles:u,instructions:u].freeze
  LEAST_CPU_SHARE = 0.97
  MOST_SWITCHES_PER_SECOND = 60

  Engine = Struct.new(:name, :build, :binary, :env) do
    def argv
      command = binary ? [binary] : [File.join(build, "ruby"), "--disable-gems", "--yjit"]
      env.empty? ? command : ["env", *env.map { |k, v| "#{k}=#{v}" }, *command]
    end
  end

  module_function

  def measured(app, log, began)
    times = log.scan(/^ITER \d+ (\S+)/).map { |t,| t.to_f }
    total = log[/^T1 (\S+)/, 1].to_f - began
    { "load_s" => total - times.sum / 1000,
      "first_window_ms" => times.first(app.first).sum,
      "last_window_median_ms" =>
        RPyYARVEvaluation::Analyzer.median_value(times.last(app.measured)),
      "total_s" => total, "major_gcs" => log[/^GC (\d+)/, 1] }
  end

  def counters(perf)
    { "cycles" => perf[/^(\d+),,cycles:u/, 1],
      "instructions" => perf[/^(\d+),,instructions:u/, 1] }
  end

  def usage(err)
    seconds = err.scan(/(?:User|System) time \(seconds\): (\S+)/).sum { |s,| s.to_f }
    { "cpu_s" => seconds,
      "involuntary_switches" => err[/Involuntary context switches: (\d+)/, 1].to_i,
      "peak_rss_kib" => MemoryHarness.parse_peak_rss(err).to_i / 1024 }
  end

  def verdict(row)
    return "failed" unless row["exit_status"].zero?
    return if row["cpu_s"] >= LEAST_CPU_SHARE * row["wall_s"] &&
              row["involuntary_switches"] <= MOST_SWITCHES_PER_SECOND * row["wall_s"]

    "disturbed"
  end

  def row(key, app, status, log, perf, used, began, ended)
    out = key.merge("exit_status" => status, "wall_s" => ended - began)
             .merge(used, counters(perf))
    out.merge!(measured(app, log, began)) if status.zero?
    out.merge("dropped" => verdict(out))
  end

  def engine_env(engine)
    previous = ENV["RPYYARV_BUILD"]
    ENV["RPYYARV_BUILD"] = engine.build
    RPyYARVEvaluation.base_env.merge("RUBYLIB" => RPyYARVEvaluation.uninstalled_rubylib)
  ensure
    ENV["RPYYARV_BUILD"] = previous
  end

  def order(engines, stream, round)
    turned = engines.rotate(round * 2 + stream)
    (round + stream).odd? ? turned.reverse : turned
  end

  def checkout(source, name, home)
    dir = File.join(home, "benchmarks", name)
    FileUtils.mkdir_p(dir)
    Dir.children(File.join(source, "benchmarks", name)).each do |entry|
      next if entry == "log" || entry.start_with?("prof_drv_", DRV_PREFIX)

      FileUtils.cp_r(File.join(source, "benchmarks", name, entry), dir)
    end
    FileUtils.rm_rf(File.join(dir, "tmp", "cache"))
    FileUtils.mkdir_p([File.join(dir, "log"), File.join(dir, "tmp", "cache")])
    home
  end

  def instrument(script)
    text = File.read(script).gsub('"/tmp/', "\"#{File.dirname(script)}/tmp/")
    marked = text.sub('puts "DONE true"', <<~RUBY.chomp)
      puts "T1 " + Process.clock_gettime(Process::CLOCK_MONOTONIC).to_s
        puts "DONE true"
    RUBY
    raise "no end marker in #{script}" if marked == text

    File.write(script, "#{marked}\nputs \"GC \" + GC.stat(:major_gc_count).to_s\n")
  end

  def command(engine, cpu, perf, script)
    ["taskset", "-c", cpu.to_s] +
      MemoryHarness.time_wrapper(COUNTERS + ["-o", perf] + engine.argv + [script])
  end

  def run_once(suite, engine, key, cpu, raw)
    app = APPS.fetch(key["app"])
    base = File.join(raw, key.values_at("app", "variant", "stream", "round").join("."))
    suite.with_script(key["app"]) do |script, env, _|
      instrument(script)
      env = env.merge(engine_env(engine), "WARMUP_TIME" => "0", "MIN_BENCH_TIME" => "0")
      began = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      Process.wait(Process.spawn(env, *command(engine, cpu, "#{base}.perf", script),
                                 out: "#{base}.log", err: "#{base}.err"))
      ended = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      status = $?.exitstatus || 128 + $?.termsig
      row(key, app, status, File.read("#{base}.log").scrub, File.read("#{base}.perf"),
          usage(File.read("#{base}.err").scrub), began, ended)
    end
  end

  def plan(opts)
    lanes = opts[:streams].times.to_a.product(opts[:apps])
    raise ArgumentError, "#{lanes.size} CPUs needed" if opts[:cpus].size < lanes.size

    lanes.zip(opts[:cpus]).map do |(stream, name), cpu|
      runs = (opts[:rounds] || APPS.fetch(name).rounds).times.flat_map do |round|
        order(opts[:engines], stream, round).map do |engine|
          [engine, { "series" => opts[:series], "app" => name, "variant" => engine.name,
                     "stream" => stream, "round" => round }]
        end
      end
      [name, stream, cpu, runs]
    end
  end

  def show(lanes)
    lanes.each do |_, _, cpu, runs|
      runs.each do |engine, key|
        puts "#{key.values.join(' ')}: #{command(engine, cpu, 'PERF', 'DRIVER').shelljoin}"
      end
    end
  end

  def measure(lanes, opts)
    raw = File.join(opts[:out], "raw")
    FileUtils.mkdir_p(raw)
    rows = []
    lock = Mutex.new
    lanes.map do |name, stream, cpu, runs|
      app = APPS.fetch(name)
      home = checkout(opts[:bench], name, File.join(opts[:out], "work", "#{name}.#{stream}"))
      suite = RubyBenchSuite.new(dir: home, warmup: opts[:warmup] || app.warmup,
                                 iters: app.measured, gem_require: true)
      Thread.new do
        runs.each do |engine, key|
          result = run_once(suite, engine, key, cpu, raw)
          lock.synchronize do
            rows << result
            RPyYARVEvaluation::Csv.write(File.join(opts[:out], "applications.csv"),
                                         HEADERS, rows)
          end
        end
      end
    end.each(&:join)
  end

  def parse(argv)
    opts = { apps: APPS.keys, engines: [], streams: 2, env: Hash.new { |h, k| h[k] = {} },
             bench: ENV.fetch("RUBY_BENCH", File.join(RPyYARVEvaluation::ROOT, "ruby-bench")) }
    OptionParser.new do |o|
      o.on("--series NAME") { |v| opts[:series] = v }
      o.on("--rpyyarv NAME=BUILD,BINARY") do |v|
        name, paths = v.split("=", 2)
        opts[:engines] << [name, *paths.split(",", 2)]
      end
      o.on("--yjit NAME=BUILD") { |v| opts[:engines] << v.split("=", 2) }
      o.on("--env NAME:KEY=VALUE") do |v|
        name, setting = v.split(":", 2)
        opts[:env][name].store(*setting.split("=", 2))
      end
      o.on("--apps A,B", Array) { |v| opts[:apps] = v }
      o.on("--streams N", Integer) { |v| opts[:streams] = v }
      o.on("--rounds N", Integer) { |v| opts[:rounds] = v }
      o.on("--warmup N", Integer) { |v| opts[:warmup] = v }
      o.on("--cpus FIRST-LAST") { |v| opts[:cpus] = Range.new(*v.split("-", 2).map { |n| Integer(n) }).to_a }
      o.on("--ruby-bench DIR") { |v| opts[:bench] = v }
      o.on("--out DIR") { |v| opts[:out] = File.expand_path(v) }
      o.on("--dry-run") { opts[:dry] = true }
    end.parse!(argv)
    missing = %i[series cpus out].reject { |k| opts[k] }
    missing << :engines if opts[:engines].empty?
    raise OptionParser::MissingArgument, missing.join(", ") unless missing.empty?

    opts[:engines].map! do |name, build, binary|
      Engine.new(name, File.expand_path(build), binary && File.expand_path(binary),
                 opts[:env].fetch(name, {}))
    end
    opts
  end

  def main(argv)
    opts = parse(argv)
    lanes = plan(opts)
    return show(lanes) if opts[:dry]

    MemoryHarness.load_bench
    measure(lanes, opts)
  end
end

Applications.main(ARGV) if $PROGRAM_NAME == __FILE__
