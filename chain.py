"""Частный реестр. Для принятия блока нужны обе подписи."""
import hashlib
import json
import multiprocessing as mp
import sqlite3
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey
)

ZERO = "0" * 64


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(block):
    return hashlib.sha256(encode(block)).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def reward(amount, spend, balance):
    check(type(amount) is int and 20 <= amount <= 100000, "Недопустимая сумма")
    check(type(spend) is int and 0 <= spend <= balance, "Недостаточно баллов")
    check(spend <= amount // 5, "Скидка ограничена 20%")
    return -spend if spend else amount // 20


def validate(block, state, keys=None):
    """Каждый узел заново считает баланс, не доверяя ответу API."""
    balances, seen, height, previous = state
    body = block["body"]
    check(body["height"] == height + 1 and body["prev"] == previous,
          "Нарушена связь блоков")
    check(body["receipt"] not in seen, "Чек уже проведён")
    account = body["account"]
    before = balances.get(account, 0)
    change = reward(body["amount"], body["spend"], before)
    check(body["delta"] == change, "Ошибка расчёта")
    if keys:
        for i, key in enumerate(keys):
            signature = bytes.fromhex(block["signatures"][i])
            key.verify(signature, encode(body))
    seen.add(body["receipt"])
    balances[account] = before + change
    return balances, seen, height + 1, digest(block)


def replay(chain, keys):
    state = ({}, set(), 0, ZERO)
    for block in chain:
        state = validate(block, state, keys)
    return state


def worker(folder, pipe):
    # У каждого валидатора свой ключ и собственная база.
    folder.mkdir(exist_ok=True)
    name = folder / "node.key"
    if not name.exists():
        name.write_bytes(Ed25519PrivateKey.generate().private_bytes_raw())
    key = Ed25519PrivateKey.from_private_bytes(name.read_bytes())
    db = sqlite3.connect(folder / "blocks.db")
    db.execute("CREATE TABLE IF NOT EXISTS blocks(id INTEGER PRIMARY KEY, data BLOB)")
    db.execute("CREATE TABLE IF NOT EXISTS vote(id INTEGER PRIMARY KEY, body BLOB)")
    pipe.send(key.public_key().public_bytes_raw())
    keys = [Ed25519PublicKey.from_public_bytes(k) for k in pipe.recv()]
    while True:
        try:
            op, value = pipe.recv()
        except EOFError:
            break
        if op == "stop":
            break
        try:
            items = [json.loads(r[0]) for r in db.execute("SELECT data FROM blocks ORDER BY id")]
            state = replay(items, keys)
            result = items
            with db:
                if op == "vote":
                    if value["height"] <= len(items):
                        # При восстановлении первый узел мог уже записать этот блок.
                        check(items[value["height"] - 1]["body"] == value, "Иное предложение")
                    else:
                        validate({"body": value}, state)
                    raw = encode(value)
                    # Не подписываем два разных предложения на одной высоте.
                    db.execute("INSERT OR IGNORE INTO vote VALUES(?,?)", (value["height"], raw))
                    saved = db.execute("SELECT body FROM vote WHERE id=?", (value["height"],)).fetchone()
                    check(saved[0] == raw, "Обнаружена конкурирующая версия")
                    result = key.sign(raw).hex()
                elif op == "commit":
                    h = value["body"]["height"]
                    if h <= len(items):
                        check(items[h - 1] == value, "Конфликт блоков")
                    else:
                        validate(value, state, keys)
                        db.execute("INSERT INTO blocks VALUES(?,?)", (h, encode(value)))
                    result = True
            pipe.send((True, result))
        except Exception as exc:
            pipe.send((False, str(exc) or "Подпись не прошла проверку"))
    db.close()


class Network:
    def __init__(self, path):
        self.nodes = []
        self.keys = []
        for label in ("north", "south"):
            parent, child = mp.Pipe()
            process = mp.Process(target=worker, args=(Path(path) / label, child), daemon=True)
            process.start()
            child.close()
            self.nodes.append((parent, process))
            self.keys.append(parent.recv())
        check(self.keys[0] != self.keys[1], "Ключи узлов совпадают")
        for pipe, _ in self.nodes:
            pipe.send(self.keys)

    def call(self, index, op, value=None):
        pipe, proc = self.nodes[index]
        check(proc.is_alive(), "Узел недоступен")
        pipe.send((op, value))
        if not pipe.poll(12):
            proc.terminate()
            raise ValueError("Нет ответа валидатора")
        ok, data = pipe.recv()
        check(ok, data)
        return data

    def audit(self):
        items = self.call(0, "read")
        check(items == self.call(1, "read"), "Реестры расходятся")
        keys = [Ed25519PublicKey.from_public_bytes(k) for k in self.keys]
        return items, replay(items, keys)

    def commit(self, body):
        block = {"body": body, "signatures": [self.call(i, "vote", body) for i in range(2)]}
        for i in range(2):
            self.call(i, "commit", block)
        return block

    def close(self):
        for pipe, proc in self.nodes:
            if proc.is_alive():
                pipe.send(("stop", None))
                proc.join(3)
            pipe.close()
