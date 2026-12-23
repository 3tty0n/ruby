#!/usr/bin/env ruby
# frozen_string_literal: true

require_relative "ae"

module ApplicationsSummary
  PAIRS = {
    "int11" => [%w[base2 base], %w[int11 base], %w[int11 yjit], %w[int11 yjithuge],
                %w[base yjithuge], %w[yjithuge yjit]],
    "int12" => [%w[int12 int11], %w[int12 base], %w[int11 base]],
  }.freeze

  VALUES = {
    "last" => "last_window_median_ms", "first" => "first_window_ms",
    "load" => "load_s", "total" => "total_s", "rss" => "peak_rss_kib",
  }.freeze

  T_BY_FREEDOM = { 1 => 12.71, 2 => 4.30, 3 => 3.18, 4 => 2.78, 5 => 2.57, 6 => 2.45,
                   7 => 2.36, 8 => 2.31, 9 => 2.26, 10 => 2.23, 11 => 2.20 }.freeze

  module_function

  def interval(ratios)
    logs = ratios.map { |q| Math.log(q) }
    mean = logs.sum / logs.size
    freedom = logs.size - 1
    deviation = Math.sqrt(logs.sum { |x| (x - mean)**2 } / freedom)
    half = T_BY_FREEDOM.fetch(freedom) * deviation / Math.sqrt(logs.size)
    [mean, mean - half, mean + half].map { |x| Math.exp(x) }
  end

  def ratios(runs, app, over, under, value)
    runs.keys.select { |name, variant,| name == app && variant == over }
        .filter_map do |_, _, stream, round|
      other = runs[[app, under, stream, round]]
      runs[[app, over, stream, round]][value].to_f / other[value].to_f if other
    end
  end

  def show(series, rows)
    puts series
    dropped, kept = rows.reject { |r| r["dropped"].empty? }.then { |out| [out, rows - out] }
    dropped.each do |r|
      puts "dropped #{r.values_at('app', 'variant', 'stream', 'round').join('.')} #{r['dropped']}"
    end
    runs = kept.to_h { |r| [r.values_at("app", "variant", "stream", "round"), r] }
    apps = rows.map { |r| r["app"] }.uniq
    VALUES.each do |label, value|
      PAIRS.fetch(series).each do |over, under|
        cells = apps.map { |app| interval(ratios(runs, app, over, under, value)) }
        texts = apps.zip(cells).map { |app, c| format("%s %.3f[%.2f-%.2f]", app[0, 6], *c) }
        puts format("%-5s %-15s geo %.3f  %s", label, "#{over}/#{under}",
                    RPyYARVEvaluation::Analyzer.geomean(cells.map(&:first)), texts.join("  "))
      end
    end
  end
end

if $PROGRAM_NAME == __FILE__
  path = ARGV.fetch(0, File.join(__dir__, "applications.csv"))
  AE.read_csv(path).group_by { |r| r["series"] }
     .each { |series, rows| ApplicationsSummary.show(series, rows) }
end
