"""Real Mach-O header fixtures for separate native mappings and XNU markers."""
import struct
import unittest

from fileset_layout import Layout, PAGE
from fileset_segmented import SegmentedEmit
from kc_image import Image

BASE = 0xfffffff007004000


def segment(name, address, fileoff, size, protection=3, filesize=None):
    return struct.pack('<II16sQQQQIIII', 0x19, 72, name.encode(), address, size,
                       fileoff, size if filesize is None else filesize,
                       protection, protection, 0, 0)


def header(commands, kind):
    return struct.pack('<8I', 0xfeedfacf, 0x100000c, 2, kind, len(commands),
                       sum(map(len, commands)), 0, 0) + b''.join(commands)


def fixture(const_prefix=PAGE, data_prefix=PAGE, large=True):
    roots = [('__TEXT', 0, 1), ('__PRELINK_TEXT', 1, 4),
             ('__DATA_CONST', 5, 4), ('__TEXT_EXEC', 9, 4),
             ('__DATA', 13, 4), ('__LINKEDIT', 17, 1), ('__PRELINK_INFO', 18, 1)]
    commands = [segment(name, BASE+at*PAGE, at*PAGE, size*PAGE) for name, at, size in roots]
    child_at = 4*PAGE
    child = [segment('__TEXT', BASE+child_at, child_at, PAGE, 1),
             segment('__DATA_CONST', BASE+5*PAGE+const_prefix, 5*PAGE+const_prefix, PAGE, 3),
             segment('__TEXT_EXEC', BASE+9*PAGE, 9*PAGE, PAGE, 5),
             segment('__DATA', BASE+13*PAGE+data_prefix, 13*PAGE+data_prefix, PAGE, 3)]
    entry = struct.pack('<IIQQII', 0x80000035, 40, BASE+child_at, child_at, 32, 0)+b'kext\0\0\0\0'
    commands.append(entry)
    blob = bytearray(19*PAGE)
    child_header = header(child, 2)
    blob[child_at:child_at+len(child_header)] = child_header
    root_header = header(commands, 12)
    blob[:len(root_header)] = root_header
    cache = Image(bytes(blob))

    native_base = 0xfffffff020000000
    names = [('__TEXT', PAGE), ('__DATA_CONST', PAGE), ('__LASTDATA_CONST', PAGE),
             ('__TEXT_EXEC', PAGE), ('__KLD', PAGE), ('__LAST', 0),
             ('__DATA', 3*PAGE if large else PAGE), ('__PRELINK_DATA', 0),
             ('__LINKINFO', PAGE), ('__LINKEDIT', PAGE), ('__KLDDATA', PAGE), ('__BOOTDATA', PAGE)]
    native_commands = []
    cursor = 0
    for name, size in names:
        protection = 5 if name in ('__TEXT_EXEC', '__KLD') else 3
        native_commands.append(segment(name, native_base+cursor, cursor, size, protection))
        cursor += size
    thread = bytearray(288)
    struct.pack_into('<II', thread, 0, 5, len(thread))
    struct.pack_into('<Q', thread, 272, native_base+3*PAGE)
    native_commands.append(thread)
    native_blob = bytearray(cursor)
    native_header = header(native_commands, 2)
    native_blob[:len(native_header)] = native_header
    native = Image(bytes(native_blob))
    # These fixtures test capacity/headers. Chain and split records have their
    # own real-byte fixtures; no artificial rebinding algorithm is introduced.
    cache.fixups = native.fixups = lambda: {}
    native.function_starts = lambda: []
    return cache, native


class CapacityTests(unittest.TestCase):
    def test_large_data_and_constants_keep_kext_ranges_and_permanent_storage(self):
        cache, native = fixture()
        original = cache.data
        layout = Layout(cache, native, {'kext'})
        self.assertEqual(layout.separate_native,
                         [('__DATA_CONST', '__NATIVE_CONST'), ('__DATA', '__NATIVE_DATA')])
        self.assertEqual(layout.placements['__LASTDATA_CONST'], BASE+5*PAGE)
        self.assertEqual(layout.placements['__PRELINK_DATA'], BASE+13*PAGE)
        self.assertEqual(layout.segment('__PRELINK_DATA')['size'], 0)
        self.assertLessEqual(layout.end('__LASTDATA_CONST'), BASE+6*PAGE)
        self.assertGreater(layout.placements['__DATA'], BASE+19*PAGE)
        self.assertEqual(layout.roots['__NATIVE_DATA']['size'], 3*PAGE)
        self.assertEqual(layout.roots['__NATIVE_DATA']['native_source'], '__DATA')
        self.assertEqual(layout.roots['__NATIVE_CONST']['native_source'], '__DATA_CONST')
        self.assertLessEqual(layout.end('__DATA'), layout.placements['__BOOTDATA'])
        self.assertEqual(cache.data, original)
        layout.validate()

    def test_small_existing_layout_stays_in_original_prefixes(self):
        cache, native = fixture(const_prefix=3*PAGE, data_prefix=2*PAGE, large=False)
        layout = Layout(cache, native, {'kext'})
        self.assertEqual(layout.separate_native, [])
        self.assertEqual(layout.placements['__DATA_CONST'], BASE+5*PAGE)
        self.assertEqual(layout.placements['__LASTDATA_CONST'], BASE+6*PAGE)
        self.assertEqual(layout.placements['__DATA'], BASE+13*PAGE)
        self.assertEqual(layout.placements['__PRELINK_DATA'], BASE+14*PAGE)
        self.assertNotIn('__NATIVE_DATA', layout.roots)

    def test_no_marker_space_and_nonempty_rw_marker_are_refused(self):
        cache, native = fixture(const_prefix=0)
        with self.assertRaisesRegex(ValueError, 'LASTDATA_CONST marker'):
            Layout(cache, native, {'kext'})
        cache, native = fixture()
        next(s for s in native.segments if s['name'] == '__PRELINK_DATA')['size'] = PAGE
        with self.assertRaisesRegex(ValueError, 'empty native PRELINK_DATA'):
            Layout(cache, native, {'kext'})

    def test_overlap_and_bad_markers_still_fail_after_capacity_fallback(self):
        cache, native = fixture()
        layout = Layout(cache, native, {'kext'})
        layout.placements['__DATA'] = BASE+14*PAGE
        with self.assertRaisesRegex(ValueError, 'overlaps a retained segment'):
            layout.validate()
        layout = Layout(cache, native, {'kext'})
        layout.placements['__PRELINK_DATA'] = BASE+15*PAGE
        with self.assertRaisesRegex(ValueError, 'PRELINK_DATA does not precede'):
            layout.validate()
        layout = Layout(cache, native, {'kext'})
        layout.placements['__LASTDATA_CONST'] = BASE+18*PAGE
        with self.assertRaises(ValueError):
            layout.validate()

    def test_real_root_header_serializes_aliases_with_native_protections(self):
        cache, native = fixture()
        layout = Layout(cache, native, {'kext'})
        emitter = SegmentedEmit.__new__(SegmentedEmit)
        emitter.cache, emitter.native, emitter.layout = cache, native, layout
        emitter.data = bytearray(cache.data)+bytes(layout.size-len(cache.data))
        emitter.fileoff = layout.placements['__TEXT']-cache.base
        emitter.closure, emitter.report = {'kext'}, {}
        emitter.patch_headers()
        parsed = Image(bytes(emitter.data))
        for alias, source_name in [('__NATIVE_CONST', '__DATA_CONST'), ('__NATIVE_DATA', '__DATA')]:
            root = next(s for s in parsed.segments if s['name'] == alias)
            self.assertEqual(root['va'], layout.placements[source_name])
            self.assertEqual(root['size'], layout.segment(source_name)['size'])
            actual = struct.unpack_from('<II', parsed.data, root['command_offset']+56)
            source = layout.segment(source_name)
            expected = struct.unpack_from('<II', native.data, source['command_offset']+56)
            self.assertEqual(actual, expected)
            self.assertEqual(actual[1] & 4, 0)  # no execute permission for these mappings
        self.assertEqual(parsed.entries['kext'], cache.entries['kext'])


if __name__ == '__main__':
    unittest.main()
