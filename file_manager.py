"""Validated Windows file operations used by the voice command router."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path


INVALID_NAME_CHARS = set('<>:"/\\|?*')
PROTECTED_ROOT_NAMES = {
    "windows", "program files", "program files (x86)", "programdata",
    "system volume information", "$recycle.bin", "recovery", "users", "perflogs",
    "boot", "bootmgr", "pagefile.sys", "hiberfil.sys", "swapfile.sys",
}


def validate_name(name: str) -> str:
    """Validate one file or folder name (not a path)."""
    cleaned = name.strip().rstrip(" .")
    if not cleaned or cleaned in {".", ".."}:
        raise ValueError("The name cannot be empty or a relative path.")
    if any(char in INVALID_NAME_CHARS or ord(char) < 32 for char in cleaned):
        raise ValueError("The name contains characters Windows does not allow.")
    if cleaned.split(".", 1)[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        raise ValueError("That name is reserved by Windows.")
    return cleaned


def available_drives() -> list[str]:
    """Return existing Windows drive roots, using only a fixed system command."""
    if os.name != "nt":
        return []
    import ctypes

    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return [f"{chr(65 + index)}:\\" for index in range(26) if mask & (1 << index)]


def drive_root(drive: str) -> Path:
    normalized = drive.strip().upper().rstrip(":\\/")
    if not re.fullmatch(r"[A-Z]", normalized):
        raise ValueError("Use a drive letter such as D.")
    root = Path(normalized + ":\\")
    if not root.exists():
        raise FileNotFoundError(f"Drive {normalized}: is not available.")
    return root


def safe_child(parent: str | Path, name: str, *, drive: str | None = None, writing: bool = False) -> Path:
    """Resolve a child under a selected root and reject traversal/protected targets."""
    safe_name = validate_name(name)
    root = drive_root(drive) if drive else Path(parent).resolve()
    candidate = root / safe_name
    resolved = candidate.resolve()
    if resolved == root or root not in resolved.parents:
        raise ValueError("The requested path must stay inside its selected folder or drive.")
    if writing and root.parent == root:
        relative_parts = [part.casefold() for part in resolved.relative_to(root).parts]
        if relative_parts and relative_parts[0] in PROTECTED_ROOT_NAMES:
            raise PermissionError("Voice commands cannot modify protected Windows folders.")
    return candidate


def safe_relative_path(root: str | Path, relative_path: str, *, writing: bool = False) -> Path:
    """Resolve a spoken nested path made of validated folder names."""
    root_path = Path(root).resolve()
    parts = [validate_name(part) for part in re.split(r"[\\/]+", relative_path.strip()) if part.strip()]
    if not parts:
        raise ValueError("A destination folder name is required.")
    candidate = root_path.joinpath(*parts).resolve()
    if root_path not in candidate.parents:
        raise ValueError("The requested path must stay inside its selected folder or drive.")
    if writing and root_path.parent == root_path and parts[0].casefold() in PROTECTED_ROOT_NAMES:
        raise PermissionError("Voice commands cannot modify protected Windows folders.")
    return candidate


def create_folder(parent: str | Path, name: str, *, drive: str | None = None) -> Path:
    target = safe_child(parent, name, drive=drive, writing=True)
    target.mkdir(parents=True, exist_ok=False)
    return target


def create_file(parent: str | Path, name: str, *, drive: str | None = None, content: str = "") -> Path:
    target = safe_child(parent, name, drive=drive, writing=True)
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; it was not overwritten.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as file_obj:
        file_obj.write(content)
    return target


def find_directories(root: str | Path, name: str, *, limit: int = 10) -> list[Path]:
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"Search location does not exist: {root_path}")
    target = validate_name(name).casefold()
    results: list[Path] = []
    for current, dirs, _files in os.walk(root_path, onerror=lambda _error: None):
        if Path(current) != root_path and Path(current).name.casefold() == target:
            results.append(Path(current))
            dirs[:] = []
            if len(results) >= limit:
                break
        dirs[:] = [d for d in dirs if d.casefold() not in PROTECTED_ROOT_NAMES]
    return results


def parse_file_request(command: str) -> dict[str, str] | None:
    """Parse a small, explicit set of file intents; never interpret shell text."""
    text = " ".join(command.lower().strip().split())
    match = re.fullmatch(r"(?:find|search for|locate) (?:my )?(.+?) project", text)
    if match:
        project_name = match.group(1).strip()
        if project_name and project_name not in {"a", "the", "any"}:
            return {"action": "find_project", "name": project_name}
    # Accept the location-first way people naturally dictate folder requests.
    match = re.fullmatch(
        r"(?:make|create) (?:a )?(?:new )?folder (?:in|on) (?:local )?(?:drive )?([a-z]):?"
        r"(?: drive)? (?:with the name(?: of)?|named|called|name) (.+)",
        text,
    )
    if match:
        return {"action": "create_folder", "name": match.group(2), "drive": match.group(1).upper()}
    match = re.fullmatch(
        r"(?:make|create) (?:a )?(?:new )?folder (?:with the name(?: of)?|named|called|name) (.+?) "
        r"(?:in|on) (?:local )?(?:drive )?([a-z]):?(?: drive)?",
        text,
    )
    if match:
        return {"action": "create_folder", "name": match.group(1), "drive": match.group(2).upper()}
    match = re.fullmatch(r"(?:make|create) (?:a )?(?:new )?folder(?: named| called)? (.+?) (?:in|on) (?:drive )?([a-z])(?: drive)?", text)
    if match:
        return {"action": "create_folder", "name": match.group(1), "drive": match.group(2).upper()}
    match = re.fullmatch(r"(?:make|create) (?:a )?(?:new )?folder (?:in|on) (?:local )?(?:drive )?([a-z]):?(?: drive)?", text)
    if match:
        return {"action": "prompt_drive_folder", "drive": match.group(1).upper()}
    match = re.fullmatch(r"(?:create|make) (?:a )?folder named (.+?) in drive ([a-z])", text)
    if match:
        return {"action": "create_folder", "name": match.group(1), "drive": match.group(2).upper()}
    match = re.fullmatch(r"(?:create|make) (?:a )?folder (.+?) in (downloads|documents|desktop|pictures|music|videos)", text)
    if match:
        return {"action": "create_user_folder", "name": match.group(1), "parent": match.group(2)}
    match = re.fullmatch(r"(?:create|make) (?:a )?folder named (.+?) (?:inside|in) (?:my )?(downloads|documents|desktop|pictures|music|videos)(?: folder)?", text)
    if match:
        return {"action": "create_user_folder", "name": match.group(1), "parent": match.group(2)}
    match = re.fullmatch(r"create (?:a )?python file named (.+?) in drive ([a-z])(?:,? inside (?:the )?(.+?) folder)?", text)
    if match:
        return {"action": "create_file", "name": match.group(1), "drive": match.group(2).upper(), "inside": match.group(3) or ""}
    match = re.fullmatch(r"(?:search for all|find all) python files in drive ([a-z])", text)
    if match:
        return {"action": "search_files", "pattern": "*.py", "drive": match.group(1).upper()}
    match = re.fullmatch(r"(?:find|search for) (?:the )?file named (.+)", text)
    if match:
        return {"action": "find_file", "name": match.group(1)}
    match = re.fullmatch(r"read (?:the )?(?:file|document) (?:named |called )?(.+?)(?: in (?:drive )?([a-z]|downloads))?", text)
    if match:
        return {
            "action": "read_document",
            "name": match.group(1).strip(),
            "location": (match.group(2).upper() if match.group(2) and match.group(2) != "downloads" else match.group(2) or ""),
        }
    match = re.fullmatch(r"show (?:me )?(?:the )?contents of drive ([a-z])", text)
    if match:
        return {"action": "list_drive", "drive": match.group(1).upper()}
    match = re.fullmatch(r"(?:tell me )?(?:how much )?free space (?:on )?(?:does )?drive ([a-z])(?: have| has)?", text)
    if match:
        return {"action": "disk_space", "drive": match.group(1).upper()}
    match = re.fullmatch(r"open drive ([a-z])", text)
    if match:
        return {"action": "open_drive", "drive": match.group(1).upper()}
    match = re.fullmatch(r"open the folder named (.+)", text)
    if match:
        return {"action": "open_folder", "name": match.group(1)}
    match = re.fullmatch(
        r"open (?:the )?(document|doc|image|picture|pic|photo|audio|song|music|video|movie|file) "
        r"(?:named |called )?(.+?) (?:in|on) (?:drive )?([a-z]|downloads)(?: drive)?",
        text,
    )
    if match:
        kind = match.group(1)
        category = "document" if kind in ("document", "doc") else "image" if kind in ("image", "picture", "pic", "photo") else "audio" if kind in ("audio", "song", "music") else "video" if kind in ("video", "movie") else "file"
        return {"action": "open_media_file", "name": match.group(2), "location": match.group(3).upper() if match.group(3) != "downloads" else "downloads", "category": category}
    match = re.fullmatch(r"open (?:the )?(document|doc|image|picture|pic|photo|audio|song|music|video|movie|file) (?:in|from|on) (?:drive )?([a-z]|downloads)(?: drive)?", text)
    if match:
        kind = match.group(1)
        category = "document" if kind in ("document", "doc") else "image" if kind in ("image", "picture", "pic", "photo") else "audio" if kind in ("audio", "song", "music") else "video" if kind in ("video", "movie") else "file"
        location = match.group(2).upper() if match.group(2) != "downloads" else "downloads"
        return {"action": "prompt_open_media_file", "location": location, "category": category}
    match = re.fullmatch(r"open (?:the )?(.+?) (?:in|from|on) (?:drive )?([a-z]|downloads)(?: drive)?", text)
    if match:
        location = match.group(2).upper() if match.group(2) != "downloads" else "downloads"
        return {"action": "open_media_file", "name": match.group(1).removeprefix("file ").strip(), "location": location, "category": "file"}
    match = re.fullmatch(r"(?:delete|remove) (?:the )?folder (?:named |called )?(.+?) (?:(?:in|on) )?(?:drive )?([a-z])(?: drive)?", text)
    if match:
        return {"action": "delete_path", "name": match.group(1), "drive": match.group(2).upper()}
    match = re.fullmatch(r"(?:delete|remove) (?:the )?folder (?:named |called )?(.+)", text)
    if match:
        return {"action": "prompt_delete_drive", "name": match.group(1)}
    match = re.fullmatch(r"rename (?:the )?(?:folder|file) (.+?) to (.+?) in drive ([a-z])", text)
    if match:
        return {"action": "rename_path", "old_name": match.group(1), "new_name": match.group(2), "drive": match.group(3).upper()}
    match = re.fullmatch(r"(copy|move) (?:the )?(?:folder|file) (.+?) from drive ([a-z]) to drive ([a-z])", text)
    if match:
        return {"action": match.group(1) + "_path", "name": match.group(2), "source_drive": match.group(3).upper(), "destination_drive": match.group(4).upper()}
    match = re.fullmatch(r"delete (?:the )?(?:folder|file) (.+?) in drive ([a-z])", text)
    if match:
        return {"action": "delete_path", "name": match.group(1), "drive": match.group(2).upper()}
    if text in ("empty the recycle bin", "empty recycle bin"):
        return {"action": "empty_recycle_bin"}
    return None


def find_named_files(root: str | Path, name: str, *, category: str = "file", limit: int = 10) -> list[Path]:
    """Find files by a spoken name, optionally restricting to a familiar media type."""
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"Search location does not exist: {root_path}")
    query = name.strip().casefold()
    if not query or len(query) > 180:
        raise ValueError("Say the file name you want to open.")
    extensions = {
        "document": {".pdf", ".doc", ".docx", ".rtf", ".txt", ".odt", ".xls", ".xlsx", ".ppt", ".pptx"},
        "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic"},
        "audio": {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".wma"},
        "video": {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".m4v"},
    }
    allowed = extensions.get(category)
    results: list[Path] = []
    for current, dirs, files in os.walk(root_path, onerror=lambda _error: None):
        dirs[:] = [d for d in dirs if d.casefold() not in PROTECTED_ROOT_NAMES]
        for filename in files:
            path = Path(current) / filename
            if (query in path.stem.casefold() or query == filename.casefold()) and (allowed is None or path.suffix.casefold() in allowed):
                results.append(path)
                if len(results) >= limit:
                    return results
    return results


def find_files(root: str | Path, pattern: str, *, limit: int = 25) -> list[Path]:
    """Search a root recursively, skipping inaccessible directories."""
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"Search location does not exist: {root_path}")
    if not pattern or any(char in pattern for char in "/\\"):
        raise ValueError("Search for a file name or extension, not a path.")
    results: list[Path] = []
    for current, dirs, files in os.walk(root_path, onerror=lambda _error: None):
        dirs[:] = [d for d in dirs if d.casefold() not in PROTECTED_ROOT_NAMES]
        for filename in files:
            if Path(filename).match(pattern) or filename.casefold() == pattern.casefold():
                results.append(Path(current) / filename)
                if len(results) >= limit:
                    return results
    return results


def disk_space(drive: str) -> tuple[int, int, int]:
    root = drive_root(drive)
    usage = shutil.disk_usage(root)
    return usage.total, usage.used, usage.free


def _assert_not_protected(path: Path) -> None:
    if len(path.parts) > 1 and path.parts[1].casefold() in PROTECTED_ROOT_NAMES:
        # The Users directory itself is protected, but a user's own profile
        # (for example, their Downloads folder) is an ordinary working area.
        if path.parts[1].casefold() == "users" and len(path.parts) > 2:
            return
        raise PermissionError("Voice commands cannot modify protected Windows files or folders.")


def list_directory(path: str | Path) -> list[Path]:
    target = Path(path)
    if not target.is_dir():
        raise FileNotFoundError(f"Folder does not exist: {target}")
    return sorted(target.iterdir(), key=lambda item: (not item.is_dir(), item.name.casefold()))


def rename_path(source: str | Path, new_name: str) -> Path:
    source_path = Path(source).absolute()
    if source_path.is_symlink():
        raise ValueError("Voice file operations do not follow symbolic links.")
    source_path = source_path.resolve(strict=True)
    validate_name(new_name)
    target = source_path.with_name(new_name.strip().rstrip(" ."))
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; it was not overwritten.")
    _assert_not_protected(source_path)
    return source_path.rename(target)


def copy_path(source: str | Path, destination: str | Path) -> Path:
    source_path = Path(source).absolute()
    if source_path.is_symlink():
        raise ValueError("Voice file operations do not follow symbolic links.")
    source_path = source_path.resolve(strict=True)
    destination_path = Path(destination).resolve()
    _assert_not_protected(destination_path)
    target = destination_path / source_path.name
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; it was not overwritten.")
    if destination_path == source_path or source_path in destination_path.parents:
        raise ValueError("A folder cannot be copied into itself or one of its subfolders.")
    if source_path.is_dir():
        shutil.copytree(source_path, target, symlinks=True)
    else:
        shutil.copy2(source_path, target)
    return target


def move_path(source: str | Path, destination: str | Path) -> Path:
    source_path = Path(source).absolute()
    if source_path.is_symlink():
        raise ValueError("Voice file operations do not follow symbolic links.")
    source_path = source_path.resolve(strict=True)
    destination_path = Path(destination).resolve(strict=True)
    _assert_not_protected(source_path)
    _assert_not_protected(destination_path)
    target = destination_path / source_path.name
    if target.exists():
        raise FileExistsError(f"{target.name} already exists; it was not overwritten.")
    if destination_path == source_path or source_path in destination_path.parents:
        raise ValueError("A folder cannot be moved into itself or one of its subfolders.")
    return Path(shutil.move(str(source_path), str(target)))


def send_to_recycle_bin(path: str | Path) -> None:
    """Move one explicitly confirmed path to the Windows Recycle Bin."""
    if os.name != "nt":
        raise RuntimeError("Recycle Bin operations are only available on Windows.")
    import ctypes

    target = Path(path).absolute()
    if target.is_symlink():
        raise ValueError("Voice deletion does not follow symbolic links.")
    target = target.resolve(strict=True)
    _assert_not_protected(target)
    if len(target.parts) <= 1:
        raise PermissionError("A drive root cannot be deleted.")

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", ctypes.c_int),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    source = ctypes.create_unicode_buffer(str(target) + "\0\0")
    operation = SHFILEOPSTRUCTW()
    operation.wFunc = 3  # FO_DELETE
    operation.pFrom = ctypes.cast(source, ctypes.c_wchar_p)
    operation.fFlags = 0x0040  # FOF_ALLOWUNDO: request Recycle Bin behavior.
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0 or operation.fAnyOperationsAborted:
        raise OSError("Windows could not move the item to the Recycle Bin.")


def empty_recycle_bin() -> None:
    """Empty the Windows Recycle Bin (caller must confirm first)."""
    if os.name != "nt":
        raise RuntimeError("Recycle Bin operations are only available on Windows.")
    import ctypes

    result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0)
    if result != 0:
        raise OSError("Windows could not empty the Recycle Bin.")
