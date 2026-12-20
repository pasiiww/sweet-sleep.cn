"""Bounded, persistent verdict cache. Never store images, URLs or message data."""
import asyncio
import base64
import hashlib
import logging
from io import BytesIO
import time

from PIL import Image, ImageOps, ImageStat

from image_history import MAX_VISION_IMAGE_PIXELS, image_mime

LOG = logging.getLogger('knowledge-bot')
HIT_LABELS = {'EXPLICIT': '色情', 'SOFT_PORN': '软色情', 'SEXUAL_HINT': '性暗示'}
CACHE_SECONDS = 30 * 86400
CACHE_SIZE = 4096
MIN_SIMILARITY = 95
MAX_EDGE = 13 * 42  # DeepSeek Flash: 14 px patches, downsampled 3:1


def _thumbnail(source, edge, *, animated=False):
    # Resize stills in place before EXIF correction. Keep the animation decoder
    # intact so the following frame can still be composited on the original.
    frame = source.copy() if animated else source
    frame.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    frame = ImageOps.exif_transpose(frame)
    if 'A' in frame.getbands() or 'transparency' in frame.info:
        rgba = frame.convert('RGBA')
        frame = Image.new('RGB', rgba.size, 'white')
        frame.paste(rgba, mask=rgba.getchannel('A'))
        return frame
    return frame.convert('RGB')


def _signature(frame):
    # A flat icon or blank page has too little structure for perceptual matching.
    gray = frame.convert('L').resize((17, 16), Image.Resampling.LANCZOS)
    stats = ImageStat.Stat(gray)
    if stats.stddev[0] < 18 or min(frame.size) < 32:
        return None
    pixels = gray.tobytes()
    gradient = level = 0
    mean = stats.mean[0]
    for i, value in enumerate(pixels):
        if i % 17 != 16:
            gradient = (gradient << 1) | (value > pixels[i + 1])
            level = (level << 1) | (value > mean)
    color = frame.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return (frame.width / frame.height, *color, round(stats.stddev[0]),
            gradient.to_bytes(32, 'big'), level.to_bytes(32, 'big'))


def similarity(left, right):
    """Percent matching bits in the stronger of the two perceptual hashes."""
    if not left or not right or abs(left[0] / right[0] - 1) > .01:
        return 0
    if any(abs(a - b) > 3 for a, b in zip(left[1:5], right[1:5])):
        return 0
    distance = min((int.from_bytes(a, 'big') ^ int.from_bytes(b, 'big')).bit_count()
                   for a, b in zip(left[5:], right[5:]))
    return 100 * (256 - distance) / 256


def prepare_image(data):
    image_mime(data)
    with Image.open(BytesIO(data), formats=['JPEG', 'PNG', 'WEBP', 'GIF']) as source:
        if max(source.size) <= 255:
            return None, None
        pixels = source.width * source.height
        if not 0 < pixels <= MAX_VISION_IMAGE_PIXELS:
            raise ValueError('Image dimensions exceed the vision limit')
        # The deployed bot has a 200 MiB memory limit. Request downsampling
        # from libjpeg and bound full-size pixel buffers for other decoders.
        if source.format == 'JPEG':
            source.draft('RGB', (MAX_EDGE, MAX_EDGE))
        animated = getattr(source, 'is_animated', False)
        limit = 4_000_000 if animated or source.format == 'WEBP' else 12_000_000
        if source.width * source.height > limit:
            raise ValueError('Image exceeds decoder memory budget')
        if animated:
            # Bound both decoding and model cost. Never match animations by cover.
            frames = []
            edge = min(MAX_EDGE, max(source.size)) // 2
            for i in range(min(120, 96_000_000 // pixels)):
                try:
                    source.seek(i)
                except EOFError:
                    break
                if source.width * source.height > pixels:
                    raise ValueError('Animation canvas changed')
                frames.append(_thumbnail(source, edge, animated=True))
            w, h = frames[0].size
            canvas = Image.new('RGB', (2 * w, 2 * h))
            for i in range(4):
                tile = frames[round(i * (len(frames) - 1) / 3)]
                canvas.paste(tile, (w * (i % 2), h * (i // 2)))
        else:
            canvas = _thumbnail(source, MAX_EDGE)
        output = BytesIO()
        canvas.save(output, 'JPEG', quality=85)
        # Fingerprint the actual JPEG sent to the model.
        signature = None
        if not animated:
            with Image.open(output) as compressed:
                signature = _signature(compressed)
        return signature, 'data:image/jpeg;base64,' + base64.b64encode(output.getvalue()).decode('ascii')


class ImageModeration:
    def __init__(self, conn, kb_id, classify, forward=None):
        self.conn = conn
        self.scope = 'v2:' + kb_id
        self.classify = classify
        self.forward = forward
        self.decoding = asyncio.Lock()
        self.pending = {}
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS image_review_outbox (
                scope TEXT, event_id TEXT, observed INTEGER, group_key TEXT, slot INTEGER,
                verdict TEXT, source TEXT, score REAL, PRIMARY KEY(scope, event_id)
            );
            CREATE INDEX IF NOT EXISTS image_review_pending ON image_review_outbox(scope,observed);
            CREATE TABLE IF NOT EXISTS image_verdicts (
                scope TEXT, digest TEXT, checked REAL, verdict TEXT,
                aspect REAL, red INTEGER, green INTEGER, blue INTEGER, contrast INTEGER,
                gradient BLOB, level BLOB, PRIMARY KEY(scope, digest)
            );
            CREATE INDEX IF NOT EXISTS image_verdict_age ON image_verdicts(checked);
            CREATE INDEX IF NOT EXISTS image_verdict_shape ON image_verdicts(scope, aspect);
        ''')

        if 'delivery' not in {row[1] for row in conn.execute('PRAGMA table_info(image_review_outbox)')}:
            with conn:
                conn.execute('ALTER TABLE image_review_outbox ADD COLUMN delivery TEXT')

        # Older caches used a binary flag. Preserve pending reports, but never
        # reuse their binary verdicts under the expanded policy.
        if 'verdict' not in {row[1] for row in conn.execute('PRAGMA table_info(image_verdicts)')}:
            with conn:
                conn.execute('ALTER TABLE image_verdicts ADD COLUMN verdict TEXT')

    def event_keys(self, group, mid, slot):
        # Stable per-attachment IDs allow retries without sending member IDs, URLs or content.
        group_key = hashlib.sha256((self.scope + '\0' + group).encode()).hexdigest()[:12]
        event_id = hashlib.sha256(f'{group_key}\0{mid}\0{slot}'.encode()).hexdigest()
        return group_key, event_id

    def record(self, group, mid, slot, verdict, source, score=None, delivery=None):
        group_key, event_id = self.event_keys(group, mid, slot)
        if source in ('download_error', 'review_error'):
            verdict = 'ERROR'
        now = int(time.time())
        with self.conn:
            self.conn.execute('DELETE FROM image_review_outbox WHERE observed<?', (now - CACHE_SECONDS,))
            self.conn.execute("""INSERT INTO image_review_outbox VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(scope,event_id) DO UPDATE SET verdict=excluded.verdict,
                  source=excluded.source,score=excluded.score,delivery=excluded.delivery
                WHERE image_review_outbox.verdict IN ('ERROR','UNKNOWN')""",
                (self.scope, event_id, now, group_key, slot, verdict, source, score, delivery))

    async def flush(self, send):
        rows = self.conn.execute("""SELECT event_id,observed,group_key,slot,verdict,source,score,delivery
            FROM image_review_outbox WHERE scope=? ORDER BY observed,rowid LIMIT 100""", (self.scope,)).fetchall()
        keys = ('event_id', 'observed', 'group_key', 'slot', 'verdict', 'source', 'score', 'delivery')
        if rows and await send([dict(zip(keys, row)) for row in rows]):
            with self.conn:
                self.conn.executemany("""DELETE FROM image_review_outbox
                    WHERE scope=? AND event_id=? AND verdict=?""", [(self.scope, r[0], r[4]) for r in rows])

    def exact(self, digest):
        row = self.conn.execute('''SELECT verdict FROM image_verdicts
            WHERE scope=? AND digest=? AND checked>?''',
            (self.scope, digest, time.time() - CACHE_SECONDS)).fetchone()
        return row[0] if row else None

    def similar(self, signature):
        if not signature:
            return None, None
        aspect = signature[0]
        rows = self.conn.execute('''SELECT verdict,aspect,red,green,blue,contrast,gradient,level
            FROM image_verdicts WHERE scope=? AND checked>? AND verdict IS NOT NULL AND aspect BETWEEN ? AND ?
            AND red BETWEEN ? AND ? AND green BETWEEN ? AND ? AND blue BETWEEN ? AND ?''',
            (self.scope, time.time() - CACHE_SECONDS, aspect / 1.01, aspect / .99,
             *(bound for v in signature[1:4] for bound in (v - 3, v + 3))))
        hits = {}
        for row in rows:
            score = similarity(signature, row[1:])
            if score >= MIN_SIMILARITY:
                verdict = row[0]
                hits[verdict] = max(score, hits.get(verdict, 0))
        # Conflicting neighbours must be resolved by the model.
        return hits.popitem() if len(hits) == 1 else (None, None)

    async def _classify(self, digest, signature, image):
        verdict = await self.classify(image)
        if verdict not in ('EXPLICIT', 'SOFT_PORN', 'SEXUAL_HINT', 'SAFE'):
            return 'UNKNOWN'
        now = time.time()
        # Only model decisions become references, preventing similarity drift.
        with self.conn:
            self.conn.execute('DELETE FROM image_verdicts WHERE checked<=?', (now - CACHE_SECONDS,))
            self.conn.execute('''INSERT OR REPLACE INTO image_verdicts
                (scope,digest,checked,verdict,aspect,red,green,blue,contrast,gradient,level)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                (self.scope, digest, now, verdict, *(signature or (None,) * 7)))
            self.conn.execute('''DELETE FROM image_verdicts WHERE rowid IN
                (SELECT rowid FROM image_verdicts ORDER BY checked DESC LIMIT -1 OFFSET ?)''', (CACHE_SIZE,))
        return verdict

    async def review(self, digest, data, *, event=None):
        verdict, source, score, preview = await self._review(digest, data)
        if event and source != 'small':
            delivery = None
            if verdict in HIT_LABELS and self.forward:
                group_key, event_id = self.event_keys(*event)
                try:
                    # For exact cache hits we still need this attachment's own image.
                    if not preview:
                        async with self.decoding:
                            _, preview = await asyncio.to_thread(prepare_image, data)
                    delivery = await self.forward(event_id, group_key, event[2], HIT_LABELS[verdict], preview)
                except Exception as exc:
                    LOG.warning('IMAGE_FORWARD_FAILED error=%s', type(exc).__name__)
                    delivery = 'unavailable'
            self.record(*event, verdict, source, score, delivery)
        return verdict, source, score

    async def _review(self, digest, data):
        hit = self.exact(digest)
        if hit is not None:
            return hit, 'exact', 100, None
        if digest in self.pending:
            return await asyncio.shield(self.pending[digest][1]), 'pending', 100, None
        async with self.decoding:
            signature, image = await asyncio.to_thread(prepare_image, data)
            if image is None:
                return None, 'small', None, None
            # A concurrent review may have finished while we decoded this file.
            hit = self.exact(digest)
            if hit is not None:
                return hit, 'exact', 100, image
            hit, score = self.similar(signature)
            if hit is not None:
                return hit, 'similar', score, image
            for key, (other, task) in self.pending.items():
                score = 100 if key == digest else similarity(signature, other)
                if score >= MIN_SIMILARITY:
                    source = 'pending'
                    break
            else:
                source, score = 'model', None
                task = asyncio.create_task(self._classify(digest, signature, image))
                self.pending[digest] = (signature, task)
                task.add_done_callback(lambda _: self.pending.pop(digest, None))
        return await asyncio.shield(task), source, score, image
