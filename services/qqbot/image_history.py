"""Group-scoped image history. Only hashes and event metadata reach SQLite."""
import asyncio
import base64
from datetime import datetime, timezone, timedelta
import hashlib
import ipaddress
from io import BytesIO
import logging
import re
from urllib.parse import urlsplit

import aiohttp
from compat import is_sticker

LOG = logging.getLogger('knowledge-bot')
MAX_BYTES = 20 * 1024 * 1024
MAX_VISION_IMAGE_BYTES = 4 * 1024 * 1024
MAX_SOURCE_VISION_IMAGE_BYTES = 12 * 1024 * 1024
MAX_VISION_IMAGE_PIXELS = 48_000_000
BEIJING = timezone(timedelta(hours=8))


def field(obj, key, default=''):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def small_image(attachment):
    try:
        return all(0 < int(field(attachment, name)) <= 255 for name in ('width', 'height'))
    except (TypeError, ValueError, OverflowError):
        return False  # Missing SDK dimensions are checked on the downloaded file.


class PublicResolver(aiohttp.resolver.ThreadedResolver):
    async def resolve(self, host, port=0, family=0):
        addresses = await super().resolve(host, port, family)
        if any(not ipaddress.ip_address(row['host']).is_global for row in addresses):
            raise ValueError('Non-public image address')
        return addresses


def image_url(value):
    value = str(value or '')
    if value.startswith('//'):
        value = 'https:' + value
    elif '://' not in value:
        value = 'https://' + value
    parts = urlsplit(value)
    host = (parts.hostname or '').lower()
    if (parts.scheme not in ('http', 'https') or parts.username or parts.password
            or parts.port not in (None, 80, 443)
            or not any(host.endswith('.' + domain) for domain in ('qpic.cn', 'qq.com', 'qq.com.cn'))):
        raise ValueError('Unsupported image URL')
    # QQ may deliver scheme-less or HTTP URLs; only fetch with TLS.
    return parts._replace(scheme='https', netloc=host).geturl()


async def hash_image(url, api=None, buffer=None):
    url = image_url(url)
    headers = {'Accept-Encoding': 'identity'}
    # The media host requires bot auth. Never send credentials to other hosts or redirects.
    if urlsplit(url).hostname == 'multimedia.nt.qq.com.cn':
        token = getattr(getattr(api, '_http', None), '_token', None)
        if token is not None:
            await token.check_token()
            headers['Authorization'] = token.get_string()
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), limit=1)
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=15),
                                     auto_decompress=False) as session:
        async with session.get(url, headers=headers, allow_redirects=False) as response:
            if response.status != 200:
                raise ValueError('Image HTTP failure')
            if response.content_length is not None and response.content_length > MAX_BYTES:
                raise ValueError('Image too large')
            digest, size = hashlib.sha256(), 0
            async for chunk in response.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('Image too large')
                digest.update(chunk)
                if buffer is not None:
                    buffer.extend(chunk)
            if not size:
                raise ValueError('Empty image')
            return digest.hexdigest()


def image_mime(data):
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('Unsupported image format')


def compress_vision_image(data):
    """Resize and JPEG-encode a large vision input under the model size limit."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise ValueError('Image compression is unavailable') from exc

    try:
        with Image.open(BytesIO(data)) as source:
            width, height = source.size
            if width <= 0 or height <= 0 or width * height > MAX_VISION_IMAGE_PIXELS:
                raise ValueError('Image dimensions exceed the vision limit')
            # Vision models consume a still image, so use the first frame of an animation.
            source.seek(0)
            frame = ImageOps.exif_transpose(source)
            frame.load()
            transparent = 'A' in frame.getbands() or 'transparency' in frame.info
            if transparent:
                rgba = frame.convert('RGBA')
                background = Image.new('RGB', rgba.size, 'white')
                background.paste(rgba, mask=rgba.getchannel('A'))
                rgb = background
            else:
                rgb = frame.convert('RGB')

            resampling = getattr(Image, 'Resampling', Image).LANCZOS
            max_edge = min(max(rgb.size), 4096)
            while max_edge >= 256:
                resized = rgb.copy()
                if max(resized.size) > max_edge:
                    resized.thumbnail((max_edge, max_edge), resampling)
                for quality in (88, 80, 72, 64):
                    output = BytesIO()
                    resized.save(output, format='JPEG', quality=quality,
                                 optimize=True, progressive=True)
                    encoded = output.getvalue()
                    if len(encoded) <= MAX_VISION_IMAGE_BYTES:
                        return encoded
                max_edge = int(max_edge * 0.8)
    except ValueError:
        raise
    except Exception as exc:
        # Pillow exposes different decoder exceptions for corrupt formats.
        raise ValueError('Image cannot be compressed for vision input') from exc
    raise ValueError('Image cannot be compressed below the vision size limit')


async def read_image_data_url(url, api=None):
    """Fetch one QQ image into bounded memory for this reply; never write it to disk."""
    url = image_url(url)
    headers = {'Accept-Encoding': 'identity'}
    if urlsplit(url).hostname == 'multimedia.nt.qq.com.cn':
        token = getattr(getattr(api, '_http', None), '_token', None)
        if token is not None:
            await token.check_token()
            headers['Authorization'] = token.get_string()
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), limit=1)
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=15),
                                     auto_decompress=False) as session:
        async with session.get(url, headers=headers, allow_redirects=False) as response:
            if response.status != 200:
                raise ValueError('Image HTTP failure')
            if response.content_length is not None and response.content_length > MAX_SOURCE_VISION_IMAGE_BYTES:
                raise ValueError('Source image exceeds 12 MiB')
            chunks, size = [], 0
            async for chunk in response.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_SOURCE_VISION_IMAGE_BYTES:
                    raise ValueError('Source image exceeds 12 MiB')
                chunks.append(chunk)
    data = b''.join(chunks)
    if not data:
        raise ValueError('Empty image')
    mime = image_mime(data)
    if len(data) > MAX_VISION_IMAGE_BYTES:
        data = await asyncio.to_thread(compress_vision_image, data)
        mime = 'image/jpeg'
    encoded = base64.b64encode(data).decode('ascii')
    return f'data:{mime};base64,{encoded}'


class ImageHistory:
    def __init__(self, connection):
        self.conn = connection
        self.capacity = asyncio.Semaphore(4)
        self.review_capacity = asyncio.Semaphore(2)
        self.pending = {}
        self.conn.executescript('''
            CREATE TABLE IF NOT EXISTS image_occurrences (
                group_id TEXT NOT NULL, message_id TEXT NOT NULL, slot INTEGER NOT NULL,
                msg_idx TEXT NOT NULL, hash TEXT, member_id TEXT NOT NULL,
                member_name TEXT NOT NULL, sent_at REAL NOT NULL,
                PRIMARY KEY (group_id, message_id, slot)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS image_hash_history
                ON image_occurrences(group_id, hash, sent_at);
            CREATE INDEX IF NOT EXISTS image_message_index
                ON image_occurrences(group_id, msg_idx);
        ''')

    async def observe(self, message, reviewer=None):
        group, mid = field(message, 'group_openid'), field(message, 'id')
        attachments = field(message, 'attachments', []) or []
        images = [(i, a) for i, a in enumerate(attachments)
                  if str(field(a, 'content_type')).lower().split('/')[0] == 'image']
        if not group or not mid or not images:
            return
        key = (group, mid)
        if key in self.pending:
            return await asyncio.shield(self.pending[key])
        task = asyncio.create_task(self._record(message, images, reviewer))
        self.pending[key] = task
        try:
            return await asyncio.shield(task)
        finally:
            if task.done():
                self.pending.pop(key, None)
            else:
                task.add_done_callback(lambda _: self.pending.pop(key, None))

    async def _record(self, message, images, reviewer):
        group, mid = message.group_openid, message.id
        meta = field(message, 'sweet_learning', {}) or {}
        idx = meta.get('msg_idx', '')
        author = field(message, 'author', None)
        member = field(author, 'member_openid')
        name = field(message, 'sweet_sender_name') or field(author, 'username') or field(author, 'nickname')
        try:
            at = datetime.fromisoformat(str(message.timestamp).replace('Z', '+00:00'))
            if at.tzinfo is None:
                raise ValueError('Missing timezone')
            sent_at = at.timestamp()
        except (AttributeError, ValueError, TypeError, OverflowError):
            LOG.warning('IMAGE_RECORD_FAILED reason=invalid_timestamp')
            sent_at = None
        record = bool(member and sent_at is not None)
        if record:
            with self.conn:
                self.conn.executemany('''INSERT INTO image_occurrences VALUES(?,?,?,?,NULL,?,?,?)
                    ON CONFLICT(group_id,message_id,slot) DO UPDATE SET
                    msg_idx=CASE WHEN excluded.msg_idx<>'' THEN excluded.msg_idx ELSE image_occurrences.msg_idx END''',
                    [(group, mid, slot, idx, member, str(name or '')[:100], sent_at) for slot, _ in images])
        for slot, attachment in images:
            review = reviewer is not None and not is_sticker(attachment) and not small_image(attachment)
            row = self.conn.execute('SELECT hash FROM image_occurrences WHERE group_id=? AND message_id=? AND slot=?',
                                    (group, mid, slot)).fetchone()
            if not review and (not record or (row and row[0])):
                continue
            if review and row and row[0] and reviewer.exact(row[0]) is not None:
                continue
            async with self.review_capacity if review else self.capacity:
                buffer = bytearray() if review else None
                try:
                    digest = await hash_image(field(attachment, 'url'), field(message, '_api', None), buffer)
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError, RuntimeError) as exc:
                    LOG.warning('IMAGE_HASH_FAILED error=%s', type(exc).__name__)
                    if review:
                        reviewer.record(group, mid, slot, None, 'download_error')
                    buffer = None
                    continue
                if review:
                    try:
                        verdict, source, score = await reviewer.review(digest, buffer)
                    except Exception as exc:
                        # Keep the original /old digest and continue reviewing later attachments.
                        LOG.warning('IMAGE_REVIEW_FAILED error=%s', type(exc).__name__)
                        verdict, source, score = None, 'review_error', None
                    finally:
                        buffer = None
                    if source != 'small':
                        reviewer.record(group, mid, slot, verdict, source, score)
                if record:
                    with self.conn:
                        self.conn.execute('UPDATE image_occurrences SET hash=? WHERE group_id=? AND message_id=? AND slot=?',
                                          (digest, group, mid, slot))

    async def lookup(self, message):
        meta = field(message, 'sweet_learning', {}) or {}
        ref = meta.get('reference') or {}
        mid, idx = ref.get('message_id', ''), ref.get('msg_idx', '')
        quoted = field(message, 'sweet_quoted_images', []) or []
        if not mid and not idx and not quoted:
            return '请引用一条图片消息，再发送 /old。'
        group = field(message, 'group_openid')
        def rows():
            # Prefer exact message IDs; do not mix distinct messages on an index collision.
            found = self.conn.execute('SELECT message_id,slot,hash FROM image_occurrences WHERE group_id=? AND message_id=? ORDER BY slot', (group, mid)).fetchall() if mid else []
            return found or (self.conn.execute('SELECT message_id,slot,hash FROM image_occurrences WHERE group_id=? AND msg_idx=? ORDER BY slot', (group, idx)).fetchall() if idx else [])
        records = rows()
        for message_id in dict.fromkeys(r[0] for r in records):
            task = self.pending.get((group, message_id))
            if task:
                await asyncio.shield(task)
        records = rows()
        if not records and quoted:
            # QQ reference indices need not equal the original delivery index.
            # Match the quoted bytes against existing group history without incrementing it.
            for slot, attachment in enumerate(quoted):
                try:
                    async with self.capacity:
                        digest = await hash_image(field(attachment, 'url'), field(message, '_api', None))
                    records.append(('', slot, digest))
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError, RuntimeError) as exc:
                    LOG.warning('IMAGE_QUOTE_HASH_FAILED error=%s', type(exc).__name__)
                    records.append(('', slot, None))
            LOG.info('IMAGE_QUOTE_LOOKUP images=%s', len(records))
        if not records:
            LOG.info('IMAGE_REFERENCE_MISS has_mid=%s has_idx=%s quoted_images=%s', bool(mid), bool(idx), len(quoted))
            return '没有找到这条引用消息的图片记录。只能查询启用后机器人在本群收到的图片。'
        parts = []
        for _, slot, digest in records[:10]:
            prefix = f'图片 {slot + 1}：' if len(records) > 1 else ''
            if not digest:
                parts.append(prefix + '图片未能完成哈希记录（下载失败或超过20MB），暂时无法统计。')
                continue
            count = self.conn.execute('SELECT count(*) FROM image_occurrences WHERE group_id=? AND hash=?', (group, digest)).fetchone()[0]
            if not count:
                parts.append(prefix + '本群还没有这张图的发送记录，无法确认首次发送者。请重新发送原图后再引用查询。')
                continue
            member, name, at = self.conn.execute('''SELECT member_id,member_name,sent_at FROM image_occurrences
                WHERE group_id=? AND hash=? ORDER BY sent_at,message_id,slot LIMIT 1''', (group, digest)).fetchone()
            safe_name = re.sub(r'[@<>\x00-\x1f]', '', name)[:60]
            safe_name = safe_name.strip()
            if safe_name == member or re.fullmatch(r'[A-Za-z0-9_-]{16,128}', safe_name):
                safe_name = ''
            display_name = safe_name or '昵称未记录的群友'
            first = '这是第一次发送。' if count == 1 else ''
            parts.append(f'{prefix}{first}这张图在本群已记录 {count} 次。\n最早发送：{display_name}\n首次时间：{datetime.fromtimestamp(at, BEIJING):%Y-%m-%d %H:%M:%S}（北京时间）')
        if len(records) > 10:
            parts.append('本条消息图片较多，仅展示前10张的统计。')
        return '\n\n'.join(parts)
