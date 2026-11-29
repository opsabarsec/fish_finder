"""Terminal progress bar and end-of-run report (standard library only)."""

from __future__ import annotations

import logging
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

_ACTIVE: ProgressBar | None = None


class ProgressBar:
    """Single-line bar on stderr. Log lines are printed above it, never through it."""

    def __init__(self, total: int, description: str = "") -> None:
        self.total = max(total, 1)
        self.done = 0
        self.description = description
        self.detail = ""
        self._tty = sys.stderr.isatty()
        self._shown = False

    def __enter__(self) -> ProgressBar:
        global _ACTIVE
        _ACTIVE = self
        self.render()
        return self

    def __exit__(self, *exc: object) -> None:
        global _ACTIVE
        self.clear()
        _ACTIVE = None

    def update(self, step: int = 1, detail: str | None = None) -> None:
        self.done += step
        if detail is not None:
            self.detail = detail
        self.render()

    def set_detail(self, detail: str) -> None:
        self.detail = detail
        self.render()

    def render(self) -> None:
        if not self._tty:
            return
        width = shutil.get_terminal_size((100, 20)).columns
        cells = 24
        filled = int(cells * self.done / self.total)
        bar = "#" * filled + "-" * (cells - filled)
        line = f"{self.description} [{bar}] {self.done}/{self.total} {self.detail}"
        sys.stderr.write("\r" + line[: width - 1].ljust(width - 1))
        sys.stderr.flush()
        self._shown = True

    def clear(self) -> None:
        if self._tty and self._shown:
            width = shutil.get_terminal_size((100, 20)).columns
            sys.stderr.write("\r" + " " * (width - 1) + "\r")
            sys.stderr.flush()
            self._shown = False


class BarAwareHandler(logging.StreamHandler):
    """Logging handler that clears and redraws the active progress bar around each line."""

    def emit(self, record: logging.LogRecord) -> None:
        if _ACTIVE is not None:
            _ACTIVE.clear()
        super().emit(record)
        if _ACTIVE is not None:
            _ACTIVE.render()


def configure_logging(verbose: bool) -> None:
    handler = BarAwareHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.DEBUG if verbose else logging.INFO)


@dataclass
class VariantResult:
    species: str
    variant: str
    target: int
    candidates: int
    saved: int
    note: str = ""


@dataclass
class RunStats:
    """What a scraper run did; printed by ``print_report``."""

    dry_run: bool = False
    results: list[VariantResult] = field(default_factory=list)
    new_rows: list[dict[str, str]] = field(default_factory=list)


def _megabytes(rows: list[dict[str, str]]) -> float:
    return sum(int(row.get("file_size") or 0) for row in rows) / (1024 * 1024)


def print_report(
    stats: RunStats,
    total_records: int,
    image_dir: Path,
    manifest: Path,
    interrupted: bool = False,
) -> None:
    saved = sum(result.saved for result in stats.results)
    verb = "would be downloaded" if stats.dry_run else "downloaded"
    print("\n" + "=" * 72)
    print("SCRAPE RESULT" + (" (DRY RUN - nothing written)" if stats.dry_run else ""))
    if interrupted:
        print("Run was interrupted: the figures below cover what finished before that.")
    print("=" * 72)
    print(f"{'Species [variant]':<40}{'target':>7}{'found':>7}{'saved':>7}  note")
    for result in stats.results:
        label = f"{result.species} [{result.variant or 'any'}]"
        counts = f"{result.target:>7}{result.candidates:>7}{result.saved:>7}"
        print(f"{label:<40}{counts}  {result.note}")
    short = [
        r for r in stats.results if r.saved < r.target and not r.note.startswith("already")
    ]
    print("-" * 72)
    print(f"Images {verb}: {saved}")
    if not stats.dry_run:
        print(
            f"New data on disk: {_megabytes(stats.new_rows):.1f} MB | "
            f"manifest records now: {total_records}"
        )
        licences = Counter(row.get("licence_family", "?") for row in stats.new_rows)
        if licences:
            print("Licences: " + ", ".join(f"{k} x{v}" for k, v in sorted(licences.items())))
        assumed = sum("variant-assumed" in row.get("flags", "") for row in stats.new_rows)
        weak = sum("species-not-in-text" in row.get("flags", "") for row in stats.new_rows)
        sources = Counter(row.get("source_name", "?") for row in stats.new_rows)
        if sources:
            print("Sources: " + ", ".join(f"{k} x{v}" for k, v in sorted(sources.items())))
        if assumed:
            print(f"Variant only assumed (confirm adult/etc.): {assumed}")
        if weak:
            print(f"Species not named in title/description (check identity): {weak}")
    if short:
        listing = "; ".join(
            f"{r.species} [{r.variant or 'any'}] {r.saved}/{r.target}" for r in short[:8]
        )
        more = " ..." if len(short) > 8 else ""
        print(f"Variants below target ({len(short)}): {listing}{more}")
    if not stats.dry_run:
        print(f"Images folder: {image_dir}")
        print(f"Manifest:      {manifest}")
        print("All images are PENDING human review (identity, quality, licence).")
        print("Next: python main.py database   (imports the manifest into SQLite)")
    print("=" * 72)
