"""Sahte bir SDCP yazıcısıyla uçtan uca test (gerçek yazıcı gerekmez)."""
import asyncio
import hashlib
import json
import struct
import urllib.request

from hephaistos.core import printer_net as N


class FakePrinter(asyncio.DatagramProtocol):
    ID = "ABCD1234ABCD1234"

    def __init__(self):
        self.received = b""
        self.commands = []
        self.done = asyncio.Event()

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data == b"M99999":
            reply = {"Id": "desc-1", "Data": {"Attributes": {"MainboardID": self.ID, "Name": "Saturn3Ultra",
                     "MachineName": "ELEGOO Saturn 3 Ultra", "FirmwareVersion": "V1.4.2"}, "Status": {}}}
            self.transport.sendto(json.dumps(reply).encode(), addr)
        elif data.startswith(b"M66666 "):
            asyncio.ensure_future(self.mqtt_client(addr[0], int(data.split()[1])))

    async def mqtt_client(self, host, port):
        r, w = await asyncio.open_connection(host, port)
        cid = self.ID.encode()
        var = N._str("MQTT") + bytes([4, 2]) + struct.pack(">H", 60)
        body = var + struct.pack(">H", len(cid)) + cid
        w.write(bytes([0x10]) + N._varint(len(body)) + body)
        await N.read_packet(r)
        t = N._str(f"/sdcp/request/{self.ID}")
        sub = struct.pack(">H", 1) + t + b"\x00"
        w.write(bytes([0x82]) + N._varint(len(sub)) + sub)
        await w.drain()
        await N.read_packet(r)
        while True:
            ptype, _, body = await N.read_packet(r)
            if ptype != 3:
                continue
            tl = struct.unpack(">H", body[:2])[0]
            d = json.loads(body[2 + tl + 2:])["Data"]
            self.commands.append(d["Cmd"])
            self._pub(w, f"/sdcp/response/{self.ID}",
                      {"Data": {"Cmd": d["Cmd"], "Data": {"Ack": 0}, "RequestID": d["RequestID"], "MainboardID": self.ID}})
            if d["Cmd"] == N.CMD_UPLOAD:
                url = d["Data"]["URL"].replace("${ipaddr}", host)
                data = await asyncio.to_thread(lambda: urllib.request.urlopen(url).read())
                self.received = data
                ok = hashlib.md5(data).hexdigest() == d["Data"]["MD5"]
                self._pub(w, f"/sdcp/status/{self.ID}",
                          {"Data": {"Status": {"FileTransferInfo": {"Status": N.TRANSFER_DONE if ok else N.TRANSFER_ERROR}}}})
            if d["Cmd"] == N.CMD_START_PRINT:
                self.done.set()
            await w.drain()

    def _pub(self, w, topic, obj):
        body = N._str(topic) + json.dumps(obj).encode()
        w.write(bytes([0x30]) + N._varint(len(body)) + body)


def test_parse_discovery():
    p = N.parse_discovery(json.dumps({"Id": "x", "Data": {"Attributes": {"MainboardID": "M1", "Name": "S3U"}}}).encode(), "10.0.0.5")
    assert (p.ip, p.id, p.name, p.desc_id) == ("10.0.0.5", "M1", "S3U", "x")


def test_upload_and_start_with_fake_printer(tmp_path):
    f = tmp_path / "deneme.goo"
    f.write_bytes(bytes(range(256)) * 4000)

    async def run():
        loop = asyncio.get_running_loop()
        transport, fake = await loop.create_datagram_endpoint(FakePrinter, local_addr=("127.0.0.1", 0))
        port = transport.get_extra_info("sockname")[1]
        found = await asyncio.to_thread(N.discover, 1.0, "127.0.0.1", port)
        assert len(found) == 1 and found[0].machine == "ELEGOO Saturn 3 Ultra"
        await N.send_file(found[0], f, start=True, timeout=20, udp_port=port)
        await asyncio.wait_for(fake.done.wait(), 5)
        transport.close()
        return fake

    fake = asyncio.run(run())
    assert fake.received == f.read_bytes()
    assert fake.commands == [0, 1, N.CMD_TIME_PERIOD, N.CMD_UPLOAD, N.CMD_START_PRINT]
