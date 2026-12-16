from __future__ import annotations

import hashlib
import lzma
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

LogFn = Callable[[str], None]


@dataclass
class PeModule:
    offset: int
    size: int
    machine: int
    name: str
    kind: str  # LinuxLoader/OdinApp/unknown
    sha256: str
    path: Optional[Path] = None
    notes: List[str] = field(default_factory=list)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _log(log: Optional[LogFn], msg: str) -> None:
    if log:
        log(msg)


def read_file(path: Path, log: Optional[LogFn] = None) -> bytes:
    _log(log, f"Leyendo archivo: {path}")
    data = path.read_bytes()
    _log(log, f"Tamaño: {len(data)} bytes (0x{len(data):x}) SHA256: {sha256_bytes(data)}")
    return data


def detect_kind(data: bytes) -> str:
    if data[:4] == b'\x7fELF':
        return 'elf'
    if data[:2] == b'MZ':
        return 'pe'
    # LZMA_ALONE commonly starts with props byte 0x5D and dict 0x00 00 01 00 / 0x00 00 00 01 etc.
    if len(data) > 13 and data[0] == 0x5D:
        return 'lzma_candidate'
    if b'_FVH' in data[:0x1000]:
        return 'firmware_volume'
    return 'unknown'


def find_lzma_payload_offset(data: bytes, log: Optional[LogFn] = None) -> Optional[int]:
    """Find LZMA_ALONE payload offset.

    Documented chain (SAFZI1): abl.elf @0x1078 has LZMA header 5D 00 00 00 01.
    We try the documented offset first, then scan for plausible LZMA_ALONE headers.
    """
    candidates: List[int] = []
    # documented offset
    if len(data) > 0x1078 + 13 and data[0x1078] == 0x5D:
        candidates.append(0x1078)
    # scan for LZMA_ALONE-like header: props 0x5D, dict size common, uncompressed size = 0xFFFFFFFFFFFFFFFF or plausible
    for i in range(0, min(len(data) - 13, 0x400000), 1):
        if data[i] != 0x5D:
            continue
        dict_size = struct.unpack_from('<I', data, i + 1)[0]
        # common dict sizes 1<<16..1<<30
        if dict_size not in (0x00010000, 0x00100000, 0x00200000, 0x00400000, 0x00800000, 0x01000000,
                             0x02000000, 0x04000000, 0x00000001, 0x00008000, 0x00004000):
            # also accept powers-of-two-ish sizes
            if dict_size == 0 or (dict_size & (dict_size - 1)) != 0 or dict_size < 0x1000:
                continue
        usize = struct.unpack_from('<Q', data, i + 5)[0]
        if usize == 0xFFFFFFFFFFFFFFFF or (0x10000 <= usize <= 0x20000000):
            if i not in candidates:
                candidates.append(i)
    # prefer 0x1078 when present
    for off in candidates:
        _log(log, f"Candidato LZMA_ALONE en offset 0x{off:x} (props=0x{data[off]:02x} dict=0x{struct.unpack_from('<I', data, off+1)[0]:x} usize=0x{struct.unpack_from('<Q', data, off+5)[0]:x})")
    return candidates[0] if candidates else None


def decompress_lzma_payload(data: bytes, offset: int, log: Optional[LogFn] = None) -> bytes:
    _log(log, f"Descomprimiendo LZMA_ALONE desde offset 0x{offset:x} ...")
    payload = data[offset:]
    # Try LZMA_ALONE first
    try:
        out = lzma.decompress(payload, format=lzma.FORMAT_ALONE)
        _log(log, f"Descompresión LZMA_ALONE OK: {len(out)} bytes (0x{len(out):x}) SHA256={sha256_bytes(out)}")
        return out
    except Exception as exc:
        _log(log, f"LZMA_ALONE falló: {exc}; intentando FORMAT_AUTO...")
    # Fallback: try AUTO (may work for xz/lzma streams)
    out = lzma.decompress(payload, format=lzma.FORMAT_AUTO)
    _log(log, f"Descompresión AUTO OK: {len(out)} bytes (0x{len(out):x}) SHA256={sha256_bytes(out)}")
    return out


def find_fvh_offset(data: bytes, log: Optional[LogFn] = None) -> Optional[int]:
    # UEFI FV signature '_FVH' is at +0x28 within the FV header; sometimes the block begins earlier.
    # Search for b'_FVH'
    idx = data.find(b'_FVH')
    if idx == -1:
        _log(log, "No se encontró firma _FVH (Firmware Volume).")
        return None
    # The FV header starts at idx-0x28 if valid
    fv_start = idx - 0x28
    if fv_start < 0:
        fv_start = idx
    _log(log, f"Firma _FVH encontrada en 0x{idx:x}; inicio FV estimado: 0x{fv_start:x}")
    return fv_start


def _pe_size(data: bytes, mz_offset: int) -> Optional[int]:
    if data[mz_offset:mz_offset+2] != b'MZ':
        return None
    if mz_offset + 0x40 > len(data):
        return None
    e_lfanew = struct.unpack_from('<I', data, mz_offset + 0x3c)[0]
    pe_off = mz_offset + e_lfanew
    if pe_off + 4 + 20 > len(data):
        return None
    if data[pe_off:pe_off+4] != b'PE\0\0':
        return None
    machine = struct.unpack_from('<H', data, pe_off + 4)[0]
    num_sections = struct.unpack_from('<H', data, pe_off + 6)[0]
    opt_size = struct.unpack_from('<H', data, pe_off + 20)[0]
    sections_off = pe_off + 4 + 20 + opt_size
    end = 0
    for i in range(num_sections):
        sh = sections_off + i * 40
        if sh + 40 > len(data):
            return None
        virtual_size, _va, raw_size, raw_ptr = struct.unpack_from('<IIII', data, sh + 8)
        # use raw extent
        extent = raw_ptr + raw_size
        if extent > end:
            end = extent
    if end <= 0:
        # fallback to header size
        size_of_headers = struct.unpack_from('<I', data, pe_off + 4 + 20 + 60)[0] if opt_size >= 64 else 0
        end = size_of_headers
    return end if end > 0 else None


def carve_pe_modules(data: bytes, log: Optional[LogFn] = None,
                     base_offset: int = 0) -> List[PeModule]:
    """Carve PE modules by MZ/PE headers. base_offset is added to reported offsets."""
    mods: List[PeModule] = []
    i = 0
    seen: set[int] = set()
    while i < len(data) - 2:
        idx = data.find(b'MZ', i)
        if idx == -1:
            break
        i = idx + 1
        if idx in seen:
            continue
        if idx + 0x40 > len(data):
            continue
        e_lfanew = struct.unpack_from('<I', data, idx + 0x3c)[0]
        if e_lfanew > 0x1000 or e_lfanew < 0x40:
            continue
        pe_off = idx + e_lfanew
        if pe_off + 6 > len(data) or data[pe_off:pe_off+4] != b'PE\0\0':
            continue
        size = _pe_size(data, idx)
        if not size or size < 0x200:
            continue
        if idx + size > len(data):
            # clamp to available data but keep note
            real_size = len(data) - idx
        else:
            real_size = size
        blob = data[idx:idx + real_size]
        machine = struct.unpack_from('<H', data, pe_off + 4)[0]
        kind = classify_pe(blob)
        name = suggest_name(idx + base_offset, kind)
        sha = sha256_bytes(blob)
        mod = PeModule(offset=idx + base_offset, size=real_size, machine=machine,
                       name=name, kind=kind, sha256=sha)
        mods.append(mod)
        seen.add(idx)
        _log(log, f"PE encontrado: offset=0x{idx+base_offset:x} size=0x{real_size:x} machine=0x{machine:x} kind={kind} sha256={sha}")
        # skip past this PE
        i = idx + max(real_size, 0x200)
    if not mods:
        _log(log, "No se encontraron módulos PE/COFF en el buffer analizado.")
    return mods


def classify_pe(blob: bytes) -> str:
    # Heuristics based on known strings from the research.
    if b'draw_qrcode' in blob or b'display_otp_mode' in blob or b'check_otp_input' in blob:
        return 'LinuxLoader'
    if b'LinuxLoader' in blob and b'qr' in blob.lower():
        return 'LinuxLoader'
    if b'OdinMain' in blob or b'ODIN' in blob[:0x2000] or b'DownloadHandler' in blob:
        return 'OdinApp'
    return 'unknown'


def suggest_name(offset: int, kind: str) -> str:
    if kind == 'LinuxLoader':
        return f"mod_{offset:08x}_LinuxLoader.efi"
    if kind == 'OdinApp':
        return f"mod_{offset:08x}_OdinApp.efi"
    return f"mod_{offset:08x}.pe"


def extract_device_strings(linuxloader_blob: bytes) -> dict:
    """Best-effort extraction of device/build identifiers from LinuxLoader strings."""
    text = linuxloader_blob.decode('latin-1', errors='ignore')
    found = {}
    # model like SM-S918B
    m = re.search(r'\bSM-[A-Z0-9]{4,10}\b', text)
    if m:
        found['model'] = m.group(0)
    # software/version like S918BXXUAZZI8 or similar build tokens
    m2 = re.search(r'\b[A-Z0-9]{3,}XX[A-Z0-9]{3,}\b', text)
    if m2:
        found['software'] = m2.group(0)
    # D2 marker
    found['has_d2'] = 'D2' in text
    found['has_qr'] = 'draw_qrcode' in text or 'qrcode' in text.lower()
    found['has_otp'] = 'display_otp_mode' in text or 'otp' in text.lower()
    return found


def extract_firmware(input_path: Path, output_dir: Path, device_name: str,
                     log: Optional[LogFn] = None) -> dict:
    """Run the documented extraction chain and save outputs.

    Returns a summary dict.
    """
    data = read_file(input_path, log)
    kind = detect_kind(data)
    _log(log, f"Tipo detectado (heurístico): {kind}")

    payload = data
    payload_source = f"archivo original ({kind})"
    lzma_offset = None

    # Step 1: if ELF/container, try LZMA extraction (documented: abl.elf @0x1078)
    if kind == 'elf' or (kind in ('lzma_candidate', 'unknown') and len(data) > 0x2000):
        off = find_lzma_payload_offset(data, log)
        if off is not None:
            try:
                payload = decompress_lzma_payload(data, off, log)
                lzma_offset = off
                payload_source = f"LZMA_ALONE extraído desde offset 0x{off:x}"
            except Exception as exc:
                _log(log, f"No se pudo descomprimir LZMA en 0x{off:x}: {exc}")
                _log(log, "Continuando con el buffer original (puede ser volumen ya descomprimido).")
        else:
            _log(log, "No se encontró payload LZMA; se asume buffer ya descomprimido/volumen.")

    # Step 2: locate FV
    fvh = find_fvh_offset(payload, log)
    if fvh is not None:
        _log(log, f"Firmware Volume (FV) localizado (inicio estimado 0x{fvh:x}).")

    # Step 3: carve PEs
    _log(log, "Buscando módulos PE/COFF (MZ/PE) ...")
    # carve from whole payload (some modules may be before FV header in buffer layouts)
    modules = carve_pe_modules(payload, log, base_offset=0)

    # If none found in decompressed payload but original differs, try original
    if not modules and payload is not data:
        _log(log, "No se encontraron PEs en payload descomprimido; buscando en archivo original...")
        modules = carve_pe_modules(data, log, base_offset=0)

    # Identify linuxloader
    linuxloader: Optional[PeModule] = None
    for m in modules:
        if m.kind == 'LinuxLoader':
            linuxloader = m
            break
    if linuxloader is None:
        # fallback: largest PE or one containing 'loader' in strings
        for m in modules:
            blob = payload[m.offset:m.offset+m.size]
            if b'LinuxLoader' in blob:
                m.kind = 'LinuxLoader'
                m.name = suggest_name(m.offset, 'LinuxLoader')
                linuxloader = m
                break

    # prepare output
    safe_name = re.sub(r'[^A-Za-z0-9._-]+', '_', device_name).strip('_') or 'device'
    out = output_dir / safe_name
    out.mkdir(parents=True, exist_ok=True)
    _log(log, f"Carpeta de salida: {out}")

    # Save modules
    saved = []
    for m in modules:
        blob = (payload if m.offset + m.size <= len(payload) else data)[m.offset:m.offset+m.size]
        p = out / m.name
        p.write_bytes(blob)
        m.path = p
        saved.append(m)
        _log(log, f"Guardado: {p.name} ({m.size} bytes)")

    linuxloader_info = {}
    linuxloader_saved_name = None
    if linuxloader and linuxloader.path and linuxloader.path.is_file():
        blob = linuxloader.path.read_bytes()
        linuxloader_info = extract_device_strings(blob)
        # also save canonical name LinuxLoader.efi
        canon = out / 'LinuxLoader.efi'
        canon.write_bytes(blob)
        linuxloader_saved_name = canon.name
        _log(log, f"Archivo canónico guardado: {canon.name} (copia de {linuxloader.name})")
        # also save original-name alias note (mod_001230e4.pe name in report is historical; keep actual)
    else:
        _log(log, "AVISO: no se identificó LinuxLoader.efi automáticamente. Revisa los módulos extraídos.")

    # README
    readme = out / 'readme.txt'
    lines = []
    lines.append('D2 QR/OTP - Extracción de firmware (laboratorio)')
    lines.append('=' * 60)
    lines.append(f'Dispositivo (nombre indicado): {device_name}')
    lines.append(f'Archivo fuente: {input_path}')
    lines.append(f'SHA256 fuente: {sha256_bytes(data)}')
    lines.append(f'Tipo detectado: {kind}')
    lines.append(f'Payload usado: {payload_source}')
    if lzma_offset is not None:
        lines.append(f'Offset LZMA: 0x{lzma_offset:x}')
    if fvh is not None:
        lines.append(f'Firma _FVH (offset hallado): 0x{fvh:x} (inicio FV estimado 0x{fvh:x})')
    lines.append('')
    lines.append('Cadena de extracción (documentada):')
    lines.append('  1) ABL/ELF contenedor -> payload LZMA (offset documentado 0x1078, header 5D...)')
    lines.append('  2) Descompresión LZMA_ALONE -> firmware volume/payload')
    lines.append('  3) Localizar Firmware Volume UEFI (firma _FVH)')
    lines.append('  4) Carve de módulos PE/COFF por cabeceras MZ/PE')
    lines.append('  5) Identificar LinuxLoader.efi (draw_qrcode/display_otp_mode/check_otp_input)')
    lines.append('')
    lines.append(f'Módulos PE encontrados: {len(modules)}')
    for m in modules:
        lines.append(f'  - {m.name}')
        lines.append(f'      offset=0x{m.offset:x} size=0x{m.size:x} ({m.size} bytes) machine=0x{m.machine:x} sha256={m.sha256} tipo={m.kind}')
    lines.append('')
    if linuxloader:
        lines.append('LinuxLoader identificado:')
        lines.append(f'  archivo: {linuxloader.name}')
        lines.append(f'  copia canónica: {linuxloader_saved_name}')
        lines.append(f'  offset: 0x{linuxloader.offset:x}')
        lines.append(f'  size: 0x{linuxloader.size:x} ({linuxloader.size} bytes)')
        lines.append(f'  sha256: {linuxloader.sha256}')
        for k, v in linuxloader_info.items():
            lines.append(f'  {k}: {v}')
    else:
        lines.append('LinuxLoader: NO identificado automáticamente.')
    lines.append('')
    lines.append('Notas:')
    lines.append('- Extracción best-effort basada en la cadena documentada del proyecto.')
    lines.append('- Verifica hashes/offsets contra el manifiesto de evidencia para tu build.')
    lines.append('- El módulo histórico SAFZI1 se observó como mod_001230e4.pe (LinuxLoader.efi); el nombre depende del offset del build.')
    lines.append('- Uso de laboratorio/investigación únicamente.')
    readme.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    _log(log, f"README guardado: {readme}")

    return {
        'output_dir': str(out),
        'readme': str(readme),
        'modules': [m.__dict__ for m in modules],
        'linuxloader': linuxloader.__dict__ if linuxloader else None,
        'payload_source': payload_source,
        'fvh_offset': fvh,
        'lzma_offset': lzma_offset,
    }
