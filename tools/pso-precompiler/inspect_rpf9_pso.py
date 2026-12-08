"""Inspect the open PS09 and SGD5 shader data in the local RPF9 archive.

The PS09 table layout is documented by PercyStar's rdna2.rs. This tool
does not read the RPF directory. Optional output contains only additional
DXBC containers in LARP's existing shader-catalog framing.
"""

import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import struct
import time
import zlib


PS09 = b"PS\0\x09"
CATALOG_TAG = b"VICPSHD1"
ZLIB_HEADER = re.compile(b"\x78[\x01\x9c\xda]")
SHADER_HEADER = re.compile(b"\xe7\xdc\x0d\x00")
PAGE_BYTES = 65536
MAX_SHADER_BYTES = 64 << 20
MAX_PS09_BYTES = 512 << 20
MAX_MAPPED_ARCHIVE_BYTES = 1 << 30
MISSING = 0xFFFFFFFF


def align16(value):
    return (value + 15) & ~15


def ps09_layout(header):
    if len(header) < 128 or header[:4] != PS09:
        raise ValueError("Cabecalho PS09 invalido.")
    graphics, compute, metadata, shaders, metadata_bytes, code_bytes = struct.unpack_from("<6I", header, 0x50)
    compute_at = 128 + graphics * 112
    metadata_index_at = compute_at + compute * 24
    shader_index_at = metadata_index_at + metadata * 8
    metadata_at = shader_index_at + shaders * 8
    end = metadata_at + metadata_bytes + code_bytes
    if not shaders or not code_bytes or end > MAX_PS09_BYTES:
        raise ValueError("Limites de tabelas PS09 invalidos.")
    return graphics, compute, metadata, shaders, metadata_bytes, code_bytes, compute_at, metadata_index_at, shader_index_at, end


def find_ps09(archive):
    for match in ZLIB_HEADER.finditer(archive):
        start = match.start()
        if start % 16:
            continue
        try:
            first = zlib.decompressobj().decompress(archive[start:start + 4096], 128)
        except zlib.error:
            continue
        if len(first) == 128 and first[:4] == PS09:
            return start, ps09_layout(first)
    raise ValueError("Nenhum PS09 em blocos zlib alinhados foi encontrado.")


def read_ps09(archive, start, total, max_bytes=None):
    limit = total if max_bytes is None else min(total, max_bytes)
    output = bytearray(limit)
    written = 0
    offset = start
    blocks = 0
    while written < limit:
        chunk = archive[offset:offset + PAGE_BYTES * 2]
        expected = min(PAGE_BYTES, total - written)
        decoder = zlib.decompressobj()
        try:
            block = decoder.decompress(chunk, expected + 1)
        except zlib.error as error:
            raise ValueError(f"Bloco PS09 invalido em 0x{offset:x}.") from error
        if not decoder.eof or len(block) != expected:
            raise ValueError(f"Tamanho inesperado do bloco PS09 em 0x{offset:x}.")
        offset = align16(offset + len(chunk) - len(decoder.unused_data))
        take = min(len(block), limit - written)
        output[written:written + take] = block[:take]
        written += take
        blocks += 1
    return output, blocks


def ps09_summary(archive):
    start, layout = find_ps09(archive)
    graphics, compute, metadata, shaders, metadata_bytes, code_bytes, compute_at, metadata_index_at, shader_index_at, total = layout
    data, blocks = read_ps09(archive, start, total)
    referenced = set()
    invalid_references = 0
    for record in range(128, compute_at, 112):
        for shader, binding in struct.iter_unpack("<II", data[record + 56:record + 112]):
            if shader == MISSING:
                continue
            if shader >= shaders or (binding != MISSING and binding >= metadata):
                invalid_references += 1
            else:
                referenced.add(shader)
    for record in range(compute_at, metadata_index_at, 24):
        _, resource, _, shader, binding = struct.unpack_from("<QIIII", data, record)
        if shader >= shaders or any(index != MISSING and index >= metadata for index in (resource, binding)):
            invalid_references += 1
        else:
            referenced.add(shader)
    metadata_at = shader_index_at + shaders * 8
    bad_metadata = sum(
        struct.unpack_from("<II", data, at)[0] + struct.unpack_from("<II", data, at)[1] > metadata_bytes
        for at in range(metadata_index_at, shader_index_at, 8)
    )
    bad_code = sum(
        struct.unpack_from("<II", data, at)[0] + struct.unpack_from("<II", data, at)[1] > code_bytes
        for at in range(shader_index_at, metadata_at, 8)
    )
    return {
        "archive_offset": start,
        "zlib_blocks": blocks,
        "decompressed_bytes": total,
        "graphics_records": graphics,
        "compute_records": compute,
        "shader_entries": shaders,
        "metadata_entries": metadata,
        "shader_entries_referenced": len(referenced),
        "out_of_bounds_references": invalid_references,
        "out_of_bounds_metadata_ranges": bad_metadata,
        "out_of_bounds_code_ranges": bad_code,
    }


def catalog_hashes(path):
    known = set()
    with path.open("rb") as stream:
        if stream.read(len(CATALOG_TAG)) != CATALOG_TAG:
            raise ValueError("Cabecalho do catalogo de shaders LARP invalido.")
        while header := stream.read(4):
            if len(header) != 4:
                raise ValueError("Catalogo LARP truncado.")
            size, = struct.unpack("<I", header)
            if not 0 < size <= MAX_SHADER_BYTES:
                raise ValueError("Tamanho de registro LARP invalido.")
            data = stream.read(size)
            if len(data) != size:
                raise ValueError("Registro de shader LARP truncado.")
            known.add(hashlib.sha256(data).digest())
    return known


def dxbc_stage(data):
    if len(data) < 32 or data[:4] != b"DXBC":
        return None
    version, size, count = struct.unpack_from("<III", data, 20)
    header_end = 32 + count * 4
    if version != 1 or size != len(data) or not 0 < count <= 256 or header_end > size:
        return None
    stage = None
    for part, in struct.iter_unpack("<I", data[32:header_end]):
        if not header_end <= part <= size - 8:
            return None
        tag, length = struct.unpack_from("<4sI", data, part)
        if length > size - part - 8:
            return None
        if tag == b"DXIL" and length >= 4:
            stage = struct.unpack_from("<I", data, part + 8)[0] >> 16
    return stage


def inflate_shader(archive, at, end):
    if at + 12 > end:
        return None
    packed, size = struct.unpack_from("<II", archive, at + 4)
    if not 12 < packed <= MAX_SHADER_BYTES or not 32 <= size <= MAX_SHADER_BYTES or at + packed > end:
        return None
    decoder = zlib.decompressobj(-zlib.MAX_WBITS)
    try:
        data = decoder.decompress(archive[at + 12:at + packed], size + 1)
    except zlib.error:
        return None
    if not decoder.eof or decoder.unused_data or len(data) != size:
        return None
    return packed, data


def read_sgd5(archive, end, known, extras):
    groups = [
        match.start()
        for match in re.compile(b"SGD5").finditer(archive, 16, end)
        if match.start() % 4096 == 0
    ]
    if not groups:
        raise ValueError("Nenhum cabecalho SGD5 alinhado antes do PS09.")
    seen = set()
    new_stages = Counter()
    decoded = rejected = shared = 0
    cursor = groups[0]
    while match := SHADER_HEADER.search(archive, cursor, end):
        at = match.start()
        cursor = at + 4
        entry = inflate_shader(archive, at, end)
        if entry is None:
            rejected += 1
            continue
        packed, data = entry
        stage = dxbc_stage(data)
        if stage is None:
            rejected += 1
            continue
        cursor = at + packed
        decoded += 1
        digest = hashlib.sha256(data).digest()
        if digest in seen:
            continue
        seen.add(digest)
        if digest in known:
            shared += 1
        else:
            new_stages[stage] += 1
            if extras is not None:
                extras.write(struct.pack("<I", len(data)))
                extras.write(data)
    return {
        "aligned_group_offsets": groups,
        "containers_decoded": decoded,
        "candidates_rejected": rejected,
        "unique_containers": len(seen),
        "exact_matches_to_larp": shared,
        "unique_missing_in_larp": len(seen) - shared,
        "missing_by_dxil_kind": dict(sorted(new_stages.items())),
    }


def scan_archive(path, label, known, checkpoint=None, rate_mib=0):
    markers = (b"SGD5", b"DXBC", b"\xe7\xdc\x0d\x00", PS09)
    counts = {"SGD5_aligned": 0, "DXBC_valid": 0, "compressed_DXBC_valid": 0, "PS09_raw": 0}
    unique = set()
    stat = path.stat()
    size = stat.st_size
    identity = {"file": label, "size": size, "modified_ns": stat.st_mtime_ns}
    block_size = 8 << 20
    begin = 0
    if checkpoint and checkpoint.is_file():
        state = json.loads(checkpoint.read_text(encoding="utf-8"))
        if state["identity"] != identity:
            raise ValueError("O arquivo mudou desde o checkpoint.")
        begin = state["offset"]
        if not isinstance(begin, int) or not 0 <= begin <= size:
            raise ValueError("Offset de checkpoint invalido.")
        counts.update(state["counts"])
        unique.update(bytes.fromhex(value) for value in state["hashes"])
    start_offset = begin
    started = time.monotonic()
    next_save = begin + (512 << 20)

    def save_offset(offset):
        state = {
            "identity": identity,
            "offset": offset,
            "counts": counts,
            "hashes": sorted(value.hex() for value in unique),
        }
        temp = checkpoint.with_suffix(checkpoint.suffix + ".tmp")
        temp.write_text(json.dumps(state) + "\n", encoding="utf-8")
        temp.replace(checkpoint)

    def sequential_open(name, flags):
        return os.open(name, flags | getattr(os, "O_SEQUENTIAL", 0))

    with path.open("rb") as samples, open(path, "rb", opener=sequential_open) as source:
        def read_at(offset, length):
            samples.seek(offset)
            return samples.read(length)

        source.seek(begin)
        block = source.read(block_size)
        while block:
            tail = source.read(3)
            window = block + tail
            for marker in markers:
                cursor = 0
                while (found := window.find(marker, cursor)) != -1:
                    cursor = found + len(marker)
                    at = begin + found
                    if marker == b"SGD5":
                        counts["SGD5_aligned"] += at % 4096 == 0
                        continue
                    if marker == PS09:
                        if at % 16 == 0:
                            try:
                                ps09_layout(read_at(at, 128))
                            except ValueError:
                                continue
                            counts["PS09_raw"] += 1
                        continue
                    if marker == b"DXBC":
                        if at + 32 > size:
                            continue
                        length, = struct.unpack("<I", read_at(at + 24, 4))
                        if not 32 <= length <= MAX_SHADER_BYTES or at + length > size:
                            continue
                        blob = read_at(at, length)
                        kind = "DXBC_valid"
                    else:
                        if at + 12 > size:
                            continue
                        packed, unpacked = struct.unpack("<II", read_at(at + 4, 8))
                        if not 12 < packed <= MAX_SHADER_BYTES or not 32 <= unpacked <= MAX_SHADER_BYTES or at + packed > size:
                            continue
                        entry = inflate_shader(read_at(at, packed), 0, packed)
                        if entry is None:
                            continue
                        _, blob = entry
                        kind = "compressed_DXBC_valid"
                    if dxbc_stage(blob) is not None:
                        counts[kind] += 1
                        unique.add(hashlib.sha256(blob).digest())
            begin += len(block)
            if checkpoint and (begin >= next_save or begin == size):
                save_offset(begin)
                next_save = begin + (512 << 20)
            if rate_mib:
                remaining = (begin - start_offset) / (rate_mib * (1 << 20)) - (time.monotonic() - started)
                if remaining > 0:
                    time.sleep(remaining)
            block = tail + source.read(block_size - len(tail)) if tail else b""
    if begin != size:
        raise OSError(f"Leitura interrompida em {begin} de {size} bytes.")
    return {
        "file": label,
        "bytes_scanned": size,
        **counts,
        "unique_shader_containers": len(unique),
        "new_vs_shaders_rpf_and_larp": len(unique - known),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--known-shaders", type=Path, required=True)
    parser.add_argument("--write-extra-catalog", type=Path)
    parser.add_argument("--scan-directory", action="store_true", help="scan direct DXBC, SGD5 wrappers and raw PS09 signatures")
    parser.add_argument("--only-nested", action="store_true", help="omit the archives directly under the directory")
    parser.add_argument("--only", action="append", help="relative path of an archive to scan, repeatable")
    parser.add_argument("--extra-shaders", type=Path, help="additional catalog to use when comparing archive scans")
    parser.add_argument("--jsonl", type=Path, help="new file for archive scan results")
    parser.add_argument("--checkpoint", type=Path, help="local progress file for one archive selected with --only")
    parser.add_argument("--rate-mib", type=int, default=0, help="limit the sequential scan rate in MiB/s")
    args = parser.parse_args()
    known = catalog_hashes(args.known_shaders)
    if args.extra_shaders:
        known |= catalog_hashes(args.extra_shaders)
    if args.scan_directory:
        if args.checkpoint and len(args.only or ()) != 1:
            parser.error("--checkpoint exige um unico arquivo selecionado por --only.")
        if args.rate_mib < 0:
            parser.error("--rate-mib exige um numero nao negativo.")
        paths = sorted(args.archive.rglob("*.rpf"), key=lambda path: path.stat().st_size)
        labels = {
            path.relative_to(args.archive).as_posix(): path
            for path in paths
            if path.name.casefold() != "shaders.rpf" and (not args.only_nested or path.parent != args.archive)
        }
        if args.only and (missing := set(args.only) - labels.keys()):
            parser.error(f"Arquivos nao encontrados para a varredura: {', '.join(sorted(missing))}")
        if args.jsonl and args.jsonl.exists():
            if args.jsonl.stat().st_size or not args.checkpoint:
                parser.error("O arquivo de resultados ja existe com dados ou nao tem checkpoint associado.")
            report_file = args.jsonl.open("a", encoding="utf-8")
        else:
            report_file = args.jsonl.open("x", encoding="utf-8") if args.jsonl else nullcontext()
        with report_file as report:
            for label, path in labels.items():
                if args.only and label not in args.only:
                    continue
                record = scan_archive(path, label, known, args.checkpoint, args.rate_mib)
                line = json.dumps(record)
                if report:
                    report.write(line + "\n")
                    report.flush()
                print(line, flush=True)
        return
    if args.archive.stat().st_size > MAX_MAPPED_ARCHIVE_BYTES:
        parser.error("Para arquivos acima de 1 GiB, use a varredura em blocos com --scan-directory e --only.")
    with args.archive.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as archive:
        if archive[:4] not in (b"9FPR", b"RPF9"):
            raise ValueError("A entrada nao tem cabecalho RPF9.")
        ps09 = ps09_summary(archive)
        if args.write_extra_catalog:
            with args.write_extra_catalog.open("xb") as output:
                output.write(CATALOG_TAG)
                sgd5 = read_sgd5(archive, ps09["archive_offset"], known, output)
        else:
            sgd5 = read_sgd5(archive, ps09["archive_offset"], known, None)
    print(json.dumps({"ps09": ps09, "sgd5": sgd5, "larp_catalog_unique": len(known)}, indent=2))


if __name__ == "__main__":
    main()
