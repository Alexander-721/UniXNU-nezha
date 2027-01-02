"""File-only compaction must reconstruct the same runtime memory."""
import struct
import unittest

from fileset_compact import compact_fileset
from kc_image import Image
from test_fileset_emit import collection_fixture


def post_collection_fixture(source_post=True, bad_text_offset=False):
    """Small real Mach-O collection with a POST-sensitive native text prefix.

    Its late DATA mapping contains backed bytes plus a large root zero tail.
    Compacting earlier gaps changes header-relative text unless preserved.
    """
    base = 0xfffffff007004000

    def segment(name, delta, size, off, backed, text=False):
        command = bytearray(struct.pack('<II16sQQQQiiII', 0x19,
            152 if text else 72, name.encode(), base + delta, size, off,
            backed, 7, 5 if text else 3, int(text), 0))
        if text:
            section_delta = delta + (0x4000 if bad_text_offset else 0)
            command += struct.pack('<16s16sQQIIIIIIII', b'__text', name.encode(),
                base + section_delta, 16, off, 2, 0, 0, 0x80000400, 0, 0, 0)
        return bytes(command)

    def header(kind, commands):
        return struct.pack('<8I', 0xfeedfacf, 0x100000c, 2, kind,
                           len(commands), sum(map(len, commands)), 0, 0) + b''.join(commands)

    entry = struct.pack('<IIQQII', 0x80000035, 64, base + 0x9000,
                        0x9000, 32, 0) + b'com.apple.kernel\0'.ljust(32, b'\0')
    root = header(12, [segment('__TEXT', 0, 0x1000, 0, 0x1000),
        segment('__PRELINK_TEXT', 0x8000, 0x10000, 0x8000, 0x10000),
        segment('__TEXT_EXEC', 0x20000, 0x8000, 0x20000, 0x8000),
        segment('__DATA', 0x30000, 0x20000, 0x30000, 0x20000), entry])
    name = b'_source_corecrypto14_bootstrap' if source_post else b'_ordinary_kernel_symbol'
    strings = b'\0' + name + b'\0'
    native = header(2, [segment('__TEXT', 0x9000, 0x1000, 0x9000, 0x1000),
        segment('__TEXT_EXEC', 0x21000, 0x1000, 0x21000, 0x1000, True),
        segment('__DATA', 0x30000, 0x20000, 0x30000, 0x1000),
        struct.pack('<6I', 0x2, 24, 0x9200, 1, 0x9300, len(strings))])
    assert len(native) < 0x200
    raw = bytearray(0x50000)
    raw[:len(root)] = root
    raw[0x9000:0x9000 + len(native)] = native
    raw[0x9200:0x9210] = struct.pack('<IBBHQ', 1, 0x0f, 1, 0, base + 0x21000)
    raw[0x9300:0x9300 + len(strings)] = strings
    raw[0x21000:0x21010] = struct.pack('<4I', 0xd503245f, 0xd503201f, 0xd503201f, 0xd65f03c0)
    return bytes(raw)


class CompactTests(unittest.TestCase):
    def test_post_text_prefix_is_kept_and_late_zero_tail_still_compacts(self):
        raw = post_collection_fixture()
        compact, report = compact_fileset(raw)
        self.assertLess(len(compact), len(raw) - 0x10000)
        self.assertTrue(report['loaded_memory_equivalent'])
        original, rebuilt = Image(raw), Image(compact)
        self.assertEqual(rebuilt.entries['com.apple.kernel'][1], 0x9000)
        native = Image(compact, rebuilt.entries['com.apple.kernel'][1])
        section = next(s for s in native.sections if s['name'] == '__text')
        self.assertEqual(section['va'] - native.base,
                         native.offset(section['va'], section['size']) - native.at)
        self.assertEqual(native.symbols(), Image(raw, 0x9000).symbols())
        for old, new in zip(original.segments[:3], rebuilt.segments[:3]):
            self.assertEqual(old['fileoff'], new['fileoff'])

    def test_invalid_source_post_input_is_not_repaired_or_bypassed(self):
        with self.assertRaisesRegex(ValueError, 'POST header-relative text contract'):
            compact_fileset(post_collection_fixture(bad_text_offset=True))

    def test_without_source_post_the_original_compaction_policy_stays(self):
        raw = post_collection_fixture(source_post=False)
        compact, report = compact_fileset(raw)
        self.assertLess(Image(compact).entries['com.apple.kernel'][1], 0x9000)
        self.assertTrue(report['loaded_memory_equivalent'])

    def test_zero_tail_omitted_without_changing_virtual_mapping(self):
        original = collection_fixture()
        compact, report = compact_fileset(original.data)
        self.assertLess(len(compact), len(original.data))
        self.assertTrue(report['loaded_memory_equivalent'])
        self.assertEqual(Image(compact).entries, original.entries)
        self.assertEqual([(s['va'], s['size']) for s in Image(compact).segments],
                         [(s['va'], s['size']) for s in original.segments])

    def test_live_child_file_bytes_are_not_trimmed_as_zero(self):
        original = collection_fixture()
        compact, _ = compact_fileset(original.data)
        child = Image(compact, Image(compact).entries['b'][1])
        self.assertEqual(child.segments[0]['filesize'], 0x1000)
        self.assertEqual(len(child.read(child.base, 0x1000)), 0x1000)

    def test_nonzero_tail_is_retained(self):
        raw = bytearray(collection_fixture().data)
        raw[-1] = 0x5a
        compact, _ = compact_fileset(bytes(raw))
        self.assertEqual(compact[-1], 0x5a)

    def test_unknown_command_is_rejected(self):
        raw = bytearray(collection_fixture().data)
        struct.pack_into('<I', raw, 32 + 2 * 72, 0x31)
        with self.assertRaisesRegex(ValueError, 'Unreviewed load command'):
            compact_fileset(bytes(raw))

    def test_unbacked_metadata_is_rejected(self):
        raw = bytearray(collection_fixture().data)
        # Reinterpret a complete command as a linkedit-data record beyond EOF.
        struct.pack_into('<III', raw, 32 + 2 * 72, 0x26, 72, len(raw) + 16)
        struct.pack_into('<I', raw, 44 + 2 * 72, 32)
        with self.assertRaisesRegex(ValueError, 'No unique backed file mapping'):
            compact_fileset(bytes(raw))


if __name__ == '__main__':
    unittest.main()
