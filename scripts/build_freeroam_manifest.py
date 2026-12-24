#!/usr/bin/env python3
"""Classify staged game packages for the free-roam Android build.

Story missions are outside the scope of this port (docs/ANDROID_PORTING.md).
This tool classifies the packages of a privately staged game copy into three
buckets:

- ``excluded``  matches an exclude rule (missions, story, cutscenes, ...).
- ``keep``      matches a keep rule (world, structure, audio, UI, ...).
- ``review``    matched nothing. Review packages are NEVER dropped
                automatically; per docs/ANDROID_HOST.md, package registration
                provides world assets and runtime state, so the safe default
                is to keep them until they are verified.

The tool is read-only with respect to the game copy: it only measures sizes
and writes a manifest + report under the requested output directory. The
manifest is the contract the staging/code-generation step consumes; the
report is the human-readable weight analysis ("quitar las misiones para
reducir el peso").

The classification rules are starting points. Verify every bucket against
your own game revision before booting (see docs/FREE_ROAM_PACKAGING.md).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_RULES = REPO / "scripts" / "freeroam_rules.json"
TOOL_VERSION = "1.0"


def classify(relative_name: str, rules: dict) -> str:
    """Return 'excluded', 'keep', or 'review' for one file path.

    Rules are matched against the lower-cased relative path; the first match
    wins, so put the most specific patterns first.
    """
    lowered = relative_name.lower()
    for pattern in rules.get("exclude_patterns", []):
        if pattern.lower() in lowered:
            return "excluded"
    for pattern in rules.get("keep_patterns", []):
        if pattern.lower() in lowered:
            return "keep"
    return "review"


def human_mb(size: int) -> str:
    return f"{size / (1024 * 1024):.1f} MB"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the free-roam package manifest for a staged game copy."
    )
    parser.add_argument("--packages-dir", required=True, type=Path,
                        help="Path to the staged packages directory (read-only).")
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES,
                        help=f"Rules JSON (default: {DEFAULT_RULES}).")
    parser.add_argument("--out-dir", required=True, type=Path,
                        help="Directory that receives the manifest and report.")
    parser.add_argument("--name", default="freeroam",
                        help="Manifest label (default: freeroam).")
    parser.add_argument("--strict", action="store_true",
                        help="Exit non-zero when any file lands in 'review'.")
    args = parser.parse_args()

    packages_dir: Path = args.packages_dir.resolve()
    out_dir: Path = args.out_dir.resolve()
    if not packages_dir.is_dir():
        raise SystemExit(f"packages dir does not exist: {packages_dir}")
    rules = json.loads(args.rules.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)

    buckets: dict[str, list] = {"keep": [], "excluded": [], "review": []}
    total_files = 0
    for root, _dirs, files in os.walk(packages_dir):
        for file_name in sorted(files):
            path = Path(root) / file_name
            if not path.is_file():
                continue
            relative = str(path.relative_to(packages_dir))
            bucket = classify(relative, rules)
            buckets[bucket].append({
                "path": relative,
                "size_bytes": path.stat().st_size,
            })
            total_files += 1

    sizes = {
        bucket: sum(entry["size_bytes"] for entry in entries)
        for bucket, entries in buckets.items()
    }
    total_bytes = sum(sizes.values())
    staging_bytes = sizes["keep"] + sizes["review"]  # review stays by default
    excluded_bytes = sizes["excluded"]

    rules_blob = json.dumps(rules, sort_keys=True).encode("utf-8")
    manifest = {
        "tool": "build_freeroam_manifest.py",
        "tool_version": TOOL_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "name": args.name,
        "packages_dir_name": packages_dir.name,
        "packages_dir_sha256_note":
            "directory-level digest over the manifest file list, not a game copy digest",
        "file_count": total_files,
        "totals_bytes": {
            "all": total_bytes,
            "staged_free_roam": staging_bytes,
            "excluded": excluded_bytes,
        },
        "rules_sha256": hashlib.sha256(rules_blob).hexdigest(),
        "policy": "excluded packages are dropped; review packages stay until verified",
        "keep": buckets["keep"],
        "excluded": buckets["excluded"],
        "review": buckets["review"],
    }
    manifest_path = out_dir / f"{args.name}_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    lines = [
        f"# Free-roam package report — `{packages_dir.name}`",
        "",
        f"Generated: {manifest['generated_at']} · files: {total_files} · "
        f"rules: `{args.rules.name}` (sha256 `{manifest['rules_sha256'][:16]}…`)",
        "",
        "| Bucket | Files | Size |",
        "| --- | ---: | ---: |",
        f"| Staged for free roam (keep) | {len(buckets['keep'])} | {human_mb(sizes['keep'])} |",
        f"| Excluded (missions/story) | {len(buckets['excluded'])} | {human_mb(sizes['excluded'])} |",
        f"| Review — kept by default | {len(buckets['review'])} | {human_mb(sizes['review'])} |",
        f"| **Total** | **{total_files}** | **{human_mb(total_bytes)}** |",
        "",
        f"Estimated staging weight without missions: **{human_mb(staging_bytes)}** "
        f"of {human_mb(total_bytes)} "
        f"(drop {human_mb(excluded_bytes)} once review buckets are cleared).",
        "",
        "VPP/package archives compress and dedupe content, so the on-device "
        "image saving can differ from these raw byte totals — treat them as an "
        "upper bound and verify with the staged image.",
        "",
    ]
    if buckets["excluded"]:
        lines += ["## Excluded packages", ""]
        for entry in sorted(buckets["excluded"], key=lambda e: -e["size_bytes"]):
            lines.append(f"- `{entry['path']}` — {human_mb(entry['size_bytes'])}")
        lines.append("")
    if buckets["review"]:
        lines += [
            "## Review bucket — kept by default, verify before dropping",
            "",
            "These names matched no rule. Per docs/ANDROID_HOST.md, package "
            "registration provides world assets and runtime state; do not skip "
            "a package until you have booted the world without it.",
            "",
        ]
        for entry in sorted(buckets["review"], key=lambda e: -e["size_bytes"]):
            lines.append(f"- `{entry['path']}` — {human_mb(entry['size_bytes'])}")
        lines.append("")
    lines += [
        "## Before booting the free-roam image",
        "",
        "1. Confirm the excluded list truly contains only mission/story "
        "content on your game revision (rename/patch revisions differ).",
        "2. Boot title initialization with the manifest staged; watch logs "
        "for missing-package errors and move any offender from excluded "
        "back to keep.",
        "3. Save data: free-roam entry must be reached with a controlled "
        "save; do not reuse a campaign save that references dropped packages.",
        "",
        f"Manifest: `{manifest_path.name}`",
    ]
    report_path = out_dir / f"{args.name}_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"files: {total_files} · "
          f"keep {human_mb(sizes['keep'])} · "
          f"excluded {human_mb(sizes['excluded'])} · "
          f"review {human_mb(sizes['review'])}")
    print(f"manifest: {manifest_path}")
    print(f"report:   {report_path}")

    if args.strict and buckets["review"]:
        print("strict mode: review bucket is not empty", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
