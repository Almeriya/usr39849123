#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inventory a pinned Shruthi archive and generate records approved for local qualification."""

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
from urllib.parse import quote, urlsplit
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://github.com/joegiralt/ambika-shruthi-instruments"
CATEGORIES = (
    "Bass", "Leads", "Sequences", "Arpeggios", "Drones", "Pads and Duo sounds",
    "FM and metallic textures", "Percussion", "Experimental", "Sound effects",
)
HEADERS = (bytes.fromhex("f0 00 21 02 00 02"), bytes.fromhex("f0 00 20 77 00 02"))
SIZES = {1: 92, 2: 32}


def digest(contents):
    return hashlib.sha256(contents).hexdigest()


@dataclass(frozen=True)
class Dump:
    patch: bytes
    sequence: bytes

    @property
    def name(self):
        return self.patch[68:76].decode("latin-1").strip(" \0")

    @property
    def sequence_length(self):
        if not self.sequence:
            return 0
        return next((i for i in range(16) if self.sequence[i*2:i*2+2] == b"\0\0"), 16)

    def decoded_key(self):
        # See Patch::Update and SequencerSettings::Update in the pinned firmware.
        extension = self.patch[84:91] if self.patch[89:91] != b"ng" else bytes(7)
        settings = self.patch[76:84] if self.patch[91] == ord("%") else b""
        return digest(self.patch[:68] + extension + bytes([len(settings)]) + settings
                      + bytes([bool(self.sequence)]) + self.sequence[:2 * self.sequence_length])

    def supported_issues(self):
        p = self.patch
        ranges = {
            0: ("Osc 1 model", 0, 34), 1: ("Osc 1 timbre", 0, 127),
            2: ("Osc 1 range", -48, 48), 3: ("mixer operation", 0, 13),
            4: ("Osc 2 model", 0, 34), 5: ("Osc 2 timbre", 0, 127),
            6: ("Osc 2 range", -48, 48), 7: ("Osc 2 detune", 0, 127),
            8: ("mixer balance", 0, 63), 9: ("sub level", 0, 63),
            10: ("noise level", 0, 63), 11: ("sub shape", 0, 10),
            13: ("filter resonance", 0, 63), 14: ("filter envelope", 0, 63),
            15: ("filter LFO", 0, 63),
        }
        issues = []
        for offset, (field, lo, hi) in ranges.items():
            value = signed(p[offset]) if lo < 0 else p[offset]
            if not lo <= value <= hi:
                issues.append(f"{field} code {value} is outside {lo}..{hi}")
        if 19 in (p[0], p[4]):
            issues.append("user wavetable data is missing")
        for i in (0, 1):
            wave, rate, attack, retrigger = p[24 + i*4:28 + i*4]
            if wave > 20 or attack > 127 or retrigger > 3:
                issues.append(f"LFO {i + 1} has an out-of-range setting")
            if rate > 127:
                issues.append(f"LFO {i + 1} hardware clock division {rate} has no verified mapping")
            if wave == 4 and not self.sequence:
                issues.append(f"LFO {i + 1} references a missing sequence")
        for row in range(12):
            source, dest, amount = p[32 + row*3:35 + row*3]
            if source > 31 or dest > 26 or not -63 <= signed(amount) <= 63:
                issues.append(f"modulation row {row + 1} exceeds the production parameter range")
            if amount and (source in {10, 11, 12, 13, 14, 15, 16, 17, 26, 27} or dest in {12, 13}):
                issues.append(f"modulation row {row + 1} uses hardware CV, custom MIDI CC or an operator")
            if amount and source in {2, 3, 4} and not self.sequence:
                issues.append(f"modulation row {row + 1} references a missing sequence")
        if p[89:91] != b"ng" and any(p[84:87]):
            issues.append("secondary filter or board settings have no verified board identity")
        if self.sequence and not self.sequence_length:
            issues.append("sequencer data has zero steps")
        if p[91] == ord("%"):
            performance, mode, tempo, groove, swing, arp, pattern, division = p[76:84]
            if performance > 127 or mode > 2 or not (tempo in {0, 39} or 40 <= tempo <= 240):
                issues.append("performance or clock settings have no verified mapping")
            if groove > 5 or swing > 127 or arp >> 4 > 4 or not 1 <= (arp & 15) <= 4:
                issues.append("groove, swing or arpeggiator direction/range is out of range")
            if pattern > 15 or division > 11:
                issues.append("arpeggiator pattern or division is out of range")
            if (mode == 2 or (mode == 1 and pattern >= 15)) and not self.sequence:
                issues.append("sequencing mode requires a missing pattern")
        return issues


@dataclass(frozen=True)
class SourcePreset:
    member: str
    bank: str | None
    directory: str
    author: str | None
    url: str
    revision: str | None
    contents: bytes


def signed(byte):
    return byte if byte < 128 else byte - 256


def decode(contents):
    """Decode only complete, checksummed patch and associated sequence transfers."""
    cursor = 0
    records = {}
    while cursor < len(contents):
        if contents[cursor:cursor + 6] not in HEADERS:
            raise ValueError(f"unrecognized Shruthi SysEx header at byte {cursor}")
        if cursor + 8 > len(contents):
            raise ValueError(f"truncated command at byte {cursor}")
        command, argument = contents[cursor + 6:cursor + 8]
        if command not in SIZES or argument != 0:
            raise ValueError(f"unsupported command {command:#x}, argument {argument:#x}")
        end = cursor + 8 + 2 * (SIZES[command] + 1)
        if end >= len(contents) or contents[end] != 0xf7:
            raise ValueError(f"incorrect frame length or terminator for command {command:#x}")
        nibbles = contents[cursor + 8:end]
        if any(nibble > 15 for nibble in nibbles):
            raise ValueError(f"out-of-range data nibble for command {command:#x}")
        decoded = bytes((hi << 4) | lo for hi, lo in zip(nibbles[::2], nibbles[1::2]))
        if sum(decoded[:-1]) & 255 != decoded[-1]:
            raise ValueError(f"checksum mismatch for command {command:#x}")
        if command in records:
            raise ValueError(f"multiple transfers of command {command:#x} in one preset")
        records[command] = decoded[:-1]
        cursor = end + 1
    patch = records.get(1)
    if patch is None:
        raise ValueError("missing patch transfer")
    if patch[91] not in (ord("!"), ord("%")):
        raise ValueError("unsupported patch version marker")
    if any(value > 127 for value in patch[8:24]):
        raise ValueError("invalid mixer, filter or envelope bytes")
    return Dump(patch, records.get(2, b""))


def archive_items(archive, revision):
    prefix = f"ambika-shruthi-instruments-{revision}"
    with tarfile.open(archive, "r:gz") as source:
        for member in sorted(source.getmembers(), key=lambda entry: entry.name):
            path = PurePosixPath(member.name)
            if not member.isfile() or path.parts[:2] != (prefix, "shruthi"):
                continue
            contents = source.extractfile(member).read()
            bank = path.relative_to(prefix).as_posix()
            url = f"{SOURCE}/blob/{revision}/{quote(bank)}"
            directory = str(PurePosixPath(bank).parent)
            if path.suffix.lower() == ".syx":
                yield SourcePreset(bank, None, directory, path.parts[2], url, revision, contents)
            elif path.suffix.lower() == ".zip":
                with zipfile.ZipFile(io.BytesIO(contents)) as inner:
                    for entry in sorted(inner.infolist(), key=lambda item: item.filename):
                        if entry.is_dir():
                            continue
                        if PurePosixPath(entry.filename).suffix.lower() != ".syx":
                            raise ValueError(f"unclassified bank member: {bank}!/{entry.filename}")
                        yield SourcePreset(f"{bank}!/{entry.filename}", bank, directory,
                                           path.parts[2], url, revision, inner.read(entry))
            else:
                raise ValueError(f"unclassified file in Shruthi tree: {path}")


def local_items(manifest):
    """Read separately acquired SysEx exports without making network requests."""
    root = manifest.parent.resolve()
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    seen = set()
    for row in entries:
        member = row["file"]
        path = (root / member).resolve()
        url = row["source_url"]
        if (not path.is_relative_to(root) or Path(member).is_absolute()
                or path.suffix.lower() != ".syx" or member in seen):
            raise ValueError(f"invalid or repeated local SysEx member {member!r}")
        source = urlsplit(url)
        if source.scheme != "https" or not source.netloc:
            raise ValueError(f"missing HTTPS provenance for {member!r}")
        seen.add(member)
        yield SourcePreset(member, row.get("bank"), row["directory"], row.get("author"), url,
                           row.get("revision"), path.read_bytes())


def load_approvals(path):
    approvals = {} if path is None else json.loads(path.read_text(encoding="utf-8"))
    required = ("author", "license", "evidence_url", "attribution", "category")
    for sha, row in approvals.items():
        if (not re.fullmatch(r"[a-f0-9]{64}", sha)
                or any(not isinstance(row.get(field), str) or not row[field].strip() for field in required)
                or urlsplit(row["evidence_url"]).scheme != "https"
                or row["category"] not in CATEGORIES):
            raise ValueError(f"incomplete rights or category review for {sha}")
    return approvals


def factory_data():
    header = (ROOT / "Source/Plugin/ShruthiFactoryPresetData.h").read_text(encoding="utf-8")
    records = re.findall(r'\{\s*"([^"\n]+)",\s*"[^"\n]+",\s*"[^"\n]+",\s*\{([^}]+)\}', header)
    if not records:
        raise ValueError("no existing Shruthi factory records found")
    return {
        Dump(bytes.fromhex("".join(re.findall(r"0x([a-fA-F0-9]{2})", raw))), b"").decoded_key(): name
        for name, raw in records
    }


def inspect_presets(presets, approvals):
    rows = []
    candidates = []
    payloads, decoded, candidate_keys = {}, {}, {}
    factory = factory_data()
    identities = set()
    for preset in presets:
        sha = digest(preset.contents)
        member = preset.member
        location = f"{preset.url} ({member})"
        if location in identities:
            raise ValueError(f"duplicate acquisition record: {location}")
        identities.add(location)
        rights = approvals.get(sha)
        row = {
            "original_name": PurePosixPath(member).stem,
            "original_author": rights["author"] if rights else preset.author,
            "author_verified": rights is not None,
            "source_url": preset.url,
            "source_revision": preset.revision,
            "original_bank": preset.bank,
            "original_directory": preset.directory,
            "archive_member": member,
            "original_format": "Shruthi SysEx",
            "sha256": sha,
            "declared_license": rights["license"] if rights else None,
            "license_evidence": rights["evidence_url"] if rights else None,
            "attribution_requirements": rights["attribution"] if rights else None,
            "redistribution_eligibility": "approved" if rights else "unclear",
            "conversion_status": "quarantined" if not rights else "pending",
            "exact_duplicate_of": payloads.get(sha),
            "decoded_duplicate_of": None,
            "factory_duplicate_of": None,
            "swara_pro_preset_id": None,
            "technical_issues": [],
            "adaptations": [],
        }
        rows.append(row)
        payloads.setdefault(sha, location)
        try:
            dump = decode(preset.contents)
        except ValueError as error:
            row["technical_issues"] = [str(error)]
            row["decode_status"] = "invalid"
            if rights:
                row["conversion_status"] = "unsupported"
            continue
        row["original_name"] = dump.name or row["original_name"]
        row["embedded_name_hex"] = dump.patch[68:76].hex()
        row["technical_issues"] = dump.supported_issues()
        row["decode_status"] = "valid"
        if dump.patch[91] == ord("%") and dump.patch[78] in {0, 39}:
            row["adaptations"].append("Shruthi external clock uses the plugin host transport")
        if dump.patch[91] == ord("!") and dump.sequence:
            row["adaptations"].append("pattern is preserved in the saved sequence; legacy patch has no playback mode")
        display_name = rights.get("display_name", row["original_name"]) if rights else row["original_name"]
        if rights and (not isinstance(display_name, str) or not display_name.strip() or not display_name.isprintable()):
            row["technical_issues"].append("display name requires a reviewed transcription of hardware glyphs")
        key = dump.decoded_key()
        row["decoded_sha256"] = key
        row["decoded_duplicate_of"] = decoded.get(key)
        row["factory_duplicate_of"] = factory.get(key)
        decoded.setdefault(key, location)
        if rights and not row["technical_issues"] and not row["factory_duplicate_of"]:
            if key in candidate_keys:
                row["swara_pro_preset_id"] = candidate_keys[key]
                row["conversion_status"] = "duplicate"
            else:
                identifier = f"shruthi-{key}"
                candidate_keys[key] = identifier
                row["swara_pro_preset_id"] = identifier
                row["conversion_status"] = "candidate"
                candidates.append((identifier, display_name, rights, dump))
        elif rights:
            row["conversion_status"] = "duplicate" if row["factory_duplicate_of"] else "unsupported"
    if not rows:
        raise ValueError("archive does not contain the pinned Shruthi collection")
    if approvals.keys() - payloads.keys():
        raise ValueError("rights approvals reference files absent from the acquisition corpus")
    return rows, candidates


def write_catalog(path, candidates):
    def cpp_string(value):
        return '"' + "".join(f"\\{byte:03o}" for byte in value.encode("utf-8")) + '"'

    def cpp_bytes(values):
        return "{ " + ", ".join(f"0x{value:02x}" for value in values) + " }" if values else "{}"

    lines = [
        "// SPDX-FileCopyrightText: 2026 MontroneDSP",
        "// SPDX-License-Identifier: GPL-3.0-or-later",
        "// Generated by Tools/prepare_community_presets.py.",
        "#pragma once", "", '#include "Plugin/ShruthiFactoryPresetData.h"', "",
        "namespace swaraxt {", "",
        "struct CommunityPresetRecord {",
        "    const char* id;", "    const char* name;", "    const char* author;",
        "    const char* category;",
        "    std::array<std::uint8_t, kShruthiFactoryPresetBytes> patch;",
        "    std::array<std::uint8_t, 32> sequence;", "    std::uint8_t sequenceLength;",
        "};", "",
    ]
    if not candidates:
        lines += ["inline constexpr std::array<CommunityPresetRecord, 0> kCommunityPresets {};"]
    else:
        lines += [f"inline constexpr std::array<CommunityPresetRecord, {len(candidates)}> kCommunityPresets {{{{"]
        for identifier, name, rights, dump in candidates:
            metadata = identifier, name, rights["author"], rights["category"]
            lines += ["    { " + ", ".join(map(cpp_string, metadata)) + ",",
                      "      " + cpp_bytes(dump.patch) + ",",
                      f"      {cpp_bytes(dump.sequence)}, {dump.sequence_length} }},"]
        lines += ["}};"]
    lines += ["", "}  // namespace swaraxt", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--rights-approvals", type=Path)
    parser.add_argument("--local-presets", type=Path, action="append", default=[])
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--qualification-catalog", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        parser.error("--revision must be a full Git commit ID")
    presets = list(archive_items(args.archive, args.revision))
    if not presets:
        parser.error("archive does not contain the pinned Shruthi collection")
    for manifest in args.local_presets:
        presets.extend(local_items(manifest))
    rows, candidates = inspect_presets(presets, load_approvals(args.rights_approvals))
    args.report_dir.mkdir(parents=True, exist_ok=True)
    write_json(args.report_dir / "inventory.json", rows)
    write_json(args.report_dir / "quarantine.json",
               [row for row in rows if row["redistribution_eligibility"] != "approved"])
    write_json(args.report_dir / "summary.json", {
        "source_revision": args.revision,
        "archive_sha256": digest(args.archive.read_bytes()),
        "downloaded_presets": len(rows),
        "exact_duplicates": sum(bool(row["exact_duplicate_of"]) for row in rows),
        "valid_decoded": sum(row["decode_status"] == "valid" for row in rows),
        "unique_decoded": len({row["decoded_sha256"] for row in rows if "decoded_sha256" in row}),
        "decoded_duplicates": sum(bool(row["decoded_duplicate_of"]) for row in rows),
        "existing_shruthi_factory_matches": sum(bool(row["factory_duplicate_of"]) for row in rows),
        "unsupported_or_invalid": sum(bool(row["technical_issues"]) for row in rows),
        "license_blocked": sum(row["redistribution_eligibility"] == "unclear" for row in rows),
        "converted_candidates": len(candidates),
    })
    if args.qualification_catalog:
        write_catalog(args.qualification_catalog, candidates)


if __name__ == "__main__":
    main()
