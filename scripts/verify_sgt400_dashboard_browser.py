"""Local read-only SGT400 dashboard browser smoke test. Never issues commands."""
import os
from playwright.sync_api import sync_playwright
base=os.environ.get("SGT400_FRONTEND_URL","http://localhost:5192")
routes={
"/dashboard":"SGT400", "/3d-analysis":"Exploded digital twin", "/dvr":"Persisted DVR validation",
"/pdm":"Stored RUL prediction", "/real-time-op":"Persisted RTO advisory",
"/graph-analysis":"Recorded sensor trends", "/alarms":"Persisted alarms",
"/connection":"Runtime service health", "/data-loggers":"Recorded sensor trends",
"/databases":"Persisted MySQL record counts", "/csm":"Runtime service health",
"/reporting":"System Reporting", "/thermo-vision":"Thermovision Monitoring",
"/control":"Industrial control status", "/checklist":"Manual inspection checklist",
"/monitoring":"Persisted DVR validation", "/optimization":"Persisted RTO advisory",
"/maintenance":"Stored RUL prediction", "/test-charts":"Recorded sensor trends"}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    page=browser.new_page(viewport={"width":1440,"height":900})
    errors=[]
    page.on("pageerror", lambda e: errors.append(str(e)))
    for path, marker in routes.items():
        response=page.goto(base+path,wait_until="domcontentloaded",timeout=60000)
        assert response.status==200, (path,response.status)
        page.get_by_text(marker,exact=False).first.wait_for(timeout=60000)
        assert "/login" not in page.url, path
        print("PASS",path,flush=True)
    page.goto(base+"/3d-analysis?component=compressor",wait_until="domcontentloaded")
    page.locator("canvas[aria-label='Interactive exploded 3D gas turbine model']").wait_for(timeout=60000)
    page.get_by_role("button",name="Start rotor illustration").click()
    page.get_by_role("button",name="Stop rotor illustration").wait_for(timeout=15000)
    page.get_by_role("button",name="Turbine stages",exact=True).first.click()
    assert "component=turbine" in page.url
    page.get_by_text("No independent sensor mapping for this assembly").wait_for()
    page.get_by_role("link",name="DVR",exact=True).first.click()
    page.get_by_text("Persisted DVR validation").wait_for()
    assert "component=turbine" in page.url
    assert not errors, errors
    browser.close()
    print("SGT400_BROWSER_PASS")
