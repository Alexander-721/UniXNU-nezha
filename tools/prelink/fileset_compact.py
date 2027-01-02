"""Compact file storage using existing Mach-O zero-fill and absolute file offsets.

Virtual mappings, protection bits, code, symbols and pointer chains do not move.
Only redundant zero tails and gaps between root file mappings are omitted. The
ordinary DarwinBoot root-segment loader reconstructs those zeros in memory.
"""
import hashlib
import struct

from kc_image import Image

ALIGN = 0x4000
LINK_DATA = {0x1d, 0x1e, 0x26, 0x29, 0x2b, 0x2e, 0x80000033, 0x80000034}
NO_OFFSETS = {0x5, 0x1b, 0x24, 0x25, 0x2a, 0x2f, 0x30, 0x32}


def compact_fileset(raw):
    root = Image(raw)
    if root.kind != 12:
        raise ValueError('File compaction requires an MH_FILESET collection')
    images = [('root', root)] + [(name, Image(raw, at)) for name, (_, at) in root.entries.items()]
    mappings = [dict(s, keep=0, new=0) for s in root.segments if s['filesize']]
    for a, b in zip(sorted(mappings, key=lambda s: s['fileoff']),
                    sorted(mappings, key=lambda s: s['fileoff'])[1:]):
        if a['fileoff'] + a['filesize'] > b['fileoff']:
            raise ValueError('Overlapping root file mappings')

    def owner(offset, size=1):
        matches = [s for s in mappings if s['fileoff'] <= offset
                   and offset + size <= s['fileoff'] + s['filesize']]
        if len(matches) != 1 or offset < 0 or offset + size > len(raw):
            raise ValueError(f'No unique backed file mapping at {offset:#x}+{size:#x}')
        return matches[0]

    def require(offset, size):
        if size:
            s = owner(offset, size)
            s['keep'] = max(s['keep'], offset + size - s['fileoff'])

    def offset_fields(image):
        """(header field, width, old file offset, referenced byte count)."""
        for command, at, length in image.commands:
            if command == 0x19:
                if length < 72:
                    raise ValueError('Short segment command')
                count = struct.unpack_from('<I', raw, at + 64)[0]
                if 72 + count * 80 > length:
                    raise ValueError('Section table exceeds its command')
                for i in range(count):
                    sec = at + 72 + i * 80
                    size = struct.unpack_from('<Q', raw, sec + 40)[0]
                    off, rel, nr, flags = struct.unpack_from('<I4x3I', raw, sec + 48)
                    if flags & 0xff not in (1, 0xc, 0x12):
                        yield sec + 48, 4, off, size
                    yield sec + 56, 4, rel, nr * 8
            elif command == 0x2:
                sym, count, strings, size = struct.unpack_from('<4I', raw, at + 8)
                yield at + 8, 4, sym, count * 16
                yield at + 16, 4, strings, size
            elif command == 0xb:
                for index, unit in ((6, 8), (8, 56), (10, 4), (12, 4), (14, 8), (16, 8)):
                    off, count = struct.unpack_from('<II', raw, at + 8 + index * 4)
                    yield at + 8 + index * 4, 4, off, count * unit
            elif command in LINK_DATA:
                off, size = struct.unpack_from('<II', raw, at + 8)
                yield at + 8, 4, off, size
            elif command in (0x22, 0x80000022):
                for delta in range(8, 48, 8):
                    off, size = struct.unpack_from('<II', raw, at + delta)
                    yield at + delta, 4, off, size
            elif command == 0x80000035:
                off = struct.unpack_from('<Q', raw, at + 16)[0]
                yield at + 16, 8, off, 32
            elif command not in NO_OFFSETS:
                raise ValueError(f'Unreviewed load command {command:#x}; compaction refused')

    # Retain all explicit child file extents and metadata even if their bytes
    # happen to be zero. Only a root's redundant, unreferenced zero tail goes.
    fields = []
    for name, image in images:
        require(image.at, 32 + struct.unpack_from('<I', raw, image.at + 20)[0])
        if name != 'root':
            for s in image.segments:
                require(s['fileoff'], s['filesize'])
        for item in offset_fields(image):
            fields.append(item)
            require(item[2], item[3])
    old_fixups = root.fixups()
    for va in old_fixups:
        require(root.offset(va, 8), 8)
    for s in mappings:
        blob = raw[s['fileoff']:s['fileoff'] + s['filesize']]
        s['keep'] = max(s['keep'], len(blob.rstrip(b'\0')))
        s['keep'] = min(s['filesize'], (s['keep'] + 4095) & ~4095)
        assert not any(blob[s['keep']:])

    native = next((image for name, image in images if name == 'com.apple.kernel'), None)
    source_post = bool(native and any('_source_corecrypto14_bootstrap' in names
                                     for names in native.symbols().values()))
    post_prefix = 0
    if source_post:
        # Source POST locates native text by its file offset relative to the
        # in-memory Mach-O header. Keep that file prefix in place; later BSS
        # tails can still use ordinary zero-fill compaction. Do not change
        # code, the POST calculation or its independent final check below.
        base = next(s['va'] for s in native.segments if s['name'] == '__TEXT')
        post_prefix = native.at + 32
        for command, at, _ in native.commands:
            if command != 0x19:
                continue
            for i in range(struct.unpack_from('<I', raw, at + 64)[0]):
                sec = at + 72 + i * 80
                name, segment, va, size, off = struct.unpack_from('<16s16sQQI', raw, sec)
                if name.rstrip(b'\0') == b'__text' and segment.rstrip(b'\0') in (b'__TEXT', b'__TEXT_EXEC'):
                    if va - base != off - native.at:
                        raise ValueError('Input violates source POST header-relative text contract; compaction refused')
                    if native.offset(va, size) != off:
                        raise ValueError('Source POST section differs from its file mapping')
                    post_prefix = max(post_prefix, off + size)

    cursor = 0
    for s in sorted(mappings, key=lambda s: s['fileoff']):
        if not s['keep']:
            continue
        remainder = s['va'] % ALIGN
        s['new'] = ((cursor - remainder + ALIGN - 1) // ALIGN) * ALIGN + remainder
        if s['fileoff'] < post_prefix:
            if s['fileoff'] < cursor:
                raise ValueError('Source POST file prefix overlaps compact output')
            s['new'] = s['fileoff']
        cursor = s['new'] + s['keep']
    out = bytearray(cursor)
    for s in mappings:
        out[s['new']:s['new'] + s['keep']] = raw[s['fileoff']:s['fileoff'] + s['keep']]

    def relocated(offset, size=1):
        s = owner(offset, size)
        if offset + size > s['fileoff'] + s['keep']:
            raise ValueError('A referenced range was trimmed')
        return s['new'] + offset - s['fileoff']

    patches = []
    def patch(offset, width, value):
        old = int.from_bytes(raw[offset:offset + width], 'little')
        if old == value:
            return
        struct.pack_into('<Q' if width == 8 else '<I', out, relocated(offset, width), value)
        s = owner(offset, width)
        patches.append((s['va'] + offset - s['fileoff'], width, value))

    for name, image in images:
        for s in image.segments:
            at = s['command_offset']
            if name == 'root':
                planned = next((v for v in mappings if v['command_offset'] == at), None)
                patch(at + 40, 8, planned['new'] if planned and planned['keep'] else 0)
                patch(at + 48, 8, planned['keep'] if planned else 0)
            elif s['filesize']:
                patch(at + 40, 8, relocated(s['fileoff'], s['filesize']))
            elif s['fileoff']:
                patch(at + 40, 8, 0)
    for at, width, off, size in fields:
        patch(at, width, relocated(off, size) if size else 0)

    result = bytes(out)
    rebuilt = Image(result)
    if source_post:
        current = Image(result, rebuilt.entries['com.apple.kernel'][1])
        base = next(s['va'] for s in current.segments if s['name'] == '__TEXT')
        for command, at, _ in current.commands:
            if command != 0x19:
                continue
            for i in range(struct.unpack_from('<I', result, at + 64)[0]):
                sec = at + 72 + i * 80
                name, segment, va, _, off = struct.unpack_from('<16s16sQQI', result, sec)
                if name.rstrip(b'\0') == b'__text' and segment.rstrip(b'\0') in (b'__TEXT', b'__TEXT_EXEC'):
                    if va - base != off - current.at:
                        raise ValueError('Compaction violates source POST header-relative text contract; do not bypass integrity checks')
    if rebuilt.fixups() != old_fixups:
        raise ValueError('Pointer chains changed during file compaction')
    if set(rebuilt.entries) != set(root.entries):
        raise ValueError('Fileset membership changed')
    for name, image in images[1:]:
        current = Image(result, rebuilt.entries[name][1])
        if current.symbols() != image.symbols() or current.function_starts() != image.function_starts():
            raise ValueError('Symbol/function addresses changed')

    # Emulate the existing loader: zero VM size, copy file size. Every changed
    # memory byte must be one of the explicit file-offset/size header fields.
    for old, new in zip(root.segments, rebuilt.segments):
        if (old['name'], old['va'], old['size']) != (new['name'], new['va'], new['size']):
            raise ValueError('Virtual root mapping changed')
        for delta in (56, 60):
            if raw[old['command_offset'] + delta:old['command_offset'] + delta + 4] != \
                    result[new['command_offset'] + delta:new['command_offset'] + delta + 4]:
                raise ValueError('Root protection changed')
        before = bytearray(raw[old['fileoff']:old['fileoff'] + old['filesize']])
        before.extend(bytes(old['size'] - len(before)))
        after = bytearray(result[new['fileoff']:new['fileoff'] + new['filesize']])
        after.extend(bytes(new['size'] - len(after)))
        for va, width, value in patches:
            if old['va'] <= va and va + width <= old['va'] + old['size']:
                before[va - old['va']:va - old['va'] + width] = value.to_bytes(width, 'little')
        if before != after:
            raise ValueError('Loaded memory differs beyond declared header fields')
    return result, dict(input_sha256=hashlib.sha256(raw).hexdigest(),
                        output_sha256=hashlib.sha256(result).hexdigest(),
                        input_bytes=len(raw), output_bytes=len(result),
                        saved_bytes=len(raw) - len(result), metadata_fields_changed=len(patches),
                        virtual_mappings_unchanged=True, loaded_memory_equivalent=True,
                        symbols_and_function_addresses_unchanged=True, pointer_chains_unchanged=True,
                        source_post_file_prefix_bytes=post_prefix,
                        source_post_header_relative_text_preserved=source_post,
                        runtime_qualified=False,
                        roots=[{k: s[k] for k in ('name', 'fileoff', 'filesize', 'new', 'keep')} for s in mappings])
