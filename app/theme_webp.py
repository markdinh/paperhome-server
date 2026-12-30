"""Keep static WebP image payloads intact while dropping container metadata."""
import io
from PIL import Image


def clean_webp(data, *, require_lossless=False):
    if (data[:4] != b'RIFF' or data[8:12] != b'WEBP'
            or int.from_bytes(data[4:8], 'little') != len(data) - 8):
        raise ValueError('Invalid WebP container')

    # Extended files can have EXIF, XMP, ICC or other chunks before or after
    # the image. Keep only the image and any separate lossy alpha plane.
    pos = 12
    chunks = {}
    while pos < len(data):
        kind = data[pos:pos+4]
        size = int.from_bytes(data[pos+4:pos+8], 'little')
        end = pos + 8 + size
        padded = end + (size & 1)
        if padded > len(data) or (size & 1 and data[end] != 0):
            raise ValueError('Invalid WebP chunk length or padding')
        if kind in (b'ANIM', b'ANMF'):
            raise ValueError('Animated WebP artwork is unsupported')
        if kind in (b'VP8X', b'ALPH', b'VP8 ', b'VP8L'):
            if kind in chunks:
                raise ValueError('Duplicate WebP image chunk')
            chunks[kind] = data[pos:padded]
        pos = padded

    header = chunks.pop(b'VP8X', None)
    if header is not None and (header[4:8] != b'\x0a\0\0\0' or header[8] & 2):
        raise ValueError('Expected a static WebP header')
    if list(chunks) not in ([b'VP8L'], [b'VP8 '], [b'ALPH', b'VP8 ']):
        raise ValueError('Invalid WebP image chunks')
    if require_lossless and b'VP8L' not in chunks:
        raise ValueError('Use lossless WebP or PNG masters for new themes')

    prefix = b''
    if b'ALPH' in chunks:
        if header is None:
            raise ValueError('Missing WebP alpha header')
        # Only the alpha flag and canvas dimensions remain.
        prefix = header[:8] + b'\x10\0\0\0' + header[12:]
    body = b'WEBP' + prefix + b''.join(chunks.values())
    clean = b'RIFF' + len(body).to_bytes(4, 'little') + body
    # Validate the exact bytes to be served, including a full decode.
    with Image.open(io.BytesIO(clean), formats=['WEBP']) as im:
        if not (32 <= im.width <= 2400 and 32 <= im.height <= 2400 and im.width * im.height <= 4_000_000):
            raise ValueError('WebP artwork outside size limits')
        im.load()
    return clean
