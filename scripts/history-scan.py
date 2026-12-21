#!/usr/bin/env python3
"""history-scan: find secrets and personal data in a git repo's FULL history, printing locations only.

Scans every line ever added in any commit on every ref (branches, tags, remote refs, GitHub PR refs in a
mirror clone) plus commit metadata (author/committer emails, message lines). Prints commit + file:line +
category, never the matched value, so the report itself is safe to share.

  scripts/history-scan.py REPO [REPO ...]          scan local repos (all refs they have)
  git clone --mirror URL /tmp/x.git && scripts/history-scan.py /tmp/x.git
                                                   scan exactly what GitHub serves (incl. refs/pull/*)
  scripts/history-scan.py --names-file F REPO      also look for these names (one per line; never printed)
  scripts/history-scan.py --self-test              plant fake values in a throwaway repo and check them

Exit codes: 0 no hits, 1 hits found (review them), 2 error.
"""

from __future__ import annotations

import argparse
import ipaddress
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

PROG = "history-scan"
NOREPLY = "85171527+DinethPerera-IT@users.noreply.github.com"
DUMMY_IPS = {"1.2.3.4", "4.3.2.1", "5.6.7.8"}   # classic made-up addresses in tests and docs
PUBLIC_DNS = {"1.1.1.1": "Cloudflare DNS", "1.0.0.1": "Cloudflare DNS", "8.8.8.8": "Google DNS",
              "8.8.4.4": "Google DNS", "9.9.9.9": "Quad9 DNS", "149.112.112.112": "Quad9 DNS",
              "208.67.222.222": "OpenDNS", "208.67.220.220": "OpenDNS"}
EXAMPLE_DOMAINS = ("example.com", "example.org", "example.net")
PLACEHOLDER = re.compile(r"^(<.*>|x+|\.{3}|\*+|changeme|placeholder|your[_-].*|example.*|replace.*|change.*)$", re.I)
# Files where real people's names would come from (roster emails, calendar exports, test fixtures).
NAME_FILES = re.compile(r"(^|/)(samples?|fixtures?|tests?/fixtures)/|\.(eml|ics|mbox|msg)$", re.I)
NAME_PAIR = re.compile(r"\b[A-Z][a-z]{2,}\s[A-Z][a-z]{2,}\b")
# Capitalised pairs that are ordinary words, not people.
NOT_NAMES = {"Content Type", "Message Id", "Reply To", "Return Path", "Received From", "Mime Version", "Week Starting",
             "Day Off", "Annual Leave", "Pacific Auckland", "New Zealand", "Good Morning", "Kind Regards", "Best Regards"}

PATTERNS: dict[str, re.Pattern[str]] = {
    "ipv4": re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"),
    "ipv6": re.compile(r"(?<![0-9a-f:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}(?![0-9a-f:])", re.I),
    "ts.net / tailnet name": re.compile(r"\.ts\.net\b|tailnet", re.I),
    "tailnet device name": re.compile(r"\b(?:macbook|iphone|ipad|galaxy)\b|dineths-|\bpixel-", re.I),   # \b: not "ipaddress"
    "discord id (17-20 digits)": re.compile(r"(?<!\d)\d{17,20}(?!\d)"),
    "discord bot token": re.compile(r"[MN][A-Za-z0-9_-]{23,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}"),
    "discord webhook url": re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+", re.I),
    "sk- style key": re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    "github token": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    "other provider key": re.compile(r"xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|tvly-[A-Za-z0-9]{16,}"),
    "private key": re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
    "app password shape": re.compile(r"\b[a-z]{4}-[a-z]{4}-[a-z]{4}-[a-z]{4}\b|\b[a-z]{4} [a-z]{4} [a-z]{4} [a-z]{4}\b"),
    "secret assignment": re.compile(r"\b(password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*([\x27\x22]?)([^\s\x27\x22<>$`{}]{8,})", re.I),
    "icloud / caldav url": re.compile(r"[a-z0-9.-]*caldav\.icloud\.com\S*|icloud\.com/(?:calendar|published)\S*|webcal://\S+", re.I),
    "calendar / .ics url": re.compile(r"https?://\S+\.ics\b|https?://\S*calendar\S*", re.I),
    "phone number": re.compile(r"(?<![\w+])(?:\+\d{1,3}[\s-]?\(?\d{1,4}\)?[\s-]?\d{3,4}[\s-]?\d{3,4}|\b0(?:2\d|[3-9])[\s-]?\d{3,4}[\s-]?\d{3,4})\b"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def classify(name: str, value: str, match: re.Match[str] | None, allowed_emails: set[str]) -> str | None:
    """Return a category note for a hit, or None to skip it. Never returns the value itself."""
    if name == "ipv4":
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            return None                                   # version-like string, not an IP
        if ip.is_loopback:
            return "loopback"
        if ip.is_unspecified:
            return "unspecified (all interfaces)"
        if ip in ipaddress.ip_network("100.64.0.0/10"):
            return "TAILSCALE RANGE"
        if ip in ipaddress.ip_network("172.16.0.0/12"):
            return "private (Docker range)"
        if ip.is_private:
            return "PRIVATE LAN"
        if value in DUMMY_IPS:
            return "classic dummy address"
        return PUBLIC_DNS.get(value, "PUBLIC (not a well-known DNS resolver)")
    if name == "ipv6":
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            return None
        if ip in ipaddress.ip_network("fd7a:115c:a1e0::/48"):
            return "TAILSCALE IPv6"
        return "private/link-local" if ip.is_private or ip.is_link_local else "GLOBAL"
    if name == "email":
        if value in allowed_emails or value == "noreply@github.com":   # GitHub's own web-flow committer
            return None
        domain = value.rsplit("@", 1)[1].lower()
        if domain.endswith((".service", ".timer", ".socket", ".target", ".mount", ".path")):
            return None                                   # systemd unit instance (name@instance.service), not an email
        if domain in EXAMPLE_DOMAINS or domain.endswith(".example"):
            return "example domain"
        fragment = match is not None and match.start() > 0 and match.string[match.start() - 1] == "="
        if fragment:
            return "address fragment after '=' (e.g. a Gmail forwarding tag)"
        if domain in ("gmail.com", "googlemail.com"):
            return "GMAIL address"
        if domain in ("icloud.com", "me.com", "mac.com"):
            return "ICLOUD address"
        if domain == "users.noreply.github.com":
            return "other GitHub noreply"
        return "OTHER DOMAIN address"
    if name == "secret assignment" and match is not None:
        quote, val = match.group(2), match.group(3).rstrip(",;)]")
        if PLACEHOLDER.match(val) or val.startswith(("os.environ", "getenv", "process.env", "settings.")):
            return None
        if not quote and re.fullmatch(r"[A-Za-z_][\w.]*(\(\))?", val):
            return None                                   # unquoted name/attribute: a reference, not a value
        return f"keyword '{match.group(1).lower()}' with a {len(val)}-char value"
    return ""


def scan_text(text: str, path: str | None, names: list[re.Pattern[str]], allowed: set[str]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name, rx in PATTERNS.items():
        for m in rx.finditer(text):
            note = classify(name, m.group(0), m, allowed)
            if note is not None:
                found.append((name, note))
    if path and NAME_FILES.search(path):
        for m in NAME_PAIR.finditer(text):
            if m.group(0) not in NOT_NAMES:
                found.append(("possible person name (heuristic)", ""))
    for i, rx in enumerate(names, 1):
        if rx.search(text):
            found.append(("name from --names-file", f"entry #{i}"))
    return found


def scan_repo(repo: Path, names: list[re.Pattern[str]], allowed: set[str]) -> tuple[int, dict[tuple[str, str], list[str]]]:
    hits: dict[tuple[str, str], list[str]] = defaultdict(list)
    log = git(repo, "log", "--all", "-p", "--unified=0", "--no-color", "--no-ext-diff", "--format=COMMIT %h")
    commit = path = None
    line_no = 0
    for line in log.splitlines():
        if line.startswith("COMMIT "):
            commit = line.split()[1]
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif m := re.match(r"@@ -\S+ \+(\d+)", line):
            line_no = int(m.group(1))
        elif path and line.startswith("+"):
            for cat in scan_text(line[1:], path, names, allowed):
                hits[cat].append(f"{commit} {path}:{line_no}")
            line_no += 1
    for rec in git(repo, "log", "--all", "--format=%h%x00%ae%x00%ce%x00%B%x1e").split("\x1e"):
        if not rec.strip():
            continue
        short, author, committer, body = rec.strip("\n").split("\x00", 3)
        for who, email in (("author", author), ("committer", committer)):
            note = classify("email", email, None, allowed)
            if note is not None:
                hits[(f"{who} email", note)].append(f"{short} (commit metadata)")
        for i, body_line in enumerate(body.splitlines(), 1):
            for cat in scan_text(body_line, None, names, allowed):
                hits[cat].append(f"{short} commit message line {i}")
            if re.search(r"co-authored-by|generated with", body_line, re.I):
                hits[("AI attribution line", "")].append(f"{short} commit message line {i}")
    binaries = [ln for ln in git(repo, "log", "--all", "--numstat", "--format=").splitlines() if ln.startswith("-\t-\t")]
    for ln in binaries:
        hits[("binary file (not scanned as text)", "")].append(ln.split("\t", 2)[2])
    return len(git(repo, "rev-list", "--all").split()), hits


def report(repo: Path, commits: int, refs: int, hits: dict[tuple[str, str], list[str]], max_locs: int) -> None:
    print(f"== {repo}: {commits} commits, {refs} refs, every added line + commit metadata")
    if not hits:
        print("   no hits")
        return
    for (name, note), locs in sorted(hits.items()):
        uniq = sorted(set(locs))
        print(f"[{name}{' / ' + note if note else ''}]  {len(locs)} hit(s) on {len(uniq)} line(s)")
        for loc in uniq[:max_locs]:
            print(f"   {loc}")
        if len(uniq) > max_locs:
            print(f"   ... {len(uniq) - max_locs} more")


def self_test() -> int:
    """Plant fake values in a throwaway repo; every category must be found and no value may be printed."""
    # Built from pieces so this source file never matches its own patterns (or GitHub secret scanning).
    planted = {
        "PRIVATE LAN": ".".join(["192", "168", "77", "42"]), "TAILSCALE RANGE": ".".join(["100", "101", "102", "103"]),
        "GMAIL address": "fake.person" + "@" + "gmail.com", "github token": "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2",
        "sk- style key": "s" + "k-" + "test" * 6, "icloud / caldav url": "https://p42-" + "caldav." + "icloud.com/123/calendars/x",
        "phone number": "+64 " + "21 555 " + "0199", "discord id (17-20 digits)": "1234567890" + "12345678",
        "app password shape": "-".join(["abcd", "efgh", "ijkl", "mnop"]),
        "secret assignment": "pass" + "word = " + chr(34) + "Hunter2" + "Hunter2" + chr(34),
    }
    reference_only = "client(password=cfg.pass" + "word, timeout=30)\nsystemctl start getty" + "@tty1.service"   # must NOT be reported
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        run = lambda *a: subprocess.run(["git", "-C", tmp, *a], capture_output=True, check=True)
        run("init", "-q")
        run("config", "user.email", NOREPLY)
        run("config", "user.name", "self-test")
        (repo / "notes.txt").write_text("\n".join(planted.values()) + "\n")
        (repo / "ref.py").write_text(reference_only + "\n")
        (repo / "samples").mkdir()
        (repo / "samples" / "roster.eml").write_text("Shift with Jordan Fakename on Monday\n")
        run("add", ".")
        run("commit", "-qm", "plant fake values")
        commits, hits = scan_repo(repo, [], {NOREPLY})
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report(repo, commits, 1, hits, 40)
    text = out.getvalue()
    found = {n for n, _ in hits} | {note for _, note in hits}
    failures = [cat for cat in planted if cat not in found]
    if "possible person name (heuristic)" not in found:
        failures.append("possible person name (heuristic)")
    if any("ref.py" in loc for locs in hits.values() for loc in locs):
        failures.append("reference 'password=cfg.password' was wrongly reported")
    leaks = [v for v in [*planted.values(), "Jordan Fakename"] if v in text]
    for f in failures:
        print(f"{PROG}: self-test: category not detected: {f}", file=sys.stderr)
    for v in leaks:
        print(f"{PROG}: self-test: a planted value was PRINTED (category of value #{list(planted.values()).index(v) if v in planted.values() else 'name'})", file=sys.stderr)
    if failures or leaks:
        return 1
    print(f"{PROG}: self-test passed ({len(planted) + 1} planted categories found, no value printed)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog=PROG, description=__doc__.split("\n\n")[0],
                                 epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repos", nargs="*", type=Path, help="git repos (work trees or bare/mirror clones)")
    ap.add_argument("--allow-email", action="append", default=[NOREPLY], help="emails that are fine to have (repeatable)")
    ap.add_argument("--names-file", type=Path, help="names to look for, one per line (kept outside the repo; never printed)")
    ap.add_argument("--max-locs", type=int, default=40, help="locations shown per category (default 40)")
    ap.add_argument("--self-test", action="store_true", help="check the scanner on planted fake values")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.repos:
        ap.error("give at least one repo, or --self-test")
    names: list[re.Pattern[str]] = []
    if args.names_file:
        try:
            names = [re.compile(r"\b" + re.escape(n.strip()) + r"\b", re.I)
                     for n in args.names_file.read_text().splitlines() if n.strip()]
        except OSError as e:
            print(f"{PROG}: can't read --names-file: {e.strerror}", file=sys.stderr)
            return 2
    any_hits = False
    for repo in args.repos:
        try:
            commits, hits = scan_repo(repo, names, set(args.allow_email))
            refs = len(git(repo, "for-each-ref", "--format=%(refname)").split())
        except (subprocess.CalledProcessError, FileNotFoundError, NotADirectoryError):
            print(f"{PROG}: {repo}: not a readable git repo", file=sys.stderr)
            return 2
        report(repo, commits, refs, hits, args.max_locs)
        any_hits |= bool(hits)
    return 1 if any_hits else 0


if __name__ == "__main__":
    sys.exit(main())
