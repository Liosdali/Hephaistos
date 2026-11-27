"""Saturn 3 Ultra'ya Wi-Fi ile dosya gönderme (SDCP / CHITUBOX ağ protokolü).

Protokol, topluluk aracı Cassini'den (github.com/vvuk/cassini, MIT, (c) 2023 Vladimir Vukicevic) öğrenilip
burada sıfırdan yazıldı. Resmî ELEGOO belgesi yoktur; firmware güncellemesi davranışı değiştirebilir.

Akış:
  1. Keşif: UDP 3000'e "M99999" -> her yazıcı JSON döner (Data.Attributes: MainboardID, Name, MachineName...)
  2. Bağlantı: küçük bir MQTT sunucusu açılır; yazıcıya UDP "M66666 <port>" gönderilir, yazıcı bağlanır
     (istemci kimliği = MainboardID) ve /sdcp/request/<ID> konusuna abone olur.
  3. Komutlar /sdcp/request/<ID>'ye: 0, 1, 512{TimePeriod} (CHITUBOX açılış sırası), 256 yükleme (yazıcı
     dosyayı bizim HTTP sunucumuzdan indirir; URL'deki ${ipaddr}'i yazıcı doldurur), 128 baskıyı başlat.
  4. Yanıtlar /sdcp/response/<ID> (Ack 0 = tamam), durum /sdcp/status/<ID> (FileTransferInfo.Status 2 = bitti).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import random
import socket
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

UDP_PORT = 3000
CMD_START_PRINT = 128
CMD_UPLOAD = 256
CMD_TIME_PERIOD = 512
TRANSFER_DONE, TRANSFER_ERROR = 2, 3


@dataclass
class SdcpPrinter:
    ip: str
    id: str
    name: str
    machine: str
    firmware: str
    desc_id: str
    raw: dict = field(default_factory=dict, repr=False)


def parse_discovery(data: bytes, ip: str) -> SdcpPrinter:
    d = json.loads(data.decode("utf-8"))
    a = d.get("Data", {}).get("Attributes", {})
    return SdcpPrinter(ip=ip, id=a.get("MainboardID", ""), name=a.get("Name", ""),
                       machine=a.get("MachineName", ""), firmware=a.get("FirmwareVersion", ""),
                       desc_id=d.get("Id", ""), raw=d)


def discover(timeout: float = 1.5, address: str = "<broadcast>", port: int = UDP_PORT) -> list[SdcpPrinter]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(timeout)
    s.sendto(b"M99999", (address, port))
    found: dict[str, SdcpPrinter] = {}
    end = time.time() + timeout
    try:
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                break
            try:
                p = parse_discovery(data, addr[0])
                found[p.id or addr[0]] = p
            except (ValueError, KeyError):
                continue
    finally:
        s.close()
    return list(found.values())


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


async def read_packet(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
    h = (await reader.readexactly(1))[0]
    mult, length = 1, 0
    while True:
        b = (await reader.readexactly(1))[0]
        length += (b & 0x7F) * mult
        if not b & 0x80:
            break
        mult *= 128
    body = await reader.readexactly(length) if length else b""
    return h >> 4, h & 0x0F, body


def _str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack(">H", len(b)) + b


def mqtt_publish_packet(topic: str, payload: bytes, packet_id: int = 1) -> bytes:
    """Sunucu->yazıcı PUBLISH; Cassini gibi QoS 0'da da 2 baytlık paket kimliği eklenir."""
    body = _str(topic) + struct.pack(">H", packet_id) + payload
    return bytes([0x30]) + _varint(len(body)) + body


class _Broker:
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.server = None
        self.port = 0
        self.writer = None
        self.subscribed: set[str] = set()
        self.subscribed_evt = asyncio.Event()
        self.messages: asyncio.Queue = asyncio.Queue()
        self._pid = 0

    async def start(self, host: str = "0.0.0.0") -> int:
        self.server = await asyncio.start_server(self._client, host, 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self.port

    async def _client(self, reader, writer):
        try:
            while True:
                ptype, flags, body = await read_packet(reader)
                if ptype == 1:
                    pl = struct.unpack(">H", body[:2])[0]
                    off = 2 + pl + 4
                    cl = struct.unpack(">H", body[off:off + 2])[0]
                    if body[off + 2:off + 2 + cl].decode("utf-8", "replace") != self.client_id:
                        writer.close()
                        return
                    writer.write(b"\x20\x02\x00\x00")
                    self.writer = writer
                elif ptype == 8:
                    pid = body[:2]
                    tl = struct.unpack(">H", body[2:4])[0]
                    self.subscribed.add(body[4:4 + tl].decode("utf-8"))
                    qos = body[4 + tl] if len(body) > 4 + tl else 0
                    writer.write(bytes([0x90, 3]) + pid + bytes([qos]))
                    self.subscribed_evt.set()
                elif ptype == 3:
                    tl = struct.unpack(">H", body[:2])[0]
                    topic = body[2:2 + tl].decode("utf-8")
                    rest = body[2 + tl:]
                    if (flags >> 1) & 3:
                        pid, rest = rest[:2], rest[2:]
                        writer.write(bytes([0x40, 2]) + pid)
                    await self.messages.put((topic, json.loads(rest.decode("utf-8"))))
                elif ptype == 12:
                    writer.write(b"\xd0\x00")
                elif ptype == 14:
                    break
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass

    async def publish(self, topic: str, obj: dict) -> None:
        if self.writer is None or topic not in self.subscribed:
            raise RuntimeError("Yazıcı bağlı/abone değil")
        self._pid = (self._pid % 65535) + 1
        self.writer.write(mqtt_publish_packet(topic, json.dumps(obj).encode("utf-8"), self._pid))
        await self.writer.drain()

    def close(self) -> None:
        if self.writer:
            self.writer.close()
        if self.server:
            self.server.close()


def file_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class _FileServer:
    def __init__(self, path: Path):
        self.path = path
        self.md5 = file_md5(path)
        self.route = f"/{random.getrandbits(128):032x}{path.suffix.lower()}"
        self.port = 0
        self.server = None

    async def start(self, host: str = "0.0.0.0") -> int:
        self.server = await asyncio.start_server(self._client, host, 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self.port

    async def _client(self, reader, writer):
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            method, target = head.split(b" ", 2)[:2]
            if target.decode() != self.route:
                writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            else:
                size = self.path.stat().st_size
                writer.write((f"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nEtag: {self.md5}\r\n"
                              f"Content-Length: {size}\r\n\r\n").encode())
                if method == b"GET":
                    with open(self.path, "rb") as f:
                        while chunk := f.read(1 << 20):
                            writer.write(chunk)
                            await writer.drain()
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.LimitOverrunError):
            pass
        finally:
            writer.close()

    def close(self):
        if self.server:
            self.server.close()


def make_request(p: SdcpPrinter, cmd: int, data: dict | None) -> dict:
    return {"Id": p.desc_id, "Data": {"Cmd": cmd, "Data": data, "From": 0, "MainboardID": p.id,
                                       "RequestID": f"{random.getrandbits(128):032x}",
                                       "TimeStamp": int(time.time() * 1000)}}


async def send_file(p: SdcpPrinter, path, start: bool = False, timeout: float = 600.0,
                    udp_port: int = UDP_PORT, progress: Callable[[str], None] | None = None) -> None:
    """Dosyayı yazıcıya yükler, istenirse baskıyı başlatır. Hata durumunda istisna fırlatır."""
    path = Path(path)
    say = progress or (lambda m: None)
    broker, http = _Broker(p.id), _FileServer(path)
    try:
        mport = await broker.start()
        hport = await http.start()
        loop = asyncio.get_running_loop()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(f"M66666 {mport}".encode(), (p.ip, udp_port))
        finally:
            s.close()
        say("yazıcının bağlanması bekleniyor")
        await asyncio.wait_for(broker.subscribed_evt.wait(), 20)
        topic = f"/sdcp/request/{p.id}"
        for cmd, data in ((0, None), (1, None), (CMD_TIME_PERIOD, {"TimePeriod": 5000})):
            await broker.publish(topic, make_request(p, cmd, data))
        up = make_request(p, CMD_UPLOAD, {"Check": 0, "CleanCache": 1, "Compress": 0,
                                          "FileSize": path.stat().st_size, "Filename": path.name, "MD5": http.md5,
                                          "URL": f"http://${{ipaddr}}:{hport}{http.route}"})
        await broker.publish(topic, up)
        say("yükleme başladı")
        deadline = loop.time() + timeout
        acked = done = False
        while not done:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise TimeoutError("yükleme zaman aşımı")
            t, msg = await asyncio.wait_for(broker.messages.get(), remaining)
            d = msg.get("Data", {})
            if t.startswith("/sdcp/response/") and d.get("RequestID") == up["Data"]["RequestID"]:
                if d.get("Data", {}).get("Ack", 0) != 0:
                    raise RuntimeError(f"yazıcı yüklemeyi reddetti: {d}")
                acked = True
            elif t.startswith("/sdcp/status/"):
                ft = d.get("Status", {}).get("FileTransferInfo", {})
                if ft.get("Status") == TRANSFER_ERROR:
                    raise RuntimeError("yazıcı dosya aktarımında hata bildirdi")
                if ft.get("Status") == TRANSFER_DONE and acked:
                    done = True
        say("dosya yazıcıda")
        if start:
            await broker.publish(topic, make_request(p, CMD_START_PRINT, {"Filename": path.name, "StartLayer": 0}))
            say("baskı başlatma komutu gönderildi")
    finally:
        broker.close()
        http.close()
