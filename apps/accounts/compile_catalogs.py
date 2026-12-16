"""Compile this project's simple PO catalogs using only the Python standard library.

Run from the project root with ``python -m apps.accounts.compile_catalogs``.
The current catalogs contain singular messages only; unsupported PO directives
fail explicitly so they can be compiled with GNU ``msgfmt`` instead.
"""
import ast
import struct
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = ("ky", "ru", "en")


def read_catalog(path):
    messages = {}
    fields = {}
    active_field = None

    def finish_entry():
        if "msgid" not in fields:
            return
        message_id = fields["msgid"]
        if message_id in messages:
            raise ValueError(f"{path}: duplicate msgid {message_id!r}")
        message = fields.get("msgstr", "")
        if message_id and not message:
            raise ValueError(f"{path}: untranslated msgid {message_id!r}")
        messages[message_id] = message

    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            finish_entry()
            fields = {}
            active_field = None
            continue
        if stripped.startswith("#"):
            if stripped.startswith("#,") and any(
                item.strip() == "fuzzy" for item in stripped.split(",")[1:]
            ):
                raise ValueError(f"{path}:{line_number}: fuzzy entries must be resolved first")
            continue
        if stripped.startswith(("msgid ", "msgstr ")):
            directive, literal = stripped.split(None, 1)
            if directive in fields:
                raise ValueError(f"{path}:{line_number}: duplicate {directive}")
            try:
                value = ast.literal_eval(literal)
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"{path}:{line_number}: invalid PO string") from error
            if not isinstance(value, str):
                raise ValueError(f"{path}:{line_number}: expected a string")
            fields[directive] = value
            active_field = directive
        elif stripped.startswith('"'):
            if active_field is None:
                raise ValueError(f"{path}:{line_number}: unexpected continued string")
            try:
                value = ast.literal_eval(stripped)
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"{path}:{line_number}: invalid continued PO string") from error
            if not isinstance(value, str):
                raise ValueError(f"{path}:{line_number}: expected a string")
            fields[active_field] += value
        else:
            raise ValueError(
                f"{path}:{line_number}: unsupported PO syntax; use GNU msgfmt"
            )

    finish_entry()
    if "" not in messages or "charset=UTF-8" not in messages[""]:
        raise ValueError(f"{path}: missing UTF-8 catalog header")
    return messages


def make_mo(messages):
    entries = sorted(
        (message_id.encode("utf-8"), message.encode("utf-8"))
        for message_id, message in messages.items()
    )
    count = len(entries)
    original_table_offset = 28
    translation_table_offset = original_table_offset + 8 * count
    strings_offset = translation_table_offset + 8 * count

    original_strings = bytearray()
    translation_strings = bytearray()
    original_index = []
    translation_index = []

    for message_id, _ in entries:
        original_index.append((len(message_id), strings_offset + len(original_strings)))
        original_strings.extend(message_id + b"\0")

    translation_offset = strings_offset + len(original_strings)
    for _, message in entries:
        translation_index.append((len(message), translation_offset + len(translation_strings)))
        translation_strings.extend(message + b"\0")

    catalog = bytearray(
        struct.pack(
            "<7I",
            0x950412DE,
            0,
            count,
            original_table_offset,
            translation_table_offset,
            0,
            0,
        )
    )
    for length, offset in original_index + translation_index:
        catalog.extend(struct.pack("<2I", length, offset))
    catalog.extend(original_strings)
    catalog.extend(translation_strings)
    return catalog


def compile_catalog(language):
    catalog_dir = PROJECT_ROOT / "locale" / language / "LC_MESSAGES"
    source = catalog_dir / "django.po"
    output = catalog_dir / "django.mo"
    messages = read_catalog(source)
    output.write_bytes(make_mo(messages))
    return output, len(messages)


def main():
    for language in LANGUAGES:
        output, count = compile_catalog(language)
        print(f"{output.relative_to(PROJECT_ROOT)}: compiled {count} messages")


if __name__ == "__main__":
    main()
