import { readFileSync } from "node:fs";

function measure(directory) {
  const read = name => JSON.parse(readFileSync(`${directory}/${name}.json`, "utf8"));
  const blocks = Object.values(read("cc"));
  const files = Object.values(read("mi"));
  const duplicates = read("jscpd-report").statistics.total;
  if (!duplicates.sources || blocks.some(file => !Array.isArray(file)) || files.some(file => !Number.isFinite(file.mi))) {
    throw new Error(`Incomplete analysis in ${directory}`);
  }
  const functions = blocks.flat().filter(block => block.type !== "class");
  const mean = values => (values.reduce((sum, value) => sum + value, 0) / values.length).toFixed(2);
  return {
    complex: functions.filter(block => block.complexity > 10).length,
    duplication: duplicates.percentage,
    average: mean(functions.map(block => block.complexity)),
    maintainability: mean(files.map(file => file.mi)),
  };
}

export function compare(base, current) {
  const rows = [
    ["Functions and methods above complexity 10", "complex", base.complex],
    ["Duplicated lines (%)", "duplication", Math.max(3, base.duplication)],
    ["Mean complexity", "average"],
    ["Mean file maintainability index", "maintainability"],
  ];
  const lines = ["## Python code quality", "", "| Metric | Base | PR merge | Gate |", "|---|---:|---:|---|"];
  let failed = false;
  for (const [label, key, limit] of rows) {
    const regression = current[key] > limit;
    failed ||= regression;
    const status = limit === undefined ? "-" : regression ? "Fail" : "Pass";
    lines.push(`| ${label} | ${base[key]} | ${current[key]} | ${status} |`);
  }
  return { failed, summary: lines.join("\n") };
}

if (import.meta.main) {
  const result = compare(measure(process.argv[2]), measure(process.argv[3]));
  console.log(result.summary);
  if (result.failed) process.exitCode = 1;
}
