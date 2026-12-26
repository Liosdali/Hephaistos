"""Komut satırı: hephaistos <komut> ...

    hephaistos slice model.stl [model2.obj ...] -o cikti.goo [--resin normal|yol.json] [--keep-position]
    hephaistos slice proje.vxp --plate 1 -o cikti.goo          (Tango projesinden, desteklerle)
    hephaistos info dosya.goo                                   (başlık özeti)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import trimesh


def _load_meshes(paths: list[Path], keep_position: bool, plate: int, printer) -> trimesh.Trimesh:
    from .core import mesh_io
    from .core.formats.vxp import VxpProject
    from .core.scene import Scene

    if len(paths) == 1 and paths[0].suffix.lower() == ".hep":
        from .core import project as P
        scene, _ = P.load(paths[0])
        if not 1 <= plate <= scene.plate_count:
            raise SystemExit(f"Plaka {plate} yok; projede {scene.plate_count} plaka var.")
        mesh = scene.plate_mesh(plate - 1)  # konumlar ve destekler projedeki gibi
        if mesh is None:
            raise SystemExit(f"Plaka {plate} boş.")
        return mesh
    if len(paths) == 1 and paths[0].suffix.lower() == ".vxp":
        with VxpProject(paths[0]) as p:
            cells = list(p.plates())
            if not 1 <= plate <= len(cells):
                raise SystemExit(f"Plaka {plate} yok; projede {len(cells)} plaka var.")
            return p.plate_mesh(cells[plate - 1])
    scene = Scene(printer)
    for path in paths:
        for res in mesh_io.load(path):
            for w in res.warnings:
                print(f"uyarı: {res.name}: {w}", file=sys.stderr)
            scene.add(res.name, res.mesh, center=not keep_position)
    if len(scene.objects) > 1 and not keep_position:
        from .core.arrange import place_new
        placed, count = place_new(scene.objects, [], 1, 0, printer.build_volume)
        if count > 1:
            raise SystemExit("Modeller tek plakaya sığmıyor; ayrı ayrı dilimleyin ya da .hep projesi kullanın.")
        for p in placed:
            p.obj.matrix = p.matrix
    mesh = scene.plate_mesh(0)
    if mesh is None:
        raise SystemExit("Yüklenecek model yok.")
    return mesh


def project_plates(path: Path) -> list[int]:
    """Projedeki dolu plakaların 1 tabanlı numaraları (.hep / .vxp)."""
    if path.suffix.lower() == ".vxp":
        from .core.formats.vxp import VxpProject
        with VxpProject(path) as p:
            return list(range(1, len(p.plates()) + 1))
    from .core import project as P
    scene, _ = P.load(path)
    return [i + 1 for i in range(scene.plate_count) if scene.on_plate(i)]


def _project_profiles(a) -> None:
    """--printer/--resin verilmediyse .hep projesinin yazıcı ve reçinesini kullan."""
    src = Path(a.inputs[0]) if len(a.inputs) == 1 else None
    if src is not None and src.suffix.lower() == ".hep" and (a.printer is None or a.resin is None):
        import json
        import zipfile
        doc = json.loads(zipfile.ZipFile(src).read("project.json").decode("utf-8"))
        a.printer = a.printer or doc.get("printer", "saturn3ultra")
        if a.resin is None and (doc.get("extra") or {}).get("resin_data"):
            a._resin_data = doc["extra"]["resin_data"]
        a.resin = a.resin or doc.get("resin", "normal")
    a.printer = a.printer or "saturn3ultra"
    a.resin = a.resin or "normal"


def cmd_slice(a) -> int:
    from .core import profiles
    from .core.slicing.export_goo import export_goo, format_duration

    if getattr(a, "all_plates", False):
        import copy
        if len(a.inputs) != 1 or Path(a.inputs[0]).suffix.lower() not in (".hep", ".vxp"):
            raise SystemExit("--all yalnız tek bir .hep veya .vxp projesiyle kullanılır")
        out = Path(a.output)
        rc = 0
        for n in project_plates(Path(a.inputs[0])):
            b = copy.copy(a)
            b.all_plates, b.plate = False, n
            b.output = str(out.with_name(f"{out.stem}_plaka{n}{out.suffix}"))
            rc |= cmd_slice(b)
        return rc
    _project_profiles(a)
    printer = profiles.printer(a.printer)
    resin = (profiles.resin(path=a.resin, printer=a.printer) if a.resin.endswith(".json")
             else profiles.resin(a.resin, printer=a.printer))
    if getattr(a, "_resin_data", None):
        resin = profiles.Resin(a._resin_data)
    if a.price_per_liter is not None:
        resin = profiles.Resin(dict(resin.data, price_per_liter=a.price_per_liter))
    mesh = _load_meshes([Path(p) for p in a.inputs], a.keep_position, a.plate, printer)
    if a.repair:
        from .core.repair import repair
        mesh, rep = repair(mesh)
        print("onarım: " + "; ".join(rep.steps), file=sys.stderr)
    if a.supports:
        from .core.supports.base import SupportSettings, auto_support
        ss = SupportSettings(z_lift=a.z_lift, style="tree" if a.tree else "bar")
        ss.anchors.spacing = a.anchor_spacing
        mesh, res = auto_support(mesh, ss)
        sup = res.mesh()
        if sup is not None:
            mesh = trimesh.util.concatenate([mesh, sup])
        print(f"destek: {len(res.structure.bars)} çubuk, {res.structure.skipped} atlandı, "
              f"taban {'var' if res.base is not None else 'yok'}", file=sys.stderr)
    lo, hi = mesh.bounds
    vol = printer.build_volume
    if (lo < -1e-6).any() or (hi > vol).any():
        print(f"uyarı: model yapı hacminin dışına taşıyor (sınırlar {lo.round(2)} – {hi.round(2)} mm)", file=sys.stderr)
    t0 = time.time()
    last = [0]

    def progress(done, total):
        pct = done * 100 // total
        if pct >= last[0] + 10 or done == total:
            last[0] = pct
            print(f"  %{pct:3d}  ({done}/{total} katman)", file=sys.stderr)

    out = Path(a.output)
    ext = out.suffix.lower()
    if ext in (".stl", ".3mf", ".obj", ".ply"):
        from .core import mesh_io
        mesh_io.save(mesh, out)
        print(f"{out}: model (desteklerle) kaydedildi")
        return 0
    if ext == ".zip":
        from .core.formats.zip_png import export_zip
        n = export_zip(mesh, out, printer, resin, progress=progress)
        print(f"{out}: {n} katman PNG arşivi · {time.time() - t0:.1f} s")
        return 0
    if ext in (".svg", ".cli"):
        from .core.formats import vector_slices as V
        n = (V.export_svg if ext == ".svg" else V.export_cli)(mesh, out, printer, resin, progress=progress)
        print(f"{out}: {n} katman vektör dilim · {time.time() - t0:.1f} s")
        return 0
    if (resin.get("adaptive_lift") or {}).get("enabled"):
        from .core.slicing.export_goo import PER_LAYER_RISK
        print(f"UYARI (uyarlamalı kaldırma açık): {PER_LAYER_RISK}", file=sys.stderr)
    if ext in ("", ".goo"):
        out = out.with_suffix(".goo")
        g = export_goo(mesh, out, printer, resin, progress=progress)
    else:
        from .core.formats import uvtools
        try:
            g = uvtools.via_goo(out, lambda goo: export_goo(mesh, goo, printer, resin, progress=progress))
        except uvtools.UVtoolsNotFound as ex:
            print(f"hata: {ex}", file=sys.stderr)
            return 2
    p = g.params
    print(f"{out}: {p['total_layers']} katman · {p['total_volume'] / 1000:.2f} ml · "
          f"{p['total_weight']:.2f} g · ~{p['total_price']:.2f} {resin.get('price_unit', '$')} · tahmini baskı {format_duration(p['printing_time'])} "
          f"· {time.time() - t0:.1f} s'de dilimlendi")
    rpt = getattr(g, "report", None)
    if rpt:
        print(f"en büyük katman kesiti: {rpt['max_area_mm2']:.0f} mm² (z={rpt['max_z']} mm)")
        for (i, z, area, prev, ratio) in rpt["jumps"][:5]:
            print(f"  uyarı: katman {i} (z={z} mm) alan {prev:.0f} → {area:.0f} mm² (×{ratio:.1f}) — ani kesit artışı, ayrılma riski",
                  file=sys.stderr)
    return 0


def cmd_info(a) -> int:
    from .core.formats import goo
    from .core.slicing.export_goo import format_duration

    g = goo.GooFile.read(a.file, layers=False)
    s = goo.summary(g)
    keys = ["software_info", "software_version", "file_time", "printer_name", "profile_name", "total_layers",
            "layer_thickness", "exposure_time", "bottom_exposure_time", "bottom_layers", "transition_layers",
            "total_volume", "total_weight", "total_price"]
    for k in keys:
        print(f"{k:22} {s[k]}")
    print(f"{'printing_time':22} {s['printing_time']} s ({format_duration(s['printing_time'])})")
    return 0


def cmd_discover(a) -> int:
    from .core import printer_net as N
    ps = N.discover(timeout=a.timeout)
    if not ps:
        print("Ağda yazıcı bulunamadı (yazıcı açık ve aynı ağda mı?)")
        return 1
    for p in ps:
        print(f"{p.ip:15} {p.machine or p.name}  firmware {p.firmware}  kimlik {p.id}")
    return 0


def cmd_send(a) -> int:
    import asyncio
    from .core import printer_net as N
    ps = N.discover(timeout=a.timeout, address=a.printer or "<broadcast>")
    if not ps:
        print("hata: yazıcı bulunamadı", file=sys.stderr)
        return 1
    p = ps[0]
    print(f"{p.machine or p.name} ({p.ip}) — gönderiliyor: {a.file}")
    asyncio.run(N.send_file(p, a.file, start=a.start, progress=lambda m: print("  " + m)))
    return 0


def cmd_printers(a) -> int:
    from .core import profiles
    for p in profiles.printers():
        x, y, z = p.build_volume
        rx, ry = p.resolution
        flag = "" if p.data.get("verified") else "  (doğrulanmadı)"
        fmt = profiles.output_format(p)
        fmt = "goo" if fmt == "goo" else f"{fmt}*"
        print(f"{p['id']:20} {p['name']:30} {rx}x{ry}  {x:g}x{y:g}x{z:g} mm  .{fmt:6}{flag}")
    print("* .goo dışındaki biçimler UVtools ile dönüştürülür (çıktı uzantısını o biçimle verin, ör. baski.pwsz)")
    print("  Doğrudan: .goo · .zip (PNG katmanları) · .svg / .cli (vektör dilimler) · .stl/.3mf/.obj/.ply (model)")
    return 0


def cmd_resins(a) -> int:
    from .core import profiles
    for r in profiles.resins():
        flag = "" if r.get("verified") else "  (başlangıç değeri)"
        print(f"{r['id']:26} {r['name']:36} {r['exposure_s']:>4g} s / alt {r['bottom_exposure_s']:g} s{flag}")
    return 0


def cmd_calibration(a) -> int:
    from .core import calibration as C
    from .core import profiles
    from .core.calibration import calibration_part, describe
    printer = profiles.printer(a.printer or "saturn3ultra")
    resin = profiles.resin(a.resin or "normal", printer=printer["id"])
    if a.sockets:
        out = a.output if a.output.lower().endswith(".goo") else "yuva_yonu_testi.goo"
        g, coupons = C.export_socket_test(out, printer, resin=resin)
        Path(out).with_suffix(".txt").write_text(f"{Path(out).name} — {printer['name']} · {resin['name']}\n\n"
                                                 + C.SOCKET_GUIDE + "\n", encoding="utf-8")
        print(f"{out}: yuva yönü testi · {len(coupons)} kupon · {g.params['total_layers']} katman · "
              f"{g.params['total_volume'] / 1000:.1f} ml · kılavuz {Path(out).with_suffix('.txt').name}")
        return 0
    if a.connectors:
        out = a.output if a.output.lower().endswith(".goo") else "baglanti_testi.goo"
        g, coupons = C.export_connector_test(out, printer, resin=resin)
        Path(out).with_suffix(".txt").write_text(f"{Path(out).name} — {printer['name']} · {resin['name']}\n\n"
                                                 + C.CONNECTOR_GUIDE + "\n", encoding="utf-8")
        print(f"{out}: bağlantı oturma testi · {len(coupons)} kupon · {g.params['total_layers']} katman · "
              f"{g.params['total_volume'] / 1000:.1f} ml · kılavuz {Path(out).with_suffix('.txt').name}")
        return 0
    if a.dimensions:
        out = a.output if a.output.lower().endswith(".goo") else "olcu_testi.goo"
        g, _ = C.export_dimension_test(out, printer, resin, compensated=a.compensated)
        Path(out).with_suffix(".txt").write_text(f"{Path(out).name} — {printer['name']} · {resin['name']}\n\n"
                                                 + C.DIM_GUIDE + "\n", encoding="utf-8")
        print(f"{out}: ölçü testi · {g.params['total_layers']} katman · {g.params['total_volume'] / 1000:.1f} ml · "
              f"telafi {'açık' if a.compensated else 'kapalı'} · kılavuz {Path(out).with_suffix('.txt').name}")
        return 0
    if a.ladder:
        ex = [float(v) for v in a.exposures.split(",")] if a.exposures else C.default_ladder_exposures(resin)
        from .core.slicing.export_goo import PER_LAYER_RISK
        print(f"UYARI: {PER_LAYER_RISK}", file=sys.stderr)
        out = a.output if a.output.lower().endswith(".goo") else "pozlama_merdiveni.goo"
        _, bands = C.export_ladder(out, printer, resin, exposures=ex)
        print(f"{out}: pozlama merdiveni · {printer['name']} · {resin['name']}")
        for i, (z0, z1, e) in enumerate(bands):
            print(f"  bant {i + 1} (alttan, {i + 1} çıkıntı)  z {z0:g}–{z1:g} mm  pozlama {e:g} s")
        print("Bakılacaklar: blok genişliği 10.00 mm (kumpas: büyükse fazla pozlama), delikler Ø0.6–1.5 açık mı, "
              "kanatlar 0.2–0.6 mm sağlam mı; koptuğu bant az pozlama sınırıdır.")
        return 0
    mesh, feats = calibration_part()
    mesh.export(a.output)
    print(f"{a.output}: kalibrasyon parçası ({mesh.extents[0]:g}×{mesh.extents[1]:g}×{mesh.extents[2]:g} mm)")
    print(describe(feats))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hephaistos", description="Saturn 3 Ultra için baskı hazırlama")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("slice", help="model(ler)i dilimle; çıktı uzantısı biçimi seçer: .goo | .zip (PNG) | .stl/.3mf | .ctb vb. (UVtools)")
    s.add_argument("inputs", nargs="+")
    s.add_argument("-o", "--output", required=True)
    s.add_argument("--resin", default=None, help="reçine profili adı veya .json yolu")
    s.add_argument("--price-per-liter", type=float, help="reçine litre fiyatı (maliyet hesabı için)")
    s.add_argument("--printer", default=None, help="yazıcı profili (liste: hephaistos printers)")
    s.add_argument("--keep-position", action="store_true", help="modeli plakaya ortalamadan konumunu koru")
    s.add_argument("--plate", type=int, default=1, help=".hep/.vxp projelerinde plaka numarası (1'den)")
    s.add_argument("--all", dest="all_plates", action="store_true",
                   help=".hep/.vxp: her dolu plakayı ayrı dosyaya dilimle (ad_plakaN.goo)")
    s.add_argument("--repair", action="store_true", help="dilimlemeden önce otomatik onar")
    s.add_argument("--supports", action="store_true", help="otomatik destek + taban ekle (Z kaldırma ile)")
    s.add_argument("--z-lift", type=float, default=5.0, help="destekli modelde Z kaldırma (mm)")
    s.add_argument("--tree", action="store_true", help="ağaç destek kullan")
    s.add_argument("--anchor-spacing", type=float, default=2.0, help="ankraj mesafesi (mm)")
    s.set_defaults(fn=cmd_slice)
    i = sub.add_parser("info", help=".goo dosyası özeti")
    i.add_argument("file")
    i.set_defaults(fn=cmd_info)
    pr = sub.add_parser("printers", help="yazıcı profillerini listele")
    pr.set_defaults(fn=cmd_printers)
    rs = sub.add_parser("resins", help="reçine profillerini listele")
    rs.set_defaults(fn=cmd_resins)
    cal = sub.add_parser("calibration", help="pozlama kalibrasyon parçası (STL/3MF) ya da --ladder ile pozlama "
                                             "merdiveni (.goo, bant başına farklı pozlama) üret")
    cal.add_argument("-o", "--output", default="kalibrasyon.stl")
    cal.add_argument("--ladder", action="store_true", help="pozlama merdiveni .goo (her 3 mm bant ayrı pozlama)")
    cal.add_argument("--dimensions", action="store_true", help="ölçü kalibrasyonu testi .goo (iki blok + köprü; "
                                                                "telafiler kapalı) + ölçüm kılavuzu .txt")
    cal.add_argument("--sockets", action="store_true", help="yuva yönü testi .goo (mıknatıs ve pim yuvası, ağzı "
                     "plakaya / yukarı)")
    cal.add_argument("--connectors", action="store_true", help="Kes bağlantıları oturma testi .goo (6 kupon: pim, "
                     "geçme 0.10/0.15/0.20, altıgen, kırlangıç)")
    cal.add_argument("--compensated", action="store_true", help="--dimensions: profildeki telafilerle (doğrulama)")
    cal.add_argument("--exposures", help="bant pozlamaları, alttan üste (ör. 3.2,2.9,2.6,2.3); yoksa reçineden")
    cal.add_argument("--printer", default=None, help="yazıcı profili (varsayılan saturn3ultra)")
    cal.add_argument("--resin", default=None, help="reçine profili (varsayılan normal)")
    cal.set_defaults(fn=cmd_calibration)
    d = sub.add_parser("discover", help="ağdaki ELEGOO yazıcılarını bul (Wi-Fi)")
    d.add_argument("--timeout", type=float, default=2.0)
    d.set_defaults(fn=cmd_discover)
    sd = sub.add_parser("send", help=".goo dosyasını Wi-Fi ile yazıcıya gönder (deneysel, SDCP)")
    sd.add_argument("file")
    sd.add_argument("--printer", help="yazıcı IP (yoksa ağda aranır)")
    sd.add_argument("--start", action="store_true", help="yükledikten sonra baskıyı başlat")
    sd.add_argument("--timeout", type=float, default=2.0)
    sd.set_defaults(fn=cmd_send)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
