"""Испытания на временной базе. Реальные покупки не затрагиваются."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.exceptions import InvalidSignature
from chain import reward, replay, Ed25519PublicKey
from server import Service


class ClubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.app = Service(cls.folder)
        cls.login = {"login": "sample", "password": "for-tests-only"}
        cls.a = cls.app.api("register", cls.login, "")["token"]
        cls.b = cls.app.api("register", dict(cls.login, login="second"), "")["token"]

    @classmethod
    def tearDownClass(cls):
        cls.app.close()
        cls.tmp.cleanup()

    def api(self, action, data=None, key=None):
        return self.app.api(action, data or {}, key or self.a)

    def checkout(self, number, spend=0):
        items = [1, 0, 0, 2, 0, 0, 0, 0] if not spend else [0, 0, 0, 0, 1, 0, 0, 0]
        return self.api("place", dict(items=items, spend=spend, shop=1, request=number))["number"]

    def pay(self, number):
        return self.api("pay", {"id": number}, self.app.staff)

    def test_01_login(self):
        token = self.api("login", self.login)["token"]
        self.assertEqual(self.api("state", key=token)["balance"], 0)
        self.api("logout", key=token)
        with self.assertRaises(ValueError):
            self.api("state", key=token)

    def test_02_duplicate(self):
        with self.assertRaises(ValueError):
            self.api("register", self.login)

    def test_03_password(self):
        with self.assertRaises(ValueError):
            self.api("login", dict(self.login, password="invalid-password"))

    def test_04_profile(self):
        self.api("profile", dict(name="Алексей", shop=2, favorites=[0, 3]))
        state = self.api("state")
        self.assertEqual((state["name"], state["shop"], state["favorites"]), ("Алексей", 2, [0, 3]))

    def test_05_card(self):
        code = self.api("card")["code"]
        self.api("lookup", {"code": code}, self.app.staff)
        self.api("card")
        with self.assertRaises(ValueError):
            self.api("lookup", {"code": code}, self.app.staff)

    def test_06_access(self):
        with self.assertRaises(ValueError):
            self.api("pay", {"id": 1})

    def test_07_rounding(self):
        self.assertEqual([reward(i, 0, 0) for i in [39, 40]], [1, 2])

    def test_08_limit(self):
        with self.assertRaises(ValueError):
            reward(150, 31, 43)

    def test_09_balance(self):
        with self.assertRaises(ValueError):
            reward(150, 14, 13)

    def test_10_checkout(self):
        # Один сценарий от формирования корзины до повторного входа.
        first = self.checkout("order-001")
        self.assertEqual(first, self.checkout("order-001"))
        self.assertEqual(self.api("state")["balance"], 0)
        self.pay(first)
        self.pay(first)
        self.assertEqual(self.api("state")["balance"], 43)
        self.api("ready", {"id": first}, self.app.staff)
        second = self.checkout("order-002", 30)
        self.pay(second)
        state = self.api("state")
        self.assertEqual((state["balance"], state["height"]), (13, 2))
        self.assertEqual(self.api("state", key=self.b)["orders"], [])
        self.assertEqual(state["history"][0]["body"]["prev"], state["history"][1]["hash"])
        self.assertEqual(len(set(state["keys"])), 2)

    def test_11_cancel(self):
        order = self.checkout("cancel-001")
        with self.assertRaises(ValueError):
            self.api("cancel", {"id": order}, self.b)
        self.api("cancel", {"id": order})
        with self.assertRaises(ValueError):
            self.pay(order)

    def test_12_tamper(self):
        order = self.checkout("tamper-001")
        self.pay(order)
        blocks, _ = self.app.net.audit()
        blocks[0]["body"]["time"] += 1
        with self.assertRaises(InvalidSignature):
            replay(blocks, [Ed25519PublicKey.from_public_bytes(k) for k in self.app.net.keys])

    def test_13_recovery(self):
        order = self.checkout("recover-01")
        old = self.api("state")
        original = self.app.net.call

        def fail(index, op, value=None):
            if index == 1 and op == "commit":
                raise OSError("Имитируем обрыв между записями")
            return original(index, op, value)

        with patch.object(self.app.net, "call", fail), self.assertRaises(OSError):
            self.pay(order)
        self.app.close()
        type(self).app = Service(self.folder)
        token = self.api("login", self.login)["token"]
        type(self).a = token
        new = self.api("state")
        self.assertEqual((old["height"] + 1, old["balance"] + 43), (new["height"], new["balance"]))

    def test_14_offline(self):
        self.app.net.nodes[1][1].terminate()
        self.app.net.nodes[1][1].join()
        with self.assertRaises(ValueError):
            self.api("state")

    def test_15_disk_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Service(Path(tmp))
            try:
                with sqlite3.connect(Path(tmp) / "south" / "blocks.db") as db:
                    db.execute("INSERT INTO blocks VALUES(1,?)", (b"bad",))
                db.close()
                with self.assertRaises(ValueError):
                    app.snapshot()
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
