#!/usr/bin/env python3
"""Add model toggles to the existing provider chart after the token page is built."""
import csv
import html
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import delegate_yield  # noqa: E402
from safe_write import check_input, write_text  # noqa: E402

PROVIDER_NAMES = {
    "claude": ("Claude", "var(--blue)"),
    "codex": ("Codex", "var(--teal)"),
    "deepseek": ("DeepSeek", "var(--purple)"),
    "devin": ("Devin", "var(--orange)"),
    "gemini": ("Gemini", "var(--data-model-5)"),
    "grok": ("Grok", "var(--data-model-6)"),
    "subq": ("SubQ", "var(--data-model-7)"),
    "free": ("Free", "var(--grey)"),
}
LABELS = {"older-other": "Older other", "spark": "Spark", "other": "Other"}
OPACITY = [1, 0.78, 0.6, 0.45, 0.33, 0.24, 0.17, 0.12]
STYLE_ID = "provider-model-chips-css"
CHIPS_ID = "model-chips"
SCRIPT_ID = "provider-model-toggle-script"
DRAW_NAME = "const drawProviders=()=>{"
FALLBACK_DRAW_NAME = "const drawProviderTotals=()=>{"
OUTCOME_MARKER = "\nfunction drawOutcome(){"
SHARE_WRITE_OLD = ("const writeProviderHash=()=>{if(!window.location)return;const enabled=providerKeys.filter("
                   "k=>activeProviders.has(k)).join(',');window.location.hash=enabled?'#p='+enabled:'#p=';};")
SHARE_WRITE_NEW = ("const writeProviderHash=()=>{if(!window.location)return;const q=chartState();const next='#hero'"
                   "+(q?'?'+q:'');if(window.location.hash!==next){if(window.history&&window.history.replaceState)"
                   "window.history.replaceState(null,'',next);else window.location.hash=next;}};")
SHARE_CHART_LANES = " if(selectedLanes.size<4)p.set('lanes',[...selectedLanes].sort().join('.')||'none');\n"
SHARE_CHART_PROVIDERS = (" const providersOn=providerKeys.filter(k=>activeProviders.has(k));"
                         "if(providersOn.length<providerKeys.length)p.set('p',providersOn.join('.')||'none');\n")
SHARE_APPLY_LANES = (" selectedLanes.clear();document.querySelectorAll('[data-lane-filter]').forEach(e=>{const i=Number("
                     "e.dataset.laneFilter),on=keep.has(i);e.checked=on;if(on)selectedLanes.add(i)});\n")
SHARE_APPLY_PROVIDERS = (" const pAsked=p.has('p')?(p.get('p')==='none'?[]:p.get('p').split('.').filter("
                         "k=>providerKeys.includes(k))):providerKeys;\n activeProviders.clear();for(const item of pAsked)"
                         "activeProviders.add(item);applyProviderChips();\n")

STYLE = """<style id="provider-model-chips-css">
#model-chips{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;margin:6px 0 0}
#model-chips button{display:inline-flex;align-items:center;gap:4px;min-height:32px;padding:4px 9px;font-size:12px;line-height:1.2;border-radius:16px}
#model-chips button[aria-pressed=true]{border-color:var(--blue);background:var(--accent);color:var(--ink)}
#model-chips button[aria-pressed=false]{color:var(--muted);background:var(--paper)}
#model-chips button i{display:inline-block;width:8px;height:8px;border-radius:50%;flex:0 0 8px}
#model-chips button[aria-pressed=false] i{opacity:.35}
#model-chips .chip-group{font-size:12px;color:var(--muted);margin:0 2px 0 6px}
@media(max-width:600px){#model-chips{gap:4px}#model-chips button{min-height:36px;padding:4px 8px}}
@media(max-width:600px){#bus-activity .table-wrap{overflow-x:auto}#bus-activity .table-wrap :is(th,td){white-space:nowrap;padding-inline:6px}}
</style>"""

DRAW = """
const MODEL_SHARES=__MODEL_SHARES__;
const hiddenModels=new Set(),OPACITY=[1,.78,.6,.45,.33,.24,.17,.12];
const drawProviders=()=>{
 const chart=document.getElementById('provider-chart');
 if(!chart)return;
 const W=chart.getBoundingClientRect().width;
 if(W<=0)return;
 const H=160,L=48,R=8,T=14,B=24,plot=H-T-B,bottom=H-B;
 const rows=DATA.provider_rows||[];
 chart.setAttribute('viewBox',`0 0 ${W} ${H}`);
 if(!rows.length){chart.innerHTML='<title>Raw tokens by provider</title>';return;}
 const granularity=g_.value,start=rangeStart(activeRange),end=rangeEnd(),buckets=new Map();
 const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
 for(const row of rows){
  if(row[0]<start||row[0]>end)continue;
  const bucketKey=key(row[0],granularity),weekKey=key(row[0],'weekly');
  if(!buckets.has(bucketKey))buckets.set(bucketKey,PROVIDERS.map(()=>({split:null,unsplit:0})));
  const bucket=buckets.get(bucketKey);
  for(const [index,item] of PROVIDERS.entries()){
   const value=Number(row[index+1])||0;
   if(!value)continue;
   const segment=bucket[index],meta=MODEL_SHARES[item[0]];
   const shares=meta?(meta.weekly[weekKey]||meta.shares):null;
   if(!meta||!shares||shares.length!==meta.groups.length){segment.unsplit+=value;continue;}
   let totalShare=0;
   for(const share of shares)totalShare+=Math.max(0,Number(share)||0);
   if(!totalShare){segment.unsplit+=value;continue;}
   const scale=totalShare>1?1/totalShare:1;
   if(!segment.split)segment.split=new Array(shares.length).fill(0);
   shares.forEach((share,modelIndex)=>{segment.split[modelIndex]+=value*Math.max(0,Number(share)||0)*scale;});
   if(totalShare<1)segment.unsplit+=value*(1-totalShare);
  }
 }
 const keys=[...buckets.keys()].sort();
 if(!keys.length){chart.innerHTML=`<title>${granularity} raw tokens by provider</title>`;return;}
 chart.setAttribute('aria-label',granularity+' raw tokens by provider and model where known');
 const all=keys.map(bucketKey=>{
  const segments=[],bucket=buckets.get(bucketKey);
  PROVIDERS.forEach((item,index)=>{
   if(!activeProviders.has(item[0]))return;
   const segment=bucket[index],meta=MODEL_SHARES[item[0]];
   if(segment.split&&meta)segment.split.forEach((value,modelIndex)=>{
    const model=meta.groups[modelIndex];
    if(value>0&&!hiddenModels.has(item[0]+':'+model))segments.push({provider:item[0],name:item[1],color:item[2],model,value,opacity:OPACITY[Math.min(modelIndex,OPACITY.length-1)]});
   });
   if(segment.unsplit>0)segments.push({provider:item[0],name:item[1],color:item[2],model:null,value:segment.unsplit,opacity:1});
  });
  return segments;
 });
 const maximum=Math.max(1,...all.map(segments=>segments.reduce((total,item)=>total+item.value,0)));
 const parts=[`<title>${granularity} raw tokens by provider and model where known</title>`];
 for(const factor of [0,.5,1]){
  const value=maximum*factor,yy=bottom-plot*factor;
  parts.push(`<line class="grid" x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}"/><text class="y-tick" data-value="${value}" x="2" y="${yy+4}"><title>${value}</title>${compact(value)}</text>`);
 }
 const slot=(W-L-R)/Math.max(1,keys.length),bw=Math.max(.7,slot-1),emitted=new Set();
 keys.forEach((bucketKey,index)=>{
  const x=L+index*slot;
  let stacked=0;
  for(const item of all[index]){
   const y=bottom-plot*(stacked+item.value)/maximum,height=plot*item.value/maximum;
   stacked+=item.value;
   emitted.add(item.provider);
   const label=item.model?item.name+' · '+item.model:item.name;
   parts.push(`<rect data-provider="${item.provider}"${item.model?` data-model="${esc(item.model)}"`:''} data-date="${bucketKey}" data-value="${item.value}" x="${x}" y="${y}" width="${bw}" height="${height}" fill="${item.color}" fill-opacity="${item.opacity}"><title>${esc(bucketKey+' · '+label+': '+Math.round(item.value).toLocaleString('en-US')+' raw tokens')}</title></rect>`);
  }
 });
 for(const item of PROVIDERS){if(activeProviders.has(item[0])&&!emitted.has(item[0]))parts.push(`<g data-provider="${item[0]}" data-empty="true"></g>`);}
 for(const index of [...new Set([0,Math.floor((keys.length-1)/2),keys.length-1])]){
  const x=L+index*slot+slot/2;
  parts.push(`<text class="x-tick" x="${index===keys.length-1?W-R:x}" y="${H-6}" text-anchor="${index===keys.length-1?'end':'middle'}">${shortDate(keys[index])}</text>`);
 }
 chart.innerHTML=parts.join('');
};
"""

SCRIPT = """<script id="provider-model-toggle-script">
for(const modelChip of document.querySelectorAll('[data-model-chip]')){
 modelChip.addEventListener('click',()=>{
  const key=modelChip.dataset.modelChip,pressed=modelChip.getAttribute('aria-pressed')!=='false';
  modelChip.setAttribute('aria-pressed',String(!pressed));
  if(pressed)hiddenModels.add(key);else hiddenModels.delete(key);
  drawProviders();
 });
}
</script>"""


def model_label(group):
    if group.startswith("gpt-"):
        return "GPT-" + group[4:].replace("-", " ")
    if group in LABELS:
        return LABELS[group]
    if " " in group or any(ch.isupper() for ch in group):
        return group
    return group.replace("-", " ").title()


def slug(group):
    return re.sub(r"[^a-z0-9]+", "-", group.strip().lower()).strip("-")


def unique_slug(group, seen):
    base = slug(group)
    candidate = base
    n = 2
    while candidate in seen:
        candidate = f"{base}-{n}"
        n += 1
    seen.add(candidate)
    return candidate


def lane_provider(lane):
    name = lane.strip().lower()
    if name.startswith("claude"):
        return "claude"
    if name in PROVIDER_NAMES:
        return name
    if name in ("deepseek free", "hy4 free", "mimo free"):
        return "free"
    return None


def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _delegate_rows(csv_path):
    if not csv_path or not os.path.isfile(csv_path):
        return
    with check_input(csv_path).open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "week" not in reader.fieldnames:
            return
        for row in reader:
            provider = lane_provider(row.get("lane") or "")
            model = (row.get("model") or "").strip()
            raw = (row.get("tokens") or "").strip()
            if not provider or not raw:
                continue
            tokens = _finite(raw)
            if tokens is not None and tokens > 0:
                yield provider, model, (row.get("week") or "").strip(), tokens


def read_delegate(csv_path):
    totals, weeks = {}, {}
    for provider, model, week, tokens in _delegate_rows(csv_path) or ():
        if week == "total":
            if model:
                models = totals.setdefault(provider, {})
                models[model] = models.get(model, 0.0) + tokens
        elif week:
            by_model = weeks.setdefault(provider, {}).setdefault(week, {})
            by_model[model] = by_model.get(model, 0.0) + tokens
    return totals, weeks


def provider_totals(provider_rows):
    totals = {}
    for row in provider_rows or []:
        for index, key in enumerate(PROVIDER_NAMES):
            if len(row) <= index + 1:
                continue
            value = _finite(row[index + 1] or 0)
            if value is not None and value > 0:
                totals[key] = totals.get(key, 0.0) + value
    return totals


def model_meta(data, delegate=None, delegate_weeks=None):
    if not isinstance(data, dict):
        data = {}
    weekly_models = data.get("models")
    if not isinstance(weekly_models, dict):
        weekly_models = {}
    totals = provider_totals(data.get("provider_rows") or [])
    delegate = delegate or {}
    delegate_weeks = delegate_weeks or {}
    meta = {}
    for provider in PROVIDER_NAMES:
        if totals.get(provider, 0) <= 0:
            continue
        series = weekly_models.get(provider)
        if not isinstance(series, dict):
            series = {}
        groups = series.get("groups")
        if not isinstance(groups, list):
            groups = []
        weekly = {}
        if isinstance(series.get("weekly"), list):
            for week in series["weekly"]:
                if not isinstance(week, dict) or not week.get("week_start"):
                    continue
                raw = week.get("raw") or []
                if not isinstance(raw, list):
                    continue
                numbers = [_finite(value or 0) for value in raw]
                if any(number is None for number in numbers):
                    continue
                if any(number > 0 for number in numbers):
                    weekly[str(week["week_start"])] = raw
        present = []
        for index, group in enumerate(groups):
            has_data = any(len(raw) > index and float(raw[index] or 0) > 0 for raw in weekly.values())
            if has_data and str(group):
                present.append(index)
        if present:
            meta[provider] = {
                "groups": [str(groups[index]) for index in present],
                "weekly": {
                    week: [raw[index] if len(raw) > index else 0 for index in present]
                    for week, raw in weekly.items()
                },
                "shares": None,
            }
            continue
        weeks = delegate_weeks.get(provider) or {}
        models = {}
        for name, tokens in (delegate.get(provider) or {}).items():
            number = _finite(tokens)
            if name and number is not None and number > 0:
                models[name] = number
        for by_model in weeks.values():
            for name, tokens in by_model.items():
                if name and name not in models:
                    number = _finite(sum(_finite(other.get(name, 0.0)) or 0.0 for other in weeks.values()))
                    if number is not None and number > 0:
                        models[name] = number
        ordered = sorted(models.items(), key=lambda item: (-item[1], item[0]))
        if not ordered:
            continue
        names = [name for name, _ in ordered]
        weekly = {}
        for week, by_model in weeks.items():
            clean = {name: _finite(tokens) or 0.0 for name, tokens in by_model.items()}
            denominator = sum(value for value in clean.values() if value > 0)
            if math.isfinite(denominator) and denominator > 0:
                weekly[week] = [max(0.0, clean.get(name, 0.0)) / denominator for name in names]
        if weekly:
            meta[provider] = {"groups": names, "weekly": weekly, "shares": None}
            continue
        model_sum = sum(tokens for _, tokens in ordered)
        denominator = max(totals.get(provider, 0.0), model_sum)
        if math.isfinite(denominator) and denominator > 0:
            meta[provider] = {
                "groups": names,
                "weekly": {},
                "shares": [tokens / denominator for _, tokens in ordered],
            }
    return meta


def chip_rows(meta):
    rows = []
    for provider, (name, color) in PROVIDER_NAMES.items():
        groups = (meta.get(provider) or {}).get("groups") or []
        if not groups:
            continue
        seen = set()
        buttons = "".join(
            f'<button type="button" id="model-{provider}-{unique_slug(group, seen)}" data-model-chip="{html.escape(provider + ":" + group, quote=True)}"'
            f' data-model-provider="{provider}" aria-pressed="true"><i aria-hidden="true"'
            f' style="background:{color};opacity:{OPACITY[min(index, len(OPACITY) - 1)]}"></i>'
            f'{html.escape(model_label(group))}</button>'
            for index, group in enumerate(groups)
        )
        rows.append(f'<span class="chip-group">{name}</span>{buttons}')
    if not rows:
        return ""
    return f'<div id="{CHIPS_ID}" class="provider-chips" role="group" aria-label="Model toggles">' + "".join(rows) + "</div>"


def strip_previous(page):
    page = re.sub(rf'<style id="{STYLE_ID}">.*?</style>', "", page, flags=re.S)
    page = re.sub(rf'<div id="{CHIPS_ID}".*?</div>', "", page, flags=re.S)
    page = re.sub(rf'<script id="{SCRIPT_ID}">.*?</script>', "", page, flags=re.S)
    page = re.sub(
        r"\nconst MODEL_SHARES=.*?\nconst drawProviders=\(\)=>\{.*?\n\};\nfunction drawOutcome\(\)\{",
        OUTCOME_MARKER,
        page,
        flags=re.S,
    )
    return page.replace(FALLBACK_DRAW_NAME, DRAW_NAME, 1)


def share_filter_edits(page):
    if SHARE_WRITE_NEW not in page:
        if SHARE_WRITE_OLD in page:
            page = page.replace(SHARE_WRITE_OLD, SHARE_WRITE_NEW, 1)
        else:
            print("provider_model_toggle: writeProviderHash line not recognised; left as is", file=sys.stderr)
    if "p.set('p',providersOn" not in page:
        if SHARE_CHART_LANES in page:
            page = page.replace(SHARE_CHART_LANES, SHARE_CHART_LANES + SHARE_CHART_PROVIDERS, 1)
        else:
            print("provider_model_toggle: chartState lanes line not found; provider p= link left as is", file=sys.stderr)
    if "const pAsked=p.has('p')" not in page:
        if SHARE_APPLY_LANES in page:
            page = page.replace(SHARE_APPLY_LANES, SHARE_APPLY_LANES + SHARE_APPLY_PROVIDERS, 1)
        else:
            print("provider_model_toggle: applyShared lanes line not found; provider restore left as is", file=sys.stderr)
    return page


def inject(page, data, delegate=None, delegate_weeks=None):
    page = strip_previous(page)
    meta = model_meta(data, delegate, delegate_weeks)
    chips = chip_rows(meta)
    if not chips:
        return page, 0
    if DRAW_NAME not in page:
        raise SystemExit("provider_model_toggle: provider chart generator not found; page layout changed")
    page = page.replace(DRAW_NAME, FALLBACK_DRAW_NAME, 1)
    original = page.find(FALLBACK_DRAW_NAME)
    marker = "\n};" + OUTCOME_MARKER
    position = page.find(marker, original)
    if position < 0:
        raise SystemExit("provider_model_toggle: provider chart generator end not found")
    draw = DRAW.replace(
        "__MODEL_SHARES__",
        json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
    ).rstrip("\n")
    insertion = position + 3
    page = page[:insertion] + draw + page[insertion:]
    match = re.search(r'<div id="provider-chips"[^>]*>.*?</div>', page, flags=re.S)
    if not match:
        raise SystemExit("provider_model_toggle: provider chips not found; page layout changed")
    page = page[:match.end()] + STYLE + chips + page[match.end():]
    body_end = page.rfind("</body>")
    if body_end < 0:
        raise SystemExit("provider_model_toggle: </body> not found")
    page = page[:body_end] + SCRIPT + page[body_end:]
    return page, chips.count("<button")


def main():
    html_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "research", "token-usage", "data.html")
    data_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "research", "token-usage", "data.json")
    csv_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "research", "token-usage", "delegate_yield.csv")
    sibling_csv = os.path.join(os.path.dirname(os.path.abspath(data_path)), "delegate_yield.csv")
    if len(sys.argv) <= 3 and os.path.isfile(sibling_csv):
        csv_path = sibling_csv
    repo = os.path.realpath(ROOT)
    for label, path in (("html", html_path), ("data", data_path), ("csv", csv_path)):
        resolved = os.path.realpath(os.path.abspath(path))
        if resolved != repo and not resolved.startswith(repo + os.sep):
            raise SystemExit(f"provider_model_toggle: {label} path outside the repo: {path}")
    try:
        page = check_input(html_path).read_text(encoding="utf-8")
        data = json.loads(check_input(data_path).read_text(encoding="utf-8"))
        delegate, delegate_weeks = read_delegate(csv_path)
        page, count = inject(page, data, delegate, delegate_weeks)
        page = share_filter_edits(page)
        page = delegate_yield.recost(csv_path, page)
        write_text(html_path, page)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, csv.Error) as error:
        raise SystemExit(f"provider_model_toggle: {error}") from None
    print(f"provider_model_toggle: {count} model chips -> {html_path}")


if __name__ == "__main__":
    main()
