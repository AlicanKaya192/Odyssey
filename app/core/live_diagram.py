"""Ders metnindeki canlı şemalar: kodu satır satır oynatan kutu.

Ders dosyasında tek satırlık bir işaret durur: `<!-- canli: toplam -->`.
Markdown bu yorumu olduğu gibi bırakıyor; ders HTML'e çevrildikten sonra
işaret, bölüm klasöründeki `canli/toplam.json` dosyasından üretilen kutuyla
değiştiriliyor. Adımlar (`steps`) o dosyaya `tools/live_diagrams.py`
tarafından kod gerçekten çalıştırılarak yazılmış; burada hiçbir kod
çalıştırılmıyor, yalnızca kayıtlı adımlar gösteriliyor.

Oynatıcının kendisi `PLAYER_SCRIPT`: sayfadaki her `.canli` kutusunu ayrı
çalıştırır, durumu kutunun içinde tutar (bir derste birden fazla şema
olabilir). Ok tuşları yalnızca kutu seçiliyken çalışır; sayfa kaydırmasıyla
çakışmasın.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .highlight import TOKENIZERS, highlight_code_classes

MARKER = re.compile(r"<!--\s*canli:\s*([\w-]+)\s*-->")
_CODE = re.compile(r"`([^`]+)`")


def has_marker(body_html: str) -> bool:
    return MARKER.search(body_html) is not None


def _inline(text: str) -> str:
    """Not metni: HTML kaçışlı, ters tırnaklı parçalar `<code>`."""
    return _CODE.sub(r"<code>\1</code>", html.escape(text, quote=False))


def _pick(value: dict | None, language: str) -> str:
    if not value:
        return ""
    return _inline(value.get(language) or value.get("tr", ""))


def _payload(data: dict, language: str, texts: dict) -> dict:
    """Sayfaya giden veri: adımlar ve seçili dildeki notlar."""
    notlar = []
    for note in data.get("notes", []):
        kayit = {"what": _pick(note.get("what"), language), "why": _pick(note.get("why"), language)}
        if note.get("focus"):
            kayit["focus"] = note["focus"]
        soru = note.get("ask")
        if soru:
            kayit["ask"] = {
                "type": soru.get("type", "value"),
                "var": soru.get("var", ""),
                "choices": (soru["choices"].get(language) or soru["choices"].get("tr", [])
                            if isinstance(soru["choices"], dict) else soru["choices"]),
                "q": _pick(soru.get("q"), language),
                "explain": _pick(soru.get("explain"), language),
            }
        notlar.append(kayit)
    adimlar = data.get("steps_en") if language == "en" and data.get("steps_en") else data.get("steps", [])
    return {"steps": adimlar, "base": data.get("base", []), "notes": notlar, "t": texts,
            "types": bool(data.get("types")),
            "indexes": bool(data.get("indexes"))}


def _code(data: dict, language: str) -> list[str]:
    """Kod tek liste ya da dile göre (`tools/live_diagrams.py` `code_for`)."""
    kod = data["code"]
    return (kod.get(language) or kod["tr"]) if isinstance(kod, dict) else kod


def _without_comment(line: str) -> str:
    """Satırın sonundaki yorum olmadan.

    Dersteki kod bloğunda yorumlar sonucu söylüyor (`print(total)  # 15`);
    şemada kalsalar tahmin sorusunun cevabını verirlerdi, üstelik dar
    panelde taşıyorlardı.
    """
    parcalar = [metin for tur, metin in TOKENIZERS["python"](line) if tur != "comment"]
    return "".join(parcalar).rstrip()


def _code_lines(code: list[str], extra: list[str], extra_label: str) -> str:
    """Kod satırları; deneme satırları (`extra`) ayrı bir başlığın altında, soluk."""
    satirlar = []
    for numara, satir in enumerate(code + extra, start=1):
        if numara == len(code) + 1:
            satirlar.append(f'<div class="ek-bas">{html.escape(extra_label)}</div>')
        boyali = highlight_code_classes(_without_comment(satir), "python") or "&#8203;"
        sinif = "ln ek" if numara > len(code) else "ln"
        satirlar.append(
            f'<div class="{sinif}" data-line="{numara}"><span class="no">{numara}</span>'
            f'<span class="tx">{boyali}</span></div>'
        )
    return "".join(satirlar)


def render(name: str, data: dict, language: str, texts: dict) -> str:
    """Bir şemanın kutusu (HTML)."""
    veri = json.dumps(_payload(data, language, texts), ensure_ascii=False)
    # Veri `<script>` içinde duruyor: `</script>` ya da `<!--` metinde geçerse
    # tarayıcı betiği erken kapatır ya da sayfanın kalanını yutar. `<` kaçış
    # koduyla yazılınca ikisi de olamaz; JSON yine aynı metni okur.
    veri = veri.replace("<", "\\u003c")
    t = texts
    return (
        f'<div class="canli" tabindex="0" data-name="{html.escape(name)}" '
        f'aria-label="{html.escape(t["title"])}">'
        '<div class="canli-ic">'
        f'<div class="canli-kod">{_code_lines(_code(data, language), data.get("extra", []), t["extra"])}</div>'
        '<div class="canli-durum">'
        f'<div class="canli-etiket">{html.escape(t["vars"])}</div>'
        '<div class="canli-degiskenler"></div>'
        f'<div class="canli-etiket">{html.escape(t["output"])}</div>'
        '<div class="canli-cikti"></div>'
        "</div></div>"
        '<div class="canli-anlatim" aria-live="polite">'
        '<div class="ne"></div><div class="neden"></div>'
        '<div class="soru" hidden><div class="q"></div><div class="secenek"></div>'
        '<div class="sonuc"></div></div>'
        "</div>"
        '<div class="canli-denetim">'
        f'<button class="bas" type="button" title="{html.escape(t["restart"])}">⏮</button>'
        f'<button class="geri" type="button" title="{html.escape(t["prev"])}">◀</button>'
        f'<button class="oynat" type="button" title="{html.escape(t["play"])}">▶</button>'
        f'<button class="ileri" type="button" title="{html.escape(t["next"])}">▶|</button>'
        '<span class="sayac"></span>'
        "</div>"
        f'<script type="application/json" class="canli-veri">{veri}</script>'
        "</div>"
    )


def expand(body_html: str, base_dir: Path | None, language: str, texts: dict) -> str:
    """İşaretleri şema kutularıyla değiştirir.

    Dosya bulunamazsa ya da okunamazsa işaret sessizce kalkar; ders
    metninin geri kalanı yine gösterilir (denetim bunu yayından önce yakalar).
    """
    def degistir(match: re.Match) -> str:
        if base_dir is None:
            return ""
        yol = base_dir / "canli" / f"{match.group(1)}.json"
        try:
            data = json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        if not data.get("steps"):
            return ""
        return render(match.group(1), data, language, texts)

    return MARKER.sub(degistir, body_html)


# Oynatıcı. Her `.canli` kutusu kendi verisini (`.canli-veri`) okur.
#
# Bir adım "bu satır çalıştı, sonuç bu" demek. Tahmin sorusu olan adıma
# gelince sonuç önce gizlenir: değer sorusunda bir önceki adımın değerleri
# görünür, satır sorusunda çalışan satır işaretlenmez. Cevap verilince (ya
# da "Göster"e basılınca) adım açılır; açılan soru bir daha sorulmaz.
PLAYER_SCRIPT = """
<script>
(function () {
  var reduced = !!(window.OdysseyMotion && window.OdysseyMotion.reduced);
  function esc(s) {
    return String(s).replace(/[&<>]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]; });
  }
  function fill(s, vals) {
    return s.replace(/\\{(\\w+)\\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ''; });
  }

  function Player(box) {
    var data = JSON.parse(box.querySelector('.canli-veri').textContent);
    var T = data.t, steps = data.steps, notes = data.notes;
    var lines = box.querySelectorAll('.canli-kod .ln');
    var varsEl = box.querySelector('.canli-degiskenler');
    var outEl = box.querySelector('.canli-cikti');
    var neEl = box.querySelector('.ne'), nedenEl = box.querySelector('.neden');
    var soruEl = box.querySelector('.soru');
    var sayac = box.querySelector('.sayac');
    var oynatBtn = box.querySelector('.oynat');
    var index = -1, timer = null, auto = false, answered = {};
    // Otomatik oynatmada adım başına süre (Alican 14 Aralık: 2,6 sn yavaştı).
    // Bir soru cevaplanınca açıklama okunsun diye biraz daha beklenir.
    var STEP_MS = 1700, AFTER_ANSWER_MS = 2600;
    // Durum sayfa yeniden yüklense de (dil değişimi, tema, ilerleme) kalsın:
    // `window.name` aynı sekmede yüklemeler arasında korunuyor. Anahtar
    // şemanın adı ve adım sayısı; içerik değişince eski durum geçersiz.
    var KEY = box.dataset.name + ':' + steps.length, PREFIX = 'odyssey-canli:';
    function loadAll() {
      try {
        if (window.name.indexOf(PREFIX) === 0) return JSON.parse(window.name.slice(PREFIX.length));
      } catch (err) {}
      return {};
    }
    function save() {
      var all = loadAll();
      all[KEY] = {i: index, a: answered, p: auto};
      window.name = PREFIX + JSON.stringify(all);
    }

    // Adımdan sonra görünen çerçeveler: en dıştaki program, içteki
    // çağrılar sırayla. Her çerçevede aynı listeyi gösteren adlar birlikte.
    // Başlangıçta (-1) dersin önceki bloklarından hazır gelen adlar.
    function frames(i) {
      return i < 0 ? data.base : steps[i].stack;
    }
    function valueOf(i, name) {
      var fs = frames(i);
      for (var k = fs.length - 1; k >= 0; k--) if (name in fs[k].vars) return fs[k].vars[name];
      return null;
    }

    function valueHtml(v, focus) {
      if (v.t === 'function') return '<span class="kutu fn">' + esc(T.func) + ' ' + esc(v.r) + '</span>';
      if (v.t === 'class') return '<span class="kutu fn">' + esc(T.cls) + ' ' + esc(v.r) + '</span>';
      if (v.table) {
        var tb = v.table, head = '';
        if (tb.cols.length) {
          head = '<tr>' + (tb.index.length ? '<th></th>' : '') +
                 tb.cols.map(function (c) { return '<th>' + esc(c).replace(/_/g, '_<wbr>') + '</th>'; }).join('') +
                 (tb.wide ? '<th>…</th>' : '') + '</tr>';
        }
        var body = tb.rows.map(function (r, j) {
          var on = focus && (focus.index === j || (focus.index === undefined && j >= focus.from && j < focus.to));
          return '<tr' + (on ? ' class="odak"' : '') + '>' + (tb.index.length ? '<th>' + esc(tb.index[j]) + '</th>' : '') +
                 r.map(function (c) { return '<td>' + esc(c) + '</td>'; }).join('') +
                 (tb.wide ? '<td class="fazla">…</td>' : '') + '</tr>';
        }).join('');
        return '<span class="tablo-ad">' + esc(tb.name || v.r) + '</span><table class="tablo">' + head + body + '</table>' +
               (tb.more ? '<span class="tur">…</span>' : '');
      }
      if (v.items) {
        var cells = v.items.map(function (it, j) {
          var on = focus && (focus.index === j || (focus.index === undefined && j >= focus.from && j < focus.to));
          return '<span class="hucre' + (on ? ' odak' : '') + '">' + (data.indexes ? '<i>' + j + '</i>' : '') + esc(it) + '</span>';
        });
        // Kendi sınıfımızın nesnesi `Node(value: 1, next: None)` biçiminde.
        var kap = {list: ['[', ']'], tuple: ['(', ')'], dict: ['{', '}'], set: ['{', '}'],
                   Series: ['[', ']'], ndarray: ['[', ']']}[v.t] || [v.r + '(', ')'];
        var open = kap[0], close = kap[1];
        return '<span class="liste"><span class="ayrac">' + open + '</span>' + cells.join('') +
               '<span class="ayrac">' + close + '</span></span>';
      }
      return '<span class="kutu">' + esc(v.r) + '</span>' +
             (data.types ? '<span class="tur">' + esc(v.t) + '</span>' : '');
    }

    function drawVars(i, shownStep) {
      var fs = frames(shownStep);
      var focus = i >= 0 && shownStep === i && notes[i] ? notes[i].focus : null;
      var html = '';
      fs.forEach(function (f, depth) {
        var rows = [], byRef = {};
        Object.keys(f.vars).forEach(function (name) {
          var v = f.vars[name];
          if (v.ref && byRef[v.ref]) { byRef[v.ref].names.push(name); return; }
          var row = {names: [name], v: v};
          if (v.ref) byRef[v.ref] = row;
          rows.push(row);
        });
        if (depth > 0) html += '<div class="cerceve"><div class="cerceve-ad">' + esc(fill(T.inside, {name: f.func})) + '</div>';
        rows.forEach(function (row) {
          var prev = shownStep >= 0 ? valueOf(shownStep - 1, row.names[0]) : null;
          var changed = !prev || prev.r !== row.v.r;
          var cls = 'satir' + (changed && shownStep >= 0 ? ' degisti' : '');
          var old = prev && changed && !row.v.items && !row.v.table && row.v.t !== 'function'
            ? '<span class="eski">' + esc(prev.r) + '</span><span class="ok">→</span>' : '';
          var f2 = focus && row.names.indexOf(focus.var) >= 0 ? focus : null;
          var same = row.names.length > 1
            ? '<span class="ayni">' + esc(row.v.t === 'list' ? T.same : T.same_obj) + '</span>' : '';
          html += '<div class="' + cls + '"><span class="ad">' + row.names.map(esc).join(', ') + '</span>' +
                  '<span class="esit">=</span>' + old + valueHtml(row.v, f2) + same + '</div>';
        });
        if (depth > 0) html += '</div>';
      });
      varsEl.innerHTML = html || '<div class="bos">' + esc(T.no_vars) + '</div>';
    }

    function drawOut(shownStep) {
      var text = shownStep >= 0 ? steps[shownStep].out : '';
      var prev = shownStep > 0 ? steps[shownStep - 1].out : '';
      if (!text) { outEl.innerHTML = '<div class="bos">' + esc(T.no_output) + '</div>'; return; }
      var rows = text.replace(/\\n$/, '').split('\\n');
      var oldCount = prev ? prev.replace(/\\n$/, '').split('\\n').length : 0;
      outEl.innerHTML = rows.map(function (r, j) {
        return '<div' + (j >= oldCount ? ' class="yeni"' : '') + '>' + esc(r) + '</div>';
      }).join('');
    }

    function drawLine(line) {
      lines.forEach(function (el) {
        el.classList.toggle('su-an', +el.dataset.line === line);
      });
    }

    function pending(i) {
      return !!(i >= 0 && notes[i] && notes[i].ask && !answered[i]);
    }

    function showAsk(i) {
      var a = notes[i].ask;
      soruEl.hidden = false;
      soruEl.querySelector('.q').innerHTML = a.q;
      var sonuc = soruEl.querySelector('.sonuc');
      sonuc.innerHTML = '';
      var secenek = soruEl.querySelector('.secenek');
      secenek.innerHTML = '';
      a.choices.forEach(function (c) {
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = a.type === 'line' ? fill(T.line, {n: c}) : c;
        b.addEventListener('click', function () { choose(i, c, b); });
        secenek.appendChild(b);
      });
      var g = document.createElement('button');
      g.type = 'button';
      g.className = 'goster';
      g.textContent = T.show;
      g.addEventListener('click', function () { choose(i, null, g); });
      secenek.appendChild(g);
    }

    function choose(i, c, btn) {
      var a = notes[i].ask, step = steps[i];
      var right = a.type === 'line' ? step.line
        : a.type === 'out' ? step.out.replace(/\\n$/, '').split('\\n').pop()
        : valueOf(i, a.var).r;
      answered[i] = c === null ? 'shown' : (String(c) === String(right) ? 'right' : 'wrong');
      soruEl.querySelectorAll('.secenek button').forEach(function (b) {
        b.disabled = true;
        if (b.textContent === (a.type === 'line' ? fill(T.line, {n: right}) : String(right))) b.classList.add('dogru');
      });
      if (answered[i] === 'wrong') btn.classList.add('yanlis');
      var head = answered[i] === 'right' ? T.right : answered[i] === 'wrong' ? T.wrong : '';
      soruEl.querySelector('.sonuc').innerHTML =
        (head ? '<b>' + esc(head) + '</b> ' : '') + a.explain;
      reveal(i);
      soruEl.classList.remove('bekliyor');
      save();
      if (auto) schedule(AFTER_ANSWER_MS);
    }

    function reveal(i) {
      drawLine(steps[i].line);
      drawVars(i, i);
      drawOut(i);
      neEl.innerHTML = notes[i] ? notes[i].what : '';
      nedenEl.innerHTML = notes[i] ? notes[i].why : '';
      if (!reduced) {
        box.querySelectorAll('.satir.degisti, .canli-cikti .yeni').forEach(function (el) {
          el.classList.remove('parla'); void el.offsetWidth; el.classList.add('parla');
        });
      }
    }

    function go(i) {
      show(i);
      save();
    }

    function show(i) {
      index = Math.max(-1, Math.min(steps.length - 1, i));
      sayac.textContent = index < 0 ? '' : fill(T.step, {n: index + 1, total: steps.length}) +
        (steps[index].skipped ? ' · ' + fill(T.skipped, {n: steps[index].skipped}) : '');
      soruEl.hidden = true;
      if (index < 0) {
        drawLine(0); drawVars(-1, -1); drawOut(-1);
        neEl.innerHTML = esc(T.start); nedenEl.innerHTML = '';
        return;
      }
      if (pending(index)) {
        // Sonuç gizli: bir önceki adımın görüntüsü, soru açık. Otomatik
        // oynatma sürüyorsa cevabı bekler, cevaptan sonra kendisi devam eder.
        soruEl.classList.toggle('bekliyor', auto);
        var a = notes[index].ask;
        drawLine(a.type === 'line' ? 0 : steps[index].line);
        drawVars(index - 1, index - 1);
        drawOut(index - 1);
        // Adımın cümlesi cevabı söylüyor ("`y` 5 olur"); soru açıkken yazılmıyor.
        neEl.innerHTML = '';
        nedenEl.innerHTML = '';
        showAsk(index);
        return;
      }
      if (notes[index] && notes[index].ask) {
        showAsk(index);
        soruEl.querySelectorAll('.secenek button').forEach(function (b) { b.disabled = true; });
        soruEl.hidden = true;
      }
      reveal(index);
    }

    function setButton() {
      oynatBtn.textContent = auto ? '❚❚' : '▶';
      oynatBtn.title = auto ? T.pause : T.play;
    }
    function schedule(ms) {
      clearTimeout(timer);
      timer = auto ? setTimeout(tick, ms || STEP_MS) : null;
    }
    function tick() {
      timer = null;
      if (!auto || pending(index)) return;   // soru açık: cevap bekleniyor
      if (index >= steps.length - 1) { stop(); return; }
      go(index + 1);
      if (!pending(index)) schedule();
    }
    function stop() {
      auto = false;
      clearTimeout(timer);
      timer = null;
      soruEl.classList.remove('bekliyor');
      setButton();
      save();
    }
    function play() {
      auto = true;
      setButton();
      if (index >= steps.length - 1) go(-1);
      if (pending(index)) {
        // Soru açıkken ▶: oynatma açılır, cevaptan sonra devam eder.
        soruEl.classList.add('bekliyor');
        save();
        return;
      }
      go(index + 1);
      if (!pending(index)) schedule();
    }

    // Baştan izleyen kişiye sorular yeniden soruluyor.
    box.querySelector('.bas').addEventListener('click', function () { stop(); answered = {}; go(-1); });
    box.querySelector('.geri').addEventListener('click', function () { stop(); go(index - 1); });
    box.querySelector('.ileri').addEventListener('click', function () {
      stop(); if (!pending(index)) go(index + 1);
    });
    oynatBtn.addEventListener('click', function () { auto ? stop() : play(); });
    box.addEventListener('keydown', function (e) {
      if (e.target.closest('.soru')) return;
      // Odak bir düğmedeyse boşluk o düğmeye basar; ikinci kez işlenmesin.
      if (e.key === ' ' && e.target.tagName === 'BUTTON') return;
      if (e.key === 'ArrowRight') { e.preventDefault(); stop(); if (!pending(index)) go(index + 1); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); stop(); go(index - 1); }
      else if (e.key === 'Home') { e.preventDefault(); stop(); answered = {}; go(-1); }
      else if (e.key === ' ') { e.preventDefault(); auto ? stop() : play(); }
    });
    box._canli = {go: go, choose: function (c) {
      var b = [].filter.call(soruEl.querySelectorAll('.secenek button'), function (x) {
        return x.textContent === String(c) || x.textContent === fill(T.line, {n: c});
      })[0];
      if (b) b.click();
    }, state: function () {
      return {index: index, pending: pending(index), answered: answered, playing: auto};
    }};

    var saved = loadAll()[KEY];
    if (saved) {
      answered = saved.a || {};
      show(saved.i);
      if (saved.p) {
        auto = true;
        setButton();
        if (pending(index)) soruEl.classList.add('bekliyor');
        else schedule();
      }
    } else {
      go(-1);
    }
  }

  document.querySelectorAll('.canli').forEach(function (box) {
    try { Player(box); } catch (err) { box.classList.add('bozuk'); }
  });
})();
</script>
"""

TEXT_KEYS = (
    "title", "vars", "output", "restart", "prev", "play", "pause", "next", "step", "skipped",
    "start", "show", "right", "wrong", "line", "inside", "same", "same_obj", "func", "cls", "extra",
    "no_vars", "no_output",
)


def texts(t) -> dict:
    """Oynatıcının dil metinleri (`live.*`)."""
    return {key: t(f"live.{key}") for key in TEXT_KEYS}
