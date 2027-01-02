#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pack Xiaomi 17 Ultra (nezha) stock camera.ko CSIPHY tables and QTI Chromatix V6.0.7
sensormodule binaries into kernel firmware sections:
  - __DATA_CONST,__nezcam (128 KiB N27CAM04: OVX10500U main wide + CSIPHY0 8 Gbps)
  - __DATA_CONST,__nezaux (192 KiB 3x64 KiB NZP1: front OV50M, ultrawide S5KJN5, tele S5KHPE)

Uses a self-contained pure-Python ELF64 AArch64 reader (no llvm-readobj required) and
validates register/table layouts dynamically so any stock HyperOS camera.ko revision works.
"""
import argparse
import hashlib
import struct
from collections import Counter
from pathlib import Path

CAM_CAPACITY = 128 * 1024
AUX_SLOT_BYTES = 64 * 1024
AUX_CAPACITY = 3 * AUX_SLOT_BYTES

CHROMATIX_MAGIC = b"QTI Chromatix Header"
POWER_NAMES = (
    "MCLK", "VANA", "VDIG", "VIO", "VAF", "VAF_PWDM", "CUSTOM_REG1", "CUSTOM_REG2",
    "RESET", "STANDBY", "CUSTOM_GPIO1", "CUSTOM_GPIO2", "VANA1", "CUSTOM_REG3",
)
OPERATIONS = ("WRITE", "WRITE_BURST", "WRITE_SEQUENTIAL", "READ", "POLL")


def require(cond, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def u32(buf, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


# ---------------------------------------------------------------------------
# Pure-Python ELF64 AArch64 CSIPHY table extractor (camera.ko)
# ---------------------------------------------------------------------------
class Elf64CameraModule:
    def __init__(self, path: Path):
        self.data = path.read_bytes()
        self.sha256 = hashlib.sha256(self.data).hexdigest()
        require(self.data[:6] == b"\x7fELF\x02\x01", f"{path}: expected little-endian ELF64")
        e_machine = struct.unpack_from("<H", self.data, 18)[0]
        require(e_machine == 183, f"{path}: expected EM_AARCH64 (183), got {e_machine}")

        e_shoff = struct.unpack_from("<Q", self.data, 40)[0]
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", self.data, 58)
        self.sections = []
        for i in range(e_shnum):
            off = e_shoff + i * e_shentsize
            sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize = (
                struct.unpack_from("<IIQQQQIIQQ", self.data, off)
            )
            self.sections.append({
                "index": i, "name_off": sh_name, "type": sh_type, "flags": sh_flags,
                "addr": sh_addr, "offset": sh_offset, "size": sh_size,
                "link": sh_link, "info": sh_info, "entsize": sh_entsize,
            })

        # Parse SHT_SYMTAB (type 2)
        symtab = next((s for s in self.sections if s["type"] == 2), None)
        require(symtab is not None, f"{path}: missing SHT_SYMTAB")
        strtab = self.sections[symtab["link"]]
        str_bytes = self.data[strtab["offset"] : strtab["offset"] + strtab["size"]]

        self.symbols = []
        self.named: dict[str, dict] = {}
        self.by_sec_val: dict[tuple[int, int], list[dict]] = {}
        entsize = symtab["entsize"] or 24
        count = symtab["size"] // entsize
        for idx in range(count):
            so = symtab["offset"] + idx * entsize
            st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", self.data, so)
            end = str_bytes.find(b"\x00", st_name)
            name = str_bytes[st_name:end].decode("ascii", "replace") if st_name < len(str_bytes) else ""
            sym = {"index": idx, "name": name, "shndx": st_shndx, "value": st_value, "size": st_size}
            self.symbols.append(sym)
            if st_size > 0 and name:
                self.named[name] = sym
                self.by_sec_val.setdefault((st_shndx, st_value), []).append(sym)

        # Parse SHT_RELA (type 4) for R_AARCH64_ABS64 (257)
        self.relas: dict[tuple[int, int], tuple[dict, int]] = {}
        for sec in self.sections:
            if sec["type"] != 4:
                continue
            target_shndx = sec["info"]
            start, size = sec["offset"], sec["size"]
            for r_offset, r_info, r_addend in struct.iter_unpack("<QQq", self.data[start : start + size]):
                if (r_info & 0xFFFFFFFF) == 257:
                    self.relas[(target_shndx, r_offset)] = (self.symbols[r_info >> 32], r_addend)

    def sym_bytes(self, sym: dict) -> bytes:
        sec = self.sections[sym["shndx"]]
        at = sec["offset"] + sym["value"]
        return self.data[at : at + sym["size"]]

    def deref(self, sym: dict, offset: int) -> dict:
        target, addend = self.relas[(sym["shndx"], sym["value"] + offset)]
        addr = target["value"] + addend
        cands = self.by_sec_val.get((target["shndx"], addr), [])
        require(len(cands) == 1, f"Relocated pointer in {sym['name']}+{offset} did not resolve uniquely ({len(cands)})")
        return cands[0]

    def read_regs(self, sym: dict) -> dict:
        raw = self.sym_bytes(sym)
        require(len(raw) % 16 == 0, f"Invalid register table length in {sym['name']}")
        regs = []
        for off, val, delay, kind in struct.iter_unpack("<IIII", raw):
            require(off < 0x2000 and (off % 4) == 0 and val <= 0xFF and delay <= 1000000,
                    f"Out-of-range CSIPHY register entry in {sym['name']}")
            regs.append({"offset": off, "value": val, "delay_us": delay, "kind": kind})
        return {"symbol": sym["name"], "sha256": hashlib.sha256(raw).hexdigest(), "raw": raw, "registers": regs}

    def extract_csiphy(self, control_name: str, data_rate: int) -> dict:
        ctrl = self.named[control_name]
        require(ctrl["size"] == 128, f"{control_name}: unexpected control table size {ctrl['size']}")
        out = {
            "source_sha256": self.sha256,
            "control": control_name,
            "requested_data_rate": data_rate,
            "lane_offsets": struct.unpack_from("<8I", self.sym_bytes(ctrl), 0x50),
        }
        for key, off in (
            ("common", 8), ("irq", 16), ("reset_enter", 24), ("reset_exit", 32),
            ("lane_enable", 40), ("dphy", 56), ("cphy", 64), ("dphy_clock", 72),
        ):
            out[key] = self.read_regs(self.deref(ctrl, off))

        delta = self.deref(ctrl, 120)
        count = struct.unpack_from("<Q", self.sym_bytes(delta))[0]
        profiles = self.deref(delta, 8)
        require(count > 0 and profiles["size"] == count * 416, "Unexpected CSIPHY data-rate array size")
        records = self.sym_bytes(profiles)

        selected = None
        for idx in range(count):
            at = idx * 416
            flags, rate, reg_count = struct.unpack_from("<3Q", records, at)
            if selected is None and flags == 0 and rate >= data_rate:
                sym = self.deref(profiles, at + 224)
                require(sym["size"] == reg_count * 16, "CSIPHY rate table size mismatch")
                selected = self.read_regs(sym)
                selected["max_data_rate"] = rate
                common_count = struct.unpack_from("<Q", records, at + 216)[0]
                if common_count:
                    selected["common"] = self.read_regs(self.deref(profiles, at + 24))
        require(selected is not None, f"No CSIPHY rate profile covers {data_rate} bps in {control_name}")
        out["selected"] = selected
        return out


# ---------------------------------------------------------------------------
# QTI Chromatix Parameter Parser V6.0.7 StockModule reader
# ---------------------------------------------------------------------------
class StockModule:
    def __init__(self, path: Path):
        binary = path.read_bytes()
        self.sha256 = hashlib.sha256(binary).hexdigest()
        require(len(binary) >= 0xD8 and binary.startswith(CHROMATIX_MAGIC) and u32(binary, 0x98) == 5,
                f"{path}: unexpected Chromatix header")
        require(binary[0x28:0x40].startswith(b"Parameter Parser V6.0.7") and u32(binary, 0x1C) == len(binary) - 8,
                f"{path}: unexpected Parameter Parser version or length")
        self.name = binary[0x58:0x98].split(b"\x00", 1)[0].decode("ascii")
        sections = list(struct.iter_unpack("<III", binary[0x9C:0xD8]))
        require(sections[0] == (0, 0xA8, 4) and [x[0] for x in sections[1:]] == [0, 3, 2, 1],
                f"{path}: unexpected section table")
        _, start, size = sections[2]
        self.symbols = list(struct.iter_unpack("<III", binary[start : start + size]))
        _, start, size = sections[4]
        self.data = memoryview(binary)[start : start + size]

    def symbol(self, index: int):
        offset, size, _ = self.symbols[index]
        return self.data[offset : offset + size]

    def board(self) -> dict:
        slave, addr_size, data_size, reg, expected, mask, speed = struct.unpack_from("<7I", self.data, 0x6C)
        powers, assignments = [], []
        for index, (_, length, alias) in enumerate(self.symbols[:80]):
            if index != alias:
                continue
            d = self.symbol(index)
            if length == 2 and index + 1 < len(self.symbols) and bytes(self.symbol(index + 1)) == b"\x00":
                lane_assign = struct.unpack_from("<H", d)[0]
                if lane_assign in (0x210, 0x3210):
                    assignments.append(lane_assign)
            if 128 <= length <= 224 and length % 16 == 0:
                recs = list(struct.iter_unpack("<IIII", d))
                if all(sz == 12 and k < len(POWER_NAMES) and dly <= 100 for sz, k, _, dly in recs):
                    powers.append([{"type": POWER_NAMES[k], "value": v, "delay_ms": dly} for _, k, v, dly in recs])
        require(len(assignments) == 1 and len(powers) == 2, f"{self.name}: could not decode board power/CSI table")
        require(Counter(x["type"] for x in powers[0]) == Counter(x["type"] for x in powers[1]), f"{self.name}: power mismatch")
        return {
            "slave_7bit": slave >> 1, "address_bytes": addr_size, "data_bytes": data_size,
            "id_register": reg, "expected_id": expected, "mask": mask,
            "i2c_speed_index": speed, "csi_lane_assign": assignments[0],
            "power_up": powers[0], "power_down": powers[1],
        }

    def streams(self, index: int, count: int):
        rows = self.symbol(index)
        require(1 <= count <= 4 and len(rows) == count * 89, "Unexpected CSI stream table size")
        for off in range(0, len(rows), 89):
            size, vc_shape, vc_id = struct.unpack_from("<III", rows, off)
            require(size == 85 and vc_shape in (1, 2) and u32(rows, off + 13) == 16, "Unexpected CSI stream record")
            vc = u32(self.symbol(vc_id), 0)
            dt = rows[off + 12]
            x, y, w, h, bits, kind = struct.unpack_from("<6I", rows, off + 17)
            yield {"vc": vc, "data_type": dt, "x": x, "y": y, "width": w, "height": h, "bits": bits, "type": kind}

    def settings(self, index: int):
        for rec in struct.iter_unpack("<15I", self.symbol(index)):
            size, reg, cnt, data_id, ab, db, op, delay_id = (
                rec[0], rec[7], rec[8], rec[9], rec[10], rec[11], rec[12], rec[14]
            )
            require(size == 56 and op < len(OPERATIONS), "Unexpected sensor register operation")
            values = [v for (v,) in struct.iter_unpack("<I", self.symbol(data_id))]
            yield {
                "register": reg, "operation": OPERATIONS[op], "address_bytes": ab,
                "data_bytes": db, "delay_us": u32(self.symbol(delay_id), 0), "values": values,
            }

    def modes(self) -> list[dict]:
        tables = []
        for index, (_, length, alias) in enumerate(self.symbols[:160]):
            if index != alias or length < 484:
                continue
            table = self.symbol(index)
            off, modes = 0, []
            try:
                while off < length:
                    sz = u32(table, off) + 4
                    require(400 <= sz <= 640 and off + sz <= length, "mode length")
                    rec = table[off : off + sz]
                    shape, scnt, sid = struct.unpack_from("<III", rec, 32)
                    require(shape == 8, "stream shape")
                    streams = list(self.streams(sid, scnt))
                    lanes = u32(rec, 104)
                    settle, three_phase = struct.unpack_from("<II", rec, 132)
                    fps = struct.unpack_from("<d", rec, 80)[0]
                    pclk = u32(rec, 68)
                    require(1 <= lanes <= 4 and three_phase in (0, 1) and 1 <= fps <= 1000, "mode fields")
                    shape, st_cnt, st_id = struct.unpack_from("<III", rec, 148)
                    st_bytes = self.symbol(st_id)
                    require(shape == 8 and len(st_bytes) == st_cnt * 60 and st_cnt > 0 and u32(st_bytes, 0) == 56, "settings")
                    adj = {}
                    for nm, pos in (("pre_resolution", 160), ("post_resolution", 168)):
                        pres, desc = struct.unpack_from("<II", rec, pos)
                        require(pres in (0, 1), "adj flag")
                        cnt, tgt = 0, None
                        if pres:
                            sh, cnt, tgt = struct.unpack("<III", self.symbol(desc))
                            require(sh == 8 and cnt > 0 and len(self.symbol(tgt)) == cnt * 60, "adj array")
                        adj[nm + "_settings_symbol"] = tgt
                        adj[nm + "_settings_count"] = cnt
                    fcnt, fsym = struct.unpack_from("<II", rec, 320)
                    mipi_flags = 0
                    for (fl,) in struct.iter_unpack("<I", self.symbol(fsym)):
                        mipi_flags |= 1 << fl
                    modes.append({
                        "index": len(modes), "fps": fps, "lanes": lanes, "c_phy": bool(three_phase),
                        "settle_ns": settle, "output_pixel_clock_hz": pclk,
                        "data_rate_bps": pclk * streams[0]["bits"] // lanes,
                        "streams": streams, "settings_symbol": st_id, "settings_count": st_cnt,
                        "mipi_flags": mipi_flags, **adj,
                    })
                    off += sz
            except (ValueError, struct.error):
                continue
            if modes:
                tables.append(modes)
        require(len(tables) == 1, f"{self.name}: could not identify unique mode array")
        return tables[0]

    def initialization(self) -> list[dict]:
        root = self.data[0x20 : 0x24 + u32(self.data, 0x20)]
        res = []
        for off in range(4, len(root) - 8, 4):
            pres, idx = struct.unpack_from("<II", root, off)
            if pres != 1 or idx >= len(self.symbols) or len(self.symbol(idx)) != 24:
                continue
            rec = struct.unpack_from("<6I", self.symbol(idx))
            if rec[0] != 20 or rec[5] >= len(self.symbols):
                continue
            if rec[3] == 8:
                sh, cnt, tgt = rec[3:]
            elif rec[4] == 1 and len(self.symbol(rec[5])) == 12:
                sh, cnt, tgt = struct.unpack_from("<III", self.symbol(rec[5]))
            else:
                continue
            if sh == 8 and cnt > 0 and tgt < len(self.symbols) and len(self.symbol(tgt)) == cnt * 60:
                res.append({"header_value": rec[1], "settings_symbol": tgt, "settings": list(self.settings(tgt))})
        require(res, f"{self.name}: no initialization records found")
        return res

    def ovx_module_selection(self) -> list[dict]:
        names = [i for i, (_, sz, alias) in enumerate(self.symbols) if i == alias and sz == 14 and self.symbol(i) == b"sensorVersion\x00"]
        require(len(names) == 1 and names[0] >= 4, "Missing OVX sensorVersion selector")
        groups = list(struct.iter_unpack("<6I", self.symbol(names[0] - 4)))
        def cstr(idx, sz):
            return bytes(self.symbol(idx)[:-1]).decode("ascii")
        out = []
        for _, cnt, cid, _, _, _ in groups:
            conds = []
            for _, ksz, kid, vsz, vid, *_ in struct.iter_unpack("<11I", self.symbol(cid)):
                conds.append({"field": cstr(kid, ksz), "predicate": cstr(vid, vsz)})
            out.append({"conditions": conds})
        return out


# ---------------------------------------------------------------------------
# __nezcam (128 KiB N27CAM04) builder
# ---------------------------------------------------------------------------
def _ovx_init(mod: StockModule) -> list[dict]:
    seqs = [
        g["settings"] for g in mod.initialization()
        if g["settings"] and all(e["operation"] in ("WRITE", "WRITE_BURST") for e in g["settings"])
    ]
    require(len(seqs) == 1 and seqs[0][0]["register"] == 0x103 and seqs[0][0]["values"] == [1], "Ambiguous OVX init")
    return seqs[0]


def _ovx_mode_program(mod: StockModule, mode: dict) -> list[dict]:
    prog = []
    for key in ("pre_resolution_settings_symbol", "settings_symbol", "post_resolution_settings_symbol"):
        if mode[key] is not None:
            prog.extend(mod.settings(mode[key]))
    return prog


def _ovx_selector(mod: StockModule) -> tuple[int, str]:
    conds = {e["field"]: e["predicate"] for e in mod.ovx_module_selection()[0]["conditions"]}
    return int(conds["vendorId"], 16), conds["sensorVersion"]


def build_nezcam(camera_dir: Path, ko: Elf64CameraModule) -> bytes:
    semco = StockModule(camera_dir / "com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin")
    semco_as1 = StockModule(camera_dir / "com.qti.sensormodule.nezha_semco_ovx10500u_wide_as1_i.bin")
    ofilm = StockModule(camera_dir / "com.qti.sensormodule.nezha_ofilm_ovx10500u_wide_ii.bin")
    ofilm_as1 = StockModule(camera_dir / "com.qti.sensormodule.nezha_ofilm_ovx10500u_wide_as1_ii.bin")

    board = semco.board()
    mode = semco.modes()[1]
    stream = mode["streams"][0]
    init_seq = _ovx_init(semco)
    alt_init_seq = _ovx_init(semco_as1)
    mode_seq = _ovx_mode_program(semco, mode)

    require(_ovx_init(ofilm) == init_seq and _ovx_init(ofilm_as1) == alt_init_seq, "OFILM init diverges from SEMCO")
    sel0, sel1 = _ovx_selector(semco), _ovx_selector(semco_as1)
    require(sel0[0] == sel1[0], "Paired OVX vendor mismatch")

    phy = ko.extract_csiphy("ctrl_reg_2_4_0_1", mode["data_rate_bps"])
    require("common" not in phy["selected"], "Unexpected rate-specific common table")

    version = 4
    header_len = 308
    pack = bytearray(header_len)
    pack[0:8] = b"N27CAM04"
    struct.pack_into(
        "<8IQ", pack, 8,
        version, 0, board["expected_id"], stream["width"], stream["height"],
        stream["bits"], board["csi_lane_assign"], mode["settle_ns"],
        mode["data_rate_bps"],
    )
    struct.pack_into(
        "<6I", pack, 104,
        1, 1 if mode["c_phy"] else 0,
        phy["lane_offsets"][1], phy["lane_offsets"][3], phy["lane_offsets"][5],
        stream["data_type"],
    )
    pack[128:160] = bytes.fromhex(semco.sha256)
    pack[160:192] = bytes.fromhex(phy["source_sha256"])
    struct.pack_into("<II", pack, 200, sel0[0], 0x41)
    pack[208:240] = bytes.fromhex(semco_as1.sha256)
    pack[240:272] = bytes.fromhex(ofilm.sha256)
    pack[272:304] = bytes.fromhex(ofilm_as1.sha256)
    struct.pack_into("<I", pack, 304, mode["mipi_flags"])

    pending_bursts = []
    for table_idx, seq in enumerate((init_seq, mode_seq, alt_init_seq)):
        hdr_off = 192 if table_idx == 2 else 48 + table_idx * 8
        struct.pack_into("<II", pack, hdr_off, len(pack), len(seq))
        for entry in seq:
            vals = entry["values"]
            delay_ms = (entry["delay_us"] + 999) // 1000
            if entry["operation"] == "WRITE":
                pack += struct.pack("<HBBIII", entry["register"], vals[0], 0, delay_ms, 0, 0)
            else:
                pending_bursts.append((len(pack), bytes(vals)))
                pack += struct.pack("<HBBIII", entry["register"], 0, 1, delay_ms, 0, len(vals))

    for table_idx, key in enumerate(("common", "reset_enter", "reset_exit", "cphy", "selected")):
        src = phy[key]
        struct.pack_into("<II", pack, 64 + table_idx * 8, len(pack), len(src["registers"]))
        pack += src["raw"]

    for at, data in pending_bursts:
        struct.pack_into("<I", pack, at + 8, len(pack))
        pack += data
        pack += bytes((-len(pack)) % 4)

    used = len(pack)
    require(used <= CAM_CAPACITY, f"__nezcam ({used} B) exceeds {CAM_CAPACITY} B")
    struct.pack_into("<I", pack, 12, used)
    pack += bytes(CAM_CAPACITY - used)
    return bytes(pack)


# ---------------------------------------------------------------------------
# __nezaux (192 KiB 3x64 KiB NZP1) builder
# ---------------------------------------------------------------------------
def _build_nzl1(mod: StockModule, lens: int, mode_idx: int, bits: int, chip: int, width: int, variant: int) -> bytes:
    board = mod.board()
    recipe = mod.modes()[mode_idx]
    require(board["expected_id"] == chip and board["address_bytes"] == 2, f"Lens {lens} chip ID mismatch")
    if lens != 4:
        groups = [g for g in mod.initialization() if g["header_value"] == 0]
        require(len(groups) == 1, f"Lens {lens} ambiguous init")
        init_cmds = list(groups[0]["settings"])
    else:
        count, index = struct.unpack_from("<II", mod.data, 0x20 + 159 * 4)
        require(count == 3 and 0 <= variant < count, "Unexpected HPE variant table")
        entries = list(struct.iter_unpack("<6I", mod.symbol(index)))
        _, v, _, _, present, ref = entries[variant]
        require(v == variant and present == 1, "HPE variant entry invalid")
        _, _, table = struct.unpack("<III", mod.symbol(ref))
        init_cmds = list(mod.settings(table))

    cmds = list(init_cmds)
    for key in ("pre_resolution_settings_symbol", "settings_symbol", "post_resolution_settings_symbol"):
        if recipe[key] is not None:
            cmds.extend(mod.settings(recipe[key]))

    wire = bytearray(struct.pack(">4sBBBB4H", b"NZL1", lens, mode_idx, bits, variant, chip, width, 3072, len(cmds)))
    for cmd in cmds:
        msg = cmd["register"].to_bytes(2, "big") + b"".join(v.to_bytes(bits, "big") for v in cmd["values"])
        wire += struct.pack(">HH", len(msg), cmd["delay_us"]) + msg
    return bytes(wire)


def build_nezaux(camera_dir: Path, ko: Elf64CameraModule, tele_variant: int = 2) -> bytes:
    specs = [
        (1, 0, 2, 26, 4096, 0x504D, 0, 1, 1, "ctrl_reg_2_4_0", 2500000000,
         camera_dir / "com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin"),
        (3, 0, 4, 36, 4096, 0x38E5, 1, 1, 2, "ctrl_reg_2_4_0_1", 2496000000,
         camera_dir / "com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin"),
        (4, tele_variant, 3, 36, 4080, 0x1B7E, 3, 4, 2, "ctrl_reg_2_4_0_1", 6741504000,
         camera_dir / "com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin"),
    ]
    slots = bytearray()
    for lens, var, phy_idx, settle, width, chip, bayer, mode_idx, bits, ctrl, rate, mod_path in specs:
        mod = StockModule(mod_path)
        prog = _build_nzl1(mod, lens, mode_idx, bits, chip, width, var)
        phy = ko.extract_csiphy(ctrl, rate)
        tbl_keys = ("common", "reset_enter", "reset_exit", *(["cphy", "selected"] if lens == 4 else ["dphy", "dphy_clock"]))
        counts = [len(phy[k]["registers"]) for k in tbl_keys]
        phy_bin = b"".join(phy[k]["raw"] for k in tbl_keys)
        hdr = struct.pack(
            "<4s15I", b"NZP1", lens, var, phy_idx, settle, width, 3072, chip, bayer,
            *counts, len(prog), 64 + len(phy_bin),
        )
        slot = hdr + phy_bin + prog
        require(len(slot) <= AUX_SLOT_BYTES, f"Lens {lens} NZP1 slot ({len(slot)} B) exceeds {AUX_SLOT_BYTES} B")
        slots += slot.ljust(AUX_SLOT_BYTES, b"\x00")
    return bytes(slots)


def build_camera_sections(camera_dir: Path, tele_variant: int = 2) -> tuple[bytes, bytes]:
    ko = Elf64CameraModule(camera_dir / "camera.ko")
    return build_nezcam(camera_dir, ko), build_nezaux(camera_dir, ko, tele_variant=tele_variant)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--camera-dir", type=Path, required=True, help="Directory with camera.ko and com.qti.sensormodule.nezha_*.bin")
    p.add_argument("--tele-variant", type=int, choices=[0, 1, 2], default=2, help="S5KHPE telephoto variant (default 2)")
    p.add_argument("--out-cam", type=Path, required=True, help="Output 128 KiB __nezcam.bin path")
    p.add_argument("--out-aux", type=Path, required=True, help="Output 192 KiB __nezaux.bin path")
    args = p.parse_args()

    cam, aux = build_camera_sections(args.camera_dir, tele_variant=args.tele_variant)
    args.out_cam.parent.mkdir(parents=True, exist_ok=True)
    args.out_cam.write_bytes(cam)
    args.out_aux.parent.mkdir(parents=True, exist_ok=True)
    args.out_aux.write_bytes(aux)
    print(f"[CAMERA] Wrote __nezcam: {len(cam):,} B sha={hashlib.sha256(cam).hexdigest()[:16]}")
    print(f"[CAMERA] Wrote __nezaux: {len(aux):,} B sha={hashlib.sha256(aux).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
