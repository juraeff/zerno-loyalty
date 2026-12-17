"""Зерно. HTTP API, веб-касса и запуск валидаторов."""
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from reportlab.graphics.barcode import qrencoder
from chain import Network, check, digest, reward

ROOT = Path(__file__).parent
MENU = [
    ["Капучино", "Кофе", 240, "200 мл", "Эспрессо и плотная молочная пена"],
    ["Флэт уайт", "Кофе", 280, "180 мл", "Двойная порция эспрессо, тонкая пенка"],
    ["Латте", "Кофе", 270, "300 мл", "Мягкий молочный вкус"],
    ["Матча", "Чай", 310, "300 мл", "Зелёный чай и овсяное молоко"],
    ["Круассан", "Выпечка", 150, "80 г", "Классический, на сливочном масле"],
    ["Брауни", "Выпечка", 190, "95 г", "Тёмный шоколад, грецкий орех"],
    ["Американо", "Кофе", 170, "250 мл", "Чёрный кофе на двойном эспрессо"],
    ["Облепиха", "Чай", 220, "350 мл", "Облепиха, апельсин, мёд"],
]
SHOPS = ["На проспекте", "У парка", "На набережной"]


def qr(code):
    matrix = qrencoder.QRCode(1, qrencoder.QRErrorCorrectLevel.M)
    matrix.addData(code)
    matrix.make()
    return "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(matrix.modules)
                   for x, bit in enumerate(row) if bit)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 350000)


class Service:
    def __init__(self, path):
        path.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path / "store.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id TEXT PRIMARY KEY, login TEXT UNIQUE, salt BLOB, password BLOB,
            name TEXT, shop INTEGER DEFAULT 0, favorites TEXT DEFAULT '[]');
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT REFERENCES users,
            items TEXT, amount INTEGER, spend INTEGER, shop INTEGER, status TEXT,
            created INTEGER, request TEXT, UNIQUE(account,request));
        CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY, body TEXT);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
        """)
        self.net = Network(path)
        self.staff = secrets.token_urlsafe(32)
        self.sessions, self.codes = {}, {}
        try:
            self.recover()
        except Exception:
            self.close()
            raise

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def recover(self):
        # Если сервер остановлен между записями, повторяем именно тот же блок.
        row = self.one("SELECT body FROM pending")
        if row:
            body = json.loads(row[0])
            block = self.net.commit(body)
            with self.db:
                self.db.execute("UPDATE orders SET status='paid' WHERE id=?", (body["receipt"],))
                self.db.execute("INSERT OR REPLACE INTO meta VALUES('tip',?)", (digest(block),))
                self.db.execute("DELETE FROM pending")

    def snapshot(self):
        self.recover()
        blocks, state = self.net.audit()
        tip = self.one("SELECT value FROM meta WHERE key='tip'")
        check(not tip or tip[0] == state[3], "Контрольный хеш не совпал")
        return blocks, state

    def authenticate(self, op, data):
        login = data["login"].strip().lower()
        password = data["password"]
        check(3 <= len(login) <= 32 and 8 <= len(password) <= 128,
              "Логин от 3 знаков, пароль от 8")
        user = self.one("SELECT * FROM users WHERE login=?", login)
        if op == "register":
            check(user is None, "Этот логин уже занят")
            salt, uid = secrets.token_bytes(16), secrets.token_hex(12)
            with self.db:
                self.db.execute("INSERT INTO users(id,login,salt,password,name) VALUES(?,?,?,?,?)",
                                (uid, login, salt, password_hash(password, salt), login[:24]))
        else:
            check(user and hmac.compare_digest(user["password"],
                  password_hash(password, user["salt"])), "Проверьте логин и пароль")
            uid = user["id"]
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (uid, time.time() + 86400)
        return {"token": token}

    def orders(self, uid=None):
        sql = "SELECT * FROM orders WHERE "
        if uid:
            rows = self.db.execute(sql + "account=? ORDER BY id DESC", (uid,))
        else:
            rows = self.db.execute(sql + "status IN ('new','paid') ORDER BY id DESC LIMIT 100")
        return [dict(row) for row in rows]

    def place(self, uid, data, state):
        items = data["items"]
        request = data["request"]
        check(isinstance(request, str) and 8 <= len(request) <= 80, "Нет номера заявки")
        check(isinstance(items, list) and len(items) == len(MENU) and
              all(type(q) is int and 0 <= q <= 20 for q in items), "Проверьте корзину")
        amount = sum(row[2] * q for row, q in zip(MENU, items))
        spend = data["spend"]
        shop = data["shop"]
        check(shop in range(len(SHOPS)), "Выберите кофейню")
        saved = self.one("SELECT * FROM orders WHERE account=? AND request=?", uid, request)
        if saved:
            check((saved["items"], saved["spend"], saved["shop"]) ==
                  (json.dumps(items), spend, shop), "Заявка уже использована")
            return saved["id"]
        reward(amount, spend, state[0].get(uid, 0))
        with self.db:
            return self.db.execute("INSERT INTO orders(account,items,amount,spend,shop,status,"
                                   "created,request) VALUES(?,?,?,?,?,'new',?,?)",
                                   (uid, json.dumps(items), amount, spend, shop,
                                    int(time.time()), request)).lastrowid

    def pay(self, number, state):
        row = self.one("SELECT * FROM orders WHERE id=?", number)
        check(row and row["status"] != "cancel", "Заказ отменён или не найден")
        if row["status"] != "new":
            return
        balances, _, height, tip = state
        key = row["account"]
        change = reward(row["amount"], row["spend"], balances.get(key, 0))
        body = dict(height=height + 1, prev=tip, receipt=number, account=key,
                    amount=row["amount"], spend=row["spend"], delta=change, time=int(time.time()))
        with self.db:
            self.db.execute("INSERT INTO pending VALUES(1,?)", (json.dumps(body),))
        self.recover()

    def api(self, op, data, token):
        if op in ("login", "register"):
            return self.authenticate(op, data)
        if op in ("queue", "pay", "ready", "lookup"):
            check(secrets.compare_digest(token, self.staff), "Нужны права кассира")
            _, state = self.snapshot()
            if op == "pay":
                self.pay(data["id"], state)
            if op == "ready":
                with self.db:
                    c = self.db.execute("UPDATE orders SET status='ready' WHERE id=? AND status='paid'",
                                        (data["id"],))
                    check(c.rowcount, "Сначала подтвердите оплату")
            orders = self.orders()
            if op == "lookup":
                uid, expiry = self.codes.get(data["code"], (None, 0))
                check(time.time() < expiry, "Обновите код карты")
                orders = [r for r in orders if r["account"] == uid]
            return {"orders": orders, "menu": MENU, "shops": SHOPS}

        uid, expires = self.sessions.get(token, (None, 0))
        check(expires > time.time(), "Войдите снова")
        if op == "logout":
            del self.sessions[token]
            return {}
        if op == "card":
            self.codes = {k: v for k, v in self.codes.items() if v[1] > time.time() and v[0] != uid}
            code = str(secrets.randbelow(90000000) + 10000000)
            while code in self.codes:
                code = str(secrets.randbelow(90000000) + 10000000)
            self.codes[code] = uid, time.time() + 90
            return {"code": code, "path": qr(code)}
        blocks, state = self.snapshot()
        number = None
        if op == "place":
            number = self.place(uid, data, state)
        elif op == "cancel":
            with self.db:
                c = self.db.execute("UPDATE orders SET status='cancel' WHERE id=? "
                                    "AND account=? AND status='new'", (data["id"], uid))
                check(c.rowcount, "Отмена недоступна")
        elif op == "profile":
            name = data["name"].strip()
            shop, fav = data["shop"], data["favorites"]
            check(1 <= len(name) <= 24 and shop in range(len(SHOPS)) and
                  all(type(i) is int and i in range(len(MENU)) for i in fav), "Проверьте профиль")
            with self.db:
                self.db.execute("UPDATE users SET name=?, shop=?, favorites=? WHERE id=?",
                                (name, shop, json.dumps(sorted(set(fav))), uid))
        else:
            check(op == "state", "Неизвестный запрос")
        user = self.one("SELECT * FROM users WHERE id=?", uid)
        history = [dict(b, hash=digest(b)) for b in reversed(blocks) if b["body"]["account"] == uid]
        return dict(name=user["name"], shop=user["shop"], favorites=json.loads(user["favorites"]),
                    orders=self.orders(uid), menu=MENU, shops=SHOPS, balance=state[0].get(uid, 0),
                    history=history, height=state[2], tip=state[3], number=number,
                    keys=[k.hex() for k in self.net.keys])

    def close(self):
        self.net.close()
        self.db.close()

class Handler(BaseHTTPRequestHandler):
    lock = threading.Lock()
    timeout = 8

    def send_data(self, raw, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in ("/", "/cash", "/style.css", "/app.js"):
            return self.send_error(404)
        file = {"/": "index.html", "/cash": "cash.html"}.get(path, path[1:])
        mime = {"css": "text/css", "js": "text/javascript", "html": "text/html"}[file.split(".")[-1]]
        self.send_data((ROOT / "web" / file).read_bytes(), mime)

    def do_POST(self):
        code = 200
        try:
            size = int(self.headers["Content-Length"])
            check(0 < size < 16000 and self.headers.get("Content-Type") == "application/json",
                  "Неверный формат")
            data = json.loads(self.rfile.read(size))
            op = self.path.removeprefix("/api/")
            with self.lock:
                result = self.server.service.api(op, data, self.headers.get("X-Session", ""))
        except (ValueError, KeyError, TypeError, AttributeError) as err:
            result = {"error": str(err) if isinstance(err, ValueError) else "Проверьте поля"}
            code = 400
        except Exception:
            result, code = {"error": "Сервис недоступен. Проверьте узлы"}, 503
        self.send_data(json.dumps(result).encode(), "application/json", code)


if __name__ == "__main__":
    import sys
    # Последовательная обработка исключает гонку при двух списаниях.
    with ThreadingHTTPServer(("127.0.0.1", 8787), Handler) as http:
        http.service = Service(ROOT / "data")
        try:
            address = "http://127.0.0.1:8787"
            url = address + "/cash#" + http.service.staff
            print("Клиент:", address, flush=True)
            print("Касса открывается в браузере. Для остановки нажмите Ctrl+C.", flush=True)
            if "--test-terminal" in sys.argv:
                (ROOT / "data" / "session.local").write_text(http.service.staff)
            else:
                webbrowser.open(url)
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            http.service.close()


