# seal: print twisted.trial's result totals and one line per skip reason (with
# the tests it applies to) from a saved trial log, as the job's last output.
# trial groups its [SKIPPED] / [ERROR] / [FAIL] results by reason far above the
# end of a large suite's log; this repeats them compactly after the run.
import collections
import re
import sys

SEPARATOR = re.compile(r"^={40,}$")
DASHES = re.compile(r"^-{40,}$")
SECTION = re.compile(r"^\[(SKIPPED|ERROR|FAIL|TODO|UNEXPECTED SUCCESS)\]$")
RAN = re.compile(r"^Ran \d+ tests? in ")
VERDICT = re.compile(r"^(PASSED|FAILED) \(")
TEST_ID = re.compile(r"^[A-Za-z_][\w.]*\.test_?\w*$|^[A-Za-z_][\w.]+$")


def parse(lines):
    groups = collections.defaultdict(list)
    totals = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n")
        if RAN.match(line) or VERDICT.match(line):
            totals.append(line)
        if SEPARATOR.match(line) and i + 1 < len(lines):
            m = SECTION.match(lines[i + 1].strip())
            if m:
                kind = m.group(1)
                j = i + 2
                reason = []
                while j < len(lines) and lines[j].strip():
                    reason.append(lines[j].strip())
                    j += 1
                tests = []
                while j < len(lines):
                    s = lines[j].strip()
                    if SEPARATOR.match(s) or DASHES.match(s):
                        break
                    if s and TEST_ID.match(s):
                        tests.append(s)
                    j += 1
                # For [ERROR]/[FAIL] the reason is a traceback: keep its last line.
                text = reason[-1] if kind in ("ERROR", "FAIL") and reason else " ".join(reason)
                groups[kind].append((" ".join(text.split())[:160], tests))
                i = j
                continue
        i += 1
    return groups, totals


def main(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    groups, totals = parse(lines)
    print("seal twisted.trial report:")
    for line in totals[-2:]:
        print(f"  {line}")
    for kind in ("FAIL", "ERROR", "UNEXPECTED SUCCESS", "TODO", "SKIPPED"):
        entries = groups.get(kind, [])
        if not entries:
            continue
        count = sum(len(t) or 1 for _, t in entries)
        print(f"seal [{kind}] {count} test(s), one line per reason (count x reason: tests):")
        for reason, tests in sorted(entries, key=lambda e: -len(e[1])):
            names = ", ".join(t.replace("twisted.", "", 1) for t in tests[:2])
            more = f" (+{len(tests) - 2} more)" if len(tests) > 2 else ""
            print(f"  {len(tests) or 1:4d} x {reason[:100]}: {names}{more}"[:230])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
