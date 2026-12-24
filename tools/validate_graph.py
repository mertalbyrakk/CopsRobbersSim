"""Graf dosyasını kontrol eder; --fix ile yedek alıp düzeltilmiş halini yazar.

Kullanım:
    python tools/validate_graph.py            # sadece rapor
    python tools/validate_graph.py --fix      # data/city_graph.orig.json yedeği + düzeltme
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim.graph_check import check_and_repair  # noqa: E402

GRAPH = ROOT / "data" / "city_graph.json"
BACKUP = ROOT / "data" / "city_graph.orig.json"


def main() -> int:
    data = json.loads(GRAPH.read_text(encoding="utf-8"))
    fixed, issues = check_and_repair(data)
    if not issues:
        print("Graf tutarlı, sorun yok.")
        return 0
    print(f"{len(issues)} sorun bulundu:")
    for s in issues:
        print("  -", s)
    if "--fix" in sys.argv:
        if not BACKUP.exists():
            shutil.copy2(GRAPH, BACKUP)
            print(f"Yedek: {BACKUP.name}")
        GRAPH.write_text(json.dumps(fixed, ensure_ascii=False, indent=1), encoding="utf-8")
        _, again = check_and_repair(fixed)
        print("Düzeltildi." if not again else f"Hâlâ {len(again)} sorun var!")
        return 0 if not again else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
