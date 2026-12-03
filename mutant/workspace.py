"""Read declared inputs from a trusted local project without following links."""

import os
import stat
from pathlib import Path, PureWindowsPath

SOURCE_LIMIT = 256 * 1024
MAX_SPEC_FILES = 100
MAX_SPEC_TREE_ENTRIES = 2_000
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400  # Win32 file attribute mask.


def is_reparse(entry: object) -> bool:
    return bool(getattr(entry, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def checked_directory(directory: Path) -> Path:
    root = directory.absolute()
    if ".." in root.parts:
        raise ValueError("Directory contains a traversal component")
    for path in reversed((root, *root.parents)):
        entry = path.lstat()
        if not stat.S_ISDIR(entry.st_mode) or is_reparse(entry):
            raise ValueError("Project paths must traverse ordinary local directories")
    return root


def relative_member(name: str) -> Path:
    portable = PureWindowsPath(name)
    if (
        not name
        or "\\" in name
        or portable.drive
        or portable.root
        or any(
            part in {"", ".", ".."}
            or part.endswith((".", " "))
            or any(ord(char) < 32 or char in '<>:"|?*' for char in part)
            or PureWindowsPath(part).is_reserved()
            for part in name.split("/")
        )
    ):
        raise ValueError("Project input must be a portable relative path")
    return Path(name)


def read_member(root: Path, name: str, *, limit: int = SOURCE_LIMIT) -> bytes:
    target = checked_directory(root) / relative_member(name)
    checked_directory(target.parent)
    entry = target.lstat()
    if not stat.S_ISREG(entry.st_mode) or is_reparse(entry) or entry.st_nlink != 1:
        raise ValueError("Project inputs must be ordinary files without links")
    with target.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Project input exceeds the size limit")
    return data


def spec_members(root: Path, directory: str) -> tuple[str, ...]:
    """List portable Gauge spec paths in a bounded project directory tree."""
    selected = relative_member(directory)
    if selected.parts[0] != "specs":
        raise ValueError("Select the specs directory or one of its subdirectories")
    pending = [selected]
    specs: list[str] = []
    seen: set[str] = set()
    inspected = 0
    while pending:
        parent = pending.pop()
        with os.scandir(checked_directory(root / parent)) as entries:
            for entry in entries:
                inspected += 1
                if inspected > MAX_SPEC_TREE_ENTRIES:
                    raise ValueError("The Gauge spec tree exceeds the entry limit")
                attributes = entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(attributes.st_mode) or is_reparse(attributes):
                    raise ValueError("The Gauge spec tree must not contain links")
                name = (parent / entry.name).as_posix()
                if name.casefold() in seen:
                    raise ValueError(
                        "Gauge spec tree paths must be unique across platforms"
                    )
                seen.add(name.casefold())
                is_directory = stat.S_ISDIR(attributes.st_mode)
                if not is_directory and not entry.name.casefold().endswith(".spec"):
                    continue
                member = relative_member(name)
                if is_directory:
                    pending.append(member)
                elif not entry.name.endswith(".spec") or not stat.S_ISREG(
                    attributes.st_mode
                ):
                    raise ValueError(
                        "Gauge specs must be ordinary files ending in .spec"
                    )
                else:
                    specs.append(name)
                    if len(specs) > MAX_SPEC_FILES:
                        raise ValueError("The Gauge spec tree exceeds the file limit")
    if not specs:
        raise ValueError("The Gauge spec directory contains no .spec files")
    return tuple(sorted(specs))
