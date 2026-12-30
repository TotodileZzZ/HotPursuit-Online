"""Poe a foto de um jogador no servidor: poe_foto.py IMAGEM NOME [pasta de fotos]. NOME pode ser pc-Fulano, ps4-Fulano (PS5 tambem) ou nx-Fulano. Precisa do Pillow."""
import re, sys
from pathlib import Path
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGBA"); n = re.sub(r"[^\w.\-]", "_", sys.argv[2]); d = Path(sys.argv[3] if len(sys.argv) > 3 else Path(__file__).resolve().parent.parent / "servidor/dados/fotos"); d.mkdir(parents=True, exist_ok=True)
k = min(im.size); x, y = (im.width - k) // 2, (im.height - k) // 2; im = im.crop((x, y, x + k, y + k))
for t, l in (("s", 64), ("m", 128), ("l", 256)): im.resize((l, l), Image.LANCZOS).save(d / ("%s_%s.png" % (n, t)))
print("foto de", n, "em", d)
