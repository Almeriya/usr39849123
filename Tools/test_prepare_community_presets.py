# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from prepare_community_presets import Dump, SourcePreset, decode, digest, inspect_presets


def frame(command, payload, old=False):
    header = bytes.fromhex("f0 00 20 77 00 02" if old else "f0 00 21 02 00 02")
    nibbles = bytes(n for byte in payload + bytes([sum(payload) & 255])
                    for n in (byte >> 4, byte & 15))
    return header + bytes([command, 0]) + nibbles + b"\xf7"


def patch(name=b"P01 test"):
    data = bytearray(92)
    data[0] = 1
    data[12] = 90
    data[68:76] = name
    data[76:84] = bytes([0x45, 2, 120, 0, 0, 1, 1, 7])
    data[91] = ord("%")
    return bytes(data)


def source(member, data):
    return SourcePreset(member, None, "fixtures", "Fixture author",
                        f"https://example.org/{member}", None, data)


class PrepareCommunityPresetsTests(unittest.TestCase):
    def test_strict_framing(self):
        body = patch()
        pattern = bytes([0xb0, 0x70, 0xb7, 0xd0]) + bytes(28)
        wire = frame(1, body, old=True) + frame(2, pattern)
        self.assertEqual(decode(wire), Dump(body, pattern))
        self.assertEqual(decode(wire).sequence_length, 2)
        for damaged in (wire[:-1], wire + b"\x00", wire + frame(1, body),
                        wire[:8] + b"\x10" + wire[9:], wire[:9] + b"\x02" + wire[10:]):
            with self.subTest(damaged=damaged):
                with self.assertRaises(ValueError):
                    decode(damaged)
        with self.assertRaisesRegex(ValueError, "missing patch"):
            decode(frame(2, pattern))

    def test_rights_gate_and_duplicates_across_sources(self):
        sequence = frame(2, bytes([0xb0, 0x70]) + bytes(30))
        first = frame(1, patch()) + sequence
        renamed = frame(1, patch(b"New name"), old=True) + sequence
        changed = frame(1, patch()) + frame(2, bytes([0xb1, 0x70]) + bytes(30))
        presets = [source("first.syx", first), source("alias.syx", renamed), source("change.syx", changed)]
        rows, candidates = inspect_presets(presets, {})
        self.assertTrue(all(row["conversion_status"] == "quarantined" for row in rows))
        self.assertEqual(candidates, [])
        self.assertEqual(rows[1]["decoded_duplicate_of"], f"{presets[0].url} (first.syx)")
        self.assertIsNone(rows[2]["decoded_duplicate_of"])

        rights = {"author": "Fixture author", "license": "CC0-1.0", "category": "Sequences",
                  "attribution": "Synthetic test fixture", "evidence_url": "https://example.org/fixture"}
        rows, candidates = inspect_presets(presets, {digest(renamed): rights, digest(changed): rights})
        self.assertEqual([row["conversion_status"] for row in rows], ["quarantined", "candidate", "candidate"])
        self.assertEqual(len(candidates), 2)
        self.assertNotEqual(candidates[0][0], candidates[1][0])

    def test_unsupported_features_are_reported(self):
        body = bytearray(patch())
        body[0] = 19
        body[25] = 135
        body[84] = 90
        issues = decode(frame(1, body)).supported_issues()
        self.assertTrue(any("user wavetable" in issue for issue in issues))
        self.assertTrue(any("clock division" in issue for issue in issues))
        self.assertTrue(any("board" in issue for issue in issues))
        self.assertTrue(any("missing pattern" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
