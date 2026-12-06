"""Exercise a language-bearing stock Next build through the actual dot loader."""

import tempfile
from pathlib import Path

import nxc
import test_nexclash_dot as T
import test_nexclash_menu as menu_tests
from test_nexclash_menu import GAME, PATCH


@T.needs_tools
class StockGraphics(T.Base):
    run_menu = menu_tests.LoaderMenuNex.run_menu

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            original = folder / "game_v3.z80"
            original.write_bytes(GAME)
            bare = folder / "base.nex"
            bare.write_bytes(nxc.apply(PATCH, game=GAME))
            lang = folder / "language.nex"
            lang.write_bytes(nxc.apply(PATCH, game=GAME, language="Vector"))
            stock = folder / "stock.nex"
            stock.write_bytes(nxc.apply(PATCH, game=GAME, colours="Painted"))
            cls.pair, _ = nxc.make(
                str(original),
                bare,
                {"file": original.name},
                {
                    "game_language_name": "English",
                    "stock_graphics": "Original graphics",
                },
                colours={"Original graphics": stock},
                languages={"Spanish": lang},
            )

    def test_off_keeps_language_selectable(self):
        menu = self.run_menu(self.pair, GAME, ["game_v3.z80"], ("1", "2", "enter"))
        self.assertIn("[Spanish]", menu.screens[-2])
        self.assertEqual(
            bytes(menu.written[T.NEX]),
            nxc.original_with_pokes(self.pair, GAME, (), language="Spanish"),
        )

    def test_stock_default_and_export(self):
        for key in ("enter", "space"):
            with self.subTest(key=key):
                menu = self.run_menu(self.pair, GAME, ["game_v3.z80"], ("1", key))
                self.assertEqual(
                    bytes(menu.written[T.NEX]),
                    nxc.apply_enter(self.pair, GAME, colours="Original graphics"),
                )

    def test_existing_patch_still_returns_its_original(self):
        self.assertIsNone(nxc.stock_graphics(PATCH))
        self.assertEqual(nxc.original_with_pokes(PATCH, GAME, ()), GAME)
