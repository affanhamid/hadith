"""Split Tahdhib al-Kamal mARkdown into individual narrator biography entries."""

import re
from dataclasses import dataclass


@dataclass
class BiographyEntry:
    number: int | None
    header: str
    raw_text: str
    entry_type: str  # "main" (### $), "secondary" (### $$), "cross_ref" (### $$$)


def parse_biographies(filepath: str) -> list[BiographyEntry]:
    with open(filepath, "r", encoding="utf-8") as f:
        text = f.read()

    # Split on any ### $ marker (captures $, $$, or $$$)
    pattern = re.compile(r"^(### \${1,3})", re.MULTILINE)
    parts = pattern.split(text)

    entries = []
    # parts alternates: [before_first_match, marker, content, marker, content, ...]
    i = 1
    while i < len(parts) - 1:
        marker = parts[i]
        content = parts[i + 1]

        # Determine entry type
        dollar_count = marker.count("$")
        entry_type = {1: "main", 2: "secondary", 3: "cross_ref"}[dollar_count]

        # Full raw text includes the marker
        full_text = marker + content

        # Extract number from header line (e.g. "### $ 1- دفق: أحمد...")
        header_line = content.split("\n")[0].strip()
        num_match = re.match(r"\s*(\d+)", header_line)
        number = int(num_match.group(1)) if num_match else None

        entries.append(BiographyEntry(
            number=number,
            header=header_line,
            raw_text=full_text.strip(),
            entry_type=entry_type,
        ))
        i += 2

    return entries


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "data/tahdhib_kamal.mARkdown"
    entries = parse_biographies(path)
    print(f"Total entries: {len(entries)}")
    print(f"  Main: {sum(1 for e in entries if e.entry_type == 'main')}")
    print(f"  Secondary: {sum(1 for e in entries if e.entry_type == 'secondary')}")
    print(f"  Cross-ref: {sum(1 for e in entries if e.entry_type == 'cross_ref')}")
    print(f"\nFirst 3 entries:")
    for e in entries[:3]:
        print(f"  #{e.number} [{e.entry_type}] {e.header[:80]}")
