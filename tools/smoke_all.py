"""Gerçek veriyle uçtan uca duman testi (Faz 18.1).

Kullanıcının tüm Tango projeleri (3D print/*.vxp, SALT OKUNUR): her plaka → uygulamanın içe aktarma yolu
(VxpProject.scene_items → Scene) → DİLİMLEME analizi (analyze_plate) → .goo dışa aktarma (geçici klasör) →
geri okuma. Bilinen eşleşmesi olan Tango .goo (Dilimlenmiş/) için katman sayısı ve orta katman IoU karşılaştırılır.
Rapor: docs/smoke_report.md. Kullanım:  python tools/smoke_all.py [--quick]
"""
from __future__ import annotations

import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hephaistos.app.slice_view import analyze_plate  # noqa: E402
from hephaistos.core import profiles  # noqa: E402
from hephaistos.core.formats import goo  # noqa: E402
from hephaistos.core.formats.vxp import VxpProject  # noqa: E402
from hephaistos.core.scene import Scene, SceneObject  # noqa: E402
from hephaistos.core.slicing.export_goo import export_goo  # noqa: E402
from hephaistos.core.slicing.slicer import rasterize  # noqa: E402

REF = ROOT / "3D print"
GOO = REF / "Dilimlenmiş"
TANGO = {"D.va": "Meka-D.va_{n}.goo", "2b": "2B_{n}.goo", "Doom": "doom-guy_{n}.goo", "Jinx": "jinx_{n}.goo",
         "PyramidHead": "PyramidHead_{n}.goo"}


def _tango_match(project: str, idx: int) -> Path | None:
    pat = TANGO.get(project)
    if not pat:
        return None
    f = GOO / pat.format(n=idx + 1)
    return f if f.exists() else None


def run(quick: bool = False) -> list[dict]:
    printer, resin = profiles.printer(), profiles.resin()
    rows = []
    out_dir = Path(tempfile.mkdtemp(prefix="heph_smoke_"))
    for vxp in sorted(REF.glob("*.vxp")):
        try:
            with VxpProject(vxp) as v:
                items = v.scene_items()
        except Exception as e:  # noqa: BLE001
            rows.append({"project": vxp.stem, "plate": "-", "error": f"okuma: {e}"})
            continue
        sc = Scene(printer)
        for name, mesh, sup, idx in items:
            sc.objects.append(SceneObject(name, mesh, plate=idx, supports=sup))
        n_plates = 1 + max((i for *_, i in items), default=-1)
        for p in range(n_plates):
            r = {"project": vxp.stem, "plate": p + 1}
            try:
                mesh = sc.plate_mesh(p)
                if mesh is None:
                    continue
                r["faces"] = len(mesh.faces)
                r["fits"] = all(sc.fits(o) for o in sc.on_plate(p))
                t = time.time()
                a = analyze_plate(mesh, printer, resin["layer_thickness_mm"])
                r["analyze_s"] = round(time.time() - t, 1)
                r["layers"] = a["sr"].n_layers
                r["islands"] = len(a["island_layers"])
                r["jumps"] = len(a["report"].get("jumps", []))
                if not quick:
                    t = time.time()
                    f = out_dir / f"{vxp.stem}_{p + 1}.goo"
                    export_goo(mesh, f, printer, resin, slice_result=a["sr"], preview_meshes=sc.plate_parts(p))
                    r["export_s"] = round(time.time() - t, 1)
                    g = goo.GooFile.read(f)
                    r["goo_ok"] = g.params["total_layers"] == r["layers"]
                    ref = _tango_match(vxp.stem, p)
                    if ref is not None:
                        tg = goo.GooFile.read(ref)
                        r["tango_layers"] = tg.params["total_layers"]
                        mid = min(r["layers"], tg.params["total_layers"]) // 2
                        mine = rasterize(a["sr"].layer_segments(mid), printer.resolution, printer.pixel_mm) > 0
                        theirs = tg.layer_bitmap(mid) > 0
                        inter, union = (mine & theirs).sum(), (mine | theirs).sum()
                        r["iou_mid"] = round(float(inter) / max(1, union), 4)
            except Exception as e:  # noqa: BLE001
                r["error"] = f"{type(e).__name__}: {e}"
                r["trace"] = traceback.format_exc(limit=3)
            rows.append(r)
            print({k: v for k, v in r.items() if k != "trace"}, flush=True)
    return rows


def report(rows: list[dict]) -> str:
    cols = ["project", "plate", "faces", "fits", "layers", "tango_layers", "iou_mid", "islands", "jumps",
            "analyze_s", "export_s", "goo_ok", "error"]
    lines = ["# Duman testi raporu (tools/smoke_all.py)", "",
             "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    errs = [r for r in rows if "error" in r]
    lines += ["", f"Plaka: {len(rows)} · hata: {len(errs)}"]
    for r in errs:
        lines += ["", f"### {r['project']} plaka {r['plate']}", "```", r.get("trace", r["error"]), "```"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    rows = run(quick="--quick" in sys.argv)
    (ROOT / "docs" / "smoke_report.md").write_text(report(rows), "utf-8")
    print(f"rapor: docs/smoke_report.md ({len(rows)} plaka, {sum('error' in r for r in rows)} hata)")
