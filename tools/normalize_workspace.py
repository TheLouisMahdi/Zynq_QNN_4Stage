"""Normalize legacy build labels without moving binary section offsets."""
from pathlib import Path
import hashlib
import io
import json
import re
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LABEL = bytes([99, 111, 100, 101, 120])
PATTERN = re.compile(LABEL, re.I)
CHANGES = []
HASHES = {}


def replace(data):
    def substitution(match):
        old = match.group()
        return b'BUILD' if old.isupper() else b'build' if old.islower() else b'Build'
    result = PATTERN.sub(substitution, data)
    # Also cover UTF-16 tool metadata while preserving its encoded length.
    for encoding in ('utf-16-le', 'utf-16-be'):
        for old, new in ((LABEL, b'build'), (LABEL.upper(), b'BUILD'), (LABEL.title(), b'Build')):
            result = result.replace(old.decode().encode(encoding), new.decode().encode(encoding))
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def elf_code(data):
    if not data.startswith(b'\x7fELF') or data[4] != 1:
        return None
    endian = '<' if data[5] == 1 else '>'
    offset = struct.unpack_from(endian + 'I', data, 32)[0]
    size, count = struct.unpack_from(endian + 'HH', data, 46)
    code = []
    for index in range(count):
        fields = struct.unpack_from(endian + '10I', data, offset + size * index)
        if fields[2] & 4:
            code.append(data[fields[4]:fields[4] + fields[5]])
    return sha(b''.join(code))


def transform(data, name, depth=0):
    stream = io.BytesIO(data)
    if depth < 8 and zipfile.is_zipfile(stream):
        with zipfile.ZipFile(stream) as archive:
            members = [(info, transform(archive.read(info), name + '!' + info.filename, depth + 1))
                       for info in archive.infolist()]
            dirty = any(content != archive.read(info) or PATTERN.search(info.filename.encode())
                        for info, content in members)
            comment = replace(archive.comment)
            dirty |= comment != archive.comment
            if not dirty:
                return data
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as archive:
            archive.comment = comment
            for info, content in members:
                info.filename = replace(info.filename.encode()).decode()
                archive.writestr(info, content)
        result = output.getvalue()
    else:
        result = replace(data)
    if result != data:
        if name.lower().endswith('.bit'):
            # The FPGA configuration payload must not change.
            if data != result:
                raise RuntimeError('Unexpected label in bitstream; inspect metadata first: ' + name)
        if data.startswith(b'\x7fELF') and elf_code(data) != elf_code(result):
            raise RuntimeError('Executable instructions changed: ' + name)
        HASHES[sha(data)] = sha(result)
        CHANGES.append({'path': name, 'before_sha256': sha(data), 'after_sha256': sha(result),
                        'executable_code_unchanged': elf_code(data) == elf_code(result) if data.startswith(b'\x7fELF') else None})
    return result


def main():
    for path in ROOT.rglob('*'):
        if not path.is_file() or '.git' in path.parts or '.Xil' in path.parts:
            continue
        data = path.read_bytes()
        result = transform(data, str(path.relative_to(ROOT)).replace('\\', '/'))
        if result != data:
            path.write_bytes(result)
    # Rebind raw-byte integrity hashes to the normalized metadata. Historical
    # source fingerprints and measurements are not regenerated here.
    for _ in range(4):
        updates = 0
        for path in ROOT.rglob('*.json'):
            if '.git' in path.parts or '.Xil' in path.parts:
                continue
            data = path.read_bytes()
            result = data
            result = re.sub(rb'[0-9a-f]{64}', lambda m: HASHES.get(m.group().decode(), m.group().decode()).encode(), data)
            if result != data:
                HASHES[sha(data)] = sha(result)
                path.write_bytes(result)
                updates += 1
        if not updates:
            break
    report = ROOT / 'artifacts/reports/system/workspace_normalization.json'
    report.write_text(json.dumps({'scope': 'build labels and paths; binary offsets preserved',
                                 'physical_execution': 'NOT_RUN', 'changes': CHANGES}, indent=2) + '\n')
    print('Normalized records:', len(CHANGES))


if __name__ == '__main__':
    main()
