import asyncio
import base64
import hashlib
from io import BytesIO
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image, ImageDraw
from aiohttp import web
from aiohttp.test_utils import TestServer

from bot import KnowledgeBot, Retriever, SeenMessages
from compat import FullGroupMessage
from image_moderation import ImageModeration, prepare_image, similarity


def fixture(size=(800, 600), fmt='PNG', color='navy'):
    frame = Image.new('RGB', size, 'white')
    ImageDraw.Draw(frame).polygon([(0, 0), (size[0], size[1]), (0, size[1])], fill=color)
    out = BytesIO()
    frame.save(out, fmt, quality=87)
    return out.getvalue()


def decoded(url):
    return Image.open(BytesIO(base64.b64decode(url.split(',')[1])))


class ImageReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.model = AsyncMock(return_value='EXPLICIT')
        self.cache = ImageModeration(self.conn, 'kb', self.model)

    def test_downscale_only_without_padding(self):
        for before, after in [((1920, 1080), (546, 307)), ((900, 1800), (273, 546)),
                              ((546, 546), (546, 546)), ((300, 270), (300, 270)),
                              ((255, 256), (255, 256))]:
            with self.subTest(before=before):
                _, url = prepare_image(fixture(before))
                with decoded(url) as img:
                    self.assertEqual(img.size, after)
                    self.assertLess(img.getpixel((0, img.height - 1))[0], 30)
        self.assertEqual(prepare_image(fixture((255, 255))), (None, None))

    def test_animated_image_uses_multiple_frames_and_no_perceptual_cache(self):
        frames = [Image.new('RGB', (600, 400), color) for color in ('red', 'blue')]
        out = BytesIO()
        frames[0].save(out, 'GIF', save_all=True, append_images=frames[1:])
        sig, url = prepare_image(out.getvalue())
        self.assertIsNone(sig)
        with decoded(url) as img:
            self.assertEqual(img.size, (546, 364))
            self.assertGreater(img.getpixel((10, 10))[0], 220)
            self.assertGreater(img.getpixel((500, 320))[2], 220)

    async def test_95_percent_cutoff_on_both_compressed_fingerprints(self):
        original, image = prepare_image(fixture())
        with decoded(image) as jpeg:
            from image_moderation import _signature
            self.assertEqual(original, _signature(jpeg))
        await self.cache._classify('a', original, image)
        # 12 of 256 bits different is 95.31%, 13 is 94.92%. Either hash can match.
        for distances in ((12, 80), (80, 12), (13, 13), (13, 80)):
            other = list(original)
            for index, bits in enumerate(distances, 5):
                changed = int.from_bytes(other[index], 'big') ^ ((1 << bits) - 1)
                other[index] = changed.to_bytes(32, 'big')
            expected = 100 * (256 - min(distances)) / 256
            self.assertEqual(similarity(original, other), expected)
            self.assertEqual(self.cache.similar(other),
                             ('EXPLICIT', expected) if expected >= 95 else (None, None))

    async def test_new_categories_preserved_on_exact_and_near_hits(self):
        for verdict, color in [('SOFT_PORN', 'green'), ('SEXUAL_HINT', 'red')]:
            self.model.return_value = verdict
            image = fixture(color=color)
            self.assertEqual(await self.cache.review(color, image), (verdict, 'model', None))
            self.assertEqual(await self.cache.review(color, image), (verdict, 'exact', 100))
            near = await self.cache.review(color + '2', fixture((400, 300), color=color))
            self.assertEqual(near[:2], (verdict, 'similar'))
        self.assertEqual(self.model.await_count, 2)

    async def test_binary_cache_is_not_reused(self):
        with sqlite3.connect(':memory:') as conn:
            conn.execute("""CREATE TABLE image_verdicts (scope TEXT, digest TEXT, checked REAL,
                explicit INTEGER, aspect REAL, red INTEGER, green INTEGER, blue INTEGER,
                contrast INTEGER, gradient BLOB, level BLOB, PRIMARY KEY(scope, digest))""")
            conn.execute("INSERT INTO image_verdicts(scope,digest,checked,explicit) VALUES('v2:kb','a',9999999999,0)")
            cache = ImageModeration(conn, 'kb', self.model)
            self.model.return_value = 'SEXUAL_HINT'
            self.assertEqual(await cache.review('a', fixture()), ('SEXUAL_HINT', 'model', None))
            self.assertEqual(cache.exact('a'), 'SEXUAL_HINT')

    async def test_exact_near_and_unrelated_images(self):
        original = fixture()
        self.assertEqual(await self.cache.review('a', original), ('EXPLICIT', 'model', None))
        reopened = ImageModeration(self.conn, 'kb', self.model)
        self.assertEqual(await reopened.review('a', b''), ('EXPLICIT', 'exact', 100))
        verdict, source, score = await reopened.review('b', fixture((400, 300), 'JPEG'))
        self.assertEqual((verdict, source), ('EXPLICIT', 'similar'))
        self.assertGreaterEqual(score, 95)
        self.model.assert_awaited_once()
        self.model.return_value = 'SAFE'
        self.assertEqual(await reopened.review('c', fixture(color='red')), ('SAFE', 'model', None))
        self.assertEqual((await reopened.review('d', fixture((400, 300), color='red')))[:2], ('SAFE', 'similar'))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM image_verdicts').fetchone()[0], 2)
        self.assertIsNone(ImageModeration(self.conn, 'other', self.model).exact('a'))
        self.conn.execute('UPDATE image_verdicts SET checked=0')
        self.assertEqual(await reopened.review('a', original), ('SAFE', 'model', None))

    async def test_concurrent_duplicates_and_unknown(self):
        async def slow(_):
            await asyncio.sleep(.1)
            return 'SAFE'
        self.model.side_effect = slow
        data = fixture()
        results = await asyncio.gather(*(self.cache.review(key, data) for key in ('a', 'a', 'b')))
        self.assertTrue(all(verdict == 'SAFE' for verdict, _, _ in results))
        self.model.assert_awaited_once()
        self.model.side_effect = ['UNKNOWN', 'EXPLICIT']
        other = fixture(color='green')
        self.assertEqual(await self.cache.review('c', other), ('UNKNOWN', 'model', None))
        self.assertEqual(await self.cache.review('c', other), ('EXPLICIT', 'model', None))

    async def test_bounded_cache_and_conflicting_matches(self):
        data = fixture()
        signature, image = prepare_image(data)
        await self.cache.review('first', data)
        self.model.return_value = 'SAFE'
        await self.cache._classify('second', signature, image)
        with patch('image_moderation.CACHE_SIZE', 2):
            self.assertEqual(await self.cache.review('third', data), ('SAFE', 'model', None))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM image_verdicts').fetchone()[0], 2)

    async def test_retriever_uses_moderation_settings_and_read_key_for_review(self):
        requests = []

        async def settings(request):
            requests.append(request.headers['Authorization'])
            return web.json_response({'sensitive_words': [], 'image_moderation_enabled': True})

        async def classify(request):
            requests.append((request.headers['Authorization'], await request.json()))
            return web.json_response({'verdict': 'SAFE'})

        app = web.Application()
        app.router.add_get('/moderation-settings', settings)
        app.router.add_post('/group-image-review', classify)
        async with TestServer(app) as server:
            client = Retriever(str(server.make_url('/retrieve')), 'read', 'kb')
            client.moderation_token = 'moderate'
            self.assertTrue((await client.moderation_settings())['image_moderation_enabled'])
            self.assertEqual(await client.review_image('fixture'), 'SAFE')
        self.assertEqual(requests, ['Bearer moderate', ('Bearer read', {
            'kb_id': 'kb', 'image_data_urls': ['fixture']})])


class ImageGroupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen = SeenMessages(':memory:')
        self.addCleanup(self.seen.conn.close)
        self.settings = {'image_moderation_enabled': True}
        self.model = AsyncMock(return_value='EXPLICIT')
        retriever = SimpleNamespace(kb_id='kb', moderation_settings=AsyncMock(return_value=self.settings),
                                    review_image=self.model)
        self.bot = KnowledgeBot(retriever, self.seen)
        self.bot.recall_group_message = AsyncMock()
        self.bot.answer = AsyncMock()
        self.bot.learner = Mock()
        self.files = {'big': fixture(), 'small': fixture((255, 255)), 'other': fixture(color='red')}

        async def download(url, api, buffer=None):
            data = self.files[url]
            if buffer is not None:
                buffer.extend(data)
            return hashlib.sha256(data).hexdigest()
        mock = patch('image_history.hash_image', side_effect=download)
        self.download = mock.start()
        self.addCleanup(mock.stop)

    def message(self, *images, mid='m'):
        return FullGroupMessage(None, 'event', {
            'id': mid, 'group_openid': 'g', 'author': {'member_openid': 'user'},
            'timestamp': '2026-12-01T00:00:00Z', 'content': '测试图片',
            'attachments': [{'content_type': 'image/png', **image} for image in images]}, 'bot')

    async def test_observe_all_images_no_recall_or_suppression_and_retry_report(self):
        event = self.message({'url': 'big', 'is_emoji': True}, {'url': 'small'},
                             {'url': 'other'}, {'url': 'big'})
        await asyncio.gather(self.bot.on_group_message_create(event), self.bot.on_group_at_message_create(event))
        await self.bot.on_group_message_create(event)
        await self.bot.on_group_message_create(self.message({'url': 'other'}, mid='another'))
        self.assertEqual(self.model.await_count, 2)
        self.bot.recall_group_message.assert_not_awaited()
        self.bot.answer.assert_awaited()
        self.bot.learner.observe.assert_called()
        self.assertFalse(self.seen.moderated('g', 'm'))
        self.assertEqual(self.seen.pending_moderation_recalls(), [])
        self.assertEqual(self.bot._recall_context('g'), [])
        self.assertEqual(self.seen.conn.execute('SELECT count(*) FROM image_occurrences').fetchone()[0], 5)
        sender = AsyncMock(side_effect=[False, True])
        await self.bot.image_moderation.flush(sender)
        events = sender.await_args.args[0]
        self.assertEqual([e['source'] for e in events], ['model', 'model', 'exact'])
        self.assertEqual([e['slot'] for e in events], [2, 3, 0])
        self.assertTrue(all(e['verdict'] == 'EXPLICIT' for e in events))
        self.assertNotIn('测试图片', str(events))
        self.assertNotIn('url', str(events))
        await self.bot.image_moderation.flush(sender)
        self.assertEqual(sender.await_args.args[0], events)
        await self.bot.image_moderation.flush(sender)
        self.assertEqual(sender.await_count, 2)

    async def test_sticker_small_quoted_and_disabled_pass(self):
        event = self.message({'url': 'big', 'is_sticker': True}, {'url': 'small'},
                             {'url': 'big', 'emoji_id': 'abc'}, {'url': 'other', 'sub_type': 1})
        event.sweet_quoted_images = [{'url': 'other', 'content_type': 'image/png'}]
        await self.bot.on_group_message_create(event)
        self.settings['image_moderation_enabled'] = False
        await self.bot.on_group_message_create(self.message({'url': 'other'}, mid='two'))
        self.model.assert_not_awaited()
        self.bot.recall_group_message.assert_not_awaited()
        self.assertEqual(self.seen.conn.execute('SELECT count(*) FROM image_occurrences').fetchone()[0], 5)

    async def test_failed_review_does_not_skip_next_image_or_cache_failure(self):
        self.model.side_effect = [asyncio.TimeoutError(), 'EXPLICIT', 'SAFE']
        await self.bot.on_group_message_create(self.message({'url': 'big'}, {'url': 'other'}))
        await self.bot.on_group_message_create(self.message({'url': 'big'}, mid='again'))
        self.bot.recall_group_message.assert_not_awaited()
        self.assertEqual(self.model.await_count, 3)
        rows = self.seen.conn.execute('SELECT verdict FROM image_review_outbox ORDER BY rowid').fetchall()
        self.assertEqual(rows, [('ERROR',), ('EXPLICIT',), ('SAFE',)])
