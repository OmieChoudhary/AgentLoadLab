"""Check the actual static upload against the approved data and source assets."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

frontend = Path(__file__).resolve().parents[1]
dist = frontend / "dist"
brand = frontend / "site/brand"
files = [path for path in dist.rglob("*") if path.is_file()]
largest = max(files, key=lambda path: path.stat().st_size)
print(f"{len(files)} files, largest {largest.name} ({largest.stat().st_size} bytes)")
if len(files) > 20_000 or largest.stat().st_size > 25 * 1024**2:
    raise SystemExit("Cloudflare Pages Free upload limits exceeded")

(matrix,) = (dist / "assets").glob("forecasts-*.json")
data = matrix.read_bytes()
expected_digest = "1581daf5180f4e883e5d2f04a4eebf14e2324a886b7ed28918dad940a35da282"
if sha256(data).hexdigest() != expected_digest:
    raise SystemExit("Unexpected forecast digest")
if data != (frontend / "site/generated/forecasts.json").read_bytes():
    raise SystemExit("Deployed forecast differs from generated data")

video = "AgentLoadLab-demo-captioned.mp4"
source = frontend.parent / "docs/videos" / video
if (dist / video).read_bytes() != source.read_bytes():
    raise SystemExit("Video differs from source")

for name in (
    "scaleahead-ai.svg",
    "favicon.svg",
    "favicon.png",
    "apple-touch-icon.png",
    "social-preview.png",
):
    if (dist / name).read_bytes() != (brand / name).read_bytes():
        raise SystemExit(f"Unexpected brand asset {name}")

with ZipFile(dist / "scaleahead-ai-brand-kit.zip") as kit:
    if sorted(kit.namelist()) != sorted(
        path.name
        for path in brand.iterdir()
        if path.is_file() and not path.name.startswith(".")
    ):
        raise SystemExit("Brand kit file list differs from source")
    for name in kit.namelist():
        if kit.read(name) != (brand / name).read_bytes():
            raise SystemExit(f"Unexpected kit asset {name}")
    print(f"Verified {len(kit.namelist())} brand assets, ZIP {kit.filename}")
