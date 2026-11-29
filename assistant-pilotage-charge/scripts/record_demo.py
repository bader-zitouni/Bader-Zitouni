"""
Enregistre automatiquement la vidéo de démo (≈ 3 min) avec zoom avant/arrière
sur chaque partie. Sortie : demo_output/demo.webm

Prérequis : backend (port 8000), frontend (port 5173) et Ollama déjà lancés.
Usage     : python scripts/record_demo.py
"""
import shutil
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:5173"
EMAIL = "tguermazi@vermeg.com"
OUT = Path(__file__).resolve().parent.parent / "demo_output"
W, H = 1600, 900

# Ces deux scripts sont injectés dans la page : zoom animé sur #root + bandeau de légende.
JS_SETUP = """
() => {
  const root = document.getElementById('root');
  root.style.transition = 'transform 0.9s cubic-bezier(.4,0,.2,1)';
  root.style.willChange = 'transform';
  document.documentElement.style.overflow = 'hidden';
  if (!document.getElementById('demo-caption')) {
    const c = document.createElement('div');
    c.id = 'demo-caption';
    c.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);' +
      'background:rgba(15,23,42,.92);color:#fff;padding:12px 26px;border-radius:12px;' +
      'font:600 20px Segoe UI,sans-serif;z-index:99999;opacity:0;transition:opacity .4s;' +
      'box-shadow:0 8px 24px rgba(0,0,0,.35);max-width:80vw;text-align:center';
    document.body.appendChild(c);
    const d = document.createElement('div');
    d.id = 'demo-cursor';
    d.style.cssText = 'position:fixed;width:22px;height:22px;border-radius:50%;' +
      'background:rgba(239,68,68,.55);border:2px solid #ef4444;z-index:99999;' +
      'pointer-events:none;transform:translate(-50%,-50%);left:-50px;top:-50px';
    document.body.appendChild(d);
    document.addEventListener('mousemove', e => {
      d.style.left = e.clientX + 'px'; d.style.top = e.clientY + 'px';
    });
  }
}
"""


def caption(page, text):
    page.evaluate(
        "t => { const c=document.getElementById('demo-caption'); if(!c) return;"
        " c.textContent=t; c.style.opacity = t ? 1 : 0; }", text)


def zoom_in(page, selector, scale=1.6):
    """Zoom progressif centré sur l'élément ; sans effet si l'élément est absent."""
    box = None
    try:
        box = page.locator(selector).first.bounding_box(timeout=3000)
    except Exception:
        pass
    if not box:
        return
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.evaluate(
        "([x,y,s]) => { const r=document.getElementById('root');"
        " r.style.transformOrigin = x+'px '+y+'px'; r.style.transform = 'scale('+s+')'; }",
        [cx, cy, scale])
    page.wait_for_timeout(1000)


def zoom_out(page):
    page.evaluate("() => { document.getElementById('root').style.transform = 'scale(1)'; }")
    page.wait_for_timeout(1500)


def part(page, text, selector, hold_ms, scale=1.6):
    """Une 'partie' : légende + zoom avant, pause, zoom arrière."""
    caption(page, text)
    zoom_in(page, selector, scale)
    page.wait_for_timeout(hold_ms)
    zoom_out(page)


def go_tab(page, label):
    page.locator(".v-nav__item", has_text=label).first.click()
    page.wait_for_timeout(1200)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, args=[f"--window-size={W},{H + 100}"])
        ctx = browser.new_context(viewport={"width": W, "height": H},
                                  record_video_dir=str(OUT),
                                  record_video_size={"width": W, "height": H})
        page = ctx.new_page()
        page.goto(URL)
        page.wait_for_selector(".login-input")
        page.evaluate(JS_SETUP)
        page.wait_for_timeout(1500)

        # 1. Connexion (≈ 25 s)
        caption(page, "1. Connexion sécurisée — accès réservé au manager")
        zoom_in(page, ".login-form", 1.5)
        page.fill(".login-input", "inconnu@exemple.com")
        page.wait_for_timeout(600)
        page.click(".login-submit-btn")
        page.wait_for_timeout(2500)
        caption(page, "Email non autorisé → accès refusé")
        page.wait_for_timeout(1800)
        page.fill(".login-input", "")
        page.type(".login-input", EMAIL, delay=70)
        page.wait_for_timeout(500)
        zoom_out(page)
        page.click(".login-submit-btn")
        page.wait_for_selector(".v-nav__item", timeout=15000)
        page.wait_for_timeout(3000)
        page.evaluate(JS_SETUP)  # la page a changé : on réinjecte les overlays

        # 2. Dashboard : Badreddine Zitouni, juillet 2026, jour 24 (≈ 55 s)
        caption(page, "2. Dashboard — sélection de l'employé : Badreddine Zitouni")
        page.wait_for_timeout(800)
        page.evaluate("""() => {
          const sel = document.querySelector('select.v-select--wide'); if (!sel) return;
          const opt = [...sel.options].find(o => /badr/i.test(o.value + o.text) && /zitouni/i.test(o.value + o.text));
          if (opt) { const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;
            set.call(sel, opt.value); sel.dispatchEvent(new Event('change', {bubbles:true})); }
        }""")
        zoom_in(page, ".v-controls", 1.7)
        page.wait_for_timeout(1200)
        # Reculer jusqu'à juillet 2026
        caption(page, "Mois analysé : juillet 2026")
        for _ in range(40):
            if "juillet 2026" in page.locator(".v-month-label").inner_text().lower():
                break
            page.locator(".v-month-btn").first.click()
            page.wait_for_timeout(500)
        page.wait_for_timeout(2500)
        zoom_out(page)

        part(page, "Indicateurs du mois : activités, temps tracé, jours actifs", ".v-kpi-strip", 2500, 1.5)
        part(page, "Activité quotidienne — Jira, GitLab, Outlook", ".v-chart-wrap", 2500, 1.6)
        part(page, "Calendrier de juillet 2026 alimenté par les 3 sources", ".mgrid", 2500, 1.7)

        # Jour 24
        caption(page, "Sélection du 24 juillet 2026")
        page.locator(".mgrid__cell", has=page.locator(".mgrid__num", has_text="24")).first.click()
        page.wait_for_timeout(1500)
        try:
            page.locator(".v-seg__btn", has_text="IA").first.click(timeout=5000)
            page.wait_for_timeout(2500)
            part(page, "Analyse IA de la charge du 24 juillet", ".wl-verdict__label, .v-seg", 4500, 1.6)
            page.locator(".v-seg__btn", has_text="Traces").first.click(timeout=5000)
            page.wait_for_timeout(1000)
            part(page, "Traces détaillées du 24 juillet (Jira, GitLab, Outlook)", ".v-seg", 4500, 1.5)
        except Exception as e:
            print("Détail du jour non affiché :", e)

        # 3-8. Autres onglets, séquence rapide (≈ 15 s chacun)
        for label, text, sel, hold, sc in [
            ("Équipes", "3. Vue Équipes — charge par équipe", "main", 3500, 1.3),
            ("Heatmap", "4. Heatmap de présence", "main", 3500, 1.4),
            ("Alertes RH", "5. Alertes RH — détection des surcharges", "main", 3500, 1.4),
            ("Recherche", "6. Recherche et filtrage des employés", "main", 3000, 1.4),
            ("Tâches", "7. Affectation de tâches (Kanban)", "main", 3500, 1.3),
            ("Comparaison", "8. Comparaison des employés et des périodes", "main", 3500, 1.3),
        ]:
            go_tab(page, label)
            part(page, text, sel, hold, sc)

        # 9. Assistant IA RH (≈ 40 s)
        go_tab(page, "Dashboard")
        caption(page, "9. Assistant IA RH (Ollama, 100 % local)")
        page.click(".chat-float__btn")
        page.wait_for_selector(".hrchat__input", timeout=5000)
        zoom_in(page, ".hrchat__input", 1.5)
        page.type(".hrchat__input", "Qui est en surcharge ce mois-ci ?", delay=60)
        page.keyboard.press("Enter")
        page.wait_for_timeout(12000)  # temps de réponse du LLM
        zoom_out(page)

        caption(page, "Merci — Questions ?")
        page.wait_for_timeout(3000)
        caption(page, "")

        ctx.close()  # finalise la vidéo
        browser.close()

    videos = list(OUT.glob("*.webm"))
    if videos:
        videos[0].rename(OUT / "demo.webm")
    print(f"Terminé en {time.time() - t0:.0f}s -> {OUT / 'demo.webm'}")


if __name__ == "__main__":
    main()
