from pathlib import Path
import dashboard, ocr
for p in sorted(Path('/photos').glob("*.jp*g")):
    if not p.name.startswith(("Laguna","Espace")): continue
    data = ocr.normalize(p.read_bytes())
    profile,score,_ = dashboard.match(data,p.name)
    selected,confidence,ref = dashboard.match(data)
    assert selected == ('iv' if 'IV' in p.name else 'laguna' if 'Laguna' in p.name else 'v')
    print(p.name,profile or '?',round(score,2),ref,dashboard.digits(data,ref),flush=True)
