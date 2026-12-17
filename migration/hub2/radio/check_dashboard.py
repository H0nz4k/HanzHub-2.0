"""Offline Playwright regression with the actual Dashboard radio fragment."""
import base64
from io import BytesIO
from pathlib import Path
import shutil

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
html = (HERE / 'dashboard-web.patch').read_text().split('+  <div class="radio-layout">', 1)[1]
html = '<div class="radio-layout">' + '\n'.join(line[1:] for line in html.split('@@', 1)[0].splitlines() if line.startswith('+'))
station_ids = ['radio1', 'zun', 'helax']
stations = [dict(id=key, name=key, urls=['https://example.invalid/' + key]) for key in station_ids]


def jpeg(color):
    data = BytesIO()
    Image.new("RGB", (192, 192), color).save(data, "JPEG")
    return base64.b64encode(data.getvalue()).decode()


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.route("**/*", lambda route: route.abort())
    page.set_content('<meta name="viewport" content="width=device-width"><button id="radio-presets-jump"></button>' + html)
    page.evaluate("""stations => {
      HTMLMediaElement.prototype.play = function() {
        this.dispatchEvent(new Event('playing'));
        return Promise.resolve();
      };
      Object.defineProperty(document.getElementById('radio-audio'), 'src', {set: () => {}});
      window.pending = {};
      window.setInterval = fn => {window.refresh = fn;};
      window.fetch = async path => {
        if (path === '/api/radio/stations') return Response.json({stations});
        if (path === '/api/radio/presets') return Response.json([]);
        const key = new URL(path, 'https://example.invalid').searchParams.get('station');
        return new Promise(resolve => {window.pending[key] = value => resolve(Response.json(value));});
      };
    }""", stations)
    page.add_style_tag(path=str(HERE/'dashboard-radio.css'))
    page.add_script_tag(path=str(HERE/'dashboard-radio.js'))
    page.click('#radio-play')
    page.click('button[value=zun]')
    cover, logo = jpeg("red"), jpeg("blue")
    info = dict(cover=cover, logo=logo, artist="Example Artist", song="Mix", title="Example Artist - Mix")
    page.evaluate('data => window.pending.zun(data)', info)
    page.wait_for_selector('.radio-art img:visible', timeout=2000)
    page.evaluate("window.pending.radio1({title:'STALE'})")
    assert page.inner_text('#radio-now') == 'Mix'
    for width in (1120, 390, 320):
        page.set_viewport_size(dict(width=width, height=800))
        assert page.evaluate('document.body.scrollWidth <= window.innerWidth')
    page.evaluate("void window.refresh()")
    page.evaluate("data => window.pending.zun(data)", dict(title="New", logo=logo))
    assert page.get_attribute('.radio-art img', 'src').endswith(logo)
    page.click('button[value=helax]')
    assert not page.is_visible('.radio-art img')
    page.click('#radio-stop')
    page.evaluate('data => window.pending.helax(data)', info)
    assert page.inner_text('#radio-now') == 'Přehrávání je zastavené'
    assert not page.is_visible('.radio-art img')
    assert not errors, errors
    browser.close()
    print("Station switch, late replies, artwork fallback, mobile and stop passed.")
