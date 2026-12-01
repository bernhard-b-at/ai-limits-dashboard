from array import array
import ctypes
import io
import re
import sys
import unicodedata
from unittest import TestCase, skipUnless

from languages import CATALOG, MESSAGES, NAMES, message, resolve_language, unique_keys
from leitstand import LEITSTAND_HTML
from mac_server import DEFAULT_CONFIG
from pi_display import FixedInfo, frame_layout, pack_pixels, write_frame
from web_ui import HTML_PAGE, config_patch

try:
    import numpy
    from PIL import Image, ImageDraw
except ImportError:
    numpy = Image = ImageDraw = None


class LocaleTests(TestCase):
    def test_regional_and_script_fallbacks(self):
        self.assertEqual(resolve_language("es-MX"), "es")
        self.assertEqual(resolve_language("zh_TW"), "zh-Hant")
        self.assertEqual(resolve_language("zh-Hans-SG"), "zh-Hans")
        self.assertEqual(resolve_language("zh-Hans-TW"), "zh-Hans")
        self.assertEqual(resolve_language("iw-IL"), "he")
        self.assertEqual(resolve_language("xx-ZZ"), "en")
        self.assertEqual(message("ja", "settings"), "設定")
        self.assertEqual(set(NAMES), set(MESSAGES))
        self.assertTrue(all(all(catalog.values()) for catalog in MESSAGES.values()))

    def test_catalog_entries_have_identical_clean_keys_and_strings(self):
        expected = set(MESSAGES["en"])
        for code, catalog in CATALOG.items():
            with self.subTest(code=code):
                self.assertIn(catalog["direction"], ("ltr", "rtl"))
                self.assertEqual(set(catalog["messages"]), expected)
                for value in [catalog["name"], *catalog["messages"].values()]:
                    self.assertEqual(value, unicodedata.normalize("NFC", value))
                    self.assertEqual(value, value.strip())
                    self.assertNotIn("\ufffd", value)
        html = HTML_PAGE + LEITSTAND_HTML
        used = re.findall(r"""data-text="([^"]+)"|\btr\('([a-z_]+)'\)""", html)
        self.assertLessEqual({label or call for label, call in used}, expected)
        with self.assertRaisesRegex(ValueError, "Duplicate translation key"):
            unique_keys([("settings", "Settings"), ("settings", "Configuration")])

    def test_language_is_validated_with_existing_config(self):
        self.assertEqual(config_patch({"language": "ar", "demo_mode": True}, DEFAULT_CONFIG),
                         {"language": "ar", "demo_mode": True})
        self.assertEqual(config_patch({"language": []}, DEFAULT_CONFIG), {})


class FramebufferTests(TestCase):
    def make_layout(self, bits=16):
        fixed = FixedInfo()
        fixed.visual, fixed.line_length, fixed.smem_len = 2, 12, 48
        var = array("I", [2, 2, 3, 4, 1, 1, bits, 0] + [0] * 32)
        var[8:17] = array("I", [11, 5, 0, 5, 6, 0, 0, 5, 0] if bits == 16 else
                               [16, 8, 0, 8, 8, 0, 0, 8, 0])
        return frame_layout(fixed, var, 2, 2)

    def test_stride_and_visible_offset(self):
        layout = self.make_layout()
        self.assertEqual((layout.stride, layout.offset), (12, 14))
        stream = io.BytesIO(bytearray(48))
        write_frame(stream, layout, b"ABCD1234")
        self.assertEqual(stream.getvalue()[14:18], b"ABCD")
        self.assertEqual(stream.getvalue()[18:26], bytes(8))
        self.assertEqual(stream.getvalue()[26:30], b"1234")

    @skipUnless(sys.platform.startswith("linux"), "Linux ioctl structure")
    def test_fixed_screeninfo_matches_linux_user_abi(self):
        self.assertEqual(ctypes.sizeof(FixedInfo), 80 if ctypes.sizeof(ctypes.c_ulong) == 8 else 68)
        self.assertEqual(FixedInfo.line_length.offset, 48 if ctypes.sizeof(ctypes.c_ulong) == 8 else 44)

    @skipUnless(Image is not None, "optional Pi graphics dependencies")
    def test_pixel_formats_and_rotation(self):
        image = Image.new("RGB", (2, 2))
        image.putdata([(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)])
        self.assertEqual(pack_pixels(image, 100, False, self.make_layout(16)), b"\x00\xf8\xe0\x07\x1f\x00\xff\xff")
        self.assertEqual(pack_pixels(image, 100, True, self.make_layout(24))[:3], b"\xff\xff\xff")
        self.assertEqual(pack_pixels(image, 100, False, self.make_layout(32))[:4], b"\x00\x00\xff\x00")

    @skipUnless(Image is not None, "optional Pi graphics dependencies")
    def test_pi_menu_draws_and_header_opens_it(self):
        import monitor
        from unittest.mock import patch

        for language in ("en", "es", "ar", "zh-Hant"):
            image = Image.new("RGB", (320, 240))
            monitor.draw_settings(ImageDraw.Draw(image), {**monitor.DEFAULT_CONFIG, "language": language})
            self.assertIsNotNone(image.getbbox())
        with patch.dict(monitor.state, {"settings_open": False, "wifi_open": False}):
            with patch.dict(monitor.config, monitor.DEFAULT_CONFIG), patch.object(monitor, "save_config") as save:
                monitor.handle_tap(310, 12)
                self.assertTrue(monitor.state["settings_open"])
                monitor.handle_tap(280, 44)
                self.assertEqual(monitor.config["language"], "en")
                save.assert_called_once()
